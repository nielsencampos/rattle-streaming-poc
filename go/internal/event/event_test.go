// Tests of the checks of a record, with the topic that the three consumers share.

package event

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"slices"
	"testing"
)

// sharedRecord is a record of testdata/records-v1.json.
type sharedRecord struct {
	Name     string
	Time     *int64
	Key      *string
	Value    *string
	Expected string
}

// sharedTopic is the part of testdata/records-v1.json that these tests use.
type sharedTopic struct {
	Records []sharedRecord
	Stops   []sharedRecord
}

// readJSON reads a file of testdata/, or stops the test.
//
// Args:
//
//	name: The name of the file, with no folder.
//	value: A pointer to what the file fills.
func readJSON(t testing.TB, name string, value any) {
	t.Helper()
	text, err := os.ReadFile("../../../testdata/" + name)
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(text, value); err != nil {
		t.Fatal(err)
	}
}

// fromHex decodes a text in hexadecimal, or stops the test.
//
// Args:
//
//	text: Two digits for each byte.
//
// Returns:
//
//	The bytes, which are never nil: no byte is not a missing value.
func fromHex(t testing.TB, text string) []byte {
	t.Helper()
	decoded, err := hex.DecodeString(text)
	if err != nil {
		t.Fatal(err)
	}
	return decoded
}

// record makes what would come from Kafka.
//
// Returns:
//
//	The record. What the file does not have is missing: the time is NoTime, and the key or
//	    the value is nil.
func (s sharedRecord) record(t testing.TB) Record {
	t.Helper()
	record := Record{Time: NoTime}
	if s.Time != nil {
		record.Time = *s.Time
	}
	if s.Key != nil {
		record.Key = fromHex(t, *s.Key)
	}
	if s.Value != nil {
		record.Value = fromHex(t, *s.Value)
	}
	return record
}

// outcome says what Check gave, in the words of the file.
//
// Args:
//
//	record: The one to check.
//
// Returns:
//
//	"saved", "stop" for an unknown version, or the reason to refuse it.
func outcome(record Record) string {
	_, reason, err := Check(record)
	if _, unknown := errors.AsType[UnknownVersionError](err); unknown {
		return "stop"
	}
	if reason != "" {
		return string(reason)
	}
	return "saved"
}

// TestSharedRecords gives each record alone to Check, also the one after the stop, which is good.
func TestSharedRecords(t *testing.T) {
	t.Parallel()
	var topic sharedTopic
	readJSON(t, "records-v1.json", &topic)
	for _, shared := range topic.Records {
		expected := shared.Expected
		if expected == "not read" {
			expected = "saved"
		}
		if got := outcome(shared.record(t)); got != expected {
			t.Errorf("%s: got %q, and not %q", shared.Name, got, expected)
		}
	}
	for _, shared := range topic.Stops {
		if got := outcome(shared.record(t)); got != "stop" {
			t.Errorf("%s: got %q, and not a stop", shared.Name, got)
		}
	}
}

// TestEveryReasonHasARecord looks for a reason that the shared topic never gives.
func TestEveryReasonHasARecord(t *testing.T) {
	t.Parallel()
	var topic sharedTopic
	readJSON(t, "records-v1.json", &topic)
	for _, rule := range rules {
		if !slices.ContainsFunc(topic.Records, func(shared sharedRecord) bool {
			return shared.Expected == string(rule.reason)
		}) {
			t.Errorf("no record is refused with %q", rule.reason)
		}
	}
}
