// Tests of the server with a real PostgreSQL. scripts/compare_mcp.py runs the whole program too.

package mcpserver

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// password is the one of tremor_mcp in the tests.
const password = "example-mcp-password"

// kept is a log that keeps its lines, with no time and no duration.
type kept struct {
	mutex sync.Mutex
	lines []string
}

// duration is what changes in a line.
var duration = regexp.MustCompile(`\d+ ms$`)

// log makes the log that writes here.
//
// Returns:
//
//	The log.
func (k *kept) log() *logline.Log {
	return logline.NewLog(logline.NewHandler(func(line []byte) bool {
		k.mutex.Lock()
		defer k.mutex.Unlock()
		text := strings.TrimSuffix(string(line[25:]), "\n")
		k.lines = append(k.lines, duration.ReplaceAllString(text, "MS ms"))
		return true
	}))
}

// want checks the start of each line, and forgets them.
//
// Args:
//
//	starts: What each line has to start with.
func (k *kept) want(t *testing.T, starts ...string) {
	t.Helper()
	k.mutex.Lock()
	defer k.mutex.Unlock()
	if !slices.EqualFunc(k.lines, starts, strings.HasPrefix) {
		t.Errorf("the log is %q, and not %q", k.lines, starts)
	}
	k.lines = nil
}

// withRows starts a PostgreSQL with the rows of the examples.
//
// Returns:
//
//	The PostgreSQL.
func withRows(t *testing.T) *servers.Postgres {
	t.Helper()
	db := servers.NewPostgres(t)
	rows, err := os.ReadFile(filepath.Join(folder, "rows.sql"))
	servers.Must(t, err)
	_, err = db.Admin.PgConn().Exec(t.Context(), string(rows)).ReadAll()
	servers.Must(t, err)
	return db
}

// talk is a server that runs beside the test.
type talk struct {
	kept
	signal context.CancelFunc
	input  *io.PipeWriter
	output *bufio.Reader // with room for only 16 bytes
	ended  chan int
}

// start starts a server.
//
// Args:
//
//	port: The one of a PostgreSQL, or of nothing.
//
// Returns:
//
//	The server, which is already running. It ends with the test, if not before.
func start(t *testing.T, port uint16) *talk {
	t.Helper()
	ctx, cancel := context.WithCancel(context.Background())
	inside, input := io.Pipe()
	output, outside := io.Pipe()
	one := &talk{signal: cancel, input: input, output: bufio.NewReaderSize(output, 16),
		ended: make(chan int, 1)}
	settings := map[string]string{
		"POSTGRES_MCP_PASSWORD": password, "TREMOR_POSTGRES_PORT": fmt.Sprint(port)}
	server := Server{Getenv: func(name string) string { return settings[name] },
		Log: one.log(), Input: inside, Output: outside}
	go func() { one.ended <- server.Run(ctx) }()
	t.Cleanup(func() {
		cancel()
		input.Close()
		output.Close()
	})
	return one
}

// send writes a request in the form of 2026-07-28.
//
// Args:
//
//	id: Its number.
//	method: The method.
//	more: What goes in the parameters after the version, or nothing.
func (s *talk) send(t *testing.T, id int, method, more string) {
	t.Helper()
	const prefix = `"io.modelcontextprotocol/`
	_, err := fmt.Fprintf(s.input, `{"jsonrpc":"2.0","id":%d,"method":%q,"params":{"_meta":{`+
		prefix+`protocolVersion":"2026-07-28",`+prefix+`clientInfo":{"name":"t","version":"1"},`+
		prefix+`clientCapabilities":{}}%s}}`+"\n", id, method, more)
	servers.Must(t, err)
}

// reply is what comes back.
type reply struct {
	ID     int
	Result struct {
		Tools   any
		IsError bool
		Content []struct{ Text string }
	}
	Error struct{ Code int }
}

// receive reads the next answer.
//
// Returns:
//
//	The answer.
func (s *talk) receive(t *testing.T) reply {
	t.Helper()
	line, err := s.output.ReadBytes('\n')
	servers.Must(t, err)
	var read reply
	servers.Must(t, json.Unmarshal(line, &read))
	return read
}

// call calls a tool.
//
// Args:
//
//	id: The number of the request.
//	tool: The name.
//	arguments: The JSON.
func (s *talk) call(t *testing.T, id int, tool, arguments string) {
	t.Helper()
	s.send(t, id, "tools/call", fmt.Sprintf(`,"name":%q,"arguments":%s`, tool, arguments))
}

// now is the time of the question in an answer.
var now = regexp.MustCompile(`"now":"[^"]+"`)

// TestTheAnswers asks every example, lists the tools, and closes the input.
func TestTheAnswers(t *testing.T) {
	t.Parallel()
	server := start(t, withRows(t).Port)
	server.send(t, 1, "tools/list", "")
	text, err := os.ReadFile(filepath.Join(folder, "tools.json"))
	servers.Must(t, err)
	var announced struct{ Tools any }
	servers.Must(t, json.Unmarshal(text, &announced))
	if got := server.receive(t).Result.Tools; fmt.Sprint(got) != fmt.Sprint(announced.Tools) {
		t.Errorf("the tools are %v", got)
	}
	log := []string{"INFO started: waiting for questions"}
	for i, one := range examples(t) {
		server.call(t, i+2, one.Tool, one.sent())
		got := server.receive(t)
		if got.ID != i+2 || len(got.Result.Content) != 1 {
			t.Fatalf("%s: %+v", one.Name, got)
		}
		back := now.ReplaceAllString(got.Result.Content[0].Text, `"now":"NOW"`)
		if back != one.Answer+one.Error || got.Result.IsError != (one.Error != "") {
			t.Errorf("%s: %s", one.Name, back)
		}
		if one.Query != "" {
			log = append(log, "INFO answered: "+one.Tool+", MS ms")
		} else {
			log = append(log, "WARNING refused: "+one.Tool+", "+one.Error)
		}
	}
	server.call(t, 1000, "data_freshness", "[]")
	if got := server.receive(t); got.Error.Code != -32602 {
		t.Errorf("a list: %+v", got)
	}
	server.input.Close()
	if code := <-server.ended; code != 0 {
		t.Errorf("code %d", code)
	}
	server.want(t, append(log, "INFO stopped: the input ended")...)
}

// waiting counts the questions that wait for a lock.
const waiting = "SELECT count(*) FROM pg_locks WHERE NOT granted"

// TestTheEndInAQuestion ends the input, and sends the signal, while a question waits for a lock.
// The server leaves at once, and says nothing of the question.
func TestTheEndInAQuestion(t *testing.T) {
	t.Parallel()
	db := withRows(t)
	defer db.Lock(t, "earthquakes")()
	for end, how := range map[string]func(*talk){
		"INFO stopped: the input ended":       func(s *talk) { s.input.Close() },
		"INFO stopped: a signal asked for it": func(s *talk) { s.signal() },
	} {
		servers.Eventually(t, "no question", func() bool { return db.Number(t, waiting) == 0 })
		server := start(t, db.Port)
		server.call(t, 1, "search_earthquakes", "{}")
		db.Until(t, 1, waiting)
		how(server)
		begin := time.Now()
		if code := <-server.ended; code != 0 || time.Since(begin) > 2*time.Second {
			t.Errorf("%s: code %d, in %v", end, code, time.Since(begin))
		}
		server.want(t, "INFO started", end)
	}
}

// TestTheSignalWhenNobodyReads leaves at once too, in the middle of an answer that has no room.
func TestTheSignalWhenNobodyReads(t *testing.T) {
	t.Parallel()
	server := start(t, 1)
	server.send(t, 1, "tools/list", "")
	// With the first byte read, the server is writing the others.
	_, err := io.ReadFull(server.output, make([]byte, 1))
	servers.Must(t, err)
	server.signal()
	select {
	case code := <-server.ended:
		if code != 0 {
			t.Errorf("code %d", code)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("it still runs")
	}
	server.want(t, "INFO started", "INFO stopped: a signal asked for it")
}

// TestTheEndWhenNobodyReads leaves some seconds after the end of the input, in the middle of an
// answer that has no room.
func TestTheEndWhenNobodyReads(t *testing.T) {
	t.Parallel()
	server := start(t, 1)
	server.send(t, 1, "tools/list", "")
	_, err := io.ReadFull(server.output, make([]byte, 1))
	servers.Must(t, err)
	servers.Must(t, server.input.Close())
	select {
	case code := <-server.ended:
		if code != 0 {
			t.Errorf("code %d", code)
		}
	case <-time.After(lastLimit + 5*time.Second):
		t.Fatal("it still runs")
	}
	server.want(t, "INFO started", "INFO stopped: the input ended")
}

// asking makes what answers a question about one event, with no protocol around it.
//
// Args:
//
//	port: The one of PostgreSQL, or of a relay.
//
// Returns:
//
//	Asks, and gives the text of the answer.
//	The database.
//	The log.
func asking(t *testing.T, port uint16) (func(context.Context) (string, error), *database, *kept) {
	t.Helper()
	lines := &kept{}
	db, err := newDatabase(port, password, lines.log())
	servers.Must(t, err)
	t.Cleanup(db.close)
	_, tools, err := readContract()
	servers.Must(t, err)
	call := handler(tools["get_earthquake"], db, lines.log())
	return func(ctx context.Context) (string, error) {
		got, err := call(ctx, &mcp.CallToolRequest{Params: &mcp.CallToolParamsRaw{
			Arguments: json.RawMessage(`{"event_id":"us_blast"}`)}})
		if err != nil {
			return "", err
		}
		return got.Content[0].(*mcp.TextContent).Text, nil
	}, db, lines
}

const (
	good     = `{"event_id":"us_blast",`
	answered = "INFO answered: get_earthquake, MS ms"
	again    = "WARNING connection lost: asking again"
	fell     = "ERROR failed: get_earthquake, PostgreSQL connection: "
)

// TestTheConnectionFalls cuts it before the question, in one, in both tries, and leaves it silent.
func TestTheConnectionFalls(t *testing.T) {
	t.Parallel()
	real := withRows(t)
	var falls atomic.Int32
	relay := servers.NewRelay(t, real.Port, func(sent []byte) servers.Verdict {
		if sent[0] == 'P' && falls.Add(-1) >= 0 { // Parse, the start of a question
			return servers.Drop
		}
		return servers.Pass
	})
	ask, db, lines := asking(t, relay.Port)
	want := func(count int32, start string, log ...string) {
		t.Helper()
		falls.Store(count)
		if got, err := ask(t.Context()); err != nil || !strings.HasPrefix(got, start) {
			t.Errorf("%d falls: %q, %v", count, got, err)
		}
		lines.want(t, log...)
	}
	want(0, good, answered)
	want(1, good, again, answered)
	want(2, noAnswer, again, fell)
	want(0, good, answered)
	real.Exec(t, "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "+
		"WHERE usename = 'tremor_mcp'")
	want(0, good, again, answered)
	real.Exec(t, "UPDATE earthquakes SET place = repeat('x', 1048576)")
	want(0, string(tooLarge), "WARNING refused: get_earthquake, "+string(tooLarge))
	real.Exec(t, "ALTER TABLE earthquakes RENAME TO gone")
	want(0, anError, "ERROR failed: get_earthquake, PostgreSQL 42P01: ")
	relay.Target(1)
	want(1, noAnswer, again, fell)
	want(0, noAnswer, fell)
	db.config.Password = "another"
	relay.Target(real.Port)
	want(0, anError, "ERROR failed: get_earthquake, PostgreSQL 28P01: ")
}

// TestQuestionsThatWait has a lock on the table: PostgreSQL stops one question at its limit, the
// server stops another at its own, and two are given up, one of them while it waits its turn.
func TestQuestionsThatWait(t *testing.T) {
	t.Parallel()
	real := withRows(t)
	ask, db, lines := asking(t, real.Port)
	free := real.Lock(t, "earthquakes")
	if got, err := ask(t.Context()); err != nil || got != tooLong || db.conn == nil {
		t.Errorf("%q, %v", got, err)
	}
	lines.want(t, "ERROR failed: get_earthquake, PostgreSQL 57014: ")
	db.answer = 100 * time.Millisecond
	if got, err := ask(t.Context()); err != nil || got != noAnswer || db.conn != nil {
		t.Errorf("%q, %v", got, err)
	}
	lines.want(t, again, fell)
	db.answer = answerLimit
	first, cancelFirst := context.WithCancel(t.Context())
	ended := make(chan error, 1)
	go func() { _, err := ask(first); ended <- err }()
	real.Until(t, 1, waiting)
	// Without its turn, it would find the connection busy, and get another error.
	second, cancelSecond := context.WithTimeout(t.Context(), 100*time.Millisecond)
	defer cancelSecond()
	if _, err := ask(second); err != context.DeadlineExceeded {
		t.Errorf("the second gave %v", err)
	}
	cancelFirst()
	if err := <-ended; err != context.Canceled || db.conn != nil {
		t.Errorf("the first gave %v", err)
	}
	lines.want(t)
	free()
	if got, err := ask(t.Context()); err != nil || !strings.HasPrefix(got, good) {
		t.Errorf("%q, %v", got, err)
	}
	lines.want(t, answered)
}

// TestPanicInAQuestion gives only a code to the assistant, and the server goes on.
func TestPanicInAQuestion(t *testing.T) {
	t.Parallel()
	lines := &kept{}
	call := handler(tool{}, nil, lines.log())
	_, err := call(t.Context(), &mcp.CallToolRequest{Params: &mcp.CallToolParamsRaw{}})
	if err == nil || !strings.Contains(err.Error(), "the server broke") {
		t.Errorf("%v", err)
	}
	lines.want(t, "ERROR broke: runtime.errorString at server.go:")
}

// TestWrongSettings leaves with 1, and names the first one that is wrong.
func TestWrongSettings(t *testing.T) {
	t.Parallel()
	for want, settings := range map[string]map[string]string{
		"POSTGRES_MCP_PASSWORD is missing or empty": {"TREMOR_POSTGRES_PORT": "x"},
		"TREMOR_POSTGRES_PORT is not a port": {
			"TREMOR_POSTGRES_PORT": "x", "POSTGRES_MCP_PASSWORD": password},
	} {
		lines := &kept{}
		server := Server{Log: lines.log(),
			Getenv: func(name string) string { return settings[name] }}
		if code := server.Run(t.Context()); code != 1 {
			t.Errorf("code %d", code)
		}
		lines.want(t, "ERROR stopped: "+want)
	}
}

// TestLastLimit keeps the 5 seconds of docs/mcp.md, since the test of the end follows any value.
func TestLastLimit(t *testing.T) {
	t.Parallel()
	if lastLimit != 5*time.Second {
		t.Errorf("the last answers have %v", lastLimit)
	}
}
