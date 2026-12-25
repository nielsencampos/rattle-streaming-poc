# Journal of Phase 4: the PostgreSQL client

**English** · [Português (Brasil)](phase-4.pt-BR.md) · [Español (Latinoamérica)](phase-4.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work, on the maintainer's mini PC, so the times are of that machine. The experiments of this page were throwaway programs outside the project: what matters of them is here.

## Before the first pull request: the recon

2026-12-25. A client of about 60 lines in Python, which writes the bytes of the protocol by hand, asked a real PostgreSQL 19.0 in a throwaway container. Each case ran once, unless the text says more.

**What confirmed the plan.** After an error, everything until `Sync` is ignored, and each `Sync` gets one `ReadyForQuery`. `COMMIT` in a transaction that failed answers `ROLLBACK`. A text with quotes and `drop table` was only a value. A text with the character zero gives error `22021`. A latitude sent as an integer of 4 bytes, and multiplied by `0.000001` in the SQL, was saved as exactly `-90.000000`.

**What surprised:**

- **`COMMIT` with no transaction open answers `COMMIT`,** with a warning. So that word alone does not say that anything was saved.
- **When another consumer moved the offset first, the answer is `UPDATE 0`,** which is not an error. A `COMMIT` sent together would save the events without the offset. The two became [decision 28](../adr/0028-commit-goes-alone.md).
- **Sending without reading stops everything,** after 194,000 rows. And one command with arrays, the fastest way, refuses a batch that has the same earthquake twice. This is [decision 29](../adr/0029-one-command-per-row-in-groups.md), with the times.

**PostgreSQL went away:**

| | `docker restart` | `docker kill`, then `docker start` |
|---|---|---|
| What an idle connection saw | Error `57P01`, and then the end | The end, with no message |
| Until it answered again | 1.3 s | 1.3 s |
| In between | `57P03`, dropped and refused connections | Dropped and refused connections |

It is much faster than Kafka, which took 12.5 s after a kill. In 3 kills right after the answer to `COMMIT`, the row was there every time. In 3 connections lost before that answer, one closed by us and two by a kill, the row was there too. That is luck, and not a rule: the client cannot know.

**Not tried:** a real power cut, a full disk, a deadlock, and what PostgreSQL does with a transaction when the client disappears.

## Pull request 1: the decisions

The maintainer approved seven decisions, which are the ADRs [28](../adr/0028-commit-goes-alone.md) to [32](../adr/0032-no-password-in-the-tests-until-scram.md). The first one has three of them: when `COMMIT` goes, what "saved" means, and who writes it.

Two other changes that the maintainer asked for came in the same pull request:

- **Python 3.15.3,** in place of 3.13.18. The packages are the same, all with files ready for it. All the tests passed at the first run. Ruff asked for one change, the quotes around a type, which Python no longer needs.
- **The plan no longer has a version number.** The project will probably end below v1.0. The file is now `docs/plan.md`, so its address on the site changed too. The first migration still names the old file in its text, since a migration that is on `main` never changes.
