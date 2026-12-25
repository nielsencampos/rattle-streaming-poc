# 32. No password in the tests, until SCRAM

**English** · [Português (Brasil)](0032-no-password-in-the-tests-until-scram.pt-BR.md) · [Español (Latinoamérica)](0032-no-password-in-the-tests-until-scram.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

Phase 4a makes the codec and the session, and Phase 4b makes the login. Our PostgreSQL asks for a password with SCRAM in every connection, so until 4b the client cannot enter it.

## Options

- **Test only with a fake server until 4b.** Phase 3 showed what a real one finds that a fake one does not.
- **Take the password out of our Compose for some weeks.** Easy to forget there.
- **A container of the tests only,** that asks for no password.

## Decision

The tests of Phase 4a start a PostgreSQL of their own, with the same image, that takes any user without a password (`trust`). Its port opens only on 127.0.0.1, it has no data of anybody, and it is removed at the end. Our Compose does not change.

Until 4b, the client only accepts a server that asks for nothing. If the server asks for any kind of password, the client stops, and the error says which kind.

## Consequences

- What is shown in 4a is not shown yet for a server with a password. The tests of 4b run the same cases again, with SCRAM.
- While the tests run, any program on this computer can enter that container.
- The client never sends a password without protection, even if the server asks for it.
