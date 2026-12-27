// Package kafka reads the only partition of the topic, from where the consumer stopped. The
// library, franz-go, connects and tries again by itself. This package watches it (ADR 53).
package kafka

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/twmb/franz-go/pkg/kerr"
	"github.com/twmb/franz-go/pkg/kgo"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/store"
)

const (
	// The checkpoints that Kafka waits for (ADR 19), and the limit of a response (ADR 20).
	minBytes    = 1 << 20
	maxBytes    = 4 << 20
	maxResponse = 100<<20 + 1<<10
	// apart is the longest time between two errors of the same missing topic. After more than
	// that, the count of its limit starts again.
	apart = 15 * time.Second
	// goodbye is the longest wait for the library to close.
	goodbye = 500 * time.Millisecond
	// maxStrikes is how many questions in a row have to find records that do not come.
	maxStrikes = 2
)

// Limits are how long the reader waits. Only the tests change them.
type Limits struct {
	// Gather is how long Kafka may hold an answer, to gather more records (ADR 19).
	Gather time.Duration
	// Quiet is the time with no record before each question of where the log ends. It has to be
	// longer than Gather.
	Quiet time.Duration
	// Missing is how long a topic may not exist.
	Missing time.Duration
}

// DefaultLimits are the ones of the program.
var DefaultLimits = Limits{Gather: 5 * time.Second, Quiet: 30 * time.Second,
	Missing: 60 * time.Second}

// MuteError is for a library that brings nothing, with Kafka there and records waiting.
type MuteError struct {
	Next int64
}

// Error gives the sentence of docs/consumer.md.
//
// Returns:
//
//	The sentence, with the offset where the reading stands.
func (e *MuteError) Error() string {
	return fmt.Sprintf("records are waiting from offset %d, and the client of Kafka does not "+
		"bring them", e.Next)
}

// Reader reads the topic. Only one goroutine may use it.
type Reader struct {
	client *kgo.Client
	// closing closes the library. It is a value so that a test can make it never end.
	closing func()
	reports *reports
	port    uint16
	topic   string
	limits  Limits

	// last is the record that has to come first, or nil after it came (ADR 41).
	last *store.Position
	// next is the offset after all that came, the marks of transactions included.
	next int64
	// strikes counts the questions in a row that found records waiting, with nothing coming.
	strikes int
	// missingSince and missingLast are of the first and the last error of a missing topic.
	missingSince, missingLast time.Time
}

// New makes a reader of the topic. It does not wait for Kafka.
//
// Args:
//
//	port: The one of Kafka, at 127.0.0.1.
//	topic: Its name.
//	last: Where the consumer stopped, or nil to read from the start of the log. The reading
//	    starts at the last record that was saved, which Read compares and does not hand over
//	    (ADR 41).
//	limits: How long it waits.
//	warn: Gets each kind of problem that passes, once in an outage and again after 30
//	    seconds. Any goroutine may call it.
//
// Returns:
//
//	The reader, which has to be closed.
//
// Raises:
//
//	StopError: If the library refuses the options.
func New(port uint16, topic string, last *store.Position, limits Limits,
	warn func(string)) (*Reader, error) {
	r := &Reader{port: port, topic: topic, limits: limits, last: last,
		reports: &reports{warn: warn, said: map[string]time.Time{}}}
	from := kgo.NewOffset().AtStart()
	if last != nil {
		r.next = last.LastOffset
		from = kgo.NewOffset().At(last.LastOffset)
	}
	options := append(connection(port),
		kgo.ConsumePartitions(map[string]map[int32]kgo.Offset{topic: {partition: from}}),
		// Never jump to another offset.
		kgo.ConsumeResetOffset(kgo.NoResetOffset()),
		kgo.FetchIsolationLevel(kgo.ReadUncommitted()),
		// The marks of transactions only move next: they count in the end of the log.
		kgo.KeepControlRecords(),
		kgo.KeepRetryableFetchErrors(),
		kgo.FetchMaxWait(limits.Gather),
		kgo.FetchMinBytes(minBytes),
		kgo.FetchMaxBytes(maxBytes),
		kgo.FetchMaxPartitionBytes(maxBytes),
		kgo.BrokerMaxReadBytes(maxResponse),
		kgo.WithHooks(r.reports),
	)
	client, err := kgo.NewClient(options...)
	if err != nil {
		return nil, stops(err)
	}
	r.client, r.closing = client, client.Close
	return r, nil
}

// Close closes the library, and nothing more is told.
//
// Time:
//
//	At most 500 ms. With a Kafka that does not answer, the library takes 2 seconds, and the
//	    program may have used 9 of the 10 of docker stop. So the library may still be
//	    closing.
func (r *Reader) Close() {
	r.reports.end()
	closed := make(chan struct{})
	go func() {
		r.closing()
		close(closed)
	}()
	select {
	case <-closed:
	case <-time.After(goodbye):
	}
}

// Read waits for the next records.
//
// Args:
//
//	ctx: The signal, which ends the wait.
//
// Returns:
//
//	At least one record, in the order of the log, if there is no error.
//
// Raises:
//
//	The error of the context, after the signal.
//	MuteError: If the library brings nothing, with Kafka there and records waiting.
//	Any other: It stops the consumer.
//
// Time:
//
//	There is no limit, while there is nothing to read or while Kafka is away.
func (r *Reader) Read(ctx context.Context) ([]store.Record, error) {
	since := time.Now()
	for {
		until := since.Add(r.limits.Quiet)
		if r.strikes == maxStrikes {
			until = time.Now() // only what is already here
		}
		wait, cancel := context.WithDeadline(ctx, until)
		fetched := r.client.PollFetches(wait)
		cancel()
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		before := r.next
		records, err := r.take(ctx, fetched)
		if err != nil || len(records) > 0 {
			return records, err
		}
		switch {
		case r.next != before:
			since = time.Now()
		case r.strikes == maxStrikes:
			return nil, &MuteError{Next: r.next}
		case time.Since(since) >= r.limits.Quiet:
			if err := r.question(ctx); err != nil {
				return nil, err
			}
			since = time.Now()
		}
	}
}

// question asks where the log ends, and counts one strike if there are records waiting. The count
// starts again if there is nothing to read, if Kafka does not answer, or if the topic is missing,
// which has a limit of its own.
//
// Args:
//
//	ctx: The signal.
//
// Raises:
//
//	Only the error of the context, after the signal. One of Kafka goes to the log.
func (r *Reader) question(ctx context.Context) error {
	start, end, err := ends(ctx, r.port, r.topic)
	switch {
	case ctx.Err() != nil:
		return ctx.Err()
	case err != nil:
		r.strikes = 0
		r.reports.tell(err)
	case !r.missingSince.IsZero() && time.Since(r.missingLast) <= apart:
		r.strikes = 0 // Kafka does answer the client: the limit of a missing topic counts
	case end > max(r.next, start):
		r.strikes++
	default:
		r.strikes = 0
	}
	return nil
}

// take looks at all that the library brought.
//
// Args:
//
//	ctx: The signal.
//	fetched: The records and the errors of one wait.
//
// Returns:
//
//	The records, which may be none. The marks of transactions are left out, and so is the
//	    last record that was saved.
//
// Raises:
//
//	What problem gives for an error of the library.
//	An error that stops the consumer, if an offset goes back, also in a mark: a gap is good.
//	    None of these records is handed over then.
//	An error that stops it too, if the first record of all is not the last one that was
//	    saved.
func (r *Reader) take(ctx context.Context, fetched kgo.Fetches) ([]store.Record, error) {
	for _, problem := range fetched.Errors() {
		if errors.Is(problem.Err, context.DeadlineExceeded) {
			continue // the end of our own wait for records
		}
		if err := r.problem(ctx, problem.Err); err != nil {
			return nil, err
		}
	}
	var records []store.Record
	for _, came := range fetched.Records() {
		if r.last == nil && came.Offset < r.next {
			return nil, stops(fmt.Errorf("offset %d came after %d", came.Offset, r.next-1))
		}
		r.arrived(came.Offset + 1)
		if r.last != nil {
			if !isSame(came, r.last) {
				return nil, fmt.Errorf("the record at offset %d is not the one that was saved: "+
					"the topic was made again, or lost its end", r.last.LastOffset)
			}
			r.last = nil
			continue
		}
		if !came.Attrs.IsControl() {
			records = append(records, store.Record{Offset: came.Offset, Record: event.Record{
				Time: came.Timestamp.UnixMilli(), Key: came.Key, Value: came.Value}})
		}
	}
	return records, nil
}

// arrived is for anything that came: every count starts again.
//
// Args:
//
//	next: The offset after it.
func (r *Reader) arrived(next int64) {
	r.next, r.strikes, r.missingSince = next, 0, time.Time{}
	r.reports.forget()
}

// isSame compares a record with the last one that was saved.
//
// Args:
//
//	came: The record of Kafka.
//	last: What the database has of the last one that was saved.
//
// Returns:
//
//	True if the offset, the time and the key are the same, and it is not a mark of a
//	    transaction. A key with no bytes is not a missing one.
func isSame(came *kgo.Record, last *store.Position) bool {
	at := int64(event.NoTime)
	if last.LastTime != nil {
		at = *last.LastTime
	}
	return !came.Attrs.IsControl() && came.Offset == last.LastOffset &&
		came.Timestamp.UnixMilli() == at && bytes.Equal(came.Key, last.LastKey) &&
		(came.Key == nil) == (last.LastKey == nil)
}

// problem says whether an error of the library stops the consumer.
//
// Args:
//
//	ctx: The signal.
//	err: What the library gave, instead of records.
//
// Raises:
//
//	An error that stops the consumer. There is none if err passes: then it goes to the log.
//	For a missing topic, what noTopic gives, which may also be the error of the context.
func (r *Reader) problem(ctx context.Context, err error) error {
	switch {
	case errors.Is(err, kerr.OffsetOutOfRange):
		return r.notInLog(ctx)
	case isOne(err, missing):
		return r.noTopic(ctx, err)
	case passes(err):
		r.missingSince = time.Time{}
		r.reports.tell(err)
		return nil
	}
	return stops(err)
}

// notInLog explains an offset that is out of the log.
//
// Args:
//
//	ctx: The signal.
//
// Raises:
//
//	Always an error, which stops the consumer. It says where the log starts and ends, if
//	    Kafka answers that.
func (r *Reader) notInLog(ctx context.Context) error {
	start, end, err := ends(ctx, r.port, r.topic)
	if err != nil {
		return fmt.Errorf("offset %d is not in the log, and Kafka did not say where it starts and "+
			"ends", r.next)
	}
	return fmt.Errorf("offset %d is not in the log, which goes from %d to %d", r.next, start, end)
}

// noTopic counts how long the topic is missing. After the whole limit, a question by its name says
// whether it is really not there, or is another one with the same name.
//
// Args:
//
//	ctx: The signal.
//	err: The one of the missing topic, which goes to the log.
//
// Raises:
//
//	An error that stops the consumer, in those two cases. If the topic has just come, or if
//	    Kafka does not say, there is none and the count starts again.
//	The error of the context, if the signal came during the question.
func (r *Reader) noTopic(ctx context.Context, err error) error {
	now := time.Now()
	if r.missingSince.IsZero() || now.Sub(r.missingLast) > apart {
		r.missingSince = now
	}
	r.missingLast = now
	r.reports.tell(err)
	if now.Sub(r.missingSince) < r.limits.Missing {
		return nil
	}
	switch asked := lookFor(ctx, r.port, r.topic); {
	case errors.Is(asked, kerr.UnknownTopicOrPartition):
		return fmt.Errorf("there is no partition %d of a topic %s", partition, r.topic)
	case asked == nil && !errors.Is(err, kerr.UnknownTopicOrPartition):
		return stops(err)
	}
	r.missingSince = time.Time{} // it has just come, or Kafka does not say
	return ctx.Err()
}
