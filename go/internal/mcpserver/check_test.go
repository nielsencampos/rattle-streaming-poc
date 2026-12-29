// Tests of what goes to PostgreSQL, with the examples that the servers share. No test here needs a
// server.

package mcpserver

import (
	"encoding/json"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// folder has the examples.
var folder = servers.Root("testdata/mcp-v1")

// example is one of testdata/mcp-v1/cases.json.
type example struct {
	Name          string
	Tool          string
	Arguments     json.RawMessage
	ArgumentsText string `json:"arguments_text"`
	Query         string
	Values        []any
	Answer        string
	Error         string
}

// sent gives the arguments as the assistant sends them.
//
// Returns:
//
//	The JSON.
func (e example) sent() string {
	if e.ArgumentsText != "" {
		return e.ArgumentsText
	}
	return string(e.Arguments)
}

// examples reads the ones that the servers share.
//
// Returns:
//
//	At least one.
func examples(t *testing.T) []example {
	t.Helper()
	text, err := os.ReadFile(filepath.Join(folder, "cases.json"))
	servers.Must(t, err)
	var file struct{ Cases []json.RawMessage }
	servers.Must(t, json.Unmarshal(text, &file))
	var all []example
	for _, one := range file.Cases {
		var read example
		decoder := json.NewDecoder(strings.NewReader(string(one)))
		decoder.UseNumber()
		servers.Must(t, decoder.Decode(&read))
		all = append(all, read)
	}
	if len(all) == 0 {
		t.Fatal("no examples")
	}
	return all
}

// TestTheContractIsTheSame compares the copies in the program with the files of the contract.
func TestTheContractIsTheSame(t *testing.T) {
	t.Parallel()
	ours, theirs := map[string]string{}, map[string]string{}
	read := func(from fs.FS, to map[string]string) {
		names, err := fs.Glob(from, "queries/*")
		servers.Must(t, err)
		for _, name := range append(names, "tools.json") {
			text, err := fs.ReadFile(from, name)
			servers.Must(t, err)
			to[name] = string(text)
		}
	}
	inside, err := fs.Sub(contract, "contract")
	servers.Must(t, err)
	read(inside, ours)
	read(os.DirFS(folder), theirs)
	if len(ours) < 2 || !reflect.DeepEqual(ours, theirs) {
		t.Errorf("contract/ is not a copy of testdata/mcp-v1/")
	}
}

// TestEachValue asks the query of each good example with its values, and nothing for a wrong one.
func TestEachValue(t *testing.T) {
	t.Parallel()
	_, tools, err := readContract()
	servers.Must(t, err)
	for _, one := range examples(t) {
		came, err := decode([]byte(one.sent()))
		servers.Must(t, err)
		asked, err := tools[one.Tool].ask(came)
		if one.Query == "" {
			if err == nil || err.Error() != one.Error {
				t.Errorf("%s: %v", one.Name, err)
			}
			continue
		}
		var values [][]byte
		for _, value := range one.Values {
			switch value := value.(type) {
			case nil:
				values = append(values, nil)
			case string:
				values = append(values, []byte(value))
			case json.Number:
				values = append(values, []byte(value))
			}
		}
		if err != nil || asked.query != one.Query || !reflect.DeepEqual(asked.values, values) {
			t.Errorf("%s: %s %q, %v", one.Name, asked.query, asked.values, err)
		}
	}
}

// TestRanges takes a range with two equal limits. With two wrong ranges, the latitude is the one
// that is told.
func TestRanges(t *testing.T) {
	t.Parallel()
	_, tools, err := readContract()
	servers.Must(t, err)
	const latitude = "min_latitude must not be above max_latitude"
	const both = `{"min_longitude":"1","max_longitude":"0","min_latitude":"1","max_latitude":"0"}`
	for sent, want := range map[string]string{
		`{"min_magnitude":"5","max_magnitude":"5.00"}`: "",
		both: latitude,
	} {
		came, err := decode([]byte(sent))
		servers.Must(t, err)
		said := ""
		if _, err = tools["search_earthquakes"].ask(came); err != nil {
			said = err.Error()
		}
		if said != want {
			t.Errorf("%s: %q", sent, said)
		}
	}
}

// TestTheNamesOfATool writes them in the sentence, also when there is only one.
func TestTheNamesOfATool(t *testing.T) {
	t.Parallel()
	for want, names := range map[string][]string{
		"none": nil, "only a": {"a"}, "only a and b": {"a", "b"},
		"only a, b and c": {"a", "b", "c"},
	} {
		if got := listed(names); got != want {
			t.Errorf("%q, and not %q", got, want)
		}
	}
}

// TestArgumentsThatAreNotAnObject gives the code of the protocol.
func TestArgumentsThatAreNotAnObject(t *testing.T) {
	t.Parallel()
	for _, text := range []string{"[]", `"x"`, "1", "true"} {
		if came, err := decode([]byte(text)); err == nil {
			t.Errorf("%s: %v", text, came)
		}
	}
	for _, text := range []string{"", "null", "{}"} {
		if came, err := decode([]byte(text)); err != nil || len(came) != 0 {
			t.Errorf("%q: %v, %v", text, came, err)
		}
	}
}

// TestWrongContract gives an error for a schema that is not an object, or that ends too soon.
func TestWrongContract(t *testing.T) {
	t.Parallel()
	for _, text := range []string{"", `{"limit"`, `{"limit":{"default"`} {
		if arguments, err := readArguments([]byte(text), nil); err == nil {
			t.Errorf("%q: %v", text, arguments)
		}
	}
}

// TestLines lets only the lines with one good request pass, whatever comes before them.
func TestLines(t *testing.T) {
	t.Parallel()
	good := `{"jsonrpc":"2.0","id":1,"method":"ping"}`
	padded := func(size int) string {
		return good + strings.Repeat(" ", size-len(good)-1)
	}
	for name, c := range map[string]struct {
		line string
		pass bool
	}{
		"a request":                {good, true},
		"with a carriage return":   {good + "\r", true},
		"the longest line":         {padded(longestLine), true},
		"a line of one byte more":  {padded(longestLine + 1), false},
		"a line of 3 times that":   {padded(3 * longestLine), false},
		"not JSON":                 {"this is not JSON", false},
		"nothing":                  {"", false},
		"two requests in a list":   {"[" + good + "," + good + "]", false},
		"two requests, no list":    {good + good, false},
		"not UTF-8":                {strings.Replace(good, "ping", "\xff", 1), false},
		"an object of another use": {`{"method":"ping"}`, false},
	} {
		want := good + "\n"
		if c.pass {
			want = c.line + "\n" + want
		}
		for _, end := range []string{"\n", ""} { // the last line may have no line break
			got, err := io.ReadAll(newLines(strings.NewReader(c.line+"\n"+good+end), func() {}))
			if err != nil || strings.TrimSpace(string(got)) != strings.TrimSpace(want) {
				t.Errorf("%s: %d bytes, %v", name, len(got), err)
			}
		}
	}
}
