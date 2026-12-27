// Package event reads one record of the topic, and says whether it is an event to save or why it is
// refused. It has no IO, and follows docs/message-format.md.
package event

import (
	"fmt"
	"slices"
	"strings"
)

// NoTime is the time of a record that came with none, as Kafka writes it.
const NoTime = -1

// The limits of each number, which are accepted themselves. The times are the years 1 to 9999.
const (
	minTime      = -62_135_596_800_000
	maxTime      = 253_402_300_799_999
	maxLatitude  = 90_000_000
	maxLongitude = 180_000_000
	minDepth     = -10_000
	maxDepth     = 1_000_000
	minMagnitude = -300
	maxMagnitude = 1_000
	maxIDBytes   = 255
)

// Record is what comes from Kafka. A key or a value that is nil is missing, and an empty
// one is not.
type Record struct {
	// Time is in milliseconds since 1970, or NoTime.
	Time  int64
	Key   []byte
	Value []byte
}

// Event is one version of one earthquake, in the integers of the message.
type Event struct {
	// Updated and Time are in milliseconds since 1970, in UTC.
	Updated int64
	Time    int64
	// Latitude and Longitude are in millionths of a degree.
	Latitude  int32
	Longitude int32
	// Depth is in meters.
	Depth int32
	// Magnitude is in hundredths.
	Magnitude int16
	ID        string
	OtherIDs  []string
	// Place and MagnitudeType are nil when the USGS gives none.
	Place         *string
	MagnitudeType *string
	Type          string
	Status        string
	Network       string
}

// Reason says why a record is refused, with the text that goes to rejected_events.
type Reason string

// UnknownVersionError is what stops the consumer: a message that a newer producer wrote.
type UnknownVersionError struct {
	Version byte
}

// Error says which version came.
//
// Returns:
//
//	The sentence. The log has another one, with the offset too.
func (e UnknownVersionError) Error() string {
	return fmt.Sprintf("unknown version %d of the message", e.Version)
}

// rule is one line of the list of reasons, from the key on.
type rule struct {
	reason Reason
	broken func(Record, message) bool
}

// rules has the reasons in the order of the page. The first one that is broken counts.
var rules = []rule{
	{"no key", func(r Record, _ message) bool { return r.Key == nil }},
	{"key is not the event id", func(r Record, m message) bool { return string(r.Key) != m.ID }},
	{"no record time", func(r Record, _ message) bool { return r.Time == NoTime }},
	{"record time out of range", func(r Record, _ message) bool { return badTime(r.Time) }},
	{"updated out of range", func(_ Record, m message) bool { return badTime(m.Updated) }},
	{"time out of range", func(_ Record, m message) bool { return badTime(m.Time) }},
	{"latitude out of range", func(_ Record, m message) bool {
		return outside(m.Latitude, -maxLatitude, maxLatitude)
	}},
	{"longitude out of range", func(_ Record, m message) bool {
		return outside(m.Longitude, -maxLongitude, maxLongitude)
	}},
	{"no depth", func(_ Record, m message) bool { return !m.hasDepth }},
	{"depth out of range", func(_ Record, m message) bool {
		return outside(m.Depth, minDepth, maxDepth)
	}},
	{"no magnitude", func(_ Record, m message) bool { return !m.hasMagnitude }},
	{"magnitude out of range", func(_ Record, m message) bool {
		return outside(m.Magnitude, minMagnitude, maxMagnitude)
	}},
	{"empty event id", func(_ Record, m message) bool { return m.ID == "" }},
	{"event id too long", func(_ Record, m message) bool { return len(m.ID) > maxIDBytes }},
	{"character zero in a text", func(_ Record, m message) bool { return hasZero(m.Event) }},
}

// Check says whether a record is an event to save.
//
// Args:
//
//	record: What came from Kafka.
//
// Returns:
//
//	The event, which only counts if there is no reason and no error.
//	The reason to refuse the record, which is empty for a good one. It is the first of the
//	    list in docs/message-format.md.
//
// Raises:
//
//	UnknownVersionError: If the first byte is another version. Nothing else in the message is
//	    looked at before it.
func Check(record Record) (Event, Reason, error) {
	if record.Value == nil {
		return Event{}, "no value", nil
	}
	if len(record.Value) == 0 {
		return Event{}, "empty message", nil
	}
	if record.Value[0] != version {
		return Event{}, "", UnknownVersionError{Version: record.Value[0]}
	}
	decoded, ok := decode(record.Value)
	if !ok {
		return Event{}, "malformed message", nil
	}
	for _, rule := range rules {
		if rule.broken(record, decoded) {
			return Event{}, rule.reason, nil
		}
	}
	return decoded.Event, "", nil
}

// outside says whether a number is out of its limits.
//
// Args:
//
//	value: The number.
//	lowest: The smallest one that is good.
//	highest: The largest one that is good.
//
// Returns:
//
//	True if it is below the lowest or above the highest.
func outside[T int16 | int32 | int64](value, lowest, highest T) bool {
	return value < lowest || value > highest
}

// badTime says whether a time is before the year 1 or after the year 9999.
//
// Args:
//
//	ms: Milliseconds since 1970, in UTC.
//
// Returns:
//
//	True if it is.
func badTime(ms int64) bool {
	return outside(ms, minTime, maxTime)
}

// hasZero looks for the character zero, which PostgreSQL refuses.
//
// Args:
//
//	e: The event.
//
// Returns:
//
//	True if any of its texts has one, the other IDs included.
func hasZero(e Event) bool {
	texts := append(slices.Clone(e.OtherIDs), e.ID, e.Type, e.Status, e.Network)
	for _, text := range []*string{e.Place, e.MagnitudeType} {
		if text != nil {
			texts = append(texts, *text)
		}
	}
	return slices.ContainsFunc(texts, func(text string) bool {
		return strings.Contains(text, "\x00")
	})
}
