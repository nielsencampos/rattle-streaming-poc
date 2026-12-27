// Package logline writes the log lines that the three consumers share, in the format of
// docs/adr/0045-one-line-that-may-be-lost.md, and may lose one, but never stops the program.
package logline

import (
	"fmt"
	"log/slog"
	"time"
)

// maxText is how many bytes of a text go in the line, before any is replaced.
const maxText = 512

// timeLayout is the time in the line. Go cuts the milliseconds, and does not round them.
const timeLayout = "2006-01-02T15:04:05.000Z"

// The first and the last time that a line has. Any other becomes the nearest one.
var (
	firstTime = time.Unix(0, 0).UTC()
	lastTime  = time.Date(9999, time.December, 31, 23, 59, 59, 999_999_999, time.UTC)
)

// Line makes a whole line, with its line break.
//
// Args:
//
//	at: When it happened. A time before 1970 or after the year 9999 becomes the nearest one
//	    that is not.
//	level: One of slog, which becomes INFO, WARNING or ERROR.
//	text: What happened. After 512 bytes, "..." takes the place of the rest.
//
// Returns:
//
//	The line, only with printable ASCII but for the line break. Any other byte, and the
//	    backslash, becomes \x and two digits.
func Line(at time.Time, level slog.Level, text string) []byte {
	line := clamp(at.UTC()).AppendFormat(nil, timeLayout)
	line = append(line, ' ')
	line = append(line, levelName(level)...)
	line = append(line, ' ')
	for i := range min(len(text), maxText) {
		line = appendByte(line, text[i])
	}
	if len(text) > maxText {
		line = append(line, "..."...)
	}
	return append(line, '\n')
}

// clamp keeps a time between 1970 and the end of the year 9999, which has 4 digits.
//
// Args:
//
//	at: Any time, in UTC.
//
// Returns:
//
//	The same time, or the nearest one in those limits.
func clamp(at time.Time) time.Time {
	if at.Before(firstTime) {
		return firstTime
	}
	if at.After(lastTime) {
		return lastTime
	}
	return at
}

// levelName gives one of the three levels, which are not the names of slog.
//
// Args:
//
//	level: Any level of slog.
//
// Returns:
//
//	ERROR or WARNING from that level of slog on, and INFO for anything below.
func levelName(level slog.Level) string {
	switch {
	case level >= slog.LevelError:
		return "ERROR"
	case level >= slog.LevelWarn:
		return "WARNING"
	default:
		return "INFO"
	}
}

// appendByte writes one byte of the text.
//
// Args:
//
//	line: The line up to it.
//	b: The byte.
//
// Returns:
//
//	The line with the byte as it is, or as \x and two digits if it is a backslash or is not
//	    printable ASCII.
func appendByte(line []byte, b byte) []byte {
	if b < ' ' || b > '~' || b == '\\' {
		return fmt.Appendf(line, `\x%02x`, b)
	}
	return append(line, b)
}
