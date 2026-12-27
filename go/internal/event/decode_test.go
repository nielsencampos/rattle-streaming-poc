// Tests of the decoder, with the shared messages and with bytes changed at random.

package event

import (
	"encoding/binary"
	"reflect"
	"testing"
)

// sharedMessages is testdata/message-v1.json.
type sharedMessages struct {
	Valid []struct {
		Name   string
		Fields sharedFields
		Hex    string
	}
	Invalid []struct {
		Name string
		Hex  string
	}
}

// sharedFields has the fields of a message, with the names of the page.
type sharedFields struct {
	Updated       int64
	Time          int64
	Latitude      int32
	Longitude     int32
	Depth         *int32
	Magnitude     *int16
	EventID       string   `json:"event_id"`
	OtherIDs      []string `json:"other_ids"`
	Place         *string
	MagnitudeType *string `json:"magnitude_type"`
	EventType     string  `json:"event_type"`
	Status        string
	Network       string
}

// message puts the fields of the file in the form of the decoder.
//
// Returns:
//
//	The message. A depth or a magnitude that is missing is 0, and its flag is false.
func (f sharedFields) message() message {
	m := message{hasDepth: f.Depth != nil, hasMagnitude: f.Magnitude != nil}
	m.Updated, m.Time = f.Updated, f.Time
	m.Latitude, m.Longitude = f.Latitude, f.Longitude
	if f.Depth != nil {
		m.Depth = *f.Depth
	}
	if f.Magnitude != nil {
		m.Magnitude = *f.Magnitude
	}
	m.ID, m.Place, m.MagnitudeType = f.EventID, f.Place, f.MagnitudeType
	if len(f.OtherIDs) > 0 {
		m.OtherIDs = f.OtherIDs
	}
	m.Type, m.Status, m.Network = f.EventType, f.Status, f.Network
	return m
}

// encode writes a message again. Each event has only one way to be written.
//
// Args:
//
//	m: What the decoder gave.
//
// Returns:
//
//	The bytes of version 1.
func encode(m message) []byte {
	flags := byte(0)
	if m.hasMagnitude {
		flags |= 1
	}
	if m.hasDepth {
		flags |= 2
	}
	big := binary.BigEndian
	out := big.AppendUint64([]byte{1, flags}, uint64(m.Updated))
	out = big.AppendUint64(out, uint64(m.Time))
	for _, number := range []int32{m.Latitude, m.Longitude, m.Depth} {
		out = big.AppendUint32(out, uint32(number))
	}
	out = big.AppendUint16(out, uint16(m.Magnitude))
	out = appendText(out, &m.ID)
	out = big.AppendUint32(out, uint32(len(m.OtherIDs)))
	for _, id := range m.OtherIDs {
		out = appendText(out, &id)
	}
	for _, text := range []*string{m.Place, m.MagnitudeType, &m.Type, &m.Status, &m.Network} {
		out = appendText(out, text)
	}
	return out
}

// appendText writes a string of the message.
//
// Args:
//
//	out: The bytes before it.
//	text: The string, or nil for a null one.
//
// Returns:
//
//	Those bytes, with the size and the string after them.
func appendText(out []byte, text *string) []byte {
	if text == nil {
		return append(out, 0xff, 0xff)
	}
	return append(binary.BigEndian.AppendUint16(out, uint16(len(*text))), *text...)
}

// TestSharedMessages compares each field of the good messages, and refuses the others.
func TestSharedMessages(t *testing.T) {
	t.Parallel()
	var shared sharedMessages
	readJSON(t, "message-v1.json", &shared)
	for _, valid := range shared.Valid {
		got, ok := decode(fromHex(t, valid.Hex))
		if want := valid.Fields.message(); !ok || !reflect.DeepEqual(got, want) {
			t.Errorf("%s: got %+v, and not %+v", valid.Name, got, want)
		}
	}
	for _, invalid := range shared.Invalid {
		result := outcome(Record{Value: fromHex(t, invalid.Hex)})
		if result != "malformed message" && result != "stop" && result != "empty message" {
			t.Errorf("%s: got %q", invalid.Name, result)
		}
	}
}

// TestHugeCountReservesNothing gives a message that says it has 2,147,483,647 other ids.
func TestHugeCountReservesNothing(t *testing.T) {
	value := append(make([]byte, 34), 0x7f, 0xff, 0xff, 0xff)
	allocations := testing.AllocsPerRun(10, func() {
		if _, ok := decode(value); ok {
			t.Error("the message was accepted")
		}
	})
	if allocations > 50 {
		t.Errorf("%v allocations", allocations)
	}
}

// FuzzDecode changes the shared messages at random. What is accepted is written back equal, so no
// byte was ignored, and nothing panics. `go test` alone runs only the shared ones.
func FuzzDecode(f *testing.F) {
	var topic sharedTopic
	readJSON(f, "records-v1.json", &topic)
	for _, shared := range topic.Records {
		if value := shared.record(f).Value; len(value) > 0 {
			f.Add(value)
		}
	}
	f.Fuzz(func(t *testing.T, value []byte) {
		if len(value) == 0 || value[0] != version {
			return
		}
		if m, ok := decode(value); ok && string(encode(m)) != string(value) {
			t.Errorf("%x came back as %x", value, encode(m))
		}
	})
}
