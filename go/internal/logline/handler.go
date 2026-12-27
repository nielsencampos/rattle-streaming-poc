// The handler of slog, which puts one message in one line.

package logline

import (
	"context"
	"errors"
	"log/slog"
	"sync"
)

// ErrLost says that a line did not go out whole. Nobody tries it again.
var ErrLost = errors.New("the log line was lost")

// Handler gives each message of slog to a writer, as one line. The texts of the lines are whole
// sentences, equal in the three consumers, so attributes and groups are not written.
type Handler struct {
	mutex sync.Mutex
	write func(line []byte) bool
}

// NewHandler makes a handler.
//
// Args:
//
//	write: Writes one line, and says whether all of it went out. The handler never calls it
//	    twice at the same time.
//
// Returns:
//
//	The handler.
func NewHandler(write func(line []byte) bool) *Handler {
	return &Handler{write: write}
}

// Enabled leaves out what is below INFO: the format has no such level.
//
// Args:
//
//	level: The one of a message.
//
// Returns:
//
//	True from INFO on.
func (h *Handler) Enabled(_ context.Context, level slog.Level) bool {
	return level >= slog.LevelInfo
}

// Handle writes one line.
//
// Args:
//
//	record: Only its time, its level and its message are written.
//
// Raises:
//
//	ErrLost: If the line did not go out whole.
func (h *Handler) Handle(_ context.Context, record slog.Record) error {
	line := Line(record.Time, record.Level, record.Message)
	h.mutex.Lock()
	defer h.mutex.Unlock()
	if !h.write(line) {
		return ErrLost
	}
	return nil
}

// WithAttrs leaves the attributes out, since they are not written.
//
// Returns:
//
//	The same handler.
func (h *Handler) WithAttrs([]slog.Attr) slog.Handler { return h }

// WithGroup leaves the group out, since groups are not written.
//
// Returns:
//
//	The same handler.
func (h *Handler) WithGroup(string) slog.Handler { return h }
