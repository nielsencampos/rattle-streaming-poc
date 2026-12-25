# 17. The function says how far it saved

**English** · [Português (Brasil)](0017-the-function-says-how-far-it-saved.pt-BR.md) · [Español (Latinoamérica)](0017-the-function-says-how-far-it-saved.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

Whoever uses the client hands over a function that saves records, and never writes the loop. The client may only move on after a yes. A yes or a no is not enough: a function may save the first records of a batch and then find one that must stop everything, such as a message of an unknown version. If it could only say "stop", the records before that one would be saved but not counted.

## Options

- **A closure that answers yes or no.** Simple, but it cannot say how far it got. Rattle also refuses to pass a function whose only contract is about IO.
- **A trait whose method answers how far it saved.** The trait can have a value that exists only in the proof: the position before which everything is saved.
- **Check the answer while running**, or **put its limits in the contract**, so that the proof refuses a wrong one.

## Decision

The user implements a trait. Its method receives the records of one response, the offset where they start and the next offset after them, and answers one of three:

- `Saved`: all of them, up to the next offset.
- `TryAgain { saved_to }`: everything before `saved_to` is saved. The client keeps the records in memory, waits 1 second, then twice as long each time, up to 30, and hands over what is left. The wait starts over when the function makes progress.
- `Stop { saved_to, reason }`: everything before `saved_to` is saved, and the client stops with that reason, whose type belongs to the user.

`saved_to` is the next offset to read. For a message that cannot be read, it is the offset of that message, so the next run stops at the same place.

The proof has three parts:

- **What the client proves at each call:** every record is in the range from the start to the next offset. Nothing that is saved comes after the start.
- **What its loop proves at each turn:** there is no record for the application between what is saved and the start. Without this, a prototype that skipped the records left by a `TryAgain` passed the proof ([journal](../journal/phase-3.md)). What it does not prove, that the responses are the ones that Kafka sent, is in [decision 26](0026-the-loop-tries-again-tells-and-ends.md).
- **What the function has to prove:** `saved_to` is not before the start nor after the next offset, and its position is exactly `saved_to`.

A `saved_to` out of those limits is refused by the proof, so nothing checks it while running.

**A response with only control batches** has nothing to hand over. The offset moves in memory and is saved with the next records. After a restart, those batches are read again, which does no harm.

**SIGTERM.** The program creates the `Signals`, before anything else, and lends them to the client: a library should not change the signals of the process, and the consumer of Phase 5 will also open PostgreSQL. A signal during the function waits for its answer, and then the client leaves, whatever the answer is. A signal during any wait, also the one of a `TryAgain`, ends it at once, with no new try. The client gives back the offset up to which everything is saved.

## Consequences

- The guarantee reaches the user through what the client proves at each call. Since [decision 26](0026-the-loop-tries-again-tells-and-ends.md), the loop also has an end, and its contract says what is saved there. That it ends is not proved.
- That the records are really in the database is the word of the function. The client cannot see it.
- A program built without proofs has no guarantee, not even about `saved_to`.
- That no record is missing also depends on Kafka sending every record that it has. That is an assumption.
- The function does its own IO, so no contract lists all the system calls of the loop.
- A function that never answers holds SIGTERM back. The time limit of PostgreSQL is the work of Phase 5.
- In our consumer, only a message of an unknown version stops the client. [Decision 39](0039-what-is-refused-and-what-stops.md) says what happens to the others that cannot be read.
