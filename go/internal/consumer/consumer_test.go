// Tests of the program from end to end, with a real Kafka and a real PostgreSQL that stop and die.

package consumer

import (
	"context"
	"encoding/binary"
	"fmt"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/twmb/franz-go/pkg/kmsg"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/kafka"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// program is a consumer that runs beside the test.
type program struct {
	signal context.CancelFunc
	ended  chan int
	mutex  sync.Mutex
	lines  []string
}

// run starts a consumer, which hears a signal at the end of the test, if not before.
//
// Args:
//
//	kafkaPort: The one of a Kafka, or of nothing.
//	postgresPort: The one of a PostgreSQL, of a relay, or of nothing.
//	change: Changes the consumer before it starts, or nil.
//
// Returns:
//
//	The program, which is already running.
func run(t *testing.T, kafkaPort, postgresPort uint16, change func(*Consumer)) *program {
	t.Helper()
	ctx, cancel := context.WithCancel(context.Background())
	p := &program{signal: cancel, ended: make(chan int, 1)}
	settings := map[string]string{
		"POSTGRES_CONSUMER_PASSWORD": servers.ConsumerPassword,
		"TREMOR_KAFKA_PORT":          fmt.Sprint(kafkaPort),
		"TREMOR_POSTGRES_PORT":       fmt.Sprint(postgresPort),
	}
	c := &Consumer{
		Getenv: func(name string) string { return settings[name] },
		Log:    logline.NewLog(logline.NewHandler(p.keep)),
		Limits: kafka.Limits{Gather: 100 * time.Millisecond, Quiet: 30 * time.Second,
			Missing: time.Minute},
	}
	if change != nil {
		change(c)
	}
	done := make(chan struct{})
	go func() {
		defer close(done)
		p.ended <- c.Run(ctx)
	}()
	t.Cleanup(func() {
		cancel()
		<-done
		if t.Failed() {
			t.Logf("the log of the program:\n%s", p.log())
		}
	})
	return p
}

// keep keeps a line, without its time.
//
// Args:
//
//	line: The whole line.
//
// Returns:
//
//	Always true: no line is lost.
func (p *program) keep(line []byte) bool {
	p.mutex.Lock()
	defer p.mutex.Unlock()
	p.lines = append(p.lines, strings.TrimSpace(string(line[len("2026-12-26T00:00:00.000Z "):])))
	return true
}

// log gives what the program wrote up to now.
//
// Returns:
//
//	All the lines, with no time.
func (p *program) log() string {
	p.mutex.Lock()
	defer p.mutex.Unlock()
	return strings.Join(p.lines, "\n")
}

// says waits for a text in the log, and stops the test if it takes too long.
//
// Args:
//
//	text: The text, which may be a part of a line, or have been there before.
func (p *program) says(t *testing.T, text string) {
	t.Helper()
	servers.Eventually(t, text, func() bool { return strings.Contains(p.log(), text) })
}

// wantEnd waits for the end, and checks the last line and the code.
//
// Args:
//
//	last: The whole last line, with its level and no time.
//	code: The exit code.
func (p *program) wantEnd(t *testing.T, last string, code int) {
	t.Helper()
	p.wantEndWithin(t, servers.Patience, last, code)
}

// wantSignalHeard sends the signal. The program has the 10 seconds of docker stop to leave.
func (p *program) wantSignalHeard(t *testing.T) {
	t.Helper()
	p.signal()
	p.wantEndWithin(t, 10*time.Second, "INFO stopped: a signal asked for it", 0)
}

// wantEndWithin is wantEnd with a limit.
//
// Args:
//
//	limit: How long to wait. The test stops after that.
//	last: The whole last line, with its level and no time.
//	code: The exit code.
func (p *program) wantEndWithin(t *testing.T, limit time.Duration, last string, code int) {
	t.Helper()
	select {
	case got := <-p.ended:
		lines := strings.Split(p.log(), "\n")
		if lines[len(lines)-1] != last || got != code {
			t.Errorf("code %d and %q, want %d and %q", got, lines[len(lines)-1], code, last)
		}
	case <-time.After(limit):
		t.Fatalf("it did not end with %q in %v", last, limit)
	}
}

// both starts the two servers at the same time.
//
// Args:
//
//	judge: What the relay of Kafka does with each piece that the consumer sends, or nil.
//
// Returns:
//
//	The Kafka.
//	The PostgreSQL.
func both(t *testing.T, judge func([]byte) servers.Verdict) (*servers.Kafka, *servers.Postgres) {
	t.Helper()
	var k *servers.Kafka
	var db *servers.Postgres
	var wait sync.WaitGroup
	wait.Go(func() { k = servers.NewKafka(t, judge) })
	wait.Go(func() { db = servers.NewPostgres(t) })
	wait.Wait()
	if k == nil || db == nil {
		t.Fatal("a server did not start")
	}
	return k, db
}

// offset is where the consumer stopped, or -1.
const offset = "SELECT coalesce(max(next_offset), -1) FROM consumer_offsets"

// wantAll waits for the offset, and checks that each event is there once.
//
// Args:
//
//	db: Where to look.
//	count: How many events and versions there have to be, and also the next offset.
func wantAll(t *testing.T, db *servers.Postgres, count int64) {
	t.Helper()
	db.Until(t, count, offset)
	next := db.Number(t, offset)
	events := db.Number(t, "SELECT count(*) FROM earthquakes")
	revisions := db.Number(t, "SELECT count(*) FROM earthquake_revisions")
	if next != count || events != count || revisions != count {
		t.Errorf("offset %d, %d events and %d revisions, want %d", next, events, revisions, count)
	}
}

// TestSharedTopic reads the topic that the three consumers share, up to the unknown version.
func TestSharedTopic(t *testing.T) {
	t.Parallel()
	k, db := both(t, nil)
	file, records := servers.ReadShared(t)
	for _, record := range records {
		k.Send(t, record) // one in each batch: their times are too far apart
	}
	p := run(t, k.Port, db.Port, nil)
	p.wantEnd(t, "ERROR stopped: offset 96: version 2 is unknown", 0)
	var refused, expected []string
	for _, line := range strings.Split(p.log(), "\n") {
		if strings.HasPrefix(line, "WARNING refused") {
			refused = append(refused, line)
		}
	}
	for _, r := range file.Records[:96] {
		if r.Expected != "saved" {
			line := fmt.Sprintf("WARNING refused: offset %d, %s", r.Offset, r.Expected)
			expected = append(expected, line)
		}
	}
	if strings.Join(refused, "\n") != strings.Join(expected, "\n") {
		t.Errorf("refused %q, want %q", refused, expected)
	}
	if !strings.HasPrefix(p.log(), "INFO started: topic earthquakes, from the start\n") {
		t.Errorf("it started with %q", p.log()[:60])
	}
	if next := db.Number(t, offset); next != 96 {
		t.Errorf("the offset is %d", next)
	}
	// The second start stops at the same place, after it recognized the last record.
	again := run(t, k.Port, db.Port, nil)
	again.wantEnd(t, "ERROR stopped: offset 96: version 2 is unknown", 0)
	again.says(t, "INFO started: topic earthquakes, from offset 96")
}

// TestPostgresGoesAway stops and kills PostgreSQL in the middle of a part, more than once.
func TestPostgresGoesAway(t *testing.T) {
	t.Parallel()
	for name, away := range map[string]func(*servers.Postgres, *testing.T){
		"stopped": func(p *servers.Postgres, t *testing.T) { p.Stop(t) },
		"killed":  func(p *servers.Postgres, t *testing.T) { p.Kill(t) },
	} {
		t.Run(name, func(t *testing.T) {
			t.Parallel()
			k, db := both(t, nil)
			const count = 12_000
			k.Send(t, servers.Quakes("a", count)...)
			relay := servers.NewRelay(t, db.Port, nil)
			p := run(t, k.Port, relay.Port, nil)
			for _, after := range []int64{1000, 5000} {
				db.Until(t, after, offset)
				db.Until(t, 1, "SELECT count(*) FROM pg_stat_activity "+
					"WHERE usename = 'tremor_consumer' AND state = 'active' "+
					"AND xact_start IS NOT NULL")
				away(db, t)
				p.says(t, "WARNING trying again in 1 s: PostgreSQL ")
				db.Reach(t, db.Again(t))
				if next := db.Number(t, offset); next < after || next%1000 != 0 || next == count {
					t.Errorf("the offset is %d", next)
				}
				relay.Target(db.Port)
			}
			wantAll(t, db, count)
		})
	}
}

// TestKafkaGoesAway stops and kills Kafka just after it got records, with the consumer reading.
func TestKafkaGoesAway(t *testing.T) {
	t.Parallel()
	k, db := both(t, nil)
	p := run(t, k.Port, db.Port, nil)
	const each = 3000
	sent := int64(0)
	for i, away := range []func(*testing.T){k.Kill, k.Stop, k.Kill} {
		k.Send(t, servers.Quakes(fmt.Sprintf("%d/", i), each)...)
		away(t)
		p.says(t, "WARNING Kafka: ")
		k.Target(k.Again(t))
		sent += each
	}
	k.Send(t, servers.Quake(1, "last"))
	wantAll(t, db, sent+1)
	p.wantSignalHeard(t)
}

// TestMuteReader leaves with the code 1, so that Docker starts it again.
func TestMuteReader(t *testing.T) {
	t.Parallel()
	k, db := both(t, func(sent []byte) servers.Verdict {
		if len(sent) > 5 && kmsg.Key(binary.BigEndian.Uint16(sent[4:])) == kmsg.Fetch {
			return servers.Hold
		}
		return servers.Pass
	})
	k.Send(t, servers.Quake(1, "a"))
	p := run(t, k.Port, db.Port, func(c *Consumer) { c.Limits.Quiet = time.Second })
	p.wantEnd(t, "ERROR broke: records are waiting from offset 0, and the client of Kafka does "+
		"not bring them", 1)
}

// TestSignal comes while the program opens, while it waits before a new try, and while it waits for
// records.
func TestSignal(t *testing.T) {
	t.Parallel()
	k, db := both(t, nil)
	opening := run(t, k.Port, db.Port, nil)
	opening.wantSignalHeard(t)

	waiting := run(t, k.Port, 1, nil)
	waiting.says(t, "WARNING trying again in 2 s: PostgreSQL connection: ")
	waiting.wantSignalHeard(t)

	k.Send(t, servers.Quake(1, "a"))
	reading := run(t, k.Port, db.Port, nil)
	db.Until(t, 1, offset)
	reading.wantSignalHeard(t)
}

// TestSignalInATryThatFails sends the signal while a part is being saved, and then breaks its
// connection. There is no other try, so no line speaks of one.
func TestSignalInATryThatFails(t *testing.T) {
	t.Parallel()
	k, db := both(t, nil)
	unlock := db.Lock(t, "earthquakes")
	k.Send(t, servers.Quake(1, "a"))
	p := run(t, k.Port, db.Port, nil)
	const waits = "FROM pg_stat_activity WHERE usename = 'tremor_consumer' " +
		"AND wait_event_type = 'Lock'"
	db.Until(t, 1, "SELECT count(*) "+waits)
	p.signal()
	db.Exec(t, "SELECT pg_terminate_backend(pid) "+waits)
	p.wantSignalHeard(t)
	unlock()
	if strings.Contains(p.log(), "trying again") {
		t.Errorf("another try after the signal: %q", p.log())
	}
	if next := db.Number(t, offset); next != -1 {
		t.Errorf("the offset is %d", next)
	}
}

// TestStops has what needs a person: a wrong password, with one try, and another log.
func TestStops(t *testing.T) {
	t.Parallel()
	k, db := both(t, nil)
	wrong := run(t, k.Port, db.Port, func(c *Consumer) {
		right := c.Getenv
		c.Getenv = func(name string) string {
			if name == "POSTGRES_CONSUMER_PASSWORD" {
				return "another"
			}
			return right(name)
		}
	})
	wrong.wantEnd(t, "ERROR stopped: PostgreSQL 28P01: password authentication failed for user "+
		`"tremor_consumer"`, 0)
	if tries := strings.Count(db.Log(t), "password authentication failed"); tries != 1 {
		t.Errorf("%d tries in the log of PostgreSQL", tries)
	}

	k.Send(t, servers.Quake(1, "a"), event.Record{Time: servers.RecordTime})
	first := run(t, k.Port, db.Port, nil)
	db.Until(t, 2, offset)
	first.wantSignalHeard(t)
	db.Exec(t, "UPDATE consumer_offsets SET last_record_key = 'x'")
	run(t, k.Port, db.Port, nil).wantEnd(t, "ERROR stopped: the record at offset 1 is not the one "+
		"that was saved: the topic was made again, or lost its end", 0)
}

// TestPanic ends with the kind and the place of the panic, and nothing of its value.
func TestPanic(t *testing.T) {
	t.Parallel()
	for name, c := range map[string]struct {
		getenv func(string) string
		kind   string
	}{
		"a text":     {func(string) string { panic("a part of a message") }, "string"},
		"an index":   {func(name string) string { return name[1000:] }, "runtime.boundsError"},
		"an error":   {func(string) string { panic(fmt.Errorf("a part")) }, "*errors.errorString"},
		"a nil call": {nil, "runtime.errorString"},
	} {
		p := run(t, 1, 1, func(program *Consumer) { program.Getenv = c.getenv })
		if code := <-p.ended; code != 1 {
			t.Errorf("%s: code %d", name, code)
		}
		start, place, _ := strings.Cut(p.log(), " at ")
		if !strings.HasPrefix(start, "ERROR broke: ") || strings.Contains(p.log(), "part") ||
			!strings.Contains(place, ".go:") || strings.Contains(place, "\n") {
			t.Errorf("%s: %q", name, p.log())
		}
		if name != "a nil call" && name != "an error" && start != "ERROR broke: "+c.kind {
			t.Errorf("%s: %q", name, start)
		}
	}
}
