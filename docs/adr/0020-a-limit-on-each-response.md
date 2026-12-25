# 20. A limit on each response, above any valid batch

**English** · [Português (Brasil)](0020-a-limit-on-each-response.pt-BR.md) · [Español (Latinoamérica)](0020-a-limit-on-each-response.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

A response starts with its size, in 4 bytes. If the client believed it, one wrong number could ask for 2 GiB. But a limit that is too low is also a trap: Kafka sends the first batch whole, even above the limits of the request. A real Kafka 4.4.0 sent a batch of 2.5 MB to a request with limits of 1,000 bytes. A client that refused it would stop at that offset forever.

## Options

- **Use `max_bytes` of the request as the limit.** Wrong, as shown above.
- **No limit.**
- **A limit above the largest batch that a producer can send.**

## Decision

The limit is a setting that the user has to write, with no default in the client. We recommend 100 MiB and 1 KiB, 104,858,624 bytes. By default, Kafka takes requests of at most 100 MiB (`socket.request.max.bytes`), so no batch from a producer is larger. The 1 KiB is for what comes around the records. By default, a batch may have only about 1 MiB (`max.message.bytes`), but each topic may change that.

The size is checked before any memory is reserved. Above the limit, or negative, the client stops with an error that has both numbers. It does not try again, since the same response would come.

Below the limit, the memory grows as the bytes arrive, and not by the size that was declared.

The client refuses a limit that is not at least 1 KiB above `partition_max_bytes`.

## Consequences

- A broker whose `socket.request.max.bytes` was raised may need a higher limit here too. The error says which size came.
- The decoder copies the records, so the client uses more memory than the size of a response.
- That the size is checked first can be proved. How much memory is reserved is only tests and the reading of the code, as in [decision 15](0015-the-codec-follows-kafkas-readers.md).
