// Consume is the consumer in Go. docs/consumer.md has its settings and what it writes.
package main

import (
	"context"
	"os"
	"os/signal"
	"strings"
	"syscall"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/consumer"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/kafka"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
)

// main hears the signals before anything else, and leaves with the code of the consumer.
func main() {
	ctx, _ := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	forgetPostgres()
	program := consumer.Consumer{
		Getenv: os.Getenv,
		Log:    logline.NewLog(logline.NewHandler(logline.WriteStderr)),
		Limits: kafka.DefaultLimits,
	}
	os.Exit(program.Run(ctx))
}

// forgetPostgres takes out the variables of PostgreSQL itself, such as PGSERVICE and PGOPTIONS:
// pgx would read them, and only the settings of docs/consumer.md may change the connection.
func forgetPostgres() {
	for _, variable := range os.Environ() {
		if name, _, _ := strings.Cut(variable, "="); strings.HasPrefix(name, "PG") {
			_ = os.Unsetenv(name)
		}
	}
}
