# 51. How the consumer in Go sees PostgreSQL

**English** · [Português (Brasil)](0051-how-go-sees-postgresql.pt-BR.md) · [Español (Latinoamérica)](0051-how-go-sees-postgresql.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The consumer in Go uses `pgx` 5.14.0, a client written in Go, with no libpq. Its code and a real PostgreSQL 19 show where it does not do what our decisions say:

| What happens | What `pgx` does |
|---|---|
| The server refuses the connection | It gives the code of PostgreSQL, also for a wrong password |
| The server asks for no password, or leaves the signature out | It enters, unless told not to |
| The server says how many iterations SCRAM has | It accepts up to 10,000,000, with no minimum. This is fixed in its code |
| The time ends while `COMMIT` waits | It asks PostgreSQL to cancel, by another connection. PostgreSQL stops waiting, and **the transaction is saved** |
| The context of a call is cancelled | It stops at once, also in the middle of a transaction |
| The same command comes again | PostgreSQL keeps its plan. One made with an empty table reads the whole table each time, also after it grows |

The case of the `COMMIT` that waits was seen with a `COMMIT` that waited for a standby server that does not exist: once with a throwaway program, and then each time that the test which repeats it ran, more than 25.

## Options

- **For the client:** `pgx`; `lib/pq`, by the interface of the standard library; or a client of our own, as in Rattle.
- **For the iterations:** change the code of `pgx`, or accept its limit.
- **For the signal:** one context for everything, or one for what may stop and another for the transaction.
- **For the plans:** a new plan for each command, or a session that never reads a whole table if there is an index.

## Decision

**`pgx`, with `require_auth=scram-sha-256`.** A server that does not sign is refused ([decision 36](0036-only-a-server-that-signs.md)). With a code, the list of [decision 30](0030-which-errors-of-postgresql-pass.md) decides, and no text of an error is read. With no code, only the lost connections of the decisions [24](0024-how-the-bytes-of-a-message-move.md) and [25](0025-how-a-connection-opens-and-closes.md) and the end of the time pass.

**The limit of iterations is the one of `pgx`.** The one of [decision 37](0037-a-limit-on-the-iterations.md), from 4,096 to 100,000, is only for the client that we wrote.

**Two contexts.** The signal cancels the one that opens the connection and reads the offset, also after "not known". The transaction has another one, which only the time ends ([decision 35](0035-a-signal-does-not-stop-a-save.md)). Both have the same limit of 8 seconds, from the start of the try.

**Every problem of `COMMIT` is "not known",** except an answer of severity `ERROR` or `ROLLBACK`. The next try reads the offset first ([decision 42](0042-after-not-known-read-the-offset.md)).

**Always by an index.** The session has `enable_seqscan` off, and the rule of the IDs looks for its rows by arrays and not by joins. This changes only the way, and not the result. The time of each 1,000 events, up to 8,000, in one run of each:

| How | The first | The last |
|---|---|---|
| With joins, as it was first written | 0.25 s | 1.92 s |
| With arrays, and a new plan for each command | 0.74 s | 0.48 s |
| With arrays, and `enable_seqscan` off | 0.18 s | 0.17 s |

**An index can also be the wrong one.** That was not enough. The rule of the IDs had `AND superseded_by IS NOT NULL`, and with a small table that was just analyzed, PostgreSQL used the index of the pointers for it, and read all of that index for each event. The planning session measured it, after the consumer in Python had the same problem: 1,799,400 rows for 6,000 events. The condition is gone. A null in the list finds nothing, so the result is the same: the shared tables and the model of the IDs say so.

**The text of the rule is now the one of the consumer in Rattle,** since 2026-12-26, by [decision 58](0058-one-command-for-the-rule-of-the-ids.md): the three consumers use the same, so that Phase 7 compares the programs and not the SQL. The one that was here had no defect. `pgx` takes the new one with no change, and `enable_seqscan` stays off. The table above was measured with the text of before.

## Consequences

- The request to cancel does not undo a transaction whose `COMMIT` is waiting. The consumer does not count on it: it reads the offset, as after any other "not known".
- In that case PostgreSQL gives up waiting for the standby server. Ours has none, so this only matters if one is added.
- A false server may ask for 1 iteration, and then try passwords against the proof on its own computer. It may also ask for 10,000,000, and hold the consumer for longer than its limit of time: the calculation does not look at the clock.
- **With no standard error,** Go opens `/dev/null` in its place before the program starts. Nothing else gets the number 2, as [decision 45](0045-one-line-that-may-be-lost.md) asks, but the lines go nowhere and count as written.
- A test counts the rows that PostgreSQL reads, with each index and with none, from a new table, from an empty one after `VACUUM`, and from tables with 1 and with 6 rows after `ANALYZE`. With the condition back, 2,000 events read 1,005,000 rows by the pointers, and it fails.
- A test compares the text of the rule with the one in the code in Rattle, but for the spaces and the types.
- The tests need Docker, and also `uv`, since the tables come from the real migrations.
