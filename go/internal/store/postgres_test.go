// What the tests use: a real PostgreSQL for each one, with the real tables, and a relay that breaks
// a connection at a chosen moment.

package store

import (
	"bytes"
	"context"
	"encoding/binary"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
)

const (
	topic            = "earthquakes"
	consumerPassword = "example-consumer-password"
	// patience is for what should come much sooner: a test that waits so long has failed.
	patience = 30 * time.Second
	compose  = "../../../docker/docker-compose.yml"
	// recordTime is the time of the records that a test makes.
	recordTime = 1_797_980_000_000
)

// database is a PostgreSQL of one test, with a connection of the superuser to look at it.
type database struct {
	port  uint16
	admin *pgx.Conn
}

// newDatabase starts the PostgreSQL of docker-compose.yml, with a name, a port and a volume of its
// own, and creates the tables with the migrations.
func newDatabase(t *testing.T) *database {
	t.Helper()
	project := fmt.Sprintf("tremor-go-%d-%s", os.Getpid(), strings.ToLower(t.Name()))
	environment := append(os.Environ(), "TREMOR_POSTGRES_PORT=0",
		"POSTGRES_ADMIN_PASSWORD=example-admin-password",
		"POSTGRES_OWNER_PASSWORD=example-owner-password",
		"POSTGRES_CONSUMER_PASSWORD="+consumerPassword,
		"POSTGRES_MCP_PASSWORD=example-mcp-password")
	docker := func(arguments ...string) string {
		all := []string{"compose", "-p", project, "-f", compose, "-f", "testdata/bridge.yml"}
		return run(t, "", environment, "docker", append(all, arguments...)...)
	}
	t.Cleanup(func() { docker("down", "--volumes", "--timeout", "1") })
	docker("up", "--detach", "--wait", "postgres")
	_, port, _ := strings.Cut(strings.TrimSpace(docker("port", "postgres", "5432")), ":")
	number, err := strconv.ParseUint(port, 10, 16)
	must(t, err)
	run(t, "../../../python", append(environment, "TREMOR_POSTGRES_PORT="+port),
		"uv", "run", "--locked", "alembic", "upgrade", "head")

	db := &database{port: uint16(number)}
	db.admin = db.connect(t)
	// So that the test itself never waits for a standby server.
	db.exec(t, "SET synchronous_commit = off")
	return db
}

// run runs a command, and stops the test if it fails.
func run(t *testing.T, dir string, environment []string, name string, arguments ...string) string {
	t.Helper()
	command := exec.Command(name, arguments...)
	command.Dir, command.Env = dir, environment
	var problems bytes.Buffer
	command.Stderr = &problems
	output, err := command.Output()
	if err != nil {
		t.Fatalf("%s %v: %v\n%s", name, arguments, err, problems.String())
	}
	return string(output)
}

// must stops the test if there is an error.
func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

// connect opens one more connection of the superuser.
func (db *database) connect(t *testing.T) *pgx.Conn {
	t.Helper()
	conn, err := pgx.Connect(context.Background(), fmt.Sprintf("host=127.0.0.1 port=%d "+
		"user=postgres dbname=tremor password=example-admin-password sslmode=disable", db.port))
	must(t, err)
	t.Cleanup(func() { _ = conn.Close(context.Background()) })
	return conn
}

// exec runs a command as the superuser.
func (db *database) exec(t *testing.T, sql string, arguments ...any) {
	t.Helper()
	_, err := db.admin.Exec(context.Background(), sql, arguments...)
	must(t, err)
}

// empty takes every row out of the tables.
func (db *database) empty(t *testing.T) {
	t.Helper()
	db.exec(t, "TRUNCATE earthquakes, earthquake_revisions, rejected_events, consumer_offsets")
}

// number gives the result of a question whose answer is one number.
func (db *database) number(t *testing.T, sql string) int64 {
	t.Helper()
	var number int64
	must(t, db.admin.QueryRow(context.Background(), sql).Scan(&number))
	return number
}

// until waits for a question to give at least a number.
func (db *database) until(t *testing.T, least int64, sql string) {
	t.Helper()
	for start := time.Now(); db.number(t, sql) < least; time.Sleep(5 * time.Millisecond) {
		if time.Since(start) > patience {
			t.Fatalf("it never came to %d: %s", least, sql)
		}
	}
}

// store gives a started Store on a port, which is the one of the database or of a relay.
func (db *database) store(t *testing.T, port uint16) *Store {
	t.Helper()
	s := newStore(t, port, consumerPassword)
	_, err := s.Start(context.Background())
	must(t, err)
	return s
}

// newStore gives a Store that has not connected yet.
func newStore(t *testing.T, port uint16, password string) *Store {
	t.Helper()
	s, err := New(port, password, topic)
	must(t, err)
	t.Cleanup(s.Close)
	return s
}

// quake gives a good record, with these IDs and this version, in seconds after recordTime.
func quake(offset, version int64, ids ...string) Record {
	big := binary.BigEndian
	value := big.AppendUint64([]byte{1, 3}, uint64(recordTime+1000*version))
	value = big.AppendUint64(value, recordTime)
	for _, number := range []uint32{1_500_000, 2_500_000, 10_000} {
		value = big.AppendUint32(value, number)
	}
	value = appendText(big.AppendUint16(value, 250), ids[0])
	value = big.AppendUint32(value, uint32(len(ids)-1))
	for _, id := range ids[1:] {
		value = appendText(value, id)
	}
	value = append(value, 0xff, 0xff, 0xff, 0xff) // no place and no magnitude type
	for _, text := range []string{"earthquake", "automatic", "us"} {
		value = appendText(value, text)
	}
	record := event.Record{Time: recordTime, Key: []byte(ids[0]), Value: value}
	return Record{Offset: offset, Record: record}
}

// appendText writes a string of the message.
func appendText(out []byte, text string) []byte {
	return append(binary.BigEndian.AppendUint16(out, uint16(len(text))), text...)
}

// bad gives a record that is refused, since it has no value.
func bad(offset int64) Record {
	return Record{Offset: offset, Record: event.Record{Time: recordTime}}
}

// cancelRequest is how a request to cancel starts: its size, 16, and its code.
var cancelRequest = binary.BigEndian.AppendUint32([]byte{0, 0, 0, 16}, 80877102)

// relay stands between a Store and PostgreSQL. It lets everything pass, until a message with the
// text of trigger goes to the server. Then, once, the connection breaks for the Store: before the
// message goes, or after it went. It never lets a request to cancel pass.
type relay struct {
	port    uint16
	target  uint16
	trigger string
	before  bool

	first sync.Once
}

// newRelay starts a relay to a port. It ends with the test, and only then closes the connections
// to the server, so that a COMMIT that waits there goes on waiting.
func newRelay(t *testing.T, target uint16, trigger string, before bool) *relay {
	t.Helper()
	r := &relay{target: target, trigger: trigger, before: before}
	r.port = serve(t, func(client net.Conn) { r.pass(t, client) })
	return r
}

// serve gives the port of a server that handles each connection by itself.
func serve(t *testing.T, handle func(net.Conn)) uint16 {
	t.Helper()
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	must(t, err)
	t.Cleanup(func() { listener.Close() })
	go func() {
		for {
			client, err := listener.Accept()
			if err != nil {
				return
			}
			go handle(client)
		}
	}()
	return uint16(listener.Addr().(*net.TCPAddr).Port)
}

// pass copies one connection, both ways, until it breaks or ends.
func (r *relay) pass(t *testing.T, client net.Conn) {
	defer client.Close()
	server, err := net.Dial("tcp4", fmt.Sprintf("127.0.0.1:%d", r.target))
	if err != nil {
		return
	}
	t.Cleanup(func() { server.Close() })
	go func() { _, _ = io.Copy(client, server) }()
	buffer := make([]byte, 1<<16)
	for {
		size, err := client.Read(buffer)
		if err != nil {
			server.Close()
			return
		}
		sent := buffer[:size]
		if bytes.HasPrefix(sent, cancelRequest) {
			server.Close()
			return
		}
		if bytes.Contains(sent, []byte(r.trigger)) && r.once() {
			if r.before {
				server.Close()
			} else {
				// The Store must not hear the answer, so its side closes first.
				client.Close()
				_, _ = server.Write(sent)
			}
			return
		}
		if _, err := server.Write(sent); err != nil {
			return
		}
	}
}

// once says true only the first time.
func (r *relay) once() bool {
	first := false
	r.first.Do(func() { first = true })
	return first
}
