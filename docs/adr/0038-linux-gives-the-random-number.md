# 38. Linux gives the random number of each login

**English** · [Português (Brasil)](0038-linux-gives-the-random-number.pt-BR.md) · [Español (Latinoamérica)](0038-linux-gives-the-random-number.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

Each login with SCRAM starts with a random number, which the client makes. The server's signature covers it, so an old answer of the server, kept by somebody, is of no use in a new login. A real PostgreSQL 19 does not check that number: it accepted an empty one.

The rules of the login are pure code, as [decision 1](0001-raw-system-calls-and-pure-codecs.md) says, and pure code cannot make a random number.

## Options

- **The program that uses the library gives it.** The library has one system call less, and each program may do it wrong, such as with the same number each time.
- **The client asks Linux,** with `getrandom`. Rattle's library has it, with a contract.

## Decision

The client asks Linux for 18 bytes, as many as `libpq` uses, and writes them in Base64, which gives 24 characters. It asks before it opens the connection. If Linux gives an error or fewer bytes, the client stops with an error, and never goes on with a number of its own.

The rules of the login take the number from outside. So the tests can give the one of the public example.

## Consequences

- To be proved: that the number in the message is the one that Linux gave.
- Assumed: that nobody can guess it. No contract says that.
- A login without a password asks for no number.
