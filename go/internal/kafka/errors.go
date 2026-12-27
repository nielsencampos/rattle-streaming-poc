// What an error of Kafka, or of its library, means: whether it passes, and what the log says of it.

package kafka

import (
	"context"
	"errors"
	"io"
	"os"
	"slices"
	"syscall"

	"github.com/twmb/franz-go/pkg/kerr"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/store"
)

// passing has the errors of Kafka that are tried again without end (ADR 21).
var passing = []error{
	kerr.LeaderNotAvailable, kerr.NotLeaderForPartition, kerr.ReplicaNotAvailable,
	kerr.KafkaStorageError, kerr.FencedLeaderEpoch, kerr.UnknownLeaderEpoch,
	kerr.OffsetNotAvailable, kerr.UnknownServerError,
}

// missing has the ones that are tried again for a while. The last two are of a topic that was
// made again: the library asks by the identity of the topic, and a Kafka that starts may not know
// it yet.
var missing = []error{
	kerr.UnknownTopicOrPartition, kerr.UnknownTopicID, kerr.InconsistentTopicID,
}

// isOne looks for an error in a list.
//
// Args:
//
//	err: The error, which may be around the one of the list.
//	list: The ones to look for.
//
// Returns:
//
//	True if it is there.
func isOne(err error, list []error) bool {
	return slices.ContainsFunc(list, func(one error) bool { return errors.Is(err, one) })
}

// why gives the words of an error for the log.
//
// Args:
//
//	err: An error of Kafka, of its library or of the network.
//
// Returns:
//
//	Our words for a connection that was closed, or an answer that did not come in time: those
//	    of the library have the port, which changes each time, or guess that TLS is missing.
//	The words of Linux, if the error has a number of it.
//	The ones of the error itself, for any other.
func why(err error) string {
	if number, ok := errors.AsType[syscall.Errno](err); ok {
		return number.Error()
	}
	switch {
	case errors.Is(err, io.EOF), errors.Is(err, io.ErrUnexpectedEOF):
		return "the connection was closed"
	case errors.Is(err, context.DeadlineExceeded), errors.Is(err, os.ErrDeadlineExceeded):
		return "no answer in time"
	}
	return err.Error()
}

// StopError is an error of Kafka, or of its library, that does not pass.
type StopError struct {
	why string
}

// Error gives the sentence of docs/consumer.md.
//
// Returns:
//
//	The sentence, with the words of the error.
func (e StopError) Error() string { return "Kafka: " + e.why }

// stops makes the error that stops the consumer.
//
// Args:
//
//	err: What went wrong.
//
// Returns:
//
//	A StopError, with the words that why gives.
func stops(err error) error { return StopError{why: why(err)} }

// passes says whether an error goes away by itself.
//
// Args:
//
//	err: One of Kafka, of its library or of the network.
//
// Returns:
//
//	True for the errors of ADR 21 that are tried without end, and for a lost connection. The
//	    ones of a missing topic are not here, since they have a limit.
func passes(err error) bool {
	return isOne(err, passing) || store.IsLost(err)
}
