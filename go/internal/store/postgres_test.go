// What the tests of this package use: a Store on a real PostgreSQL, and records for it.

package store

import (
	"bytes"
	"context"
	"encoding/binary"
	"sync"
	"testing"
	"time"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// The limits of a try in the tests. With many containers at the same time, a part takes many times
// longer than alone, and the limit of the program is not what most tests are about.
const (
	// patient is for the tests that are not about the limit.
	patient = time.Minute
	// short is for the ones that wait for it. What comes before the wait has to fit in it too.
	short = 5 * time.Second
)

// database is a PostgreSQL of one test.
type database struct{ *servers.Postgres }

// newDatabase starts a PostgreSQL, with the tables.
//
// Returns:
//
//	The database, with no rows.
func newDatabase(t *testing.T) *database {
	t.Helper()
	return &database{servers.NewPostgres(t)}
}

// started makes a Store that has read the offset.
//
// Args:
//
//	port: The one of the database, or of a relay.
//
// Returns:
//
//	The Store, with its connection open.
func started(t *testing.T, port uint16) *Store {
	t.Helper()
	s := newStore(t, port, servers.ConsumerPassword)
	_, err := s.Start(context.Background())
	servers.Must(t, err)
	return s
}

// newStore makes a Store that has not connected yet. It is closed when the test ends.
//
// Args:
//
//	port: The one of the database, or of a relay.
//	password: The one to try.
//
// Returns:
//
//	The Store, with the patient limit.
func newStore(t *testing.T, port uint16, password string) *Store {
	t.Helper()
	s, err := New(port, password, servers.Topic)
	servers.Must(t, err)
	s.limit = patient
	t.Cleanup(s.Close)
	return s
}

// quake makes a good record.
//
// Args:
//
//	offset: Its place in the log.
//	version: As in servers.Quake: a larger one is newer.
//	ids: The ID of the event, and then its other IDs.
//
// Returns:
//
//	The record.
func quake(offset, version int64, ids ...string) Record {
	return Record{Offset: offset, Record: servers.Quake(version, ids...)}
}

// bad makes a record that is refused, since it has no value.
//
// Args:
//
//	offset: Its place in the log.
//
// Returns:
//
//	The record.
func bad(offset int64) Record {
	return Record{Offset: offset, Record: event.Record{Time: servers.RecordTime}}
}

// cancelRequest is how a request to cancel starts: its size, 16, and its code.
var cancelRequest = binary.BigEndian.AppendUint32([]byte{0, 0, 0, 16}, 80877102)

// atCommit starts a relay that breaks the connection of the first COMMIT, and never lets a request
// to cancel pass.
//
// Args:
//
//	target: The port of the database.
//	verdict: How the connection breaks: before the COMMIT gets there, or after.
//
// Returns:
//
//	The port of the relay.
func atCommit(t *testing.T, target uint16, verdict servers.Verdict) uint16 {
	t.Helper()
	var first sync.Once
	return servers.NewRelay(t, target, func(sent []byte) servers.Verdict {
		if bytes.HasPrefix(sent, cancelRequest) {
			return servers.Drop
		}
		result := servers.Pass
		if bytes.Contains(sent, []byte("commit")) {
			first.Do(func() { result = verdict })
		}
		return result
	}).Port
}
