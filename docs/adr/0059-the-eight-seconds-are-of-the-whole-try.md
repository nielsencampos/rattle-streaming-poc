# 59. The 8 seconds are of the whole try

**English** · [Português (Brasil)](0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md) · [Español (Latinoamérica)](0059-the-eight-seconds-are-of-the-whole-try.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

A signal does not stop a transaction ([35](0035-a-signal-does-not-stop-a-save.md)), so decision [40](0040-a-large-response-is-saved-in-parts.md) gave 8 seconds to each `save`, below the 10 of `docker stop`. But after an answer that is not known, the program opens a connection and reads the offset before it saves again ([42](0042-after-not-known-read-the-offset.md)). With 8 seconds for each step, a signal that comes right after the reading could wait for much more than 10.

The reading also needed rules: when to do it, who decides with what it found, and what to do with a row that makes no sense.

## Options

- **A limit for each step.** Each one is easy to choose, but their sum is what `docker stop` sees.
- **One deadline for the whole try,** and each step gets what is left of it.

## Decision

**One deadline.** A try has 8 seconds, from the first step of the new connection to the answer to `COMMIT`. The clock is read at the start, and again before each step after the connection. If nothing is left, or if the clock does not answer, that step gets 0 and the try ends.

**With no connection, the offset comes first.** A connection only lives on after a part that is saved, or after an offset inside the part. After any other end it is closed, and the next try opens another one, reads the offset, and gives `settle` that offset and no other. The transaction only starts if `settle` says so.

**The program remembers one more thing between two tries:** whether the last one ended at a refusal that was already there ([47](0047-a-row-that-is-already-there.md)). With the offset still at the same place, that is another log.

**A signal** stops the connection and the reading at once. It never stops a transaction.

**A row that makes no sense stops the consumer:** two offsets that do not follow each other, or a number that does not have 8 bytes. Nobody but the consumer writes there, and a guess could lose records.

**A message of PostgreSQL** may have as many bytes as a response of Kafka: 104,858,624. The row of the offset has the key of a record, which may be large.

## Consequences

- Proved, over the calls to the system: a part is only called saved after one of two answers of PostgreSQL, to `COMMIT` with the commands of this part, or to the question of the offset with the one after its last record.
- Proved: each step after the connection gets 0, or no more than what is left of the 8 seconds since the first reading of the clock.
- Proved: a connection is never lost, and a try with a connection does not open another.
- Not proved, but tested with a real PostgreSQL: which column each value of the row is, that the row is the one of this topic and partition, and that the commands that the connection prepares are those of the parts. The contract says that it prepares some list, and not which one, since a specification in Rattle cannot name a constant made of structures.
- In the worst case, the program leaves about 9 seconds after a signal: the 8 of a transaction that has just started, and 1 for the goodbye.
- With the reading, a transaction has less than 8 seconds. If the connection is that slow, the try after it is as slow, and nothing goes forward until PostgreSQL gets better.
