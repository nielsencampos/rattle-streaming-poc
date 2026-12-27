// A PostgreSQL of one test, with the real tables.

package servers

import (
	"context"
	"fmt"
	"testing"

	"github.com/jackc/pgx/v5"
)

// Postgres has a connection of the superuser, to look at the tables. After it starts again, Reach
// opens a new one.
type Postgres struct {
	*container
	Port  uint16
	Admin *pgx.Conn
}

// NewPostgres starts a PostgreSQL, and creates the tables with the migrations.
//
// Returns:
//
//	The PostgreSQL, with a connection of the superuser.
func NewPostgres(t *testing.T) *Postgres {
	t.Helper()
	p := &Postgres{container: start(t, "postgres", 5432)}
	p.Reach(t, p.published(t))
	Run(t, Root("python"), environment(p.Port), "uv", "run", "--locked",
		"alembic", "upgrade", "head")
	return p
}

// Reach opens the connection of the superuser on a port, also after PostgreSQL starts again.
//
// Args:
//
//	port: The port of PostgreSQL from now on.
func (p *Postgres) Reach(t *testing.T, port uint16) {
	t.Helper()
	p.Port = port
	p.Admin = p.Connect(t)
	// So that the test itself never waits for a standby server.
	p.Exec(t, "SET synchronous_commit = off")
}

// Connect opens one more connection of the superuser, which is closed when the test ends.
//
// Returns:
//
//	The connection.
func (p *Postgres) Connect(t *testing.T) *pgx.Conn {
	t.Helper()
	conn, err := pgx.Connect(context.Background(), fmt.Sprintf("host=127.0.0.1 port=%d "+
		"user=postgres dbname=tremor password=example-admin-password sslmode=disable", p.Port))
	Must(t, err)
	t.Cleanup(func() { _ = conn.Close(context.Background()) })
	return conn
}

// Exec runs a command as the superuser, and stops the test if it fails.
//
// Args:
//
//	sql: The command, with $1 and so on for the values.
//	arguments: The values.
func (p *Postgres) Exec(t *testing.T, sql string, arguments ...any) {
	t.Helper()
	_, err := p.Admin.Exec(context.Background(), sql, arguments...)
	Must(t, err)
}

// Empty takes every row out of the tables.
func (p *Postgres) Empty(t *testing.T) {
	t.Helper()
	p.Exec(t, "TRUNCATE earthquakes, earthquake_revisions, rejected_events, consumer_offsets")
}

// Number asks a question whose answer is one number.
//
// Args:
//
//	sql: The question. It gives one row with one column.
//
// Returns:
//
//	The number.
func (p *Postgres) Number(t *testing.T, sql string) int64 {
	t.Helper()
	var number int64
	Must(t, p.Admin.QueryRow(context.Background(), sql).Scan(&number))
	return number
}

// Until waits for a number to be large enough, and stops the test if it takes too long.
//
// Args:
//
//	least: The smallest number that is enough.
//	sql: The question that gives the number, asked again each time.
func (p *Postgres) Until(t *testing.T, least int64, sql string) {
	t.Helper()
	Eventually(t, fmt.Sprintf("%d of %s", least, sql), func() bool {
		return p.Number(t, sql) >= least
	})
}

// Lock holds a table, so that whoever needs it waits. It has a connection of its own: inside a
// transaction, pg_stat_activity never changes.
//
// Args:
//
//	table: The name of the table.
//
// Returns:
//
//	What lets the table go. It is called once.
func (p *Postgres) Lock(t *testing.T, table string) func() {
	t.Helper()
	tx, err := p.Connect(t).Begin(context.Background())
	Must(t, err)
	_, err = tx.Exec(context.Background(), "LOCK TABLE "+pgx.Identifier{table}.Sanitize())
	Must(t, err)
	return func() { Must(t, tx.Commit(context.Background())) }
}
