// Tests of the reader with a real Kafka: what it hands over, when it says that the library is mute,
// and what stops it.

package kafka

import (
	"context"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"os"
	"reflect"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	"github.com/twmb/franz-go/pkg/kerr"
	"github.com/twmb/franz-go/pkg/kgo"
	"github.com/twmb/franz-go/pkg/kmsg"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/store"
)

var (
	// quick are limits for a test that waits for them.
	quick = Limits{Gather: 100 * time.Millisecond, Quiet: time.Second, Missing: 3 * time.Second}
	// patient are for the others: on a busy computer, an answer may take longer than that.
	patient = Limits{Gather: quick.Gather, Quiet: 30 * time.Second, Missing: time.Minute}
)

// short is for what has to come soon, also on a busy computer.
const short = 5 * time.Second

// warnings keeps what a reader told.
type warnings struct {
	mutex sync.Mutex
	told  []string
}

// tell keeps one.
//
// Args:
//
//	text: The whole sentence.
func (w *warnings) tell(text string) {
	w.mutex.Lock()
	defer w.mutex.Unlock()
	w.told = append(w.told, text)
}

// has looks for a text in all that was told.
//
// Args:
//
//	text: The text, which may be a part of a sentence.
//
// Returns:
//
//	True if it is there.
func (w *warnings) has(text string) bool {
	w.mutex.Lock()
	defer w.mutex.Unlock()
	return strings.Contains(strings.Join(w.told, "\n"), text)
}

// open makes a reader, which is closed when the test ends.
//
// Args:
//
//	port: The one of a Kafka, or of nothing.
//	last: Where it stopped, or nil for the start of the log.
//	limits: How long it waits.
//
// Returns:
//
//	The reader.
//	What it tells, from now on.
func open(t *testing.T, port uint16, last *store.Position, limits Limits) (*Reader, *warnings) {
	t.Helper()
	told := &warnings{}
	r, err := New(port, servers.Topic, last, limits, told.tell)
	servers.Must(t, err)
	t.Cleanup(r.Close)
	return r, told
}

// within makes a context with a limit, for a reading that may never end.
//
// Args:
//
//	limit: How long it lasts.
//
// Returns:
//
//	The context, which ends with the test, if not before.
func within(t *testing.T, limit time.Duration) context.Context {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	t.Cleanup(cancel)
	return ctx
}

// offsets reads until there are enough records. The test stops if the reader gives an error.
//
// Args:
//
//	r: The reader.
//	count: The least number of records.
//
// Returns:
//
//	The offsets of all that came, in order. The last reading may bring more than the count.
func offsets(t *testing.T, r *Reader, count int) []int64 {
	t.Helper()
	var all []int64
	for ctx := within(t, servers.Patience); len(all) < count; {
		records, err := r.Read(ctx)
		servers.Must(t, err)
		for _, record := range records {
			all = append(all, record.Offset)
		}
	}
	return all
}

// wantError reads once, and checks that an error stops the reader.
//
// Args:
//
//	r: The reader.
//	sentence: The whole text of the error.
func wantError(t *testing.T, r *Reader, sentence string) {
	t.Helper()
	records, err := r.Read(within(t, servers.Patience))
	if err == nil || err.Error() != sentence {
		t.Errorf("%d records and %v, want %q", len(records), err, sentence)
	}
}

// requests counts the questions of where the log ends, and holds the answers of the readings.
type requests struct{ questions atomic.Int64 }

// judge holds the answers of the readings, and counts the questions. The kind of a request comes
// after its size.
//
// Args:
//
//	sent: One piece of what the client sent. It is taken as the start of a request.
//
// Returns:
//
//	Hold for a reading, and Pass for anything else.
func (r *requests) judge(sent []byte) servers.Verdict {
	if len(sent) < 6 {
		return servers.Pass
	}
	switch kmsg.Key(binary.BigEndian.Uint16(sent[4:])) {
	case kmsg.Fetch:
		return servers.Hold
	case kmsg.ListOffsets:
		r.questions.Add(1)
	}
	return servers.Pass
}

// TestMute never lets the answers of the readings through, with a Kafka that answers the questions.
func TestMute(t *testing.T) {
	t.Parallel()
	var seen requests
	k := servers.NewKafka(t, seen.judge)
	k.Send(t, servers.Quakes("a", 3)...)
	r, _ := open(t, k.Port, nil, quick)
	start := time.Now()
	_, err := r.Read(within(t, servers.Patience))
	if mute, ok := errors.AsType[*MuteError](err); !ok || mute.Next != 0 {
		t.Fatalf("%v", err)
	}
	// The reader itself asks for the start. Then two questions, each one for the start and the end.
	if asked := seen.questions.Load(); asked < 5 || time.Since(start) < 2*quick.Quiet {
		t.Errorf("%d requests, after %v", asked, time.Since(start))
	}
}

// TestCloseDoesNotWait has a library that never ends to close, as one with a frozen Kafka seems to
// do for a while. The end of the program may not wait for it: a save may have used 9 of the 10
// seconds of docker stop, so the wait is half a second.
func TestCloseDoesNotWait(t *testing.T) {
	t.Parallel()
	r, _ := open(t, 1, nil, patient)
	library, stuck := r.closing, make(chan struct{})
	r.closing = func() {
		<-stuck
		library()
	}
	t.Cleanup(func() { close(stuck) })
	closed := make(chan struct{})
	go func() {
		r.Close()
		close(closed)
	}()
	select {
	case <-closed:
	case <-time.After(short):
		t.Error("it waits for the library")
	}
	if goodbye != 500*time.Millisecond {
		t.Errorf("the library has %v to close", goodbye)
	}
}

// TestComesBack lets the answers through after the first question, which has already found records
// waiting. The reader has to go on, also through many more questions.
func TestComesBack(t *testing.T) {
	t.Parallel()
	var seen requests
	k := servers.NewKafka(t, seen.judge)
	k.Send(t, servers.Quakes("a", 3)...)
	limits := quick
	limits.Quiet = short // the second question may not come before the answers that are let through
	r, _ := open(t, k.Port, nil, limits)
	go func() {
		for seen.questions.Load() < 3 {
			time.Sleep(time.Millisecond)
		}
		k.Release()
	}()
	if got := offsets(t, r, 3); !reflect.DeepEqual(got, []int64{0, 1, 2}) {
		t.Errorf("%v", got)
	}
	if asked := seen.questions.Load(); asked != 3 || r.strikes != 0 {
		t.Errorf("%d requests, and %d strikes", asked, r.strikes)
	}
	wantQuiet(t, r)
}

// wantQuiet reads for many times the quick limit, with nothing to come. The reader may not take
// that for a library that is mute.
//
// Args:
//
//	r: The reader, which has the quick limits from here on.
func wantQuiet(t *testing.T, r *Reader) {
	t.Helper()
	r.limits = quick
	records, err := r.Read(within(t, 5*quick.Quiet))
	if len(records) > 0 || !errors.Is(err, context.DeadlineExceeded) || r.strikes != 0 {
		t.Errorf("%d records, %d strikes, %v", len(records), r.strikes, err)
	}
}

// TestQuestionWithNoAnswer starts the count again when Kafka is not there.
func TestQuestionWithNoAnswer(t *testing.T) {
	t.Parallel()
	r, told := open(t, 1, nil, quick)
	r.strikes = 1
	servers.Must(t, r.question(context.Background()))
	if r.strikes != 0 || !told.has("Kafka: connection refused") {
		t.Errorf("%d strikes, and told %v", r.strikes, told.told)
	}
}

// TestMarksOfTransactions has one transaction that is committed and one that is aborted. The
// records of both come (ADR 27). The log ends with a mark, which moves the reader and is not handed
// over.
func TestMarksOfTransactions(t *testing.T) {
	t.Parallel()
	k := servers.NewKafka(t, nil)
	writer := k.Client(t, kgo.TransactionalID("test"))
	for i, end := range []kgo.TransactionEndTry{kgo.TryCommit, kgo.TryAbort} {
		servers.Must(t, writer.BeginTransaction())
		record := servers.ForKafka(servers.Quakes(fmt.Sprint("t", i), 1))
		servers.Must(t, writer.ProduceSync(context.Background(), record...).FirstErr())
		servers.Must(t, writer.EndTransaction(context.Background(), end))
	}
	r, _ := open(t, k.Port, nil, patient)
	if got := offsets(t, r, 2); !reflect.DeepEqual(got, []int64{0, 2}) {
		t.Fatalf("%v", got)
	}
	wantQuiet(t, r)
	if r.next != 4 {
		t.Errorf("the next offset is %d, and the last mark is at 3", r.next)
	}
	wantOrderOfMarks(t, k)
	// The same after the program starts again: the database only knows the last record.
	when := int64(servers.RecordTime)
	last := &store.Position{Next: 3, LastOffset: 2, LastTime: &when, LastKey: []byte("t10")}
	again, _ := open(t, k.Port, last, patient)
	servers.Eventually(t, "the last mark, after a new start", func() bool {
		records, err := again.Read(within(t, quick.Quiet))
		return len(records) == 0 && errors.Is(err, context.DeadlineExceeded) && again.next == 4
	})
	wantQuiet(t, again)
}

// wantOrderOfMarks takes the four records of the transactions as they are in Kafka, two of them
// marks, and gives them to a reader in another order.
//
// Args:
//
//	k: The Kafka that has those four records.
func wantOrderOfMarks(t *testing.T, k *servers.Kafka) {
	t.Helper()
	client := k.Client(t, kgo.KeepControlRecords(), kgo.ConsumePartitions(
		map[string]map[int32]kgo.Offset{servers.Topic: {0: kgo.NewOffset().AtStart()}}))
	var all []*kgo.Record
	for ctx := within(t, servers.Patience); len(all) < 4 && ctx.Err() == nil; {
		all = append(all, client.PollFetches(ctx).Records()...)
	}
	if len(all) != 4 || !all[1].Attrs.IsControl() || !all[3].Attrs.IsControl() {
		t.Fatalf("%d records", len(all))
	}
	for sentence, order := range map[string][]*kgo.Record{
		"Kafka: offset 1 came after 2": {all[0], all[2], all[1]},
		"Kafka: offset 1 came after 1": {all[0], all[1], all[1]},
		"Kafka: offset 2 came after 3": {all[0], all[3], all[2]},
	} {
		records, err := orphan(nil).take(context.Background(), delivery(order...))
		if err == nil || err.Error() != sentence || records != nil {
			t.Errorf("%d records and %v, want %q", len(records), err, sentence)
		}
	}
}

// orphan makes a reader with no library, for what a test hands to it.
//
// Args:
//
//	last: Where it stopped, or nil for the start of the log.
//
// Returns:
//
//	The reader, which tells nothing.
func orphan(last *store.Position) *Reader {
	r := &Reader{last: last, reports: &reports{warn: func(string) {}, said: map[string]time.Time{}}}
	if last != nil {
		r.next = last.LastOffset
	}
	return r
}

// delivery puts records in one answer, as the library does.
//
// Args:
//
//	records: The records, in any order.
//
// Returns:
//
//	The answer.
func delivery(records ...*kgo.Record) kgo.Fetches {
	partition := kgo.FetchPartition{Records: records}
	topic := kgo.FetchTopic{Topic: servers.Topic, Partitions: []kgo.FetchPartition{partition}}
	return kgo.Fetches{{Topics: []kgo.FetchTopic{topic}}}
}

// at makes good records, in one answer.
//
// Args:
//
//	offsets: The offset of each record, in any order.
//
// Returns:
//
//	The answer.
func at(offsets ...int64) kgo.Fetches {
	var records []*kgo.Record
	for _, offset := range offsets {
		record := servers.ForKafka(servers.Quakes("a", 1))[0]
		record.Offset = offset
		records = append(records, record)
	}
	return delivery(records...)
}

// TestOrder has offsets that repeat, that go back in one delivery and from one to the next, and
// gaps, which are normal. The delivery with the wrong one hands over nothing.
func TestOrder(t *testing.T) {
	t.Parallel()
	when := int64(servers.RecordTime)
	last := &store.Position{Next: 6, LastOffset: 5, LastTime: &when, LastKey: []byte("a0")}
	for name, c := range map[string]struct {
		last       *store.Position
		deliveries []kgo.Fetches
		sentence   string
	}{
		"gaps":                   {nil, []kgo.Fetches{at(0, 1, 5), at(9), at(100, 102)}, ""},
		"repeated":               {nil, []kgo.Fetches{at(0, 1, 1)}, "offset 1 came after 1"},
		"back in a delivery":     {nil, []kgo.Fetches{at(0, 4, 3, 5)}, "offset 3 came after 4"},
		"repeated in the next":   {nil, []kgo.Fetches{at(0, 1), at(1, 2)}, "offset 1 came after 1"},
		"back in the next one":   {nil, []kgo.Fetches{at(0, 7), at(3)}, "offset 3 came after 7"},
		"gap after the last one": {last, []kgo.Fetches{at(5, 9)}, ""},
		"the last one twice":     {last, []kgo.Fetches{at(5, 5)}, "offset 5 came after 5"},
		"back from the last one": {last, []kgo.Fetches{at(5, 6), at(4)}, "offset 4 came after 6"},
	} {
		r := orphan(c.last)
		for i, came := range c.deliveries {
			records, err := r.take(context.Background(), came)
			if c.sentence == "" || i < len(c.deliveries)-1 {
				if err != nil || len(records) == 0 {
					t.Errorf("%s: %d records and %v", name, len(records), err)
				}
			} else if err == nil || err.Error() != "Kafka: "+c.sentence || records != nil {
				t.Errorf("%s: %d records and %v", name, len(records), err)
			}
		}
	}
}

// TestLastRecord starts from the last record that was saved. It is left out if it is the same, and
// stops the reader if its time or its key is another (ADR 41).
func TestLastRecord(t *testing.T) {
	t.Parallel()
	k := servers.NewKafka(t, nil)
	k.Send(t, event.Record{Time: event.NoTime, Key: nil, Value: []byte("x")},
		event.Record{Time: 7, Key: []byte{}, Value: nil}, servers.Quake(1, "a"))
	at := func(ms int64) *int64 { return &ms }
	other := func(offset int64) string {
		return fmt.Sprintf("the record at offset %d is not the one that was saved: the topic was "+
			"made again, or lost its end", offset)
	}
	for _, last := range []store.Position{{LastOffset: 0}, {LastOffset: 1, LastTime: at(7),
		LastKey: []byte{}}} {
		r, _ := open(t, k.Port, &last, patient)
		if got := offsets(t, r, 1); got[0] != last.LastOffset+1 {
			t.Errorf("after %d came %v", last.LastOffset, got)
		}
	}
	for _, last := range []store.Position{
		{LastOffset: 0, LastTime: at(7)}, {LastOffset: 0, LastKey: []byte{}},
		{LastOffset: 1, LastTime: at(7)}, {LastOffset: 1, LastTime: at(8), LastKey: []byte{}},
	} {
		r, _ := open(t, k.Port, &last, patient)
		wantError(t, r, other(last.LastOffset))
	}
}

// TestNotInLog asks for an offset after the end, and for one whose record was deleted.
func TestNotInLog(t *testing.T) {
	t.Parallel()
	k := servers.NewKafka(t, nil)
	k.Send(t, servers.Quakes("a", 5)...)
	r, _ := open(t, k.Port, &store.Position{LastOffset: 9}, patient)
	wantError(t, r, "offset 9 is not in the log, which goes from 0 to 5")

	partition := kmsg.NewDeleteRecordsRequestTopicPartition()
	partition.Offset = 3
	topic := kmsg.NewDeleteRecordsRequestTopic()
	topic.Topic, topic.Partitions = servers.Topic, append(topic.Partitions, partition)
	request := kmsg.NewPtrDeleteRecordsRequest()
	request.Topics = append(request.Topics, topic)
	_, err := request.RequestWith(context.Background(), k.Client(t))
	servers.Must(t, err)
	r, _ = open(t, k.Port, &store.Position{LastOffset: 1}, patient)
	wantError(t, r, "offset 1 is not in the log, which goes from 3 to 5")
}

// TestTopicThatIsNotThere waits for its limit and stops. A topic that comes before that is read.
func TestTopicThatIsNotThere(t *testing.T) {
	t.Parallel()
	k := servers.NewKafka(t, nil)
	k.DeleteTopic(t)
	r, told := open(t, k.Port, nil, quick)
	wantError(t, r, "there is no partition 0 of a topic earthquakes")
	if !told.has("Kafka: UNKNOWN_TOPIC_OR_PARTITION") {
		t.Errorf("told %v", told.told)
	}
	late, told := open(t, k.Port, nil, DefaultLimits)
	go func() {
		for !told.has("UNKNOWN_TOPIC_OR_PARTITION") {
			time.Sleep(time.Millisecond)
		}
		k.CreateTopic(t)
		k.Send(t, servers.Quake(1, "a"))
	}()
	offsets(t, late, 1)
}

// TestTopicMadeAgain deletes the topic under a reader that works, and creates it with more records
// than before. The library asks by the identity of the topic, so no record is missed in silence.
func TestTopicMadeAgain(t *testing.T) {
	t.Parallel()
	k := servers.NewKafka(t, nil)
	k.Send(t, servers.Quakes("a", 2)...)
	limits := patient
	limits.Missing = quick.Missing
	r, _ := open(t, k.Port, nil, limits)
	offsets(t, r, 2)
	k.DeleteTopic(t)
	k.CreateTopic(t)
	k.Send(t, servers.Quakes("b", 5)...)
	records, err := r.Read(within(t, servers.Patience))
	if err == nil || !strings.HasPrefix(err.Error(), "Kafka: UNKNOWN_TOPIC_ID") {
		t.Errorf("%d records, and %v", len(records), err)
	}
}

// TestEveryErrorOfKafka gives each error that Kafka has to the reader, by its number: the ones of
// ADR 21 that pass, the ones of a missing topic, and all the others, which stop it.
func TestEveryErrorOfKafka(t *testing.T) {
	t.Parallel()
	pass, noTopic := []int16{5, 6, 9, 56, 74, 75, 78, -1}, []int16{3, 100, 103}
	found := 0
	for code := int16(-1); code < 1000; code++ {
		var known *kerr.Error
		// An unknown number gives the error -1. The error 1 asks Kafka where the log ends:
		// TestNotInLog has it.
		if !errors.As(kerr.ErrorForCode(code), &known) || known.Code != code || code == 1 {
			continue
		}
		told := &warnings{}
		r := &Reader{limits: DefaultLimits,
			reports: &reports{warn: told.tell, said: map[string]time.Time{}}}
		stop := r.problem(context.Background(), fmt.Errorf("%w", known))
		missing, goesOn := !r.missingSince.IsZero(), stop == nil
		listed := slices.Contains(pass, code) || slices.Contains(noTopic, code)
		if missing != slices.Contains(noTopic, code) || goesOn != listed ||
			told.has(known.Message) != listed {
			t.Errorf("%v: missing %v, stopped by %v, told %q", known, missing, stop, told.told)
		}
		if listed {
			found++
		}
	}
	if found != len(pass)+len(noTopic) {
		t.Errorf("only %d of the numbers of the lists are errors of Kafka", found)
	}
}

// TestDefaultLimits has the times of the program: 5 seconds to gather records (ADR 19), 30 with
// nothing before a question (ADR 53), and 60 for a missing topic (ADR 21). A request has 10
// seconds (ADR 21), and a response at most 100 MiB and 1 KiB (ADR 20).
func TestDefaultLimits(t *testing.T) {
	t.Parallel()
	want := Limits{Gather: 5 * time.Second, Quiet: 30 * time.Second, Missing: 60 * time.Second}
	if DefaultLimits != want {
		t.Errorf("%+v", DefaultLimits)
	}
	if requestLimit != 10*time.Second || maxResponse != 104_858_624 {
		t.Errorf("a request has %v, and a response %d bytes", requestLimit, maxResponse)
	}
}

// TestWords has errors that pass, others that do not, and what is told of them.
func TestWords(t *testing.T) {
	t.Parallel()
	for _, c := range []struct {
		err    error
		text   string
		passes bool
	}{
		{&os.SyscallError{Err: syscall.ECONNREFUSED}, "connection refused", true},
		{io.EOF, "the connection was closed", true},
		{os.ErrDeadlineExceeded, "no answer in time", true},
		{errors.New("a wrong CRC"), "a wrong CRC", false},
		{kerr.UnsupportedCompressionType, kerr.UnsupportedCompressionType.Error(), false},
		{kerr.NotLeaderForPartition, kerr.NotLeaderForPartition.Error(), true},
	} {
		around := fmt.Errorf("%w", c.err)
		if passes(around) != c.passes || why(around) != c.text {
			t.Errorf("%v: %v, %q", c.err, passes(around), why(around))
		}
		r := &Reader{reports: &reports{warn: func(string) {}, said: map[string]time.Time{}}}
		if stops := r.problem(context.Background(), around); (stops == nil) != c.passes {
			t.Errorf("%v gave %v", c.err, stops)
		}
	}
}

// TestToldOnce tells each kind of problem once, and again only after something came. After the end,
// nothing is told.
func TestToldOnce(t *testing.T) {
	t.Parallel()
	told := &warnings{}
	r := &reports{warn: told.tell, said: map[string]time.Time{}}
	for range 3 {
		r.tell(io.EOF)
		r.tell(syscall.ECONNRESET)
		r.tell(context.Canceled)
	}
	r.forget()
	r.tell(io.EOF)
	r.end()
	r.forget()
	r.tell(io.ErrUnexpectedEOF)
	closed, reset := "Kafka: the connection was closed", "Kafka: connection reset by peer"
	if !reflect.DeepEqual(told.told, []string{closed, reset, closed}) {
		t.Errorf("%q", told.told)
	}
}

// TestBackoff has the waits of ADR 21.
func TestBackoff(t *testing.T) {
	t.Parallel()
	for tries, wait := range map[int]time.Duration{
		1: 100 * time.Millisecond, 2: 200 * time.Millisecond, 6: 3200 * time.Millisecond,
		7: 5 * time.Second, 1000: 5 * time.Second,
	} {
		if got := backoff(tries); got != wait {
			t.Errorf("try %d waits %v", tries, got)
		}
	}
}
