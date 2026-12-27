// A Kafka of one test, and what the tests write in it.

package servers

import (
	"context"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"strconv"
	"testing"
	"time"

	"github.com/twmb/franz-go/pkg/kerr"
	"github.com/twmb/franz-go/pkg/kgo"
	"github.com/twmb/franz-go/pkg/kmsg"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
)

const (
	// Topic is the one of the tests.
	Topic = "earthquakes"
	// RecordTime is the time of the records that a test makes.
	RecordTime = 1_797_980_000_000
)

// Kafka is always reached by a relay, whose port stays the same when it starts again.
type Kafka struct {
	*container
	*Relay
}

// NewKafka starts a Kafka, with the topic.
//
// Args:
//
//	judge: What its relay does with each piece that a client sends, or nil to let all of them
//	    pass.
//
// Returns:
//
//	The Kafka, with the port of its relay.
func NewKafka(t *testing.T, judge func(sent []byte) Verdict) *Kafka {
	t.Helper()
	k := &Kafka{container: start(t, "kafka", 9092)}
	k.Relay = NewRelay(t, k.published(t), judge)
	k.CreateTopic(t)
	return k
}

// Client makes a client of the library, straight to Kafka and not by the relay. It is closed when
// the test ends.
//
// Args:
//
//	more: Options to add.
//
// Returns:
//
//	The client.
func (k *Kafka) Client(t *testing.T, more ...kgo.Opt) *kgo.Client {
	t.Helper()
	address := fmt.Sprintf("127.0.0.1:%d", k.target.Load())
	client, err := kgo.NewClient(append([]kgo.Opt{
		kgo.SeedBrokers(address),
		kgo.Dialer(func(ctx context.Context, _, _ string) (net.Conn, error) {
			return new(net.Dialer).DialContext(ctx, "tcp4", address)
		}),
		kgo.ProducerBatchCompression(kgo.NoCompression()),
	}, more...)...)
	Must(t, err)
	t.Cleanup(client.Close)
	return client
}

// CreateTopic creates the topic, which takes a record of any time.
func (k *Kafka) CreateTopic(t *testing.T) {
	t.Helper()
	topic := kmsg.NewCreateTopicsRequestTopic()
	topic.Topic, topic.NumPartitions, topic.ReplicationFactor = Topic, 1, 1
	for _, side := range []string{"before", "after"} {
		config := kmsg.NewCreateTopicsRequestTopicConfig()
		config.Name = "message.timestamp." + side + ".max.ms"
		config.Value = kmsg.StringPtr(strconv.FormatInt(1<<63-1, 10))
		topic.Configs = append(topic.Configs, config)
	}
	request := kmsg.NewPtrCreateTopicsRequest()
	request.Topics = append(request.Topics, topic)
	answer, err := request.RequestWith(context.Background(), k.Client(t))
	Must(t, err)
	Must(t, kerr.ErrorForCode(answer.Topics[0].ErrorCode))
}

// DeleteTopic deletes the topic, with all that it has.
func (k *Kafka) DeleteTopic(t *testing.T) {
	t.Helper()
	topic := kmsg.NewDeleteTopicsRequestTopic()
	topic.Topic = kmsg.StringPtr(Topic)
	request := kmsg.NewPtrDeleteTopicsRequest()
	request.TopicNames, request.Topics = []string{Topic}, append(request.Topics, topic)
	answer, err := request.RequestWith(context.Background(), k.Client(t))
	Must(t, err)
	Must(t, kerr.ErrorForCode(answer.Topics[0].ErrorCode))
}

// Send writes the records in the topic, and waits for Kafka to have them.
//
// Args:
//
//	records: The records, in order.
func (k *Kafka) Send(t *testing.T, records ...event.Record) {
	t.Helper()
	Must(t, k.Client(t).ProduceSync(context.Background(), ForKafka(records)...).FirstErr())
}

// ForKafka puts the records in the form of the library.
//
// Args:
//
//	records: The records. A time of -1 is no time.
//
// Returns:
//
//	The same records, in the same order, for the topic of the tests.
func ForKafka(records []event.Record) []*kgo.Record {
	var all []*kgo.Record
	for _, r := range records {
		all = append(all, &kgo.Record{Topic: Topic, Key: r.Key, Value: r.Value,
			Timestamp: time.UnixMilli(r.Time)})
	}
	return all
}

// Quake makes a good record.
//
// Args:
//
//	version: When it was updated, in seconds after RecordTime.
//	ids: The ID of the event, and then its other IDs. There is at least one.
//
// Returns:
//
//	The record, with the time RecordTime.
func Quake(version int64, ids ...string) event.Record {
	big := binary.BigEndian
	value := big.AppendUint64([]byte{1, 3}, uint64(RecordTime+1000*version))
	value = big.AppendUint64(value, RecordTime)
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
	return event.Record{Time: RecordTime, Key: []byte(ids[0]), Value: value}
}

// Quakes makes many good records, each one a new event.
//
// Args:
//
//	prefix: The start of every ID. A number from 0 on comes after it.
//	count: How many.
//
// Returns:
//
//	The records, in the order of those numbers.
func Quakes(prefix string, count int) []event.Record {
	records := make([]event.Record, count)
	for i := range records {
		records[i] = Quake(1, fmt.Sprint(prefix, i))
	}
	return records
}

// appendText writes a string of the message.
//
// Args:
//
//	out: The bytes before it.
//	text: The string, which is not null.
//
// Returns:
//
//	Those bytes, with the size and the string after them.
func appendText(out []byte, text string) []byte {
	return append(binary.BigEndian.AppendUint16(out, uint16(len(text))), text...)
}

// SharedRecord is a record of testdata/records-v1.json.
type SharedRecord struct {
	Offset   int64
	Time     *int64
	Key      *string
	Value    *string
	Expected string
}

// Shared is testdata/records-v1.json.
type Shared struct {
	Records []SharedRecord
	Tables  map[string][]map[string]any
}

// ReadShared reads testdata/records-v1.json.
//
// Returns:
//
//	The file.
//	Its records, as they would come from Kafka.
func ReadShared(t *testing.T) (Shared, []event.Record) {
	t.Helper()
	text, err := os.ReadFile(Root("testdata/records-v1.json"))
	Must(t, err)
	var file Shared
	Must(t, json.Unmarshal(text, &file))
	var records []event.Record
	for _, r := range file.Records {
		record := event.Record{Time: event.NoTime}
		record.Key, record.Value = fromHex(t, r.Key), fromHex(t, r.Value)
		if r.Time != nil {
			record.Time = *r.Time
		}
		records = append(records, record)
	}
	return file, records
}

// fromHex decodes a text in hexadecimal, or stops the test.
//
// Args:
//
//	text: Two digits for each byte, or nil.
//
// Returns:
//
//	Nil for nil, and bytes that are never nil for a text.
func fromHex(t *testing.T, text *string) []byte {
	t.Helper()
	if text == nil {
		return nil
	}
	decoded, err := hex.DecodeString(*text)
	Must(t, err)
	return decoded
}
