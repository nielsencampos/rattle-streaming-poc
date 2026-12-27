# 61. What the program carries to the next part

**English** · [Português (Brasil)](0061-what-the-program-carries-to-the-next-part.pt-BR.md) · [Español (Latinoamérica)](0061-what-the-program-carries-to-the-next-part.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The pieces of the consumer in Rattle were proved one by one: how a part is cut, how it is saved ([59](0059-the-eight-seconds-are-of-the-whole-try.md)), what an offset means, and what the client of Kafka is told ([57](0057-the-database-and-the-client-have-two-offsets.md)). Nothing yet said that the program puts them together well. It could read one offset and decide with another, or tell the client that more is saved than what is.

## Options

- **Leave the program to the tests.** It is short, but the mistakes of this place lose records.
- **Prove all the program,** with each line of the log. The specification would repeat the code.
- **Prove the path of the offset,** from what PostgreSQL answered to what the client hears, and test the rest.

## Decision

**The path of the offset is proved.** Between two parts, the program carries the connection and the offset that the database has. Its contract says, over the calls to the system:

- Each try gets the connection and the offset that the try before it left, and the next records, in order. Only an answer of PostgreSQL moves the offset, or the count of what is saved.
- What the client hears is what `saved_up_to` gives for that count.
- After a part that saved something, there is only another one if Linux was asked about the signals, and showed none. An error of `poll` counts as none: the next look sees the signal.
- The next delivery starts with the connection and the offset that the last one left. The first one starts with the ones that were read.
- A record is only taken as already saved if it is the first one, and the one that the database has: the same offset, time and key.

**"Not known" is tried again at once,** which reads the offset first. The second time in a row, the client waits, as after any other failure that passes.

**The wait of `trying again` is the one of the client.** The program keeps the reason, and writes the line only when the client says how long it waits. After a signal there is no line, since there is no other try.

**When PostgreSQL is out at the start,** there is no client yet. The program waits by itself: 1 second, then the double each time, up to 30.

**A record from before the offset of the database** stops the program, with the sentence of a record out of order. The contract of the client does not rule it out in a way that our proof can use. So the code checks it, and nothing is saved over what is already there.

**The program leaves with code 1** if the standard error is closed, or if it cannot listen to the signals. Without the first check, a connection could get the number 2, and the lines of the log would go to PostgreSQL.

## Where the three consumers differ

| Case | Rattle | Python | Go | How it is known |
|---|---|---|---|---|
| A record from before the offset | It stops with `Kafka: a record is out of order at offset N`, code 0 | It stops with `Kafka: offset N came after M`, code 0 | The same as Python | From the code: a real Kafka does not do it |
| The standard error is closed | It leaves at once with code 1, and saves nothing | It goes on with no log, and leaves with code 0 after SIGTERM | The same as Python | All three were run, once each |
| The signals cannot be heard | It leaves with code 1 | Nothing was found for it | Nothing was found for it | From the code: nobody made it fail |
| The answer to a `COMMIT` is lost | It tries again at once, with no line in the log. It only writes `trying again` and waits the second time in a row | It writes `trying again` and waits for 1 s the first time | The same as Python | Rattle and Python were run. Go is from the code |

- **The record:** Rattle compares it with the offset of the database, and the other two with the place of their reader.
- **The standard error:** Rattle stops, and the other two go on with no log. In both, `/dev/null` took its place, so no connection gets the number 2, which is what [decision 45](0045-one-line-that-may-be-lost.md) wants. [Decision 51](0051-how-go-sees-postgresql.md) already said it of Go.
- **The signals:** Rattle opens a descriptor for them, which may fail. The code of the other two opens none.
- **The lost answer:** the log of Rattle does not show the first one, so a part that was in doubt only once looks like any other.

They stay different: nothing changes in Python or in Go.

## Consequences

- The contract of the client's `save` has no place for the connection and the offset. So all the work is in functions of ours, with contracts that have them, and `save` and `report` only call one each. Nothing proves that they do only that, nor that the program passes on what it read at the start: those are three lines. A test sees a mistake in each one: with no failure, the program opens only one connection.
- With the decision 59, no record is told as saved without an answer of PostgreSQL, from the first part to the last. The only exception is the record that was saved before the program started ([41](0041-the-consumer-recognizes-the-log.md)).
- Not proved, but tested: which lines go to the log and when, the waits at the start, and how the program ends.
- What Linux says of the signals is only looked at between two parts. The part that is being saved ends first ([35](0035-a-signal-does-not-stop-a-save.md)).
