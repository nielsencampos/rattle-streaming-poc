# 31. One library for the socket of both clients

**English** · [Português (Brasil)](0031-one-library-for-the-socket.pt-BR.md) · [Español (Latinoamérica)](0031-one-library-for-the-socket.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The Kafka client has a thin layer that connects, sends, receives, waits with a time limit and hears SIGTERM. It is proved, and tested with a fake server and a real Kafka. The PostgreSQL client needs the same.

## Options

- **Copy it.** The Kafka client does not change. Then about 600 lines and their proofs exist twice, and a fix in one may never reach the other.
- **Share it.** The code moves to a library of its own, and the Kafka client is proved and tested again.

## Decision

Share it, in a pull request of its own, before any code of the PostgreSQL client. What moves is what says nothing about Kafka: the waits, the bytes, and how a connection opens and closes. The size in front of a message and the numbers of the requests stay in the Kafka client.

No rule changes, and no contract gets weaker. The rules are those of the decisions [24](0024-how-the-bytes-of-a-message-move.md) and [25](0025-how-a-connection-opens-and-closes.md).

## Consequences

- All the checks of Phase 3 run again, also the ones with a real Kafka.
- A change in this library now has to be tested in both clients.
- A contract may need another form to serve both. If a rule had to change, the work stops and the maintainer decides.
