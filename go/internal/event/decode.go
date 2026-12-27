// The decoder of version 1 of the message. It never believes a size that came in the message: it
// looks at what is left first.

package event

import (
	"encoding/binary"
	"unicode/utf8"
)

// version is the only one that this program knows.
const version = 1

// The bits of the flags.
const (
	magnitudeFlag = 1 << 0
	depthFlag     = 1 << 1
)

// message is what the bytes say, before any limit is checked.
type message struct {
	Event
	hasDepth     bool
	hasMagnitude bool
}

// decode reads a whole message of version 1.
//
// Args:
//
//	value: The bytes, with a first one that Check has seen.
//
// Returns:
//
//	What the bytes say, with no limit checked yet. It only counts with true.
//	False if the page of the format refuses the bytes.
func decode(value []byte) (message, bool) {
	r := reader{left: value}
	r.take(1) // the version, which Check has seen
	flags := r.uint8()
	m := message{hasMagnitude: flags&magnitudeFlag != 0, hasDepth: flags&depthFlag != 0}
	m.Updated = int64(r.uint64())
	m.Time = int64(r.uint64())
	m.Latitude = int32(r.uint32())
	m.Longitude = int32(r.uint32())
	m.Depth = int32(r.uint32())
	m.Magnitude = int16(r.uint16())
	m.ID = r.text()
	m.OtherIDs = r.texts()
	m.Place = r.textOrNull()
	m.MagnitudeType = r.textOrNull()
	m.Type = r.text()
	m.Status = r.text()
	m.Network = r.text()

	knownFlags := flags&^(magnitudeFlag|depthFlag) == 0
	zeros := (m.hasDepth || m.Depth == 0) && (m.hasMagnitude || m.Magnitude == 0)
	return m, knownFlags && zeros && !r.bad && len(r.left) == 0
}

// reader takes the fields from the start of the bytes. After the first one that is wrong, bad stays
// true and everything it gives is zero or empty.
type reader struct {
	left []byte
	bad  bool
}

// take takes bytes from the start of what is left.
//
// Args:
//
//	size: How many. A negative number is wrong.
//
// Returns:
//
//	The bytes, or nil if there are not so many. Then nothing else can be taken.
func (r *reader) take(size int) []byte {
	if r.bad || size < 0 || size > len(r.left) {
		r.bad = true
		return nil
	}
	taken := r.left[:size]
	r.left = r.left[size:]
	return taken
}

// number takes the bytes of a number.
//
// Args:
//
//	size: How many.
//
// Returns:
//
//	The bytes, or as many zeros if there are not so many.
func (r *reader) number(size int) []byte {
	if taken := r.take(size); taken != nil {
		return taken
	}
	return make([]byte, size)
}

// uint8 reads 1 byte.
//
// Returns:
//
//	The number, or 0 after anything wrong.
func (r *reader) uint8() uint8 { return r.number(1)[0] }

// uint16 reads 2 bytes, big-endian.
//
// Returns:
//
//	The number, or 0 after anything wrong.
func (r *reader) uint16() uint16 { return binary.BigEndian.Uint16(r.number(2)) }

// uint32 reads 4 bytes, big-endian.
//
// Returns:
//
//	The number, or 0 after anything wrong.
func (r *reader) uint32() uint32 { return binary.BigEndian.Uint32(r.number(4)) }

// uint64 reads 8 bytes, big-endian.
//
// Returns:
//
//	The number, or 0 after anything wrong.
func (r *reader) uint64() uint64 { return binary.BigEndian.Uint64(r.number(8)) }

// text reads a string that may not be null.
//
// Returns:
//
//	The string. A null one is wrong, and gives an empty text.
func (r *reader) text() string {
	text := r.textOrNull()
	if text == nil {
		r.bad = true
		return ""
	}
	return *text
}

// textOrNull reads a string that may be null.
//
// Returns:
//
//	The string, or nil for the size -1. One that is cut or is not UTF-8 is wrong, and does
//	    not count.
func (r *reader) textOrNull() *string {
	size := int16(r.uint16())
	if size == -1 {
		return nil
	}
	text := string(r.take(int(size)))
	if !utf8.ValidString(text) {
		r.bad = true
	}
	return &text
}

// texts reads an array of strings, none of them null. Its count reserves no memory: a wrong one
// ends with the bytes.
//
// Returns:
//
//	The strings, or nil if there are none. They do not count if anything is wrong.
func (r *reader) texts() []string {
	count := int32(r.uint32())
	if count < 0 {
		r.bad = true
	}
	var texts []string
	for ; count > 0 && !r.bad; count-- {
		texts = append(texts, r.text())
	}
	return texts
}
