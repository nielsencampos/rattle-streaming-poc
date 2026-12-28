// What the assistant sends, and the question that comes out of it.

package mcpserver

import (
	"bytes"
	"embed"
	"encoding/json"
	"errors"
	"fmt"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// longestByDay is the longest period to count by day.
const longestByDay = 366 * 24 * time.Hour

// contract has the files of testdata/mcp-v1/, and a test compares them.
//
//go:embed contract
var contract embed.FS

// refusal is a wrong value. Its text is the sentence for the assistant, and never has the value.
type refusal string

// Error gives the sentence.
//
// Returns:
//
//	The sentence.
func (r refusal) Error() string { return string(r) }

// question is one of the queries of contract/, and its values as texts, from $1 on. A nil is NULL.
type question struct {
	query  string
	values [][]byte
}

// tool is what the contract says of one tool.
type tool struct {
	announced *mcp.Tool
	arguments []argument
}

// argument is one that a tool takes, with its default, or nil if it has none.
type argument struct {
	name       string
	isRequired bool
	otherwise  []byte
}

// readContract reads what the server announces.
//
// Returns:
//
//	The instructions.
//	The tools, by name.
//
// Raises:
//
//	An error of the JSON, which only a wrong file in the program gives.
func readContract() (string, map[string]tool, error) {
	text, err := contract.ReadFile("contract/tools.json")
	if err != nil {
		return "", nil, err
	}
	var file struct {
		Instructions string
		Tools        []json.RawMessage
	}
	if err := json.Unmarshal(text, &file); err != nil {
		return "", nil, err
	}
	tools := map[string]tool{}
	for _, one := range file.Tools {
		var announced mcp.Tool
		var taken struct {
			InputSchema struct {
				Properties json.RawMessage
				Required   []string
			}
		}
		err := errors.Join(json.Unmarshal(one, &announced), json.Unmarshal(one, &taken))
		if err != nil {
			return "", nil, err
		}
		arguments, err := readArguments(taken.InputSchema.Properties, taken.InputSchema.Required)
		if err != nil {
			return "", nil, err
		}
		tools[announced.Name] = tool{&announced, arguments}
	}
	return file.Instructions, tools, nil
}

// readArguments reads the arguments of a schema in the order of the file, which a map would lose.
//
// Args:
//
//	properties: The JSON object with them.
//	required: The names of the ones that must be there.
//
// Returns:
//
//	The arguments.
//
// Raises:
//
//	An error of the JSON.
func readArguments(properties []byte, required []string) ([]argument, error) {
	decoder := json.NewDecoder(bytes.NewReader(properties))
	if _, err := decoder.Token(); err != nil {
		return nil, err
	}
	var arguments []argument
	for decoder.More() {
		name, err := decoder.Token()
		var schema struct{ Default json.RawMessage }
		if err := errors.Join(err, decoder.Decode(&schema)); err != nil {
			return nil, err
		}
		text := fmt.Sprint(name)
		arguments = append(arguments,
			argument{text, slices.Contains(required, text), schema.Default})
	}
	return arguments, nil
}

// ask turns what the assistant sent into a question.
//
// Args:
//
//	came: The arguments, each one as decode gives it.
//
// Returns:
//
//	The query of the tool, with good values.
//
// Raises:
//
//	A refusal, at the first thing that is wrong.
func (t tool) ask(came map[string]any) (question, error) {
	name := t.announced.Name
	values, err := t.read(came)
	if err != nil {
		return question{}, err
	}
	if err := checkPeriod(values); err != nil {
		return question{}, err
	}
	if err := checkRanges(values); err != nil {
		return question{}, err
	}
	if name == "earthquake_counts" {
		query := name + "_by_" + string(values["by"])
		return question{query, [][]byte{values["start"], values["end"]}}, nil
	}
	asked := question{query: name}
	for _, one := range t.arguments { // the queries have them in the order of tools.json
		asked.values = append(asked.values, values[one.name])
	}
	return asked, nil
}

// read checks the names, and then each value by itself.
//
// Args:
//
//	came: As in ask.
//
// Returns:
//
//	The value of every argument, with its default, or nil if it has none.
//
// Raises:
//
//	A refusal, at the first thing that is wrong.
func (t tool) read(came map[string]any) (map[string][]byte, error) {
	names := make([]string, len(t.arguments))
	for i, one := range t.arguments {
		names[i] = one.name
	}
	for name := range came {
		if !slices.Contains(names, name) {
			return nil, refusal(fmt.Sprintf(
				"unknown argument: %s takes %s", t.announced.Name, listed(names)))
		}
	}
	values := map[string][]byte{}
	for _, one := range t.arguments {
		value := came[one.name]
		if value == nil {
			if one.isRequired {
				return nil, refusal(one.name + " is missing")
			}
			values[one.name] = one.otherwise
			continue
		}
		rule := rules[one.name]
		text, good := rule.read(value)
		if !good {
			return nil, refusal(one.name + " must be " + rule.must)
		}
		values[one.name] = []byte(text)
	}
	return values, nil
}

// listed writes the names for the sentence of an unknown argument.
//
// Args:
//
//	names: The ones of a tool.
//
// Returns:
//
//	"none", or "only" and the names.
func listed(names []string) string {
	if len(names) == 0 {
		return "none"
	}
	last := len(names) - 1
	if last == 0 {
		return "only " + names[0]
	}
	return "only " + strings.Join(names[:last], ", ") + " and " + names[last]
}

// checkPeriod checks the two ends of a period, if the tool has one.
//
// Args:
//
//	values: Its values, each one good by itself.
//
// Raises:
//
//	A refusal, if they do not agree.
func checkPeriod(values map[string][]byte) error {
	byDay := string(values["by"]) == "day"
	if values["start"] == nil || values["end"] == nil {
		if byDay {
			return refusal("start and end are needed to count by day")
		}
		return nil
	}
	start, startErr := time.Parse(time.RFC3339, string(values["start"]))
	end, endErr := time.Parse(time.RFC3339, string(values["end"]))
	if err := errors.Join(startErr, endErr); err != nil {
		return err
	}
	// Of more than 292 years, Sub gives the longest time that it has.
	period := end.Sub(start)
	if period <= 0 {
		return refusal("start must be before end")
	}
	if byDay && period > longestByDay {
		return refusal(
			"start and end must have at most 366 days between them to count by day")
	}
	return nil
}

// checkRanges checks the sides of the box and the magnitudes, if the tool has them.
//
// Args:
//
//	values: Its values, each one good by itself.
//
// Raises:
//
//	A refusal, if two of them are the other way round.
func checkRanges(values map[string][]byte) error {
	for _, name := range []string{"latitude", "longitude", "magnitude"} {
		low, high := values["min_"+name], values["max_"+name]
		if low == nil || high == nil {
			continue
		}
		// With at most 9 digits, two numbers that are different stay so in 64 bits.
		from, fromErr := strconv.ParseFloat(string(low), 64)
		to, toErr := strconv.ParseFloat(string(high), 64)
		if err := errors.Join(fromErr, toErr); err != nil {
			return err
		}
		if from > to {
			hint := ""
			if name == "longitude" {
				hint = ": for a box that crosses 180 degrees, search twice"
			}
			return refusal(fmt.Sprintf("min_%s must not be above max_%s%s", name, name, hint))
		}
	}
	return nil
}
