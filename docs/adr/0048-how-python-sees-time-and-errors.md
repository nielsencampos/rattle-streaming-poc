# 48. How the consumer in Python sees time and errors

**English** · [Português (Brasil)](0048-how-python-sees-time-and-errors.pt-BR.md) · [Español (Latinoamérica)](0048-how-python-sees-time-and-errors.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The consumer in Python uses `psycopg`, which uses libpq, the client of PostgreSQL itself. A real PostgreSQL 19 showed two differences from the client in Rattle:

- **No code when a connection does not open.** libpq gives only a text, both for a wrong password and for a server that is starting. [Decision 30](0030-which-errors-of-postgresql-pass.md) needs the code.
- **No time limit for a whole transaction.** `transaction_timeout`, in the server, ends it with `25P04`, which is not in the list of decision 30. It also does nothing if the server or the network goes silent.

**The plans of the commands** were added on 2026-12-26. `psycopg` prepares a command that comes again, and PostgreSQL then keeps its plan. One made for a small table reads the whole table for each event, also after it grows.

## Options

- **For the errors:** ask for the code in some other way, try everything again, or read the text.
- **For the time:** the limit of the server, a limit for each wait, or a timer in the client that shuts the connection down.
- **For the plans:** a new plan for each command, or a session and a command that always go by an index.

## Decision

**The text, only when there is no code.** If the server refused the connection (`FATAL`), it passes only with the texts of a server that starts, stops or has no more connections. Any other refusal stops. If libpq itself says that the server did not prove that it knows the password, the consumer stops ([decision 36](0036-only-a-server-that-signs.md)). What is left is a connection that broke or never opened, and that passes.

**A timer of 8 seconds** for each part, `COMMIT` included. At its end, it shuts the connection down, and the consumer sees a lost connection. This is below the 10 seconds that `docker stop` gives.

**The error in the log has only the main message of PostgreSQL,** and not its detail, which has the whole row.

**By an index, and by the right one.** The session has `enable_seqscan` off, and the rule of the IDs ([decision 43](0043-an-old-id-points-to-the-current-one.md)) finds its rows by arrays and not by joins. Each one alone is not enough: with the joins, PostgreSQL reads the whole index in place of the whole table. This changes only the way, and not the result.

This decision said that it was then always by a good index, and that was wrong. With arrays, the command of then could still go through a whole index, if the plan was made with almost no rows in the table. [Decision 58](0058-one-command-for-the-rule-of-the-ids.md) changes the command.

**No variable of PostgreSQL itself,** as in [the one in Go](0053-how-go-reads-kafka.md). The program takes out of its environment every variable that starts with `PG`: `libpq` would read them, and with `PGHOSTADDR` it would go to another address. This was added on 2026-12-27.

## Consequences

- A test counts the rows that are read, by an index or not, from a new table, an empty one and a small one: about 3 for each event. It fails if any part of this decision is taken away.
- The texts are in English because our image is. In another language, a server that starts would stop the consumer, which shows up.
- A save that is slow is "not known", and never "not saved". Decision 42 already covers it.
- Tested with a real PostgreSQL: a wrong password, no more connections, a table that somebody holds, and a connection that the administrator ends. Tested with a fake server: no question about the password, and a wrong signature.
- PostgreSQL stopped and killed with the program working: each time it went on by itself. In the one log that was read, the server cut the connection, refused it, or gave `57P01`. The texts of a server that starts or stops did not come, so they are still not tested.
