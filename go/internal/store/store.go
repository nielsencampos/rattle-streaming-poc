// Package store saves the records in PostgreSQL. Each part of them is one transaction, with its
// events, its refusals and the offset after them (ADR 5).
package store

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
)

const (
	// maxPart is how many records go in one transaction (ADR 40).
	maxPart = 1000
	// tryLimit is for one try of a part, from the connection to the answer to COMMIT. With the
	// goodbye, it is below the 10 seconds of docker stop.
	tryLimit     = 8 * time.Second
	goodbyeLimit = time.Second
)

// Record is a record of Kafka with its place in the log.
type Record struct {
	Offset int64
	event.Record
}

// Position is where the consumer stopped, and the last record before it (ADR 41).
type Position struct {
	Next       int64
	LastOffset int64
	// LastTime is nil if the record had no time.
	LastTime *int64
	LastKey  []byte
}

// Refusal is a record that went to rejected_events.
type Refusal struct {
	Offset int64
	Reason event.Reason
}

// Part is what is told of each part that is saved, for the log.
type Part struct {
	Records int
	Refused []Refusal
	Next    int64
	// Took is the time of the last try.
	Took time.Duration
}

// checked is a record with its event, or with the reason to refuse it.
type checked struct {
	Record
	event  event.Event
	reason event.Reason
}

// doubt is why the offset has to be read before anything else is saved.
type doubt int

const (
	// sure: the offset in the database is the one in next.
	sure doubt = iota
	// notKnown: COMMIT may have worked, or the offset moved (ADR 42).
	notKnown
	// refusalThere: a refusal of the part was already in the table (ADR 47).
	refusalThere
)

// Store saves the records of one topic. Only one goroutine may use it.
type Store struct {
	config *pgx.ConnConfig
	topic  string
	sql    commands
	limit  time.Duration

	conn *pgx.Conn
	// next is the last offset that the database confirmed, or nil if it has none.
	next *int64
	// before is the one that was there before the part, also if next is already inside it.
	before *int64
	doubt  doubt
}

// New prepares a Store, with no connection yet. The password has to be checked before.
func New(port uint16, password, topic string) (*Store, error) {
	config, err := pgx.ParseConfig("host=127.0.0.1 user=tremor_consumer dbname=tremor " +
		"sslmode=disable require_auth=scram-sha-256")
	if err != nil {
		return nil, fmt.Errorf("the settings of PostgreSQL: %w", err)
	}
	config.Port = port
	config.Password = password
	// PostgreSQL keeps the plan of each command. One that was made with an empty table would read
	// the whole table for each event, also after it grows.
	config.RuntimeParams["enable_seqscan"] = "off"
	return &Store{config: config, topic: topic, sql: ourCommands, limit: tryLimit}, nil
}

// Start reads where the consumer stopped. It gives nil if nothing was ever saved from this topic.
// It comes before the first Save. A context that is cancelled stops it at once.
func (s *Store) Start(ctx context.Context) (*Position, error) {
	limited, cancel := context.WithTimeout(ctx, s.limit)
	defer cancel()
	position, err := s.read(limited)
	if err != nil {
		return nil, err
	}
	s.next, s.doubt = nil, sure
	if position != nil {
		next := position.Next
		s.next = &next
	}
	s.before = s.next
	return position, nil
}

// Save saves the records in parts, in order, and calls saved after each one. It gives the records
// that are left, which are none if there is no error. After an Error that Passes, the caller waits
// and gives it those same records again. No record may be from before the offset that Start gave.
//
// The context is the signal: it stops a connection that is opening, a reading, and what comes
// between two parts, but never a transaction (ADR 35). The error is then the one of the context.
func (s *Store) Save(ctx context.Context, records []Record, saved func(Part)) ([]Record, error) {
	for first := true; len(records) > 0; first = false {
		if !first && ctx.Err() != nil {
			return records, ctx.Err()
		}
		part, unknown := check(records[:min(len(records), maxPart)])
		if len(part) > 0 {
			took, err := s.savePart(ctx, part)
			if err != nil {
				return records, err
			}
			s.before = s.next
			saved(describe(part, took))
			records = records[len(part):]
		}
		if unknown != nil {
			return records, unknown
		}
	}
	return nil, nil
}

// Close says goodbye to PostgreSQL, for at most 1 second.
func (s *Store) Close() {
	if s.conn == nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), goodbyeLimit)
	defer cancel()
	// Whatever it answers, the connection is over: what was not committed is undone.
	_ = s.conn.Close(ctx)
	s.conn = nil
}

// check gives the records up to the first one of an unknown version, and the error of that one.
func check(records []Record) ([]checked, error) {
	part := make([]checked, 0, len(records))
	for _, record := range records {
		decoded, reason, err := event.Check(record.Record)
		if unknown, ok := errors.AsType[event.UnknownVersionError](err); ok {
			return part, fmt.Errorf("offset %d: version %d is unknown",
				record.Offset, unknown.Version)
		}
		part = append(part, checked{Record: record, event: decoded, reason: reason})
	}
	return part, nil
}

// describe gives what the log tells of a part.
func describe(part []checked, took time.Duration) Part {
	told := Part{Records: len(part), Next: after(part), Took: took}
	for _, record := range part {
		if record.reason != "" {
			refusal := Refusal{Offset: record.Offset, Reason: record.reason}
			told.Refused = append(told.Refused, refusal)
		}
	}
	return told
}

// after gives the offset that follows a part.
func after(part []checked) int64 {
	return part[len(part)-1].Offset + 1
}

// savePart makes one try at a part, and gives its time. If a row is already there, it reads the
// offset and goes on from it, all in the same limit of time. After "not known", the next try starts
// with that reading.
func (s *Store) savePart(signal context.Context, part []checked) (time.Duration, error) {
	start := time.Now()
	stoppable, cancel := context.WithDeadline(signal, start.Add(s.limit))
	defer cancel()
	whole, cancelWhole := context.WithDeadline(context.WithoutCancel(signal), start.Add(s.limit))
	defer cancelWhole()

	for {
		if s.doubt != sure {
			done, err := s.settle(stoppable, part)
			if done || err != nil {
				return time.Since(start), err
			}
		}
		if err := s.connect(stoppable); err != nil {
			return 0, err
		}
		err := s.write(whole, s.left(part))
		if !errors.Is(err, errRefusalThere) && !errors.Is(err, errOffsetMoved) {
			return time.Since(start), err
		}
	}
}

// left gives the records of a part that are not saved yet: all of them, unless the offset stopped
// inside it.
func (s *Store) left(part []checked) []checked {
	for s.next != nil && part[0].Offset < *s.next {
		part = part[1:]
	}
	return part
}

// connect opens a connection if there is none.
func (s *Store) connect(ctx context.Context) error {
	if s.conn != nil {
		return nil
	}
	conn, err := pgx.ConnectConfig(ctx, s.config)
	if err != nil {
		return s.failed(ctx, err)
	}
	s.conn = conn
	return nil
}

// failed closes the connection, which nobody may use after an error, and explains the error. One
// that comes from the signal stays as it is.
func (s *Store) failed(ctx context.Context, err error) error {
	s.Close()
	if errors.Is(ctx.Err(), context.Canceled) {
		return ctx.Err()
	}
	return explain(err)
}

// read gives the offset in the database, or nil if there is no row.
func (s *Store) read(ctx context.Context) (*Position, error) {
	if err := s.connect(ctx); err != nil {
		return nil, err
	}
	var p Position
	err := s.conn.QueryRow(ctx, selectOffset, s.topic, partition).
		Scan(&p.Next, &p.LastOffset, &p.LastTime, &p.LastKey)
	if errors.Is(err, pgx.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, s.failed(ctx, err)
	}
	return &p, nil
}

// settle ends a doubt by the table of ADR 42, with the correction of ADR 47. It says whether the
// whole part is already saved.
func (s *Store) settle(ctx context.Context, part []checked) (bool, error) {
	position, err := s.read(ctx)
	if err != nil {
		return false, err
	}
	refusal := s.doubt == refusalThere
	first, end := part[0].Offset, after(part)
	if s.before != nil {
		first = *s.before
	}
	before := position == nil && s.next == nil ||
		position != nil && s.next != nil && position.Next == *s.next
	switch {
	case before && refusal:
		return false, fmt.Errorf("a refused record from %d to %d is already there, and the "+
			"offset is not: is it another log with the same name?", part[0].Offset, end-1)
	case before:
	case position == nil:
		return false, movedError("missing", first, end)
	case position.Next < first || position.Next > end:
		return false, movedError(fmt.Sprint(position.Next), first, end)
	default:
		s.next = &position.Next
	}
	s.doubt = sure
	return s.next != nil && *s.next == end, nil
}

// movedError is for an offset that only another consumer, or a person, could have left there.
func movedError(found string, first, end int64) error {
	return fmt.Errorf("the offset is %s, and not from %d to %d: somebody else moves it",
		found, first, end)
}

// write saves the records in one transaction. COMMIT goes alone, after every answer (ADR 28). A row
// that is already there gives its own error. That, and "not known", leave a doubt.
func (s *Store) write(ctx context.Context, records []checked) error {
	tx, err := s.conn.Begin(ctx)
	if err != nil {
		return s.failed(ctx, err)
	}
	err = tx.SendBatch(ctx, s.batch(records)).Close()
	switch {
	case errors.Is(err, errRefusalThere):
		s.doubt = refusalThere
		s.Close()
		return err
	case errors.Is(err, errOffsetMoved):
		s.doubt = notKnown
		s.Close()
		return err
	case err != nil:
		return s.failed(ctx, err)
	}
	if err := tx.Commit(ctx); err != nil {
		if maybeSaved(err) {
			s.doubt = notKnown
		}
		return s.failed(ctx, err)
	}
	next := after(records)
	s.next = &next
	return nil
}
