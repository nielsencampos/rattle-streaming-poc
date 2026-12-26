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

// NewHandler makes a handler. The writer says whether the whole line went out, and is never called
// twice at the same time.
func NewHandler(write func(line []byte) bool) *Handler {
	return &Handler{write: write}
}

// Enabled leaves out what is below INFO: the format has no such level.
func (h *Handler) Enabled(_ context.Context, level slog.Level) bool {
	return level >= slog.LevelInfo
}

// Handle writes one line, or gives ErrLost.
func (h *Handler) Handle(_ context.Context, record slog.Record) error {
	line := Line(record.Time, record.Level, record.Message)
	h.mutex.Lock()
	defer h.mutex.Unlock()
	if !h.write(line) {
		return ErrLost
	}
	return nil
}

// WithAttrs gives the same handler, since attributes are not written.
func (h *Handler) WithAttrs([]slog.Attr) slog.Handler { return h }

// WithGroup gives the same handler, since groups are not written.
func (h *Handler) WithGroup(string) slog.Handler { return h }
