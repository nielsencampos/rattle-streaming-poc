// Tests of the count of the lost lines.

package logline

import (
	"reflect"
	"testing"
)

// paper takes the lines while it has room, and counts the tries.
type paper struct {
	room  int
	tries int
	lines []string
}

// write keeps a line without its time, if there is room.
//
// Args:
//
//	line: The whole line.
//
// Returns:
//
//	False if there is no room. The try counts in both cases.
func (p *paper) write(line []byte) bool {
	p.tries++
	if p.room == 0 {
		return false
	}
	p.room--
	p.lines = append(p.lines, string(line[len("2026-12-26T00:00:00.000Z "):]))
	return true
}

// TestLostLines loses some lines, and the count goes out before the next one, in a line of its own.
func TestLostLines(t *testing.T) {
	t.Parallel()
	p := &paper{}
	log := NewLog(NewHandler(p.write))
	log.Info("one")
	log.Warning("two")
	log.Error("three")
	if p.tries != 3 { // "one", and then twice only the count
		t.Errorf("%d tries", p.tries)
	}
	p.room = 3
	log.Info("four %d%%", 4)
	log.Error("five")
	log.Info("six")
	// The count goes out, and the sentence after it does not: it is the only one lost now.
	p.room = 1
	log.Info("seven")
	p.room = 2
	log.Info("eight")
	want := []string{"WARNING 3 log lines lost\n", "INFO four 4%\n", "ERROR five\n",
		"WARNING 1 log lines lost\n", "WARNING 1 log lines lost\n", "INFO eight\n"}
	if !reflect.DeepEqual(p.lines, want) {
		t.Errorf("%q", p.lines)
	}
}
