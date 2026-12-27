// What an error of PostgreSQL means: whether it passes by itself, and whether a transaction may
// have been saved in spite of it.

package store

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"slices"
	"strings"
	"syscall"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
)

// Error is a problem with PostgreSQL. If it Passes, Save can be called again after a wait, and if
// not, the consumer stops.
type Error struct {
	// Code is the SQLSTATE, or "connection" if PostgreSQL gave none.
	Code string
	// Why is only the main message: the detail of PostgreSQL has the whole row.
	Why    string
	Passes bool
}

// Error gives the sentence of docs/consumer.md.
//
// Returns:
//
//	The sentence, with the code and the words.
func (e *Error) Error() string {
	return fmt.Sprintf("PostgreSQL %s: %s", e.Code, e.Why)
}

// passingClasses and passingCodes are the list of ADR 30.
var (
	passingClasses = []string{"53", "40"}
	passingCodes   = []string{"57P01", "57P02", "57P03", "55P03", "57014", "25P03"}
)

// lostConnection has the errors of Linux that mean a connection that was lost (ADRs 24 and 25).
var lostConnection = []syscall.Errno{
	syscall.ENOMEM, syscall.ENFILE, syscall.EPIPE, syscall.EADDRNOTAVAIL, syscall.ENETDOWN,
	syscall.ENETUNREACH, syscall.ENETRESET, syscall.ECONNABORTED, syscall.ECONNRESET,
	syscall.ENOBUFS, syscall.ETIMEDOUT, syscall.ECONNREFUSED, syscall.EHOSTDOWN,
	syscall.EHOSTUNREACH,
}

// explain turns an error of pgx into ours.
//
// Args:
//
//	err: The error, which is not nil.
//
// Returns:
//
//	An Error with the code and the main message of PostgreSQL. If PostgreSQL gave none, it
//	    has "connection" and the words of pgx.
func explain(err error) *Error {
	if refused, ok := errors.AsType[*pgconn.PgError](err); ok {
		passes := slices.Contains(passingCodes, refused.Code) ||
			slices.ContainsFunc(passingClasses, func(class string) bool {
				return strings.HasPrefix(refused.Code, class)
			})
		return &Error{Code: refused.Code, Why: refused.Message, Passes: passes}
	}
	return &Error{Code: "connection", Why: err.Error(), Passes: IsLost(err)}
}

// IsLost says whether an error is of a connection that was lost.
//
// Args:
//
//	err: An error with no code of a server.
//
// Returns:
//
//	True if the connection broke, never opened or ran out of time. False for any other, such
//	    as a server that does not sign (ADR 36): it does not pass.
func IsLost(err error) bool {
	if number, ok := errors.AsType[syscall.Errno](err); ok {
		return slices.Contains(lostConnection, number)
	}
	return slices.ContainsFunc(
		[]error{context.DeadlineExceeded, os.ErrDeadlineExceeded, io.EOF, io.ErrUnexpectedEOF,
			net.ErrClosed},
		func(lost error) bool { return errors.Is(err, lost) })
}

// maybeSaved says whether the transaction may be there after an error of COMMIT.
//
// Args:
//
//	err: That error.
//
// Returns:
//
//	False only after an answer of a PostgreSQL that still works, which says that it is not
//	    there (ADR 34).
func maybeSaved(err error) bool {
	if refused, ok := errors.AsType[*pgconn.PgError](err); ok {
		return refused.SeverityUnlocalized != "ERROR"
	}
	return !errors.Is(err, pgx.ErrTxCommitRollback)
}
