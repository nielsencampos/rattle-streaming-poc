# 30. Which errors of PostgreSQL pass by themselves

**English** · [Português (Brasil)](0030-which-errors-of-postgresql-pass.pt-BR.md) · [Español (Latinoamérica)](0030-which-errors-of-postgresql-pass.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

PostgreSQL gives each error a code of 5 characters, the SQLSTATE. The first two are its class. Some errors pass if the program waits, and others come back forever. Whoever uses the library has to know which is which.

## Options

- **Try everything again.** A wrong password or a broken SQL would be tried forever, in silence.
- **Never try again.** Each restart of PostgreSQL would stop the consumer.
- **A list of the errors that pass.** Any other stops.

## Decision

A list. A connection that is lost follows [decision 24](0024-how-the-bytes-of-a-message-move.md), as in the Kafka client. An error of PostgreSQL passes if it is here:

| SQLSTATE | What it is |
|---|---|
| `57P01`, `57P02`, `57P03` | The server is stopping, crashed or is starting |
| `53` | The class of missing resources, such as too many connections or a full disk |
| `40` | The class of a transaction that lost to another, such as a deadlock |
| `55P03`, `57014`, `25P03` | A lock or a command that took too long, or a transaction that stood still |
| Any other | Stops: password, a database that does not exist, SQL, permission, data that PostgreSQL refuses, or a protocol error |

The library says which kind it was, with the code and the message of PostgreSQL. It does not try again by itself: the function of the consumer answers `TryAgain`, and the Kafka client already waits longer each time.

## Consequences

- The real server showed `57P01`, `57P03`, `53300`, `57014` and `25P03`, and, among those that stop, `22021`, `22P03`, `23502`, `28000`, `3D000`, `42P01` and `08P01`. The others of the list come from its documentation.
- A full disk is tried again until somebody makes room. Each try is reported.
- A new kind of error stops a healthy consumer. That is on purpose: it shows up, and the list can grow.
- The message of PostgreSQL may have values of the row in it. They are public data here.
