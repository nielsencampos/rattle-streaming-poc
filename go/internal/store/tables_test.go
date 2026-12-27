// Tests of the tables: the ones that the three consumers share, and the rule of the IDs.

package store

import (
	"context"
	"encoding/json"
	"fmt"
	"math/rand/v2"
	"os"
	"reflect"
	"regexp"
	"strings"
	"testing"

	"github.com/jackc/pgx/v5"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/event"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// row is a row of a table, as in the file.
type row = map[string]any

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
//
// Returns:
//
//	The rows of each table, by its name, in the form of the file.
func (db *database) tables(t *testing.T) map[string][]row {
	t.Helper()
	found := map[string][]row{}
	for name, question := range questions {
		rows, err := db.Admin.Query(context.Background(), question)
		servers.Must(t, err)
		read, err := pgx.CollectRows(rows, pgx.RowToMap)
		servers.Must(t, err)
		// Through JSON, so that the numbers have the same type as the ones of the file.
		text, err := json.Marshal(read)
		servers.Must(t, err)
		var same []row
		servers.Must(t, json.Unmarshal(text, &same))
		found[name] = same
	}
	return found
}

// saveIn saves the records in many calls.
//
// Args:
//
//	s: The Store, which has read the offset.
//	records: The records, in order.
//	size: How many go in each call.
//
// Returns:
//
//	What was told of each part, also if there is an error.
//
// Raises:
//
//	The first error of Save. Nothing is saved after it.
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
	file, came := servers.ReadShared(t)
	var records []Record
	for i, record := range came {
		records = append(records, Record{Offset: int64(i), Record: record})
	}
	db := newDatabase(t)
	for _, size := range []int{1, 7, maxPart} {
		db.Empty(t)
		told, err := saveIn(started(t, db.Port), records, size)
		if err == nil || err.Error() != "offset 96: version 2 is unknown" {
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

	db.Empty(t)
	s := started(t, db.Port)
	s.sql.upsertEvent = without(t, s.sql.upsertEvent,
		"WHERE earthquakes.updated_at < excluded.updated_at")
	_, _ = saveIn(s, records, maxPart)
	if reflect.DeepEqual(db.tables(t)["earthquakes"], file.Tables["earthquakes"]) {
		t.Error("an old version replaces a new one, and nothing sees it")
	}
}

// without takes a piece out of a command. The test stops if the piece is not there exactly once.
//
// Args:
//
//	sql: The command.
//	piece: The text to take out.
//
// Returns:
//
//	The command with no such piece.
func without(t *testing.T, sql, piece string) string {
	t.Helper()
	if strings.Count(sql, piece) != 1 {
		t.Fatalf("%q is not there once", piece)
	}
	return strings.Replace(sql, piece, "", 1)
}

// checkTold compares what was told of the parts with the file.
//
// Args:
//
//	file: What is expected of each record.
//	told: The parts, in order. There is at least one.
func checkTold(t *testing.T, file servers.Shared, told []Part) {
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

// TestSameRuleAsRattle compares the rule of the IDs with the text of the consumer in Rattle, but
// for the spaces and the types: the three consumers use the same one (ADR 58).
func TestSameRuleAsRattle(t *testing.T) {
	t.Parallel()
	source, err := os.ReadFile(servers.Root("rattle/consumer/src/statements.rt"))
	servers.Must(t, err)
	text := regexp.MustCompile(`(?s)const IDS_SQL: &\[u8\] = b"(.*?[^\\])";`)
	found := text.FindSubmatch(source)
	if found == nil {
		t.Fatal("the text is not there")
	}
	bare := func(sql string) string {
		return strings.ReplaceAll(strings.Join(strings.Fields(sql), ""), "::text[]", "")
	}
	rattle := strings.NewReplacer("\\\n", "", `\"`, `"`).Replace(string(found[1]))
	if bare(rattle) != bare(ourCommands.linkIDs) {
		t.Errorf("in Rattle:\n%s\nin Go:\n%s", rattle, ourCommands.linkIDs)
	}
}

// TestLargePart saves more than one part in one call, from four starts, since the plans are made
// then, and kept: a new table, an empty one after VACUUM, and two small ones after ANALYZE. The
// rows that PostgreSQL reads for each event may not grow with the table, by an index or by none
// (ADR 51).
func TestLargePart(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	// Its own cleaning would make new plans in the middle.
	db.Exec(t, "ALTER TABLE earthquakes SET (autovacuum_enabled = off)")
	for _, start := range []struct {
		rows    int64
		prepare string
		// known is how many rows PostgreSQL thinks that there are: -1 if it never looked.
		known int64
	}{
		{0, "SELECT 1", -1},
		{0, "VACUUM earthquakes", 0},
		// Each one sees a defect that the other does not: with 1 row, the whole index of the key is
		// read by the text that the consumer in Python had, and with 6, the one of the pointers by
		// AND superseded_by IS NOT NULL.
		{1, "ANALYZE earthquakes", 1},
		{6, "ANALYZE earthquakes", 6},
	} {
		db.Empty(t)
		small := []Record{bad(0)}
		for offset := int64(1); offset <= start.rows; offset++ {
			small = append(small, renamed(offset))
		}
		_, err := saveIn(started(t, db.Port), small, len(small))
		servers.Must(t, err)
		db.Exec(t, start.prepare)
		db.Exec(t, "SELECT pg_stat_reset()")
		known := db.Number(t, "SELECT reltuples::bigint FROM pg_class "+
			"WHERE relname = 'earthquakes'")
		if known != start.known {
			t.Fatalf("after %q, PostgreSQL knows of %d rows", start.prepare, known)
		}
		db.wantLargePart(t, start.rows)
	}
}

// wantLargePart saves two whole parts and one refusal after the first rows, by a new connection.
//
// Args:
//
//	first: The offset of the last record that is already saved.
func (db *database) wantLargePart(t *testing.T, first int64) {
	t.Helper()
	var records []Record
	for offset := first + 1; offset <= first+2*maxPart; offset++ {
		records = append(records, renamed(offset))
	}
	records = append(records, bad(first+2*maxPart+1))
	s := started(t, db.Port)
	told, err := saveIn(s, records, len(records))
	servers.Must(t, err)
	if len(told) != 3 || told[0].Records != maxPart || told[2].Records != 1 {
		t.Errorf("told %v", told)
	}
	s.Close() // PostgreSQL then gives its counts
	db.wantFewRowsRead(t, 2*maxPart)
}

// renamed makes an event for each odd offset, and a new ID of the same event for the next one. So
// half of the rows point to another, and the index of the pointers grows too.
//
// Args:
//
//	offset: Its place in the log.
//
// Returns:
//
//	The record.
func renamed(offset int64) Record {
	if offset%2 == 1 {
		return quake(offset, 1, fmt.Sprint("old", offset))
	}
	return quake(offset, 2, fmt.Sprint("new", offset), fmt.Sprint("old", offset-1))
}

// wantFewRowsRead checks the counts of PostgreSQL, which started at 0. The rule of the IDs finds
// the few rows of each group, by their key and by the pointers.
//
// Args:
//
//	events: How many new events were saved.
func (db *database) wantFewRowsRead(t *testing.T, events int64) {
	t.Helper()
	const table = " FROM pg_stat_user_tables WHERE relname = 'earthquakes'"
	const index = "SELECT idx_tup_read FROM pg_stat_user_indexes WHERE indexrelname = "
	db.Until(t, events, "SELECT n_tup_ins"+table)
	none := db.Number(t, "SELECT seq_tup_read"+table)
	pointers := db.Number(t, index+"'earthquakes_superseded_by_idx'")
	keys := db.Number(t, index+"'earthquakes_pkey'")
	if none != 0 || pointers > 5*events || keys > 5*events {
		t.Errorf("%d events read %d rows with no index, %d by the pointers and %d by the key",
			events, none, pointers, keys)
	}
}

// model is the rule of the IDs with no SQL: sets of IDs that are the same earthquake.
type model struct {
	versions map[string]int64
	group    map[string]int
}

// read adds a message: its row, and one set with those of all its IDs that have a row.
//
// Args:
//
//	set: The number of the new set, which no other message has.
//	version: The one of the message.
//	ids: The ID of the event, and then its other IDs.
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

// current finds which ID is the current one of each set: the one with the latest version, or the
// smallest in a tie.
//
// Returns:
//
//	The current ID, for each ID that has a row.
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
	s := started(t, db.Port)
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
			servers.Must(t, err)
			offset++
			m.read(step, version, ids)
			found, expected := db.current(t, prefix), m.current()
			if !reflect.DeepEqual(found, expected) {
				t.Fatalf("history %d, step %d: %v, want %v", history, step, found, expected)
			}
		}
	}
}

// current asks the table which ID is the current one of each event.
//
// Args:
//
//	prefix: The start of the IDs to look at.
//
// Returns:
//
//	The current ID, for each ID with that prefix.
func (db *database) current(t *testing.T, prefix string) map[string]string {
	t.Helper()
	rows, err := db.Admin.Query(context.Background(), `
SELECT event_id, coalesce(superseded_by, event_id) FROM earthquakes
WHERE starts_with(event_id, $1)`,
		prefix)
	servers.Must(t, err)
	found := map[string]string{}
	var id, current string
	_, err = pgx.ForEachRow(rows, []any{&id, &current}, func() error {
		found[id] = current
		return nil
	})
	servers.Must(t, err)
	return found
}
