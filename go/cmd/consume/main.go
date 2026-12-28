// Consume is the consumer in Go. docs/consumer.md has its settings and what it writes.
package main

import (
	"context"
	"os"
	"os/signal"
	"syscall"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/consumer"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/env"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/kafka"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
)

// main hears the signals before anything else, and leaves with the code of the consumer.
func main() {
	ctx, _ := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	env.ForgetPostgres()
	program := consumer.Consumer{
		Getenv: os.Getenv,
		Log:    logline.NewLog(logline.NewHandler(logline.WriteStderr)),
		Limits: kafka.DefaultLimits,
	}
	os.Exit(program.Run(ctx))
}
