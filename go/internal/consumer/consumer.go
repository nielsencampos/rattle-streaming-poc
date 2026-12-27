// Package consumer is the program: it reads the topic, saves each part, and tells what happens in
// the sentences of docs/consumer.md.
package consumer

import (
	"context"
	"errors"
	"fmt"
	"path/filepath"
	"runtime"
	"strings"
	"time"

	"github.com/nielsencampos/rattle-streaming-poc/go/internal/kafka"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/logline"
	"github.com/nielsencampos/rattle-streaming-poc/go/internal/store"
)

const (
	// The wait before PostgreSQL is tried again (ADR 17).
	firstWait   = time.Second
	longestWait = 30 * time.Second

	// The codes of the program: Docker starts it again only after the second one (ADR 44).
	chosen = 0
	broken = 1
)

// Consumer has what the program gets from outside.
type Consumer struct {
	Getenv func(string) string
	Log    *logline.Log
	Limits kafka.Limits
}

// Run works until the signal comes, or until something stops it.
//
// Args:
//
//	ctx: The signal: it is cancelled when one comes.
//
// Returns:
//
//	The exit code (ADR 44): 1 after a panic of this goroutine, or if the client of Kafka
//	    brings nothing, and 0 for everything else.
//
// Signals:
//
//	A part that is being saved ends or fails first (ADR 35), and is not tried again.
func (c *Consumer) Run(ctx context.Context) (code int) {
	defer func() {
		if value := recover(); value != nil {
			// Only the type and the place: the value may have a part of a message.
			c.Log.Error("broke: %T at %s", value, panicPlace())
			code = broken
		}
	}()
	err := c.work(ctx)
	if ctx.Err() != nil && errors.Is(err, ctx.Err()) {
		c.Log.Info("stopped: a signal asked for it")
		return chosen
	}
	if mute, ok := errors.AsType[*kafka.MuteError](err); ok {
		c.Log.Error("broke: %v", mute)
		return broken
	}
	c.Log.Error("stopped: %v", err)
	return chosen
}

// panicPlace looks for the place of the panic that is being recovered.
//
// Returns:
//
//	The file and the line, or "an unknown place" if it is not in the calls.
func panicPlace() string {
	callers := make([]uintptr, 32)
	frames := runtime.CallersFrames(callers[:runtime.Callers(1, callers)])
	for panicked := false; ; {
		frame, more := frames.Next()
		inRuntime := strings.HasPrefix(frame.Function, "runtime.")
		if panicked && !inRuntime {
			return fmt.Sprintf("%s:%d", filepath.Base(frame.File), frame.Line)
		}
		panicked = panicked || inRuntime
		if !more {
			return "an unknown place"
		}
	}
}

// work reads and saves without end.
//
// Args:
//
//	ctx: The signal.
//
// Raises:
//
//	What stopped it. It never ends with no error.
func (c *Consumer) work(ctx context.Context) error {
	set, err := readSettings(c.Getenv)
	if err != nil {
		return err
	}
	saved, err := store.New(set.postgresPort, set.password, set.topic)
	if err != nil {
		return err
	}
	defer saved.Close()
	position, err := c.start(ctx, saved, set.topic)
	if err != nil {
		return err
	}
	warn := func(text string) { c.Log.Warning("%s", text) }
	reader, err := kafka.New(set.kafkaPort, set.topic, position, c.Limits, warn)
	if err != nil {
		return err
	}
	defer reader.Close()
	for {
		records, err := reader.Read(ctx)
		if err != nil {
			return err
		}
		if err := c.save(ctx, saved, records); err != nil {
			return err
		}
	}
}

// start reads where the consumer stopped, and tells it. It tries again after each error that
// passes.
//
// Args:
//
//	ctx: The signal.
//	saved: The Store, which nobody used yet.
//	topic: Only for the log.
//
// Returns:
//
//	The position, or nil if nothing was ever saved.
//
// Raises:
//
//	An error that does not pass, or the one of the context after the signal.
func (c *Consumer) start(ctx context.Context, saved *store.Store,
	topic string) (*store.Position, error) {
	for wait := firstWait; ; wait = longer(wait) {
		position, err := saved.Start(ctx)
		if err == nil && position == nil {
			c.Log.Info("started: topic %s, from the start", topic)
			return nil, nil
		}
		if err == nil {
			c.Log.Info("started: topic %s, from offset %d", topic, position.Next)
			return position, nil
		}
		if err := c.pause(ctx, wait, err); err != nil {
			return nil, err
		}
	}
}

// save saves all the records, and tries again after each error that passes. The wait starts again
// after each part that is saved.
//
// Args:
//
//	ctx: The signal.
//	saved: The Store, which has read the offset.
//	records: What Kafka brought, in order.
//
// Raises:
//
//	An error that does not pass, or the one of the context after the signal.
func (c *Consumer) save(ctx context.Context, saved *store.Store, records []store.Record) error {
	wait := firstWait
	tell := func(part store.Part) {
		wait = firstWait
		c.tell(part)
	}
	for {
		left, err := saved.Save(ctx, records, tell)
		if err == nil {
			return nil
		}
		if err := c.pause(ctx, wait, err); err != nil {
			return err
		}
		records, wait = left, longer(wait)
	}
}

// tell writes the lines of a part that is saved: one for each refusal, and then the one of the
// part.
//
// Args:
//
//	part: What the Store told.
func (c *Consumer) tell(part store.Part) {
	for _, refusal := range part.Refused {
		c.Log.Warning("refused: offset %d, %s", refusal.Offset, refusal.Reason)
	}
	c.Log.Info("batch saved: %d records, next offset %d, %d ms",
		part.Records, part.Next, part.Took.Milliseconds())
}

// pause waits after an error that passes, and the log says so.
//
// Args:
//
//	ctx: The signal, which ends the wait.
//	wait: How long, in whole seconds.
//	err: What went wrong.
//
// Raises:
//
//	The same error, at once, if it does not pass.
//	The error of the context, if the signal came before the wait or during it. If it came
//	    before, no line says that there will be another try (ADR 61).
func (c *Consumer) pause(ctx context.Context, wait time.Duration, err error) error {
	problem, ok := errors.AsType[*store.Error](err)
	if !ok || !problem.Passes {
		return err
	}
	if ctx.Err() != nil {
		return ctx.Err()
	}
	c.Log.Warning("trying again in %d s: %v", int(wait.Seconds()), problem)
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-time.After(wait):
		return nil
	}
}

// longer gives the next wait.
//
// Args:
//
//	wait: The one before it.
//
// Returns:
//
//	Twice as long, up to 30 seconds.
func longer(wait time.Duration) time.Duration {
	return min(2*wait, longestWait)
}
