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

// NewPostgres starts it, and creates the tables with the migrations.
func NewPostgres(t *testing.T) *Postgres {
	t.Helper()
	p := &Postgres{container: start(t, "postgres", 5432)}
	p.Reach(t, p.published(t))
	Run(t, Root("python"), environment(p.Port), "uv", "run", "--locked",
		"alembic", "upgrade", "head")
	return p
}

// Reach opens the connection of the superuser on a port.
func (p *Postgres) Reach(t *testing.T, port uint16) {
	t.Helper()
	p.Port = port
	p.Admin = p.Connect(t)
	// So that the test itself never waits for a standby server.
	p.Exec(t, "SET synchronous_commit = off")
}

// Connect opens one more connection of the superuser.
func (p *Postgres) Connect(t *testing.T) *pgx.Conn {
	t.Helper()
	conn, err := pgx.Connect(context.Background(), fmt.Sprintf("host=127.0.0.1 port=%d "+
		"user=postgres dbname=tremor password=example-admin-password sslmode=disable", p.Port))
	Must(t, err)
	t.Cleanup(func() { _ = conn.Close(context.Background()) })
	return conn
}

// Exec runs a command as the superuser.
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

// Number gives the result of a question whose answer is one number.
func (p *Postgres) Number(t *testing.T, sql string) int64 {
	t.Helper()
	var number int64
	Must(t, p.Admin.QueryRow(context.Background(), sql).Scan(&number))
	return number
}

// Until waits for a question to give at least a number.
func (p *Postgres) Until(t *testing.T, least int64, sql string) {
	t.Helper()
	Eventually(t, fmt.Sprintf("%d of %s", least, sql), func() bool {
		return p.Number(t, sql) >= least
	})
}

// Lock holds a table until the function that it gives is called. It has a connection of its own:
// inside a transaction, pg_stat_activity never changes.
func (p *Postgres) Lock(t *testing.T, table string) func() {
	t.Helper()
	tx, err := p.Connect(t).Begin(context.Background())
	Must(t, err)
	_, err = tx.Exec(context.Background(), "LOCK TABLE "+pgx.Identifier{table}.Sanitize())
	Must(t, err)
	return func() { Must(t, tx.Commit(context.Background())) }
}
