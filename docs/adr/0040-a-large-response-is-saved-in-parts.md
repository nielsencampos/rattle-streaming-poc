# 40. A large response is saved in parts

**English** · [Português (Brasil)](0040-a-large-response-is-saved-in-parts.pt-BR.md) · [Español (Latinoamérica)](0040-a-large-response-is-saved-in-parts.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

`save` does not hear signals, so its time limit has to be below the 10 seconds of `docker stop` ([decision 35](0035-a-signal-does-not-stop-a-save.md)). A response of Kafka may have 4 MiB ([decision 19](0019-checkpoints-that-kafka-waits-for.md)), which is about 30,000 events, by our estimate.

On a container with 4 cores, a client in Python saved events in a real PostgreSQL 19, with three commands for each and one transaction. It ran once:

| Events | Time |
|---|---|
| 250 | 0.11 s |
| 2,500 | 0.86 s |
| 10,000 | 10.02 s |

A part of it was a missing index ([decision 43](0043-an-old-id-points-to-the-current-one.md)). But any limit of time has a batch that does not fit in it. That batch would run out of time, be tried again whole, and never be saved.

## Options

- **Ask Kafka for less.** Simple, but a first batch that is larger comes whole all the same.
- **A longer limit**, and a longer time for `docker stop`. It only moves the problem.
- **Save the response in parts.**

## Decision

The function saves the records in order, in transactions of at most 1,000 records. Each one has its events, its refusals and the offset after them, and asks for the offset that the one before left.

Between two parts, the function looks at the signal, with no wait. If one came, it answers `TryAgain`, with `saved_to` at the first record that is not saved, and the client leaves at once ([decision 26](0026-the-loop-tries-again-tells-and-ends.md)). It gives the same answer if a part fails with an error that passes, so what was saved is not done again.

Each `save` has a limit of 8 seconds. With the second of the goodbye, that is still below 10.

## Consequences

- With the index, 1,000 events took from 0.21 to 0.26 s in the same container. The program in Rattle was measured later, in the [journal of Phase 5](../journal/phase-5.md).
- A response is no longer all or nothing. Each part is, and that is what [decision 5](0005-the-offset-lives-with-the-data.md) asks for.
- More transactions cost more writes to the disk. With about 250 events a day, that changes nothing. The comparison of Phase 7 uses the same limit of 1,000 records for a part in the three consumers.
- To be proved: that every record of a part is in its commands, saved or refused, and that the last command is the offset, with exactly 1 row.
- [Decision 59](0059-the-eight-seconds-are-of-the-whole-try.md) corrects the limit: the 8 seconds are of the whole try, with the new connection and the reading of the offset, and not only of `save`.
