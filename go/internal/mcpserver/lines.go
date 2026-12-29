// What stands between the standard input and the library.

package mcpserver

import (
	"bufio"
	"encoding/json"
	"errors"
	"io"
	"unicode/utf8"

	"github.com/modelcontextprotocol/go-sdk/jsonrpc"
)

// longestLine is how many bytes a line may have, with its line break.
const longestLine = 64 << 10

// lines gives the library only the lines with one good request each, and skips the others in
// silence. The library alone answers several requests in one line, puts another character in the
// place of what is not UTF-8, and leaves after a line that is not JSON (docs/mcp.md).
type lines struct {
	input *bufio.Reader
	left  []byte
	// ended tells that the input is over. It may be called again.
	ended func()
}

// newLines makes the reader.
//
// Args:
//
//	input: Where the lines come from.
//	ended: What to call at the end of the input. It may be called again.
//
// Returns:
//
//	The reader.
func newLines(input io.Reader, ended func()) *lines {
	return &lines{input: bufio.NewReaderSize(input, longestLine), ended: ended}
}

// Read gives what is left of a good line, or looks for the next one.
//
// Args:
//
//	out: Where the bytes go.
//
// Returns:
//
//	How many bytes went.
//
// Raises:
//
//	io.EOF: At the end of the input. A good last line needs no line break.
//	Any other: Of the input.
func (l *lines) Read(out []byte) (int, error) {
	for len(l.left) == 0 {
		line, err := l.next()
		if err != nil {
			l.ended()
		}
		if isGood(line) {
			l.left = line
		} else if err != nil {
			return 0, err
		}
	}
	size := copy(out, l.left)
	l.left = l.left[size:]
	return size, nil
}

// next reads one line.
//
// Returns:
//
//	The line, which only counts until the next call, or nil if it is too long.
//
// Raises:
//
//	An error of the input, with what came before it.
func (l *lines) next() ([]byte, error) {
	line, err := l.input.ReadSlice('\n')
	if !errors.Is(err, bufio.ErrBufferFull) {
		return line, err
	}
	for errors.Is(err, bufio.ErrBufferFull) {
		_, err = l.input.ReadSlice('\n')
	}
	return nil, err
}

// Close closes nothing: the program ends soon after it.
//
// Returns:
//
//	Always nil.
func (l *lines) Close() error { return nil }

// isGood says whether the library may have a line.
//
// Args:
//
//	line: The line, with or without its line break.
//
// Returns:
//
//	True if it is UTF-8, and one message of JSON-RPC.
func isGood(line []byte) bool {
	// DecodeMessage alone takes a second object after the first one.
	_, err := jsonrpc.DecodeMessage(line)
	return err == nil && json.Valid(line) && utf8.Valid(line)
}
