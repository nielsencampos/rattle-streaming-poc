// The connection to PostgreSQL, which stays open, and the only repetition of a question (ADR 66).

package mcpserver

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5/pgconn"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/store"
)

const (
	openLimit    = 5 * time.Second
	answerLimit  = 10 * time.Second
	goodbyeLimit = time.Second

	noAnswer = "the database did not answer: try again in a moment"
	tooLong  = "the question took more than 5 seconds: ask for less, such as a shorter period"
	anError  = "the database gave an error: the log of the server says which one"
)

// failure says that there is no answer.
type failure struct {
	// why is for the log, and sentence for the assistant.
	why      *store.Error
	sentence string
	// fell: the connection is gone, so another one may answer.
	fell bool
}

// Error gives the text for the log.
//
// Returns:
//
//	The code and the words of PostgreSQL.
func (f *failure) Error() string { return f.why.Error() }

// explain says what an error means for the assistant.
//
// Args:
//
//	err: What pgconn gave, which is not nil.
//
// Returns:
//
//	The failure.
func explain(err error) *failure {
	why := store.Explain(err)
	// PostgreSQL ends the connection after a FATAL. With no code, the connection broke.
	refused, ok := errors.AsType[*pgconn.PgError](err)
	fell := why.Passes && (!ok || refused.SeverityUnlocalized != "ERROR")
	switch {
	case why.Code == "57014":
		return &failure{why, tooLong, fell}
	case why.Passes:
		return &failure{why, noAnswer, fell}
	default:
		return &failure{why, anError, fell}
	}
}

// database keeps the connection of tremor_mcp, and asks one question at a time.
type database struct {
	config *pgconn.Config
	log    *logline.Log
	open   time.Duration
	answer time.Duration
	// turn has room for one: who puts something in it may use conn.
	turn chan struct{}
	conn *pgconn.PgConn
}

// newDatabase prepares it. Nothing is opened before the first question.
//
// Args:
//
//	port: The one of PostgreSQL, at 127.0.0.1.
//	password: The one of tremor_mcp.
//	log: Where a repetition is told.
//
// Returns:
//
//	The database.
//
// Raises:
//
//	An error if pgx refuses the settings.
//
// Up to who calls:
//
//	To take the variables of PostgreSQL itself out of the environment: pgx reads them.
func newDatabase(port uint16, password string, log *logline.Log) (*database, error) {
	config, err := pgconn.ParseConfig("host=127.0.0.1 user=tremor_mcp dbname=tremor " +
		"sslmode=disable require_auth=scram-sha-256")
	if err != nil {
		return nil, fmt.Errorf("the settings of PostgreSQL: %w", err)
	}
	config.Port, config.Password = port, password
	return &database{config: config, log: log, open: openLimit, answer: answerLimit,
		turn: make(chan struct{}, 1)}, nil
}

// ask asks, and if the connection falls, asks once more in a new one.
//
// Args:
//
//	ctx: It is cancelled when nobody waits for the answer any more.
//	asked: The question.
//
// Returns:
//
//	The text that PostgreSQL wrote, or nil if it has no row.
//
// Raises:
//
//	failure: If there is no answer.
//	The error of the context, if it was cancelled.
func (d *database) ask(ctx context.Context, asked question) ([]byte, error) {
	select {
	case d.turn <- struct{}{}:
		defer func() { <-d.turn }()
	case <-ctx.Done():
		return nil, ctx.Err()
	}
	if d.conn == nil {
		if err := d.connect(ctx); err != nil {
			return nil, err
		}
	}
	text, err := d.once(ctx, asked)
	if lost, ok := errors.AsType[*failure](err); !ok || !lost.fell {
		return text, err
	}
	d.log.Warning("connection lost: asking again")
	if err := d.connect(ctx); err != nil {
		return nil, err
	}
	return d.once(ctx, asked)
}

// connect opens a connection. Nobody tries again if it does not open.
//
// Args:
//
//	ctx: As in ask.
//
// Raises:
//
//	What failed gives.
func (d *database) connect(ctx context.Context) error {
	limited, cancel := context.WithTimeout(ctx, d.open)
	defer cancel()
	conn, err := pgconn.ConnectConfig(limited, d.config)
	if err != nil {
		return failed(ctx, err)
	}
	d.conn = conn
	return nil
}

// once asks once, with the connection that is open. If it is gone after that, it is closed.
//
// Args:
//
//	ctx: As in ask.
//	asked: The question.
//
// Returns:
//
//	As in ask.
//
// Raises:
//
//	What failed gives.
func (d *database) once(ctx context.Context, asked question) ([]byte, error) {
	limited, cancel := context.WithTimeout(ctx, d.answer)
	defer cancel()
	sql, err := contract.ReadFile("contract/queries/" + asked.query + ".sql")
	if err != nil {
		return nil, err
	}
	// The types of the values come from the query, which says each one.
	result := d.conn.ExecParams(limited, string(sql), asked.values, nil, nil, nil).Read()
	if result.Err != nil {
		if d.conn.IsClosed() || limited.Err() != nil {
			d.close()
		}
		return nil, failed(ctx, result.Err)
	}
	if len(result.Rows) == 0 {
		return nil, nil
	}
	return result.Rows[0][0], nil
}

// close says goodbye to PostgreSQL, if there is a connection.
func (d *database) close() {
	if d.conn == nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), goodbyeLimit)
	defer cancel()
	// Whatever it answers, the connection is over, and the server only read.
	_ = d.conn.Close(ctx)
	d.conn = nil
}

// failed explains an error of a call.
//
// Args:
//
//	ctx: The one of who asks, without our limits.
//	err: What the call gave.
//
// Returns:
//
//	The error of the context if it was cancelled, and a failure if not.
func failed(ctx context.Context, err error) error {
	if ctx.Err() != nil {
		return ctx.Err()
	}
	return explain(err)
}
