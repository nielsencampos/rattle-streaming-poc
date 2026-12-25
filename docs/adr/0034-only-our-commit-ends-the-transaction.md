# 34. Only our COMMIT ends the transaction

**English** · [Português (Brasil)](0034-only-our-commit-ends-the-transaction.pt-BR.md) · [Español (Latinoamérica)](0034-only-our-commit-ends-the-transaction.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

[Decision 28](0028-commit-goes-alone.md) says that only the library writes `BEGIN` and `COMMIT`, and that an error after `COMMIT` means "not saved". Before the session was written, a real PostgreSQL 19 was asked about both, once each:

| What happens | What PostgreSQL does |
|---|---|
| The program's own commands are `COMMIT` and then `BEGIN` | Part of the rows is saved, and the transaction looks open, as if nothing had happened |
| Two commands in one text | Error `42601` |
| `COMMIT` inside a function or a procedure, in a transaction | Error `2D000` |
| A rule that is only checked at `COMMIT` fails | Error `23505` of severity `ERROR`, and nothing is saved |
| The process is stopped while `COMMIT` waits for a standby server | Only a notice, then the connection closes, and **the row is there** |

The first line breaks the promise in silence. The last one shows that a server can stop with the transaction saved and the client not told.

## Options

- **Look for `COMMIT` in the SQL and refuse it.** There are other names for it: `END`, `ROLLBACK`, `ABORT`, `PREPARE TRANSACTION`. A list of what is wrong can always miss one.
- **Accept only the commands that this project needs,** by their first word.
- **Trust whoever writes the SQL.** Nothing to write, and nothing to prove.

For the end: believe any error after `COMMIT`, or only the ones that PostgreSQL gives while it still works.

## Decision

**A command of the program has to start with `INSERT`, `UPDATE`, `DELETE`, `SELECT` or `WITH`,** in capitals or not, with nothing before. Any other is refused before anything is sent.

**After `COMMIT` was sent, only an error of severity `ERROR` means "not saved".** With `FATAL` or `PANIC`, the server stops the connection or itself, and the end is "not known".

## Consequences

- `CREATE`, `SET`, `MERGE` and a comment before the command are refused. The tables come from the migrations, so nothing here needs them.
- "Not known" costs one more reading of the offset, and is never wrong. "Not saved" said by mistake would send the same batch again.
- Proved: that no other command is ever sent, when `COMMIT` goes, and what each end means, for any messages that come. Assumed: that commands with those five words never end a transaction, which the table above only tested.
- That a `PANIC` may come after the transaction is on the disk is known from how PostgreSQL works. It was not provoked here.
