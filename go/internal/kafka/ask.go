// The connection of our own client to Kafka, and the question of where the log starts and ends.

package kafka

import (
	"context"
	"fmt"
	"net"
	"time"

	"github.com/twmb/franz-go/pkg/kerr"
	"github.com/twmb/franz-go/pkg/kgo"
	"github.com/twmb/franz-go/pkg/kmsg"
)

const (
	// partition is the only one of the topic.
	partition = 0
	// requestLimit is for a connection, and for each request (ADR 21).
	requestLimit = 10 * time.Second
	firstWait    = 100 * time.Millisecond
	longestWait  = 5 * time.Second
	// atStart and atEnd are how a request asks for the ends of the log.
	atStart = -2
	atEnd   = -1
)

// connection has what every client here needs. Whatever address Kafka announces, the client only
// goes to 127.0.0.1, over IPv4 (ADR 22).
//
// Args:
//
//	port: The one of Kafka.
//
// Returns:
//
//	The options: the address, the limits of time and the waits between two tries.
func connection(port uint16) []kgo.Opt {
	address := fmt.Sprintf("127.0.0.1:%d", port)
	return []kgo.Opt{
		kgo.SeedBrokers(address),
		kgo.Dialer(func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{Timeout: requestLimit}).DialContext(ctx, "tcp4", address)
		}),
		kgo.RequestTimeoutOverhead(requestLimit),
		kgo.RetryBackoffFn(backoff),
	}
}

// backoff gives the wait before a new try: 100 ms, and then twice as long each time, up to 5 s.
//
// Args:
//
//	tries: How many failed in a row, from 1 on.
//
// Returns:
//
//	The wait.
func backoff(tries int) time.Duration {
	wait := firstWait
	for ; tries > 1 && wait < longestWait; tries-- {
		wait *= 2
	}
	return min(wait, longestWait)
}

// ask gives a question a connection of its own, since the one that reads may be the problem.
//
// Args:
//
//	ctx: The signal.
//	port: The one of Kafka.
//	question: What to do with the client, which is closed after it.
//
// Raises:
//
//	The error of the question, or of the library if it makes no client.
//
// Time:
//
//	The question has 10 seconds.
func ask(ctx context.Context, port uint16,
	question func(context.Context, *kgo.Client) error) error {
	ctx, cancel := context.WithTimeout(ctx, requestLimit)
	defer cancel()
	client, err := kgo.NewClient(connection(port)...)
	if err != nil {
		return err
	}
	defer client.Close()
	return question(ctx, client)
}

// ends asks where the log starts and ends.
//
// Args:
//
//	ctx: The signal.
//	port: The one of Kafka.
//	topic: Its name.
//
// Returns:
//
//	The first offset of the log, and the one after its last. They only count if there is no
//	    error.
//
// Raises:
//
//	The error of the library, or the one that Kafka gave.
func ends(ctx context.Context, port uint16, topic string) (start, end int64, err error) {
	err = ask(ctx, port, func(ctx context.Context, client *kgo.Client) error {
		var err error
		if start, err = endOf(ctx, client, topic, atStart); err == nil {
			end, err = endOf(ctx, client, topic, atEnd)
		}
		return err
	})
	return start, end, err
}

// lookFor asks for a topic by its name.
//
// Args:
//
//	ctx: The signal.
//	port: The one of Kafka.
//	topic: The name.
//
// Raises:
//
//	The error that Kafka has for the topic, such as UnknownTopicOrPartition. There is none if
//	    the topic is there.
//	The error of the library, or an answer that is not of one topic: nobody knows then.
func lookFor(ctx context.Context, port uint16, topic string) error {
	return ask(ctx, port, func(ctx context.Context, client *kgo.Client) error {
		asked := kmsg.NewMetadataRequestTopic()
		asked.Topic = kmsg.StringPtr(topic)
		request := kmsg.NewPtrMetadataRequest()
		request.Topics = append(request.Topics, asked)
		answer, err := request.RequestWith(ctx, client)
		if err != nil {
			return err
		}
		if len(answer.Topics) != 1 {
			return fmt.Errorf("an answer of %d topics to a question of one", len(answer.Topics))
		}
		return kerr.ErrorForCode(answer.Topics[0].ErrorCode)
	})
}

// endOf asks for one end of the log.
//
// Args:
//
//	ctx: The signal, with the limit of time.
//	client: The one that asks.
//	topic: Its name.
//	which: atStart or atEnd.
//
// Returns:
//
//	The offset, which only counts if there is no error.
//
// Raises:
//
//	The error of the library, the one that Kafka gave, or an answer that is not of one
//	    partition.
func endOf(ctx context.Context, client *kgo.Client, topic string, which int64) (int64, error) {
	one := kmsg.NewListOffsetsRequestTopicPartition()
	one.Partition, one.Timestamp = partition, which
	asked := kmsg.NewListOffsetsRequestTopic()
	asked.Topic, asked.Partitions = topic, append(asked.Partitions, one)
	request := kmsg.NewPtrListOffsetsRequest()
	request.Topics = append(request.Topics, asked)
	answer, err := request.RequestWith(ctx, client)
	if err != nil {
		return 0, err
	}
	if len(answer.Topics) != 1 || len(answer.Topics[0].Partitions) != 1 {
		return 0, fmt.Errorf("an answer of %d topics to a question of one", len(answer.Topics))
	}
	found := answer.Topics[0].Partitions[0]
	return found.Offset, kerr.ErrorForCode(found.ErrorCode)
}
