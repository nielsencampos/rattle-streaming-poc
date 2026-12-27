// Tests of what may go wrong around a transaction: a COMMIT that waits, a connection that dies,
// somebody else in the same offset, and a signal.

package store

import (
	"context"
	"errors"
	"fmt"
	"reflect"
	"testing"
	"time"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// result is what one call of Save gave.
type result struct {
	told []Part
	left []Record
	err  error
}

// save calls Save once, and leaves the time of each part out of what was told.
//
// Args:
//
//	ctx: The signal.
//	s: The Store.
//	records: The records, in order.
//
// Returns:
//
//	What was told, what is left and the error.
func save(ctx context.Context, s *Store, records []Record) result {
	var r result
	r.left, r.err = s.Save(ctx, records, func(p Part) {
		p.Took = 0
		r.told = append(r.told, p)
	})
	return r
}

// saveBeside calls Save in a goroutine, for a test that does something while it waits.
//
// Args:
//
//	ctx: The signal.
//	s: The Store, which nobody else may use until the result comes.
//	records: The records, in order.
//
// Returns:
//
//	Where the result comes, once.
func saveBeside(ctx context.Context, s *Store, records []Record) <-chan result {
	done := make(chan result, 1)
	go func() { done <- save(ctx, s, records) }()
	return done
}

// wantPasses stops the test if the error is not one that passes, or if a part was told.
//
// Args:
//
//	r: What Save gave.
func wantPasses(t *testing.T, r result) {
	t.Helper()
	if problem, ok := errors.AsType[*Error](r.err); !ok || !problem.Passes || len(r.told) > 0 {
		t.Fatalf("not an error that passes: %+v", r)
	}
}

// wantSaved stops the test if the parts were not told once, or if something is left.
//
// Args:
//
//	r: What Save gave.
//	parts: The parts, in order, with no time.
func wantSaved(t *testing.T, r result, parts ...Part) {
	t.Helper()
	if r.err != nil || len(r.left) > 0 || !reflect.DeepEqual(r.told, parts) {
		t.Fatalf("got %+v, want %+v", r, parts)
	}
}

// wantRows stops the test if the tables do not have so many rows of each kind, and the offset.
//
// Args:
//
//	events: How many events, each one with one version.
//	refusals: How many refused records.
//	next: The offset, or -1 for no row.
func (db *database) wantRows(t *testing.T, events, refusals, next int64) {
	t.Helper()
	found := [4]int64{
		db.Number(t, "SELECT count(*) FROM earthquakes"),
		db.Number(t, "SELECT count(*) FROM earthquake_revisions"),
		db.Number(t, "SELECT count(*) FROM rejected_events"),
		db.Number(t, "SELECT coalesce(max(next_offset), -1) FROM consumer_offsets"),
	}
	if found != [4]int64{events, events, refusals, next} {
		t.Fatalf("%v, want %d events, %d refusals and offset %d", found, events, refusals, next)
	}
}

const (
	heldCommits = "SELECT count(*) FROM pg_stat_activity WHERE wait_event = 'SyncRep'"
	lockWaits   = "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
)

// holdCommits makes every COMMIT wait for a standby server that does not exist. PostgreSQL obeys
// some time after it reads the setting, so this waits until one COMMIT of its own is held.
func (db *database) holdCommits(t *testing.T) {
	t.Helper()
	db.Exec(t, "CREATE TABLE IF NOT EXISTS probe (at timestamptz)")
	db.Exec(t, "ALTER SYSTEM SET synchronous_standby_names = 'nobody'")
	db.Exec(t, "SELECT pg_reload_conf()")
	probe, held, ended := db.Connect(t), make(chan struct{}), make(chan struct{})
	t.Cleanup(func() {
		db.freeCommits(t)
		<-ended
	})
	go func() {
		defer close(ended)
		for {
			_, err := probe.Exec(context.Background(), "INSERT INTO probe VALUES (now())")
			select {
			case <-held:
				return
			default:
			}
			if err != nil {
				return
			}
		}
	}()
	db.Until(t, 1, heldCommits)
	close(held)
}

// freeCommits lets every COMMIT that waits end.
func (db *database) freeCommits(t *testing.T) {
	t.Helper()
	db.Exec(t, "ALTER SYSTEM RESET synchronous_standby_names")
	db.Exec(t, "SELECT pg_reload_conf()")
}

// TestCommitThatNobodyHeard holds a COMMIT, breaks its connection, and tries the part again while
// the first transaction is still open: in the first part and in a later one, with and without a
// refusal.
func TestCommitThatNobodyHeard(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	for _, later := range []bool{false, true} {
		for _, refusal := range []bool{false, true} {
			db.Empty(t)
			records, part := []Record{quake(1, 1, "a"), quake(2, 1, "b")}, Part{Records: 2, Next: 3}
			events, refusals := int64(2), int64(0)
			if refusal {
				records[0] = bad(1)
				part.Refused = []Refusal{{Offset: 1, Reason: "no value"}}
				events, refusals = 1, 1
			}
			if later {
				earlier := []Record{quake(0, 1, "z")}
				servers.Must(t, save(context.Background(), started(t, db.Port), earlier).err)
				events++
			}
			s := started(t, atCommit(t, db.Port, servers.Deafen))
			db.holdCommits(t)
			wantPasses(t, save(context.Background(), s, records))
			db.Until(t, 2, heldCommits)
			second := saveBeside(context.Background(), s, records)
			db.Until(t, 1, lockWaits)
			db.freeCommits(t)
			wantSaved(t, <-second, part)
			db.wantRows(t, events, refusals, 3)
			// The doubt is over: the refusal that was there says nothing of the next part.
			next := save(context.Background(), s, []Record{quake(3, 1, "y")})
			wantSaved(t, next, Part{Records: 1, Next: 4})
		}
	}
}

// TestOffsetInsideThePart is a restart at a bad moment: the COMMIT of the first program waits, and
// the second one reads the old offset and has more records. It tells the whole part, once.
func TestOffsetInsideThePart(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	records := []Record{bad(0), quake(1, 1, "a"), quake(2, 1, "b"), bad(3), quake(4, 1, "c")}
	first := started(t, atCommit(t, db.Port, servers.Deafen))
	db.holdCommits(t)
	wantPasses(t, save(context.Background(), first, records[:2]))
	db.Until(t, 2, heldCommits)
	second := saveBeside(context.Background(), started(t, db.Port), records)
	db.Until(t, 1, lockWaits)
	db.freeCommits(t)
	refused := []Refusal{{Offset: 0, Reason: "no value"}, {Offset: 3, Reason: "no value"}}
	wantSaved(t, <-second, Part{Records: 5, Refused: refused, Next: 5})
	db.wantRows(t, 3, 2, 5)
}

// TestOffsetAtTheStartOfThePart loses a COMMIT when nothing was ever saved, and then finds the
// offset of another program. At the first record of the part, it saves the whole part, once. Before
// it, or after the end, it stops.
func TestOffsetAtTheStartOfThePart(t *testing.T) {
	t.Parallel()
	db, background := newDatabase(t), context.Background()
	log := []Record{quake(0, 1, "x"), quake(1, 1, "y"), quake(2, 1, "a"), bad(3), quake(4, 1, "z")}
	for _, next := range []int64{1, 2, 5} {
		db.Empty(t)
		s := started(t, atCommit(t, db.Port, servers.Drop))
		wantPasses(t, save(background, s, log[2:4]))
		db.wantRows(t, 0, 0, -1)
		servers.Must(t, save(background, started(t, db.Port), log[:next]).err)
		again := save(background, s, log[2:4])
		if next != 2 {
			wantStops(t, again, fmt.Sprintf(
				"the offset is %d, and not from 2 to 4: somebody else moves it", next))
			continue
		}
		refused := []Refusal{{Offset: 3, Reason: "no value"}}
		wantSaved(t, again, Part{Records: 2, Refused: refused, Next: 4})
		db.wantRows(t, 3, 1, 4)
	}
}

// TestSameOffsetWithAnotherTime loses a COMMIT after something was saved, and then finds the same
// offset with another time of the last record. Only the offset decides: the part is saved, once.
func TestSameOffsetWithAnotherTime(t *testing.T) {
	t.Parallel()
	db, background := newDatabase(t), context.Background()
	servers.Must(t, save(background, started(t, db.Port), []Record{quake(0, 1, "z")}).err)
	s := started(t, atCommit(t, db.Port, servers.Drop))
	records := []Record{quake(1, 1, "a"), bad(2)}
	wantPasses(t, save(background, s, records))
	db.wantRows(t, 1, 0, 1)
	db.Exec(t, "UPDATE consumer_offsets SET last_record_time_ms = last_record_time_ms + 1")
	refused := []Refusal{{Offset: 2, Reason: "no value"}}
	wantSaved(t, save(background, s, records), Part{Records: 2, Refused: refused, Next: 3})
	db.wantRows(t, 2, 1, 3)
}

// TestSentenceAfterAnOffsetInside goes on from inside a part, and then finds an offset that is not
// of the part. The sentence has the offset from before the part, and not the one inside it.
func TestSentenceAfterAnOffsetInside(t *testing.T) {
	t.Parallel()
	db, background := newDatabase(t), context.Background()
	servers.Must(t, save(background, started(t, db.Port), []Record{quake(2, 1, "z")}).err)
	slow, fast := started(t, db.Port), started(t, db.Port)
	part := []Record{quake(3, 1, "a"), quake(4, 1, "b"), quake(5, 1, "c"), quake(6, 1, "d")}
	servers.Must(t, save(background, fast, part[:2]).err)

	unlock := db.Lock(t, "earthquakes")
	slow.doubt, slow.limit = notKnown, short
	wantPasses(t, save(background, slow, part))
	unlock()
	if *slow.next != 5 {
		t.Fatalf("it goes on from %d", *slow.next)
	}
	db.Exec(t, "UPDATE consumer_offsets SET next_offset = 2, last_record_offset = 1")
	slow.doubt, slow.limit = notKnown, patient
	wantStops(t, save(background, slow, part),
		"the offset is 2, and not from 3 to 7: somebody else moves it")
}

// TestConnectionDiesAroundCommit breaks the connection before COMMIT reaches PostgreSQL, and after
// it. The next try saves the part in one case, and finds it saved in the other.
func TestConnectionDiesAroundCommit(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	records := []Record{quake(0, 1, "a"), bad(1)}
	part := Part{Records: 2, Refused: []Refusal{{Offset: 1, Reason: "no value"}}, Next: 2}
	for _, verdict := range []servers.Verdict{servers.Drop, servers.Deafen} {
		before := verdict == servers.Drop
		db.Empty(t)
		s := started(t, atCommit(t, db.Port, verdict))
		wantPasses(t, save(context.Background(), s, records))
		unlock := func() {}
		if before {
			db.wantRows(t, 0, 0, -1)
		} else {
			db.Until(t, 1, "SELECT count(*) FROM consumer_offsets")
			// If it wrote again, it would stop at this table.
			unlock = db.Lock(t, "earthquakes")
		}
		wantSaved(t, save(context.Background(), s, records), part)
		unlock()
		db.wantRows(t, 1, 1, 2)
	}
}

// TestCommitOutOfTime shows what pgx does when the time ends with a COMMIT that waits: it asks
// PostgreSQL to cancel, which ends the wait, and the transaction is there.
func TestCommitOutOfTime(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	records := []Record{quake(0, 1, "a")}
	s := started(t, db.Port)
	db.holdCommits(t)
	s.limit = short
	wantPasses(t, save(context.Background(), s, records))
	db.Until(t, 1, "SELECT count(*) FROM earthquakes")
	db.wantRows(t, 1, 0, 1)
	s.limit = patient
	wantSaved(t, save(context.Background(), s, records), Part{Records: 1, Next: 1})
}

// wantStops checks an error that stops the consumer, with nothing told.
//
// Args:
//
//	r: What Save gave.
//	sentence: The whole text of the error.
func wantStops(t *testing.T, r result, sentence string) {
	t.Helper()
	if _, passes := errors.AsType[*Error](r.err); passes || r.err == nil ||
		r.err.Error() != sentence || len(r.told) > 0 {
		t.Fatalf("got %+v, want %q", r, sentence)
	}
}

// TestSomebodyElseMovesTheOffset has two consumers at the same time, a row that is gone, and the
// refusals of another log with the same name.
func TestSomebodyElseMovesTheOffset(t *testing.T) {
	t.Parallel()
	db, background := newDatabase(t), context.Background()
	slow, fast := started(t, db.Port), started(t, db.Port)
	servers.Must(t, save(background, fast, []Record{quake(3, 1, "a"), quake(4, 1, "b")}).err)
	wantStops(t, save(background, slow, []Record{quake(3, 1, "a")}),
		"the offset is 5, and not from 3 to 4: somebody else moves it")

	slow = started(t, db.Port)
	servers.Must(t, save(background, fast, []Record{quake(5, 1, "c"), quake(6, 1, "d")}).err)
	wantStops(t, save(background, slow, []Record{quake(5, 1, "c")}),
		"the offset is 7, and not from 5 to 6: somebody else moves it")
	db.Exec(t, "UPDATE consumer_offsets SET next_offset = 6, last_record_offset = 5")
	wantStops(t, save(background, fast, []Record{quake(7, 1, "e")}),
		"the offset is 6, and not from 7 to 8: somebody else moves it")
	fast = started(t, db.Port)
	servers.Must(t, save(background, fast, []Record{quake(6, 1, "d")}).err)
	db.Exec(t, "DELETE FROM consumer_offsets")
	wantStops(t, save(background, fast, []Record{quake(7, 1, "e")}),
		"the offset is missing, and not from 7 to 8: somebody else moves it")

	db.Empty(t)
	servers.Must(t, save(background, started(t, db.Port), []Record{bad(0), bad(1), bad(2)}).err)
	db.Exec(t, "DELETE FROM consumer_offsets")
	wantStops(t, save(background, started(t, db.Port), []Record{quake(0, 1, "a"), bad(1)}),
		"a refused record from 0 to 1 is already there, and the offset is not: "+
			"is it another log with the same name?")
	db.wantRows(t, 0, 3, -1)
}

// TestWithoutTheOffsetInWhere takes away what protects the data: a slow consumer then moves the
// offset back, and nobody notices.
func TestWithoutTheOffsetInWhere(t *testing.T) {
	t.Parallel()
	db, background := newDatabase(t), context.Background()
	servers.Must(t, save(background, started(t, db.Port), []Record{quake(0, 1, "a")}).err)
	slow, fast := started(t, db.Port), started(t, db.Port)
	servers.Must(t, save(background, fast, []Record{quake(1, 1, "b"), quake(2, 1, "c")}).err)
	// $7 stays in the command, since pgx counts the values.
	slow.sql.updateOffset = without(t, slow.sql.updateOffset, " AND next_offset = $7") +
		" AND $7::bigint IS NOT NULL"
	servers.Must(t, save(background, slow, []Record{quake(1, 1, "b")}).err)
	if next := db.Number(t, "SELECT next_offset FROM consumer_offsets"); next != 2 {
		t.Errorf("without the WHERE, the offset is %d", next)
	}
}

// TestPosition reads back the last record: with a time and a key, and with neither.
func TestPosition(t *testing.T) {
	t.Parallel()
	db, background := newDatabase(t), context.Background()
	s := newStore(t, db.Port, servers.ConsumerPassword)
	if position, err := s.Start(background); position != nil || err != nil {
		t.Fatal(position, err)
	}
	when := int64(servers.RecordTime)
	for _, c := range []struct {
		record Record
		want   Position
	}{
		{quake(7, 1, "a"), Position{Next: 8, LastOffset: 7, LastTime: &when, LastKey: []byte("a")}},
		{withoutTime(bad(9)), Position{Next: 10, LastOffset: 9}},
	} {
		servers.Must(t, save(background, s, []Record{c.record}).err)
		position, err := newStore(t, db.Port, servers.ConsumerPassword).Start(background)
		servers.Must(t, err)
		if !reflect.DeepEqual(*position, c.want) {
			t.Errorf("got %+v, want %+v", *position, c.want)
		}
	}
}

// withoutTime takes the time out of a record, as Kafka does when it has none.
//
// Args:
//
//	r: The record.
//
// Returns:
//
//	The same record, with the time -1.
func withoutTime(r Record) Record {
	r.Time = -1
	return r
}

// TestSignal cancels the context at each point: a connection that opens, a reading, the same
// reading after "not known", a transaction, and between two parts.
func TestSignal(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	records := []Record{quake(0, 1, "a")}
	unsure := started(t, atCommit(t, db.Port, servers.Drop))
	wantPasses(t, save(context.Background(), unsure, records))
	unlock := db.Lock(t, "consumer_offsets")
	// In this order: the relay does not let the first one be cancelled in PostgreSQL, so it is
	// still waiting there, for sure, when the second one comes.
	wantStopsAtOnce(t, "reading after not known", func(ctx context.Context) error {
		return save(ctx, unsure, records).err
	}, func() { db.Until(t, 1, lockWaits) })
	wantStopsAtOnce(t, "reading", func(ctx context.Context) error {
		_, err := newStore(t, db.Port, servers.ConsumerPassword).Start(ctx)
		return err
	}, func() { db.Until(t, 2, lockWaits) })
	unlock()

	ctx, signal := context.WithCancel(context.Background())
	defer signal()
	s := started(t, db.Port)
	unlock = db.Lock(t, "earthquakes")
	for offset := int64(1); offset <= maxPart; offset++ {
		records = append(records, quake(offset, 1, fmt.Sprint(offset)))
	}
	saving := saveBeside(ctx, s, records)
	db.Until(t, 1, lockWaits)
	signal()
	unlock()
	r := <-saving
	if !errors.Is(r.err, context.Canceled) || len(r.told) != 1 || len(r.left) != 1 {
		t.Errorf("%d parts, %d left, %v", len(r.told), len(r.left), r.err)
	}
	db.wantRows(t, maxPart, 0, maxPart)
	// What Kafka already gave is saved once, with the signal there and the connection open.
	wantSaved(t, save(ctx, s, r.left), Part{Records: 1, Next: maxPart + 1})
}

// wantStopsAtOnce cancels a call after an event, and checks that it ends soon after the signal.
//
// Args:
//
//	name: The words for the call, if it does not.
//	call: What to cancel. It runs in a goroutine.
//	event: Waits until the call is where the signal has to find it.
func wantStopsAtOnce(t *testing.T, name string, call func(context.Context) error, event func()) {
	t.Helper()
	ctx, signal := context.WithCancel(context.Background())
	defer signal()
	done := make(chan error, 1)
	go func() { done <- call(ctx) }()
	event()
	start := time.Now()
	signal()
	if err := <-done; !errors.Is(err, context.Canceled) || time.Since(start) > short {
		t.Errorf("%s: %v after %v", name, err, time.Since(start))
	}
}

// TestLimitOfTheProgram keeps the 8 seconds of ADR 40, since the other tests have their own limits.
func TestLimitOfTheProgram(t *testing.T) {
	t.Parallel()
	s, err := New(1, servers.ConsumerPassword, servers.Topic)
	servers.Must(t, err)
	if s.limit != 8*time.Second {
		t.Errorf("a try has %v", s.limit)
	}
}

// TestTimeLimit holds a table for longer than a try may take, and ends an idle connection. Both
// pass, and the next try saves.
func TestTimeLimit(t *testing.T) {
	t.Parallel()
	db, background := newDatabase(t), context.Background()
	s := started(t, db.Port)
	unlock := db.Lock(t, "earthquakes")
	s.limit = short
	wantPasses(t, save(background, s, []Record{quake(0, 1, "a")}))
	unlock()
	db.wantRows(t, 0, 0, -1)
	s.limit = patient
	servers.Must(t, save(background, s, []Record{quake(0, 1, "a")}).err)

	db.Exec(t, "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "+
		"WHERE usename = 'tremor_consumer'")
	wantPasses(t, save(background, s, []Record{quake(1, 1, "b")}))
	servers.Must(t, save(background, s, []Record{quake(1, 1, "b")}).err)
	db.wantRows(t, 2, 0, 2)
}
