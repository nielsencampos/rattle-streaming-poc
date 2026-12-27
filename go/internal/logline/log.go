// The log of a program: whole sentences, and the count of the lines that did not go out.

package logline

import (
	"context"
	"fmt"
	"log/slog"
	"sync"
	"time"
)

// Log writes sentences, and tells how many were lost before the next one that goes out
// (docs/consumer.md). Any goroutine may use it.
type Log struct {
	handler slog.Handler
	mutex   sync.Mutex
	lost    int
}

// NewLog makes a log that has lost no line.
//
// Args:
//
//	handler: What writes each line. An error of it means that the line was lost.
//
// Returns:
//
//	The log.
func NewLog(handler slog.Handler) *Log {
	return &Log{handler: handler}
}

// Info writes what is normal.
//
// Args:
//
//	format: The sentence, as fmt.Sprintf takes it.
//	values: What goes in it.
func (l *Log) Info(format string, values ...any) { l.write(slog.LevelInfo, format, values) }

// Warning writes what passes by itself, or was left out.
//
// Args:
//
//	format: The sentence, as fmt.Sprintf takes it.
//	values: What goes in it.
func (l *Log) Warning(format string, values ...any) { l.write(slog.LevelWarn, format, values) }

// Error writes what stops the program.
//
// Args:
//
//	format: The sentence, as fmt.Sprintf takes it.
//	values: What goes in it.
func (l *Log) Error(format string, values ...any) { l.write(slog.LevelError, format, values) }

// write tries the count of the lost lines first. If that one does not go out, the sentence is lost
// too, with no try.
//
// Args:
//
//	level: The one of the sentence. The count is a warning.
//	format: The sentence, as fmt.Sprintf takes it.
//	values: What goes in it.
func (l *Log) write(level slog.Level, format string, values []any) {
	l.mutex.Lock()
	defer l.mutex.Unlock()
	if l.lost > 0 && !l.try(slog.LevelWarn, fmt.Sprintf("%d log lines lost", l.lost)) {
		l.lost++
		return
	}
	l.lost = 0
	if !l.try(level, fmt.Sprintf(format, values...)) {
		l.lost = 1
	}
}

// try writes one line, with the time of now.
//
// Args:
//
//	level: The one of the line.
//	text: The whole sentence.
//
// Returns:
//
//	True if the line went out.
func (l *Log) try(level slog.Level, text string) bool {
	record := slog.NewRecord(time.Now(), level, text, 0)
	return l.handler.Handle(context.Background(), record) == nil
}
