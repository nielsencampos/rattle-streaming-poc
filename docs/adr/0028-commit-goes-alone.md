# 28. COMMIT goes alone, after every answer

**English** · [Português (Brasil)](0028-commit-goes-alone.pt-BR.md) · [Español (Latinoamérica)](0028-commit-goes-alone.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

[Decision 5](0005-the-offset-lives-with-the-data.md) puts the events and the offset in one transaction, and promises that `COMMIT` is never sent before the update of the offset. A real PostgreSQL 19 showed that the order is not enough:

| What happens | What PostgreSQL answers |
|---|---|
| The update of the offset finds another number there | `UPDATE 0`, which is not an error |
| `COMMIT` after an error in the transaction | `ROLLBACK`, with no error |
| `COMMIT` with no transaction open | `COMMIT`, with a warning |

If `COMMIT` goes together with the rest, the first line saves the events without their offset.

## Options

- **Everything in one trip.** The fastest, and it saves the first case of the table.
- **An SQL that fails when no row changes.** One trip, but the rule hides inside each command, and whoever writes the SQL has to remember it.
- **`COMMIT` in a second trip.** One trip more for each batch.
- **Who writes `BEGIN` and `COMMIT`:** the program that uses the library, or the library.

## Decision

The library writes `BEGIN` and `COMMIT`, and nobody else does. The program hands over its commands, and says for each one how many rows it has to change, or that any number will do. The offset asks for exactly 1.

`COMMIT` goes alone, only after all the answers came, with no error, with the number of rows that each command asked for, and with the transaction open.

**The end is one of three:**

| End | When |
|---|---|
| Saved | The transaction was open, and the answer to `COMMIT` was `COMMIT` |
| Not saved | Something failed before `COMMIT` was sent, or the answer to it was an error or `ROLLBACK` |
| Not known | `COMMIT` may have gone out, and the connection broke before its answer |

After `COMMIT` was sent, [decision 34](0034-only-our-commit-ends-the-transaction.md) says which errors mean "not saved", and which mean "not known".

When it is not saved because of an error or of a number of rows, the client closes the connection, and PostgreSQL undoes the transaction.

## Consequences

- This makes the promise of decision 5 stronger: `COMMIT` waits for the answers, and not only for its turn.
- "Not known" is not an error to hide. The consumer of Phase 5 reads the offset in the database again, as the [plan](../plan.md) says. That alone is not enough, and [decision 35](0035-a-signal-does-not-stop-a-save.md) says what protects the data.
- One trip more takes less than 1 ms on this machine.
- A failure costs a new connection. With one batch at a time, that is cheaper than one more state to prove.
- To be proved: when `COMMIT` is sent, and when the library says "saved". Assumed: that PostgreSQL keeps what it confirmed, and undoes the transaction of a closed connection. Tests will show both.
