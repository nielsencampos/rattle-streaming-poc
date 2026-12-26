// Tests of the tables: the ones that the three consumers share, and the rule of the IDs.

package store

import (
	"context"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/rand/v2"
	"os"
	"reflect"
	"strings"
	"testing"

	"github.com/jackc/pgx/v5"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
)

// sharedRecord is a record of testdata/records-v1.json.
type sharedRecord struct {
	Offset   int64
	Time     *int64
	Key      *string
	Value    *string
	Expected string
}

// row is a row of a table, as in the file.
type row = map[string]any

// shared is testdata/records-v1.json.
type shared struct {
	Records []sharedRecord
	Tables  map[string][]row
}

// readShared reads the file, and gives its records as they would come from Kafka.
func readShared(t *testing.T) (shared, []Record) {
	t.Helper()
	text, err := os.ReadFile("../../../testdata/records-v1.json")
	must(t, err)
	var file shared
	must(t, json.Unmarshal(text, &file))
	var records []Record
	for _, r := range file.Records {
		record := event.Record{Time: event.NoTime}
		record.Key, record.Value = fromHex(t, r.Key), fromHex(t, r.Value)
		if r.Time != nil {
			record.Time = *r.Time
		}
		records = append(records, Record{Offset: r.Offset, Record: record})
	}
	return file, records
}

// fromHex gives nil for nil, and bytes that are never nil for a text.
func fromHex(t *testing.T, text *string) []byte {
	t.Helper()
	if text == nil {
		return nil
	}
	decoded, err := hex.DecodeString(*text)
	must(t, err)
	return decoded
}

// questions gives each table as JSON, with the columns, the names and the order of the file.
var questions = map[string]string{
	"earthquakes": `
SELECT event_id, (extract(epoch FROM occurred_at) * 1000)::bigint AS occurred_at,
    (extract(epoch FROM updated_at) * 1000)::bigint AS updated_at, latitude::text, longitude::text,
    depth_km::text, magnitude::text, magnitude_type, event_type, status, network, place,
    superseded_by
FROM earthquakes ORDER BY event_id COLLATE "C"`,
	"earthquake_revisions": `
SELECT event_id, (extract(epoch FROM updated_at) * 1000)::bigint AS updated_at, magnitude::text,
    status, (extract(epoch FROM published_at) * 1000)::bigint AS published_at
FROM earthquake_revisions ORDER BY event_id COLLATE "C", updated_at`,
	"rejected_events": `
SELECT record_offset, reason, encode(payload, 'hex') AS payload
FROM rejected_events ORDER BY record_offset`,
	"consumer_offsets": `
SELECT next_offset, last_record_offset, last_record_time_ms,
    encode(last_record_key, 'hex') AS last_record_key
FROM consumer_offsets`,
}

// tables reads every table.
func (db *database) tables(t *testing.T) map[string][]row {
	t.Helper()
	found := map[string][]row{}
	for name, question := range questions {
		rows, err := db.admin.Query(context.Background(), question)
		must(t, err)
		read, err := pgx.CollectRows(rows, pgx.RowToMap)
		must(t, err)
		// Through JSON, so that the numbers have the same type as the ones of the file.
		text, err := json.Marshal(read)
		must(t, err)
		var same []row
		must(t, json.Unmarshal(text, &same))
		found[name] = same
	}
	return found
}

// saveIn saves the records in calls of a size, and gives what was told and the error that stopped.
func saveIn(s *Store, records []Record, size int) ([]Part, error) {
	var told []Part
	for start := 0; start < len(records); start += size {
		call := records[start:min(start+size, len(records))]
		_, err := s.Save(context.Background(), call, func(p Part) { told = append(told, p) })
		if err != nil {
			return told, err
		}
	}
	return told, nil
}

// TestSharedTables saves the shared topic in parts of three sizes, and compares every table. Then
// it takes away the WHERE that keeps an old version from replacing a new one, and the tables have
// to come out wrong.
func TestSharedTables(t *testing.T) {
	t.Parallel()
	file, records := readShared(t)
	db := newDatabase(t)
	for _, size := range []int{1, 7, maxPart} {
		db.empty(t)
		told, err := saveIn(db.store(t, db.port), records, size)
		if err == nil || err.Error() != "offset 94: version 2 is unknown" {
			t.Fatalf("parts of %d: %v", size, err)
		}
		checkTold(t, file, told)
		found := db.tables(t)
		for name, expected := range file.Tables {
			if len(expected) == 0 || !reflect.DeepEqual(found[name], expected) {
				t.Errorf("parts of %d: %s\n got %v\nwant %v", size, name, found[name], expected)
			}
		}
	}

	db.empty(t)
	s := db.store(t, db.port)
	s.sql.upsertEvent = without(t, s.sql.upsertEvent,
		"WHERE earthquakes.updated_at < excluded.updated_at")
	_, _ = saveIn(s, records, maxPart)
	if reflect.DeepEqual(db.tables(t)["earthquakes"], file.Tables["earthquakes"]) {
		t.Error("an old version replaces a new one, and nothing sees it")
	}
}

// without takes a piece out of a command.
func without(t *testing.T, sql, piece string) string {
	t.Helper()
	if strings.Count(sql, piece) != 1 {
		t.Fatalf("%q is not there once", piece)
	}
	return strings.Replace(sql, piece, "", 1)
}

// checkTold compares what was told of the parts with the file.
func checkTold(t *testing.T, file shared, told []Part) {
	t.Helper()
	total, refused, next := 0, []Refusal(nil), int64(0)
	for _, part := range told {
		total += part.Records
		refused = append(refused, part.Refused...)
		next = part.Next
	}
	var expected []Refusal
	for _, r := range file.Records[:next] {
		if r.Expected != "saved" {
			expected = append(expected, Refusal{Offset: r.Offset, Reason: event.Reason(r.Expected)})
		}
	}
	if int64(total) != next || !reflect.DeepEqual(refused, expected) {
		t.Errorf("told %d records up to %d, and refused %v", total, next, refused)
	}
}

// TestLargePart saves more than one part in one call, and never reads the whole table.
func TestLargePart(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	records := []Record{bad(0)}
	for offset := int64(1); offset < 2*maxPart; offset++ {
		records = append(records, quake(offset, 1, fmt.Sprint("e", offset)))
	}
	records = append(records, bad(2*maxPart))
	told, err := saveIn(db.store(t, db.port), records, len(records))
	must(t, err)
	if len(told) != 3 || told[0].Records != maxPart || told[2].Records != 1 {
		t.Errorf("told %v", told)
	}
	const counts = " FROM pg_stat_user_tables WHERE relname = 'earthquakes'"
	db.until(t, 2*maxPart-1, "SELECT n_tup_ins"+counts)
	if read := db.number(t, "SELECT seq_tup_read"+counts); read != 0 {
		t.Errorf("%d rows read with no index: each part would take longer than the last", read)
	}
	if events := db.number(t, "SELECT count(*) FROM earthquakes"); events != 2*maxPart-1 {
		t.Errorf("%d events", events)
	}
}

// model is the rule of the IDs with no SQL: sets of IDs that are the same earthquake.
type model struct {
	versions map[string]int64
	group    map[string]int
}

// read adds a message: its row, and one set with those of all its IDs that have a row.
func (m *model) read(set int, version int64, ids []string) {
	if old, there := m.versions[ids[0]]; !there || version > old {
		m.versions[ids[0]] = version
	}
	joined := map[int]bool{}
	if _, there := m.group[ids[0]]; !there {
		m.group[ids[0]] = set
	}
	for _, id := range ids {
		if old, there := m.group[id]; there {
			joined[old] = true
		}
	}
	for id, old := range m.group {
		if joined[old] {
			m.group[id] = set
		}
	}
}

// current gives, for each ID, the one of its set with the latest version, or the smallest in a tie.
func (m *model) current() map[string]string {
	best := map[int]string{}
	for id, set := range m.group {
		other, there := best[set]
		if !there || m.versions[id] > m.versions[other] ||
			m.versions[id] == m.versions[other] && id < other {
			best[set] = id
		}
	}
	current := map[string]string{}
	for id, set := range m.group {
		current[id] = best[set]
	}
	return current
}

// TestIDsFollowTheModel compares 150 random histories, after each message.
func TestIDsFollowTheModel(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	s := db.store(t, db.port)
	offset := int64(0)
	for history := range 150 {
		random := rand.New(rand.NewPCG(5, uint64(history)))
		m := model{versions: map[string]int64{}, group: map[string]int{}}
		prefix := fmt.Sprintf("%d/", history)
		for step := range 12 {
			var ids []string
			for _, i := range random.Perm(6)[:1+random.IntN(3)] {
				// Byte by byte, B is before a, and é is after everything.
				ids = append(ids, prefix+[]string{"a", "B", "c-1", "c1", "é", "_"}[i])
			}
			version := random.Int64N(6)
			_, err := saveIn(s, []Record{quake(offset, version, ids...)}, 1)
			must(t, err)
			offset++
			m.read(step, version, ids)
			found, expected := db.current(t, prefix), m.current()
			if !reflect.DeepEqual(found, expected) {
				t.Fatalf("history %d, step %d: %v, want %v", history, step, found, expected)
			}
		}
	}
}

// current gives, for each ID with a prefix, the one that is current by the table.
func (db *database) current(t *testing.T, prefix string) map[string]string {
	t.Helper()
	rows, err := db.admin.Query(context.Background(), `
SELECT event_id, coalesce(superseded_by, event_id) FROM earthquakes
WHERE starts_with(event_id, $1)`,
		prefix)
	must(t, err)
	found := map[string]string{}
	var id, current string
	_, err = pgx.ForEachRow(rows, []any{&id, &current}, func() error {
		found[id] = current
		return nil
	})
	must(t, err)
	return found
}
