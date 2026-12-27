// The problems with Kafka that pass, each kind told once in an outage.

package kafka

import (
	"context"
	"errors"
	"net"
	"sync"
	"time"

	"github.com/twmb/franz-go/pkg/kgo"
)

// again is after how long the same kind is told once more.
const again = 30 * time.Second

// reports tells each problem. The library calls it from its own goroutines, at each connection and
// each request: it does not say by itself that Kafka is away.
type reports struct {
	warn  func(string)
	mutex sync.Mutex
	said  map[string]time.Time
	over  bool
}

// tell gives a problem to the log, if it did not do it a short time ago. One that comes from this
// program leaving is not told.
//
// Args:
//
//	err: The problem. Two with the same words are of the same kind.
func (r *reports) tell(err error) {
	if errors.Is(err, context.Canceled) || errors.Is(err, kgo.ErrClientClosed) {
		return // it is this program that is leaving
	}
	text := why(err)
	r.mutex.Lock()
	defer r.mutex.Unlock()
	if at, there := r.said[text]; r.over || there && time.Since(at) < again {
		return
	}
	r.said[text] = time.Now()
	r.warn("Kafka: " + text)
}

// forget is for the end of an outage: the next one is told again.
func (r *reports) forget() {
	r.mutex.Lock()
	defer r.mutex.Unlock()
	clear(r.said)
}

// end is for a program that leaves. The library may still find closed connections, and the last
// line of the log has to be the one that says why the program stopped (ADR 44).
func (r *reports) end() {
	r.mutex.Lock()
	defer r.mutex.Unlock()
	r.over = true
}

// OnBrokerE2E is called by the library after each request, also one that found no connection.
//
// Args:
//
//	done: How the request went, with its error if there is one.
func (r *reports) OnBrokerE2E(_ kgo.BrokerMetadata, _ int16, done kgo.BrokerE2E) {
	if err := done.Err(); err != nil {
		r.tell(err)
	}
}

// OnBrokerConnect is called by the library after each try to connect.
//
// Args:
//
//	err: Why it did not connect, or nil if it did.
func (r *reports) OnBrokerConnect(_ kgo.BrokerMetadata, _ time.Duration, _ net.Conn, err error) {
	if err != nil {
		r.tell(err)
	}
}
