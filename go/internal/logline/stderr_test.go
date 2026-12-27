// Tests of the way out, in a program of its own with each kind of standard error of ADR 45.

package logline

import (
	"context"
	"io"
	"log/slog"
	"os"
	"os/exec"
	"strings"

	"testing"
	"time"
)

// childVariable tells the program of the tests to be the one that writes.
const childVariable = "TREMOR_TEST_LOGLINE_CHILD"

// longText makes the longest line, so that a pipe fills up sooner.
var longText = strings.Repeat("\n", maxText+1)

// TestMain runs the tests, or writes lines and says on the standard output how each one went.
func TestMain(m *testing.M) {
	if os.Getenv(childVariable) == "" {
		os.Exit(m.Run())
	}
	for range 100 {
		answer := "lost\n"
		if WriteStderr(Line(time.Now(), slog.LevelWarn, longText)) {
			answer = "written\n"
		}
		if _, err := os.Stdout.WriteString(answer); err != nil {
			os.Exit(3)
		}
	}
}

// childCommand prepares the program that writes, which is killed after 20 seconds.
//
// Args:
//
//	name: The program to start: this one, or a shell that starts it.
//	arguments: The ones of that program.
//
// Returns:
//
//	The command, not started yet.
func childCommand(t *testing.T, name string, arguments ...string) *exec.Cmd {
	t.Helper()
	limit, cancel := context.WithTimeout(t.Context(), 20*time.Second)
	t.Cleanup(cancel)
	child := exec.CommandContext(limit, name, arguments...)
	// The race detector waits 1 second at the end of a program, by default.
	child.Env = append(os.Environ(), childVariable+"=1", "GORACE=atexit_sleep_ms=0")
	return child
}

// runChild runs the program that writes 100 lines. The test stops if it does not end by itself,
// with code 0, even if nobody reads the standard error.
//
// Args:
//
//	stderr: Where the lines go.
//
// Returns:
//
//	How many lines the program says that it wrote.
func runChild(t *testing.T, stderr *os.File) int {
	t.Helper()
	child := childCommand(t, os.Args[0])
	child.Stderr = stderr
	output, err := child.Output()
	if err != nil {
		t.Fatalf("the program ended with %v", err)
	}
	if answers := strings.Count(string(output), "\n"); answers != 100 {
		t.Fatalf("%d answers", answers)
	}
	return strings.Count(string(output), "written")
}

// openPipe makes a pipe, and closes both ends when the test ends.
//
// Returns:
//
//	The end to read from.
//	The end to write to.
func openPipe(t *testing.T) (reader, writer *os.File) {
	t.Helper()
	reader, writer, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _, _ = reader.Close(), writer.Close() })
	return reader, writer
}

// TestPipeThatFillsUp has nobody reading. The lines that fit are there whole, and the others are
// lost.
func TestPipeThatFillsUp(t *testing.T) {
	t.Parallel()
	reader, writer := openPipe(t)
	written := runChild(t, writer)
	if written == 0 || written == 100 {
		t.Fatalf("%d lines written: the pipe did not fill up", written)
	}
	_ = writer.Close()
	content := readAll(t, reader)
	if lines := strings.Count(content, "\n"); lines != written || len(content) != lines*2085 {
		t.Errorf("%d bytes and %d lines, for %d written", len(content), lines, written)
	}
}

// TestPipeWithNoReader would end a program that writes with os.Stderr.
func TestPipeWithNoReader(t *testing.T) {
	t.Parallel()
	reader, writer := openPipe(t)
	_ = reader.Close()
	if written := runChild(t, writer); written != 0 {
		t.Errorf("%d lines written to nobody", written)
	}
}

// TestDiskWithNoSpace uses /dev/full, where each write fails.
func TestDiskWithNoSpace(t *testing.T) {
	t.Parallel()
	full, err := os.OpenFile("/dev/full", os.O_WRONLY, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer full.Close()
	if written := runChild(t, full); written != 0 {
		t.Errorf("%d lines written to a full disk", written)
	}
}

// TestFileGetsEveryLine writes to a file.
func TestFileGetsEveryLine(t *testing.T) {
	t.Parallel()
	file, err := os.Create(t.TempDir() + "/log")
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	written := runChild(t, file)
	if _, err := file.Seek(0, 0); err != nil {
		t.Fatal(err)
	}
	if lines := strings.Count(readAll(t, file), "\n"); written != 100 || lines != 100 {
		t.Errorf("%d written, and %d in the file", written, lines)
	}
}

// TestClosedStderr starts the program with no descriptor 2. Go itself opens /dev/null there before
// main, so nothing else gets that number, and the lines go nowhere.
func TestClosedStderr(t *testing.T) {
	t.Parallel()
	child := childCommand(t, "sh", "-c", `exec "$0" 2>&-`, os.Args[0])
	output, err := child.Output()
	if err != nil || strings.Count(string(output), "written") != 100 {
		t.Errorf("the program ended with %v, and said %q", err, output)
	}
}

// readAll reads a file or a pipe, from here to its end.
//
// Args:
//
//	file: What to read. A pipe ends when nobody has its other end open.
//
// Returns:
//
//	What was there.
func readAll(t *testing.T, file *os.File) string {
	t.Helper()
	content, err := io.ReadAll(file)
	if err != nil {
		t.Fatal(err)
	}
	return string(content)
}
