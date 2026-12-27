// The SQL of the consumer, whole and fixed: every value goes as a parameter.

package store

import (
	"errors"
	"math/big"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgtype"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
)

// partition is the only one of the topic.
const partition = 0

// selectOffset reads where the consumer stopped, with the last record before it (ADR 41).
const selectOffset = `
SELECT next_offset, last_record_offset, last_record_time_ms, last_record_key
FROM consumer_offsets
WHERE topic = $1 AND partition_id = $2`

// commands has what goes in a transaction. It is a value so that a test can break one of them.
type commands struct {
	upsertEvent, insertRevision, linkIDs, insertRefusal, insertOffset, updateOffset string
}

// ourCommands are the ones of the program.
var ourCommands = commands{
	// A newer version replaces an older one, never the reverse. The same version changes nothing.
	upsertEvent: `
INSERT INTO earthquakes (
    event_id, occurred_at, updated_at, latitude, longitude, depth_km, magnitude,
    magnitude_type, event_type, status, network, place
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
ON CONFLICT (event_id) DO UPDATE SET
    occurred_at = excluded.occurred_at,
    updated_at = excluded.updated_at,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    depth_km = excluded.depth_km,
    magnitude = excluded.magnitude,
    magnitude_type = excluded.magnitude_type,
    event_type = excluded.event_type,
    status = excluded.status,
    network = excluded.network,
    place = excluded.place
WHERE earthquakes.updated_at < excluded.updated_at`,

	// The first arrival of a version is the one that counts.
	insertRevision: `
INSERT INTO earthquake_revisions (event_id, updated_at, magnitude, status, published_at)
VALUES ($1, $2, $3, $4, $5)
ON CONFLICT (event_id, updated_at) DO NOTHING`,

	// The rule of the IDs (ADR 43), with the same text as the consumer in Rattle (ADR 58). named:
	// the IDs of the message, and the ones that their rows point to. family: also the rows that
	// point to any of them. The newest row of the family is the current one, or the smallest ID in
	// a tie.
	linkIDs: `
WITH named AS MATERIALIZED (
    SELECT $1 || ARRAY(SELECT superseded_by FROM earthquakes WHERE event_id = ANY ($1)) AS ids
), family AS MATERIALIZED (
    SELECT ids || ARRAY(SELECT event_id FROM earthquakes WHERE superseded_by = ANY (ids)) AS ids
    FROM named
), latest AS MATERIALIZED (
    SELECT event_id FROM earthquakes WHERE event_id = ANY ((SELECT ids FROM family)::text[])
    ORDER BY updated_at DESC, event_id COLLATE "C" LIMIT 1
)
UPDATE earthquakes SET superseded_by = nullif((SELECT event_id FROM latest), event_id)
WHERE event_id = ANY ((SELECT ids FROM family)::text[])
    AND superseded_by IS DISTINCT FROM nullif((SELECT event_id FROM latest), event_id)`,

	// No columns after ON CONFLICT: naming them needs SELECT, which this user does not have
	// (ADR 47).
	insertRefusal: `
INSERT INTO rejected_events (topic, partition_id, record_offset, reason, payload)
VALUES ($1, $2, $3, $4, $5)
ON CONFLICT DO NOTHING`,

	insertOffset: `
INSERT INTO consumer_offsets (
    topic, partition_id, next_offset, last_record_offset, last_record_time_ms, last_record_key
) VALUES ($1, $2, $3, $4, $5, $6)
ON CONFLICT DO NOTHING`,

	// The offset only moves from the one that this consumer knows: this is what protects the data.
	updateOffset: `
UPDATE consumer_offsets
SET next_offset = $3, last_record_offset = $4, last_record_time_ms = $5, last_record_key = $6
WHERE topic = $1 AND partition_id = $2 AND next_offset = $7`,
}

// errRefusalThere and errOffsetMoved are the two commands that changed 0 rows (ADR 47).
var (
	errRefusalThere = errors.New("a refused record is already there")
	errOffsetMoved  = errors.New("the offset is not the one that was read")
)

// batch puts the commands of a transaction together.
//
// Args:
//
//	records: The ones to save, in order, and at least one.
//
// Returns:
//
//	The commands of each record, in the same order, and then the one of the offset after
//	    them. The one of a refusal gives errRefusalThere if it changes no row, and the one of
//	    the offset gives errOffsetMoved.
func (s *Store) batch(records []checked) *pgx.Batch {
	batch := &pgx.Batch{}
	for _, record := range records {
		if record.reason != "" {
			s.queueRefusal(batch, record)
		} else {
			s.queueEvent(batch, record)
		}
	}
	last := records[len(records)-1]
	args := []any{s.topic, partition, last.Offset + 1, last.Offset, timeOrNull(last.Time), last.Key}
	command := s.sql.insertOffset
	if s.next != nil {
		command = s.sql.updateOffset
		args = append(args, *s.next)
	}
	batch.Queue(command, args...).Exec(oneRow(errOffsetMoved))
	return batch
}

// queueRefusal adds the row of a refused record. The payload of no value has no bytes, and is not
// null.
//
// Args:
//
//	batch: The commands so far, which get one more.
//	r: A record with a reason.
func (s *Store) queueRefusal(batch *pgx.Batch, r checked) {
	payload := append([]byte{}, r.Value...)
	batch.Queue(s.sql.insertRefusal, s.topic, partition, r.Offset, string(r.reason), payload).
		Exec(oneRow(errRefusalThere))
}

// queueEvent adds the row of the event, the one of its version, and the rule of its IDs.
//
// Args:
//
//	batch: The commands so far, which get three more.
//	r: A record with a good event.
func (s *Store) queueEvent(batch *pgx.Batch, r checked) {
	e := r.event
	updated, magnitude := instant(e.Updated), decimal(int64(e.Magnitude), 2)
	batch.Queue(s.sql.upsertEvent, e.ID, instant(e.Time), updated, decimal(int64(e.Latitude), 6),
		decimal(int64(e.Longitude), 6), decimal(int64(e.Depth), 3), magnitude, e.MagnitudeType,
		e.Type, e.Status, e.Network, e.Place)
	batch.Queue(s.sql.insertRevision, e.ID, updated, magnitude, e.Status, instant(r.Time))
	batch.Queue(s.sql.linkIDs, append([]string{e.ID}, e.OtherIDs...))
}

// oneRow makes the check of a command that has to change exactly one row.
//
// Args:
//
//	otherwise: The error if it does not.
//
// Returns:
//
//	The check, which pgx calls with what the command did.
func oneRow(otherwise error) func(pgconn.CommandTag) error {
	return func(tag pgconn.CommandTag) error {
		if tag.RowsAffected() != 1 {
			return otherwise
		}
		return nil
	}
}

// decimal makes a numeric of PostgreSQL from an integer, with no floating point.
//
// Args:
//
//	value: The number without its decimal point.
//	places: How many of its digits come after the point.
//
// Returns:
//
//	The numeric.
func decimal(value int64, places int32) pgtype.Numeric {
	return pgtype.Numeric{Int: big.NewInt(value), Exp: -places, Valid: true}
}

// instant makes a time from a number.
//
// Args:
//
//	ms: Milliseconds since 1970. event.Check has already limited them to the years 1 to 9999.
//
// Returns:
//
//	The time, in UTC.
func instant(ms int64) time.Time {
	return time.UnixMilli(ms).UTC()
}

// timeOrNull gives the time of a record as the table has it.
//
// Args:
//
//	ms: Milliseconds since 1970, or NoTime.
//
// Returns:
//
//	The same number, or nil, which is null, if the record came with no time.
func timeOrNull(ms int64) *int64 {
	if ms == event.NoTime {
		return nil
	}
	return &ms
}
