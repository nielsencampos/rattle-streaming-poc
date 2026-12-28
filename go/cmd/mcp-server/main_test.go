// Tests of the program as an assistant runs it: a process with pipes.

package main

import (
	"bytes"
	"io"
	"os"
	"os/exec"
	"strings"
	"syscall"
	"testing"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// asProgram is the variable that makes this test be the program.
const asProgram = "TREMOR_TEST_AS_PROGRAM"

// TestMain runs the program in place of the tests, if a test asked for it.
func TestMain(m *testing.M) {
	if os.Getenv(asProgram) != "" {
		main()
	}
	os.Exit(m.Run())
}

// hello is a request that needs no PostgreSQL.
const hello = `{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":` +
	`"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}` + "\n"

// TestTheEnds ends the input, sends SIGTERM, and leaves before the answer. The code is 0 each time.
func TestTheEnds(t *testing.T) {
	t.Parallel()
	const input, signal = "stopped: the input ended\n", "stopped: a signal asked for it\n"
	for end, how := range map[string]func(*exec.Cmd, io.WriteCloser, io.ReadCloser) error{
		input: func(_ *exec.Cmd, in io.WriteCloser, _ io.ReadCloser) error { return in.Close() },
		signal: func(c *exec.Cmd, _ io.WriteCloser, _ io.ReadCloser) error {
			return c.Process.Signal(syscall.SIGTERM)
		},
		// Its log is the one of an input that ended, too.
		"ended\n": func(_ *exec.Cmd, in io.WriteCloser, out io.ReadCloser) error {
			servers.Must(t, out.Close())
			_, err := io.WriteString(in, hello)
			return err
		},
	} {
		var log bytes.Buffer
		command := exec.Command(os.Args[0])
		command.Env = append(os.Environ(), asProgram+"=1", "POSTGRES_MCP_PASSWORD=x")
		command.Stderr = &log
		in, err := command.StdinPipe()
		servers.Must(t, err)
		out, err := command.StdoutPipe()
		servers.Must(t, err)
		servers.Must(t, command.Start())
		t.Cleanup(func() { _ = command.Process.Kill() })
		_, err = io.WriteString(in, hello)
		servers.Must(t, err)
		if _, err := io.ReadAtLeast(out, make([]byte, 4096), 1); err != nil {
			t.Fatal(err)
		}
		servers.Must(t, how(command, in, out))
		if err := command.Wait(); err != nil || !strings.HasSuffix(log.String(), end) {
			t.Errorf("%v, and the log is %s", err, &log)
		}
	}
}
