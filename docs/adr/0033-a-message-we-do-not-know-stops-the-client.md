# 33. A message that we do not know stops the client

**English** · [Português (Brasil)](0033-a-message-we-do-not-know-stops-the-client.pt-BR.md) · [Español (Latinoamérica)](0033-a-message-we-do-not-know-stops-the-client.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

A PostgreSQL server has about 25 kinds of messages. This client only sends commands that bring back 10 of them. The others are answers to what it never asks for: `COPY`, `LISTEN`, the description of a table, a command without text. Each message says its size, so the client could skip one that it does not know.

## Options

- **Skip it and go on.** It works while the message means nothing for us. If it means something, nobody knows that it came.
- **Read all of them,** also the ones that nothing uses. More rules to write and to prove, with no gain.
- **Stop.** A message that we did not ask for says that the client, or the server, is not where the other thinks.

## Decision

The codec reads the 10 kinds that this client can receive. Any other kind is an error, with the letter of the message, and so is a message with bytes left after its last field. After an error of the codec, the client closes the connection. PostgreSQL should then undo the transaction that was open: its documentation says so, and pull request 5 of this phase tests it with a real server.

## Consequences

- A command that brings another kind of message, such as `COPY`, does not work until the codec learns it.
- A future PostgreSQL may send a new kind of message without being asked. The client would stop with a clear error, and not go on without knowing. Version 3.0 of the protocol, which we ask for, is not expected to change.
- If the message comes after `COMMIT` was sent and before its answer, the client does not know if it was saved: that is the unknown case of [decision 28](0028-commit-goes-alone.md).
