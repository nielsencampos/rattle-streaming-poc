// Tests of the handler, through a logger of slog, as the program uses it.

package logline

import (
	"errors"
	"log/slog"
	"strings"
	"sync"
	"testing"
	"time"
)

// TestLoggerWritesOneLine uses the three levels, one that is left out, and what is not written.
func TestLoggerWritesOneLine(t *testing.T) {
	t.Parallel()
	var lines []string
	logger := slog.New(NewHandler(func(line []byte) bool {
		lines = append(lines, string(line[25:]))
		return true
	}))
	logger.Debug("nobody sees this")
	logger.Info("batch saved")
	logger.With("a", 1).WithGroup("g").Warn("refused\n", "b", 2)
	logger.Error("stopped")
	want := "INFO batch saved\nWARNING refused\\x0a\nERROR stopped\n"
	if got := strings.Join(lines, ""); got != want {
		t.Errorf("got %q, and not %q", got, want)
	}
}

// TestLostLineIsAnError gives a writer that loses the first line, and goes on.
func TestLostLineIsAnError(t *testing.T) {
	t.Parallel()
	calls := 0
	handler := NewHandler(func([]byte) bool { calls++; return calls > 1 })
	record := slog.NewRecord(time.Now(), slog.LevelInfo, "batch saved", 0)
	if err := handler.Handle(t.Context(), record); !errors.Is(err, ErrLost) {
		t.Errorf("the lost line gave %v", err)
	}
	if err := handler.Handle(t.Context(), record); err != nil || calls != 2 {
		t.Errorf("the next line gave %v, after %d calls", err, calls)
	}
}

// TestOneLineAtATime writes from many goroutines. The race detector sees two writes at once.
func TestOneLineAtATime(t *testing.T) {
	t.Parallel()
	count := 0
	logger := slog.New(NewHandler(func([]byte) bool { count++; return true }))
	var group sync.WaitGroup
	for range 100 {
		group.Go(func() { logger.Info("batch saved") })
	}
	group.Wait()
	if count != 100 {
		t.Errorf("%d lines", count)
	}
}
