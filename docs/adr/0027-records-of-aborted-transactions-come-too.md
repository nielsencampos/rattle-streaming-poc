# 27. Records of aborted and open transactions come too

**English** · [Português (Brasil)](0027-records-of-aborted-transactions-come-too.pt-BR.md) · [Español (Latinoamérica)](0027-records-of-aborted-transactions-come-too.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

A producer may write to Kafka in a transaction, and then commit it or abort it. The records go to the log at once, in both cases. What comes after them is a control batch, which says how it ended. Each Fetch says what the reader wants: isolation level 0, `READ_UNCOMMITTED`, is everything; level 1, `READ_COMMITTED`, stops before the first open transaction, and brings the list of the aborted ones, for the reader to skip.

Our client asks with level 0. That was only in the code and in the journal of Phase 2, and no decision said what it means for who uses the client.

## Options

- **Level 0:** hand over every record, and say so.
- **Level 1:** hand over only what was committed. It changes the request, which records the client chooses and the proofs of that.

## Decision

**Level 0 stays.** The producer of this project uses no transactions, so for it the two are the same.

- The records of an **aborted** transaction are handed over, as any other.
- So are those of a transaction that is still **open**. It may be aborted later, and nothing will tell the function.
- Control batches are still hidden ([decision 23](0023-what-the-client-checks-and-hands-over.md)). So the function cannot know which records were in a transaction.

The text of `run`, in the code, says this too, for who uses the client and does not read the decisions.

## Consequences

- Whoever needs only committed records cannot use this client on a topic with transactions.
- A real Kafka 4.4.0 showed it: of three transactions with three records each, one committed, one aborted and one open, the nine records came. A reader with level 1 got three.
- `librdkafka` and the consumer in Java may be set to either level, so the same topic may look different to them.
