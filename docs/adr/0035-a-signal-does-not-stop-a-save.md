# 35. A signal does not stop a save, and a question is a SELECT

**English** · [Português (Brasil)](0035-a-signal-does-not-stop-a-save.pt-BR.md) · [Español (Latinoamérica)](0035-a-signal-does-not-stop-a-save.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The library of the socket ends any wait when a signal comes, as [decision 24](0024-how-the-bytes-of-a-message-move.md) says. Kafka's client wants that: what it was reading can be read again. A transaction is different. If SIGTERM comes while `COMMIT` waits for its answer, stopping there gives "not known", for a transaction that would have ended in a few milliseconds.

"Not known" costs more than it seemed. A real PostgreSQL 19 was asked, once: a client left while its `COMMIT` waited for a standby server. The server went on, and a new connection still read the **old** offset. So reading the offset again is not enough to know.

There was also a gap that the review of the session found. A question goes outside a transaction, so an `INSERT` sent as a question is saved at once, without the offset.

## Options

For the signal:

- **Stop at once,** as Kafka's client does. The program leaves sooner, and "not known" becomes common.
- **Stop only before `COMMIT`.** Nothing is lost, but the batch is done again, and there is one more case to prove.
- **Finish, with the time limit of `save`.**

For the question:

- **Trust the program,** as it was.
- **`BEGIN READ ONLY` around it.** PostgreSQL refuses an `INSERT` there, with the error `25006`. It costs more messages for each question.
- **Declare the question when the connection opens,** and accept only a `SELECT`.

## Decision

**`save` does not hear signals.** It ends with the transaction, or with its time limit. `open` and `read` still stop at once. The program sees the signal in its next step, since nothing consumed it. The goodbye does not hear it either, and waits for at most 1 second.

**The question is given to `open`, and has to start with `SELECT`.** `read` can only ask that one. Since [decision 67](0067-many-questions-by-their-names.md), there may be many, chosen by their names, and each one still has to start with `SELECT`.

## Consequences

- The time limit of `save` has to be shorter than the time that `docker stop` gives, which is 10 seconds by default. After that, the program is killed, and the end is again not known.
- After "not known", the program reads the offset again, and the next batch may still be refused. What protects the data is that the offset only changes from the value that was read: `UPDATE … WHERE next = <that value>`. PostgreSQL then accepts only one of the two transactions. Phase 5 has to write it like that.
- `save` ignores the signal by giving `poll` a descriptor of -1, which Linux ignores. Proved: that every wait of `save` gives it. Assumed, and tested: that Linux does ignore it.
- A `SELECT` may still write: it may call a function that writes, and `SELECT … INTO` makes a table. No proof refuses that. A test with a real PostgreSQL shows this gap, so that nobody forgets it.
