# 29. One command for each row, sent in groups

**English** · [Português (Brasil)](0029-one-command-per-row-in-groups.pt-BR.md) · [Español (Latinoamérica)](0029-one-command-per-row-in-groups.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

A batch has many rows. The time to save it, on a real PostgreSQL 19 in Docker on this machine, the median of 5 runs, with a client in Python:

| Rows | One trip for each row | All sent together | Arrays, in one command |
|---|---|---|---|
| 1 | 1.1 ms | 0.7 ms | 0.8 ms |
| 250 | 27.1 ms | 8.8 ms | 5.8 ms |
| 2,500 | 282.3 ms | 84.4 ms | 53.8 ms |

Sending everything together has a trap. If nobody reads the answers, they pile up in the connection until it is full, PostgreSQL stops reading, and both sides wait forever. It happened after 194,000 rows.

## Options

- **One trip for each row.** Simple, and the slowest.
- **Arrays, with `unnest`.** The fastest. But if the batch has the same earthquake twice, which is normal here, PostgreSQL refuses it with error `21000`.
- **One command for each row, all together.** The same earthquake twice works, in order. It needs a limit.
- **Send and read at the same time.** No limit, and the hardest to prove.

## Decision

One command for each row, in groups of at most 1,000. After each group comes a `Sync`, and the client reads all its answers before it sends the next one. The groups are in the same transaction. If one fails, the next is not sent.

The answers to 1,000 rows have about 21,000 bytes, far from what a connection holds.

## Consequences

- The consumer does not have to look for repeated events in a batch.
- It is slower than arrays, by about 30 ms in 2,500 rows. Kafka brings about 250 events a day.
- A table with triggers that send a long notice for each row could still fill the connection. Ours have none, and the time limit would end the wait.
- To be proved: that no group goes over the limit, and that the next one waits for the answers.
