# 22. Where the client connects, and where it starts

**English** · [Português (Brasil)](0022-where-the-client-connects-and-starts.pt-BR.md) · [Español (Latinoamérica)](0022-where-the-client-connects-and-starts.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

Metadata gives the address that the broker announces, and a usual client goes on to it. Ours connects only to `127.0.0.1`, and our own Compose announces `localhost`. Besides, a client with no saved offset has to start somewhere, and a wrong default either loses records or repeats them.

## Options

- **The address:** follow it, which needs names and DNS; refuse any other than `127.0.0.1`, which would refuse our own Kafka; or stay on the connection that already works.
- **The start:** a default, as Kafka's `auto.offset.reset` has; or a choice that the user must write.

## Decision

- The client stays on `127.0.0.1` and the port that the user gave. The announced address goes in an event and is not used.
- With more than one broker, or if the leader of the partition is not the only one, the client stops with an error: Metadata v4 does not say which of them is on the other side of the connection. The error codes of Metadata come first: a broker that is stopping gives error 5 and the leader -1, which is tried again ([decision 21](0021-how-long-to-wait-and-when-to-stop.md)).
- The user chooses `At(offset)` or `Earliest`, with no default. There is no "latest", which skips records in silence.
- `Earliest` asks ListOffsets once, and from there on the client goes by its own offset. It is for when nothing is saved yet ([decision 5](0005-the-offset-lives-with-the-data.md)).

## Consequences

- A cluster with more than one broker needs a new decision.
- **A blind spot:** if the topic is deleted and made again, and grows past the saved offset, the client goes on from there and misses what came before. Metadata v4 has no identity of the topic, so nothing shows it. If the new topic is still shorter, error 1 stops the client.
