// Tests of the login, and of what each error means.

package store

import (
	"context"
	"errors"
	"fmt"
	"net"
	"os"
	"strings"
	"syscall"
	"testing"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgproto3"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/servers"
)

// TestWrongPassword stops with the code of PostgreSQL, after one try in its log.
func TestWrongPassword(t *testing.T) {
	t.Parallel()
	db := newDatabase(t)
	_, err := newStore(t, db.Port, "wrong").Start(context.Background())
	problem, ok := errors.AsType[*Error](err)
	if !ok || problem.Code != "28P01" || problem.Passes {
		t.Fatalf("%v", err)
	}
	if strings.Contains(err.Error(), "wrong") {
		t.Errorf("the password is in %q", err)
	}
	log := db.Log(t)
	if tries := strings.Count(log, "password authentication failed"); tries != 1 {
		t.Errorf("%d tries in the log of PostgreSQL", tries)
	}
}

// TestFalseServer tries servers that do not prove that they know the password (ADR 36).
func TestFalseServer(t *testing.T) {
	t.Parallel()
	enters := []pgproto3.BackendMessage{&pgproto3.AuthenticationOk{},
		&pgproto3.ReadyForQuery{TxStatus: 'I'}}
	asks := &pgproto3.AuthenticationSASL{AuthMechanisms: []string{"SCRAM-SHA-256"}}
	kinds := map[string][]pgproto3.BackendMessage{
		"asks for nothing":          enters,
		"wants the password itself": {&pgproto3.AuthenticationCleartextPassword{}},
		"leaves the signature out":  append([]pgproto3.BackendMessage{asks}, enters...),
	}
	for name, answers := range kinds {
		port := servers.Serve(t, func(client net.Conn) {
			defer client.Close()
			server := pgproto3.NewBackend(client, client)
			if _, err := server.ReceiveStartupMessage(); err != nil {
				return
			}
			for _, answer := range answers {
				server.Send(answer)
			}
			_ = server.Flush()
			_, _ = server.Receive()
		})
		_, err := newStore(t, port, servers.ConsumerPassword).Start(context.Background())
		problem, ok := errors.AsType[*Error](err)
		if !ok || problem.Passes || problem.Code != "connection" {
			t.Errorf("a server that %s: %v", name, err)
		}
	}
}

// TestSignalWhileOpening cancels with a server that never answers.
func TestSignalWhileOpening(t *testing.T) {
	t.Parallel()
	arrived := make(chan struct{})
	port := servers.Serve(t, func(client net.Conn) {
		close(arrived)
		t.Cleanup(func() { client.Close() })
	})
	s := newStore(t, port, servers.ConsumerPassword)
	wantStopsAtOnce(t, "opening", func(ctx context.Context) error {
		_, err := s.Start(ctx)
		return err
	}, func() { <-arrived })
}

// TestWhichErrorsPass goes over the lists of the ADRs 24, 25 and 30, and what is near them.
func TestWhichErrorsPass(t *testing.T) {
	t.Parallel()
	code := func(code string) error { return &pgconn.PgError{Code: code, Detail: "the whole row"} }
	for _, c := range []struct {
		err    error
		passes bool
	}{
		{code("57P01"), true}, {code("57P02"), true}, {code("57P03"), true}, {code("53100"), true},
		{code("53300"), true}, {code("40P01"), true}, {code("55P03"), true}, {code("57014"), true},
		{code("25P03"), true}, {code("28P01"), false}, {code("23505"), false},
		{code("42P01"), false}, {code("57P04"), false}, {code("25P02"), false},
		{code("15300"), false},
		{syscall.ECONNREFUSED, true}, {syscall.ECONNRESET, true}, {syscall.EPIPE, true},
		{syscall.ENFILE, true}, {syscall.EMFILE, false}, {syscall.EINVAL, false},
		{context.DeadlineExceeded, true}, {os.ErrDeadlineExceeded, true},
		{net.ErrClosed, true}, {errors.New("else"), false},
	} {
		problem := explain(fmt.Errorf("around: %w", c.err))
		if problem.Passes != c.passes || strings.Contains(problem.Error(), "whole row") {
			t.Errorf("%v: %+v", c.err, problem)
		}
	}
}

// TestMaybeSaved has the answers to COMMIT of ADR 34.
func TestMaybeSaved(t *testing.T) {
	t.Parallel()
	for _, c := range []struct {
		err   error
		maybe bool
	}{
		{&pgconn.PgError{SeverityUnlocalized: "ERROR"}, false},
		{&pgconn.PgError{SeverityUnlocalized: "FATAL"}, true},
		{&pgconn.PgError{SeverityUnlocalized: "PANIC"}, true},
		{pgx.ErrTxCommitRollback, false},
		{syscall.ECONNRESET, true},
	} {
		if maybeSaved(c.err) != c.maybe {
			t.Errorf("%v: %v", c.err, !c.maybe)
		}
	}
}
