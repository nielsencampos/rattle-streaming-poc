// How each value is read, and what it must be.

package mcpserver

import (
	"encoding/json"
	"fmt"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// reader reads a value of the JSON. It gives the text for PostgreSQL, and whether the value is
// good.
type reader func(value any) (string, bool)

// rule is how an argument is read, and the end of the sentence that refuses it.
type rule struct {
	read reader
	must string
}

var (
	aTime     = rule{moment, "a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z"}
	latitude  = decimal(-90, 90, 6, "-23.5")
	longitude = decimal(-180, 180, 6, "-122.5")
	magnitude = decimal(-3, 10, 2, "4.5")
)

// rules has every argument of every tool.
var rules = map[string]rule{
	"start":         aTime,
	"end":           aTime,
	"min_latitude":  latitude,
	"max_latitude":  latitude,
	"min_longitude": longitude,
	"max_longitude": longitude,
	"min_magnitude": magnitude,
	"max_magnitude": magnitude,
	"days":          whole(150_000),
	"event_id":      {identifier, "a text from 1 to 255 bytes, with no character zero"},
	"by":            {dayOrMagnitude, "day or magnitude"},
	"limit":         whole(100),
}

var (
	// momentForm is stricter than time.Parse, which takes a fraction of a second too.
	momentForm = regexp.MustCompile(`^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$`)
	// digits is a JSON number with no point and no exponent.
	digits = regexp.MustCompile(`^[0-9]+$`)
)

// moment reads a time in UTC, which may be only a day.
//
// Args:
//
//	value: What came.
//
// Returns:
//
//	The time, with its hour.
//	Whether it is one.
func moment(value any) (string, bool) {
	text, _ := value.(string)
	if len(text) == len(time.DateOnly) {
		text += "T00:00:00Z"
	}
	if !momentForm.MatchString(text) || strings.HasPrefix(text, "0000") {
		return "", false
	}
	_, err := time.Parse(time.RFC3339, text)
	return text, err == nil
}

// decimal makes the rule of a text with a decimal number.
//
// Args:
//
//	lowest: The smallest one that is good.
//	highest: The largest one that is good.
//	places: How many decimal places it may have.
//	example: One that is good.
//
// Returns:
//
//	The rule. Its reader gives the text back as it came.
func decimal(lowest, highest float64, places int, example string) rule {
	form := regexp.MustCompile(
		fmt.Sprintf(`^-?(0|[1-9][0-9]{0,2})(\.[0-9]{1,%d})?$`, places))
	read := func(value any) (string, bool) {
		text, _ := value.(string)
		if !form.MatchString(text) {
			return "", false
		}
		number, err := strconv.ParseFloat(text, 64)
		return text, err == nil && lowest <= number && number <= highest
	}
	return rule{read, fmt.Sprintf("a text with a number from %g to %g, with at most %d decimal "+
		"places, such as %q", lowest, highest, places, example)}
}

// whole makes the rule of a JSON number written only with digits, from 1 on.
//
// Args:
//
//	highest: The largest one that is good.
//
// Returns:
//
//	The rule.
func whole(highest int) rule {
	read := func(value any) (string, bool) {
		written, _ := value.(json.Number)
		number, err := strconv.Atoi(written.String())
		return written.String(), err == nil && digits.MatchString(written.String()) &&
			1 <= number && number <= highest
	}
	return rule{read, fmt.Sprintf("a whole number from 1 to %d", highest)}
}

// identifier reads the ID of an event.
//
// Args:
//
//	value: What came.
//
// Returns:
//
//	The ID.
//	Whether it is one.
func identifier(value any) (string, bool) {
	text, _ := value.(string)
	return text, 1 <= len(text) && len(text) <= 255 && !strings.Contains(text, "\x00")
}

// dayOrMagnitude reads how to count.
//
// Args:
//
//	value: What came.
//
// Returns:
//
//	The same text.
//	Whether it is one of the two.
func dayOrMagnitude(value any) (string, bool) {
	text, _ := value.(string)
	return text, text == "day" || text == "magnitude"
}
