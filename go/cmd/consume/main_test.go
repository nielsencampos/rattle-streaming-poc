// Tests of the program as Docker runs it: a process that is killed, that gets signals, and whose
// environment has more than its settings.

package main

import (
	"bytes"
	"fmt"
	"math/rand/v2"
	"os"
	"os/exec"
	"strings"
	"sync"
	"syscall"
	"testing"
	"time"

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

// ports starts the two servers, with records in the topic.
//
// Args:
//
//	records: How many good records to send, each one a new event.
//
// Returns:
//
//	The PostgreSQL.
//	The variables of the consumer, and the one that makes the program of the tests be it.
func ports(t *testing.T, records int) (*servers.Postgres, []string) {
	t.Helper()
	var k *servers.Kafka
	var db *servers.Postgres
	var wait sync.WaitGroup
	wait.Go(func() { k = servers.NewKafka(t, nil) })
	wait.Go(func() { db = servers.NewPostgres(t) })
	wait.Wait()
	if k == nil || db == nil {
		t.Fatal("a server did not start")
	}
	k.Send(t, servers.Quakes("a", records)...)
	return db, []string{asProgram + "=1",
		"POSTGRES_CONSUMER_PASSWORD=" + servers.ConsumerPassword,
		fmt.Sprintf("TREMOR_KAFKA_PORT=%d", k.Port),
		fmt.Sprintf("TREMOR_POSTGRES_PORT=%d", db.Port)}
}

// program starts the consumer in a process of its own, which is killed when the test ends.
//
// Args:
//
//	environment: The variables to add to the ones of the test.
//
// Returns:
//
//	The process.
//	What it writes on the standard error. It is only safe to read after the process ended.
func program(t *testing.T, environment []string) (*exec.Cmd, *bytes.Buffer) {
	t.Helper()
	var log bytes.Buffer
	command := exec.Command(os.Args[0])
	command.Env, command.Stderr = append(os.Environ(), environment...), &log
	servers.Must(t, command.Start())
	t.Cleanup(func() { _ = command.Process.Kill() })
	return command, &log
}

const (
	offset = "SELECT coalesce(max(next_offset), 0) FROM consumer_offsets"
	// saving counts the programs in the middle of a part.
	saving = "SELECT count(*) FROM pg_stat_activity WHERE usename = 'tremor_consumer' " +
		"AND xact_start IS NOT NULL AND query LIKE '%INSERT%'"
)

// wantAll checks that each event is there once.
//
// Args:
//
//	db: Where to look.
//	count: How many events and versions there have to be, and also the next offset.
func wantAll(t *testing.T, db *servers.Postgres, count int64) {
	t.Helper()
	events := db.Number(t, "SELECT count(*) FROM earthquakes")
	revisions := db.Number(t, "SELECT count(*) FROM earthquake_revisions")
	if next := db.Number(t, offset); next != count || events != count || revisions != count {
		t.Errorf("offset %d, %d events and %d revisions, want %d", next, events, revisions, count)
	}
}

// TestKilledAgainAndAgain kills the program at random moments: half of the times after it saved a
// part, and half in the middle of the first one. It stops half way, so that records are left for
// the last program. The variables of PostgreSQL itself, which would stop or change the connection,
// are there all the time.
func TestKilledAgainAndAgain(t *testing.T) {
	t.Parallel()
	const count = 24_000
	db, environment := ports(t, count)
	environment = append(environment, "PGSERVICE=nobody",
		"PGOPTIONS=-c default_transaction_read_only=on")
	random := rand.New(rand.NewPCG(53, 0))
	for life := 0; life < 8 && db.Number(t, offset) < count/2; life++ {
		// The transaction that the last program left would look like one of the next program.
		servers.Eventually(t, "no saving", func() bool { return db.Number(t, saving) == 0 })
		before := db.Number(t, offset)
		command, _ := program(t, environment)
		if life%2 == 0 {
			// However slow this computer is, one part is saved, and the next one is under way.
			db.Until(t, before+1, offset)
			time.Sleep(time.Duration(random.IntN(900)) * time.Millisecond)
		} else {
			db.Until(t, 1, saving)
			time.Sleep(time.Duration(random.IntN(300)) * time.Millisecond)
		}
		servers.Must(t, command.Process.Kill())
		_ = command.Wait()
	}
	command, log := program(t, environment)
	db.Until(t, count, offset)
	servers.Must(t, command.Process.Signal(syscall.SIGTERM))
	servers.Must(t, command.Wait())
	wantAll(t, db, count)
	if !strings.HasSuffix(log.String(), "Z INFO stopped: a signal asked for it\n") {
		t.Errorf("%s", log)
	}
}

// TestSignalWhileSaving sends SIGTERM in the middle of many parts. The one under way ends, and the
// program leaves with the code 0 in the time that Docker gives.
func TestSignalWhileSaving(t *testing.T) {
	t.Parallel()
	const count = 20_000
	db, environment := ports(t, count)
	command, log := program(t, environment)
	db.Until(t, 2000, offset)
	start := time.Now()
	servers.Must(t, command.Process.Signal(syscall.SIGTERM))
	servers.Must(t, command.Wait())
	next := db.Number(t, offset)
	if time.Since(start) > 10*time.Second || next == count || next%1000 != 0 {
		t.Errorf("it took %v, and the offset is %d", time.Since(start), next)
	}
	wantAll(t, db, next)
	if !strings.HasSuffix(log.String(), "Z INFO stopped: a signal asked for it\n") {
		t.Errorf("%s", log)
	}
}
