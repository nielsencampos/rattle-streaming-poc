# 5. The offset lives with the data

**English** · [Português (Brasil)](0005-the-offset-lives-with-the-data.pt-BR.md) · [Español (Latinoamérica)](0005-the-offset-lives-with-the-data.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The consumer may die at any moment. No earthquake may be lost, and none may be saved twice.

## Options

- **Commit the offset to Kafka.** The usual way. The offset and the data are then in two places, and a crash between the two writes leaves them apart.
- **Kafka transactions.** They cover what goes from Kafka to Kafka, not what goes into PostgreSQL.
- **Keep the offset in PostgreSQL.** One transaction holds the events, the rejected ones and the offset.

## Decision

The offset is a row in `consumer_offsets`, and it moves in the same transaction as the events. The update asks for the offset that this consumer started from. If no row changes, another consumer got there first, and everything is rolled back. [Decision 42](0042-after-not-known-read-the-offset.md) completes this: it may also be a `COMMIT` of this same consumer whose answer was lost, so the consumer reads the offset again before it decides.

## Consequences

- After a crash, the consumer reads the offset from the database and goes on. If the answer to a COMMIT was lost, the database still knows whether it happened.
- Two consumers by mistake waste work, but do not damage the data.
- Kafka's own tools do not show how far behind the consumer is. The database does.
- Proved: the session never sends COMMIT before the update of the offset. Assumed: PostgreSQL keeps its promise about transactions. A test kills the consumer in the middle of a batch.
