// Tests of the format of the lines, with the examples that the three consumers share.

package logline

import (
	"encoding/hex"
	"encoding/json"
	"log/slog"
	"os"
	"testing"
	"time"
)

// levels has the names of the format, and what each one is in slog.
var levels = map[string]slog.Level{
	"INFO": slog.LevelInfo, "WARNING": slog.LevelWarn, "ERROR": slog.LevelError,
}

// examples is testdata/log-lines.json.
type examples struct {
	Examples []struct {
		Name   string
		TimeMs uint64 `json:"time_ms"`
		Level  string
		Text   string `json:"text_hex"`
		Line   string
	}
}

// TestSharedLines writes every example.
func TestSharedLines(t *testing.T) {
	t.Parallel()
	file, err := os.ReadFile("../../../testdata/log-lines.json")
	if err != nil {
		t.Fatal(err)
	}
	var shared examples
	if err := json.Unmarshal(file, &shared); err != nil || len(shared.Examples) == 0 {
		t.Fatalf("no examples: %v", err)
	}
	for _, example := range shared.Examples {
		text, err := hex.DecodeString(example.Text)
		if err != nil {
			t.Fatal(err)
		}
		at := time.Unix(int64(example.TimeMs/1000), int64(example.TimeMs%1000)*1_000_000)
		level, known := levels[example.Level]
		if got := string(Line(at, level, string(text))); !known || got != example.Line {
			t.Errorf("%s: got %q, and not %q", example.Name, got, example.Line)
		}
	}
}

// TestTimeOfTheLine has what the examples cannot say: a time before 1970, one that is missing, one
// in another time zone, and a part of a millisecond, which is cut.
func TestTimeOfTheLine(t *testing.T) {
	t.Parallel()
	saoPaulo := time.FixedZone("-03", -3*60*60)
	for at, want := range map[time.Time]string{
		time.Unix(-1, 0): "1970-01-01T00:00:00.000Z",
		{}:               "1970-01-01T00:00:00.000Z",
		time.Date(2026, 12, 25, 22, 59, 59, 999_999_999, saoPaulo): "2026-12-26T01:59:59.999Z",
	} {
		if got := string(Line(at, slog.LevelInfo, "")[:24]); got != want {
			t.Errorf("got %s, and not %s", got, want)
		}
	}
}
