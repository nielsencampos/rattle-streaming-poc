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

// New prepares a Store, with no connection yet.
//
// Args:
//
//	port: The one of PostgreSQL, at 127.0.0.1.
//	password: The one of tremor_consumer.
//	topic: The only one that this Store saves.
//
// Returns:
//
//	The Store. Start comes first.
//
// Raises:
//
//	An error if pgx refuses the settings.
//
// Up to who calls:
//
//	To check the password before.
//	To take the variables of PostgreSQL itself out of the environment: pgx reads them.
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

// Start reads where the consumer stopped. It comes before the first Save.
//
// Args:
//
//	ctx: The signal, which stops it at once.
//
// Returns:
//
//	The position, or nil if nothing was ever saved from this topic.
//
// Raises:
//
//	Error: Of PostgreSQL or of the connection. If it Passes, Start may be called again.
//	The error of the context, after the signal.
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

// Save saves the records in parts, in order.
//
// Args:
//
//	ctx: The signal. It stops a connection that is opening, a reading, and what comes between
//	    two parts, but never a transaction (ADR 35).
//	records: What came from Kafka, in the order of the log.
//	saved: Called after each part that is saved.
//
// Returns:
//
//	The records that are left, which are none if there is no error.
//
// Raises:
//
//	Error: Of PostgreSQL or of the connection. If it Passes, the caller waits, and calls Save
//	    again with the records that are left.
//	The error of the context, if the signal stopped it.
//	Any other: It stops the consumer. A message has an unknown version, a refusal of another
//	    log is there, or somebody else moves the offset.
//
// Up to who calls:
//
//	To call Start before.
//	To give no record from before the offset that Start gave.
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

// check decodes the records, up to the first one of an unknown version.
//
// Args:
//
//	records: The ones of a part.
//
// Returns:
//
//	The records before that one, each with its event or with the reason to refuse it.
//
// Raises:
//
//	An error with the offset and the version of that one, if there is one.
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
//
// Args:
//
//	part: The whole part, also what an earlier try saved.
//	took: The time of the last try.
//
// Returns:
//
//	The numbers of the part, and its refusals in order.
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
//
// Args:
//
//	part: At least one record.
//
// Returns:
//
//	The offset of the last one, and 1 more.
func after(part []checked) int64 {
	return part[len(part)-1].Offset + 1
}

// savePart makes one try at a part. If a refusal is already there, or if the offset is not the one
// that was read, it reads the offset and goes on from it. After "not known", the next try starts
// with that reading.
//
// Args:
//
//	signal: It stops the connection and the reading, but not the transaction.
//	part: At least one record.
//
// Returns:
//
//	The time of the try, which only counts if there is no error.
//
// Raises:
//
//	What settle, connect and write give, but for the two errors that lead to that reading.
//
// Time:
//
//	All of it has one limit, of 8 seconds. After an error, the goodbye may take 1 more.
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
//
// Args:
//
//	part: The whole part, whose last record is not saved.
//
// Returns:
//
//	The end of the part, from the offset of the database on.
func (s *Store) left(part []checked) []checked {
	for s.next != nil && part[0].Offset < *s.next {
		part = part[1:]
	}
	return part
}

// connect opens a connection if there is none.
//
// Args:
//
//	ctx: The signal, with the limit of time.
//
// Raises:
//
//	What failed gives.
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

// failed closes the connection, which nobody may use after an error, and explains the error.
//
// Args:
//
//	ctx: The one of the call that failed.
//	err: What it gave.
//
// Returns:
//
//	The error of the context if it was cancelled, which is the signal, and an Error if not.
func (s *Store) failed(ctx context.Context, err error) error {
	s.Close()
	if errors.Is(ctx.Err(), context.Canceled) {
		return ctx.Err()
	}
	return Explain(err)
}

// read asks for the offset, with a new connection if there is none.
//
// Args:
//
//	ctx: The signal, with the limit of time.
//
// Returns:
//
//	What the database has, or nil if there is no row.
//
// Raises:
//
//	What failed gives.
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

// settle ends a doubt by the table of ADR 42, with the correction of ADR 47.
//
// Args:
//
//	ctx: The signal, with the limit of time.
//	part: The one that was being saved.
//
// Returns:
//
//	True if the whole part is already saved. If not, next says where to go on.
//
// Raises:
//
//	What read gives.
//	An error that stops the consumer, if somebody else moved the offset, or if a refusal of
//	    the part is there and the offset did not move. The doubt stays after any error.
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
//
// Args:
//
//	found: The offset in the database, or "missing".
//	first: The offset that was saved before the part, or the one of its first record if none
//	    was.
//	end: The one after its last record.
//
// Returns:
//
//	The error, with the sentence of docs/consumer.md.
func movedError(found string, first, end int64) error {
	return fmt.Errorf("the offset is %s, and not from %d to %d: somebody else moves it",
		found, first, end)
}

// write saves the records in one transaction. COMMIT goes alone, after every answer (ADR 28).
//
// Args:
//
//	ctx: The limit of time. The signal is not in it.
//	records: At least one.
//
// Raises:
//
//	errRefusalThere: If a refusal is already in the table. It leaves a doubt.
//	errOffsetMoved: If the offset is not the one that was read. It leaves a doubt too.
//	Error: Of PostgreSQL or of the connection. It leaves a doubt if COMMIT may have worked,
//	    which is "not known".
//
// Always:
//
//	After any error, the connection is closed.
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
