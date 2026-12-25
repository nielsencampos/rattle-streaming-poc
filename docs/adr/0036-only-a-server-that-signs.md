# 36. With a password, only a server that signs

**English** · [Português (Brasil)](0036-only-a-server-that-signs.pt-BR.md) · [Español (Latinoamérica)](0036-only-a-server-that-signs.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

In SCRAM, the client proves that it knows the password without sending it, and the server answers with a signature that only someone who knows the password can make. [Decision 3](0003-scram-written-in-rattle.md) says that the client checks it.

But a false server may leave the signature out. `libpq`, PostgreSQL's own library in C, was asked with its default settings. It refuses a wrong signature, and enters a server that says "you are in" without any. If the server asks for the password in clear, it sends it.

A real PostgreSQL 19 gives the same error, `28P01`, for a wrong password, a user that does not exist, a user with no password and a password that expired. Only the log of the server says which.

## Options

For the server that does not sign:

- **Enter,** as `libpq` does.
- **Refuse it.**

For a server that asks for no password:

- **The client always has a password.** One way in, and the tests of Phase 4a have to change.
- **The password is optional.**

For a wrong password:

- **An error of our own.**
- **The error of PostgreSQL,** which the client already gives.

## Decision

**With a password, the client only enters after a right signature.** A server that asks for nothing, asks for another kind of password, or skips the signature is refused.

**The password is optional.** Without one, everything stays as in Phase 4a: the client enters only a server that asks for nothing.

**A wrong password is the error of PostgreSQL,** with `28P01`. By [decision 30](0030-which-errors-of-postgresql-pass.md) it does not pass, so nobody tries again.

An empty password, or one with anything outside printable ASCII, is refused before the connection opens.

## Consequences

- The client is stricter than `libpq`. A server set to `trust` is refused if the program gives a password.
- The consumer of Phase 5 always requires a password. If it is missing or empty in the configuration, the consumer stops with a clear error before it opens a connection, and never tries to enter without one.
- The error cannot say whether the password or the user is wrong. The log of the server can.
- To be proved: that a client with a password never says that it entered without a right signature, for any messages that come. Assumed: that nobody makes that signature without knowing the password, or what PostgreSQL keeps of it.
- A right signature shows that somebody who knows the password answered, and not that it is the server that the client connected to. Somebody in the middle can pass the messages on to the real server, and both signatures come out right. Without TLS, by [decision 3](0003-scram-written-in-rattle.md), the client cannot tell. Our connections stay inside the same computer.
- The tests have the public example of RFC 7677, and one exchange with a real server. That one puts in Git the proof of a password, so the password is made up, and says that it is an example.
- What `libpq` does here is not a discovery of ours. A comment in its own source, in `fe-auth.c` of version 17.10, says that it accepts a server that leaves the signature out, that this is how it always was, and that it may be a point to revisit. Whoever uses `libpq` can ask for the signature with `require_auth=scram-sha-256`: with it, `libpq` 18 refused our false server.
