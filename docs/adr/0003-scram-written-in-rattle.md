# 3. SCRAM-SHA-256, written in Rattle

**English** · [Português (Brasil)](0003-scram-written-in-rattle.pt-BR.md) · [Español (Latinoamérica)](0003-scram-written-in-rattle.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

PostgreSQL asks for SCRAM-SHA-256 by default. It needs SHA-256, HMAC, PBKDF2 and Base64, and Rattle's library has none of them ready for us.

## Options

- **`trust` in the container.** No work, and no authentication: anyone who reaches the port gets in.
- **A C library.** Its contract would be an axiom. See [0001](0001-raw-system-calls-and-pure-codecs.md).
- **Our own, in Rattle.**

## Decision

Our own, in a phase of its own (4b), after the rest of the PostgreSQL client. Each function is proved equal to a short specification that follows its standard, and is also tested with the official vectors. Rattle's repository already specifies the rounds of SHA-256, under Apache-2.0: if we copy it, the notice comes along.

## Consequences

- The proof says that we compute SHA-256. It does not say that SHA-256 is secure.
- Nothing is claimed about timing. This code is not for a hostile network.
- Passwords are limited to printable ASCII, where the SASLprep step changes nothing. Any other password is refused with a clear message.
- The client also checks the server's signature, so a server that does not know the password is refused.
- There is no TLS in the final version, so there is no channel binding.
