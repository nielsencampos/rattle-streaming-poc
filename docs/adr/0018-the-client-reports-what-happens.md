# 18. The client reports what happens, and writes no log

**English** · [Português (Brasil)](0018-the-client-reports-what-happens.pt-BR.md) · [Español (Latinoamérica)](0018-the-client-reports-what-happens.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

The libraries write no log: decision 12 of the [plan](../plan-1.0.md). But a client that loses its connection and tries again for an hour, in silence, looks the same as one with nothing to do.

## Options

- **Give an event back and let the user call again.** Then the user writes the loop.
- **A queue of events** that the user reads. It needs a thread or a limit.
- **A second method of the trait**, that the client calls at each event.

## Decision

The trait of [decision 17](0017-the-function-says-how-far-it-saved.md) has a second method, which receives each event as a typed value: connected, connection lost and why, an error code of the broker and in which request, a quota and its `throttle_time_ms`, the function asked to try again, and stopping. Each new try has its own event, with its number and how long the client will wait before it, so no wait is silent.

The method gives nothing back, and its contract says that it does not change what is saved. The end of the client is what the call gives back, with the reason and the offset. It is also an event, since [decision 26](0026-the-loop-tries-again-tells-and-ends.md), which corrects this one.

## Consequences

- A log that fails cannot stop the client or lose a record.
- A method that never returns still stops everything, and no proof rules that out.
- The consumer of Phase 5 decides what becomes a log line. No event carries the content of a record.
