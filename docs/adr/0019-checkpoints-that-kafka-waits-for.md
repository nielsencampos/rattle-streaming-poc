# 19. Checkpoints that Kafka itself waits for

**English** · [Português (Brasil)](0019-checkpoints-that-kafka-waits-for.pt-BR.md) · [Español (Latinoamérica)](0019-checkpoints-that-kafka-waits-for.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

A save for each record is slow, and a save only by size could wait forever. The plan asks for whichever comes first, a time or a size. Fetch has both, `max_wait_ms` and `min_bytes`, but they have a trap: Kafka counts the bytes of a partition only up to its limit, `partition_max_bytes`. If `min_bytes` is above it, the size is never reached.

A real Kafka 4.4.0 showed it, with 1.5 MB ready to be read and 3 seconds as the most to wait:

| `min_bytes` | `partition_max_bytes` | Time to answer |
|---|---|---|
| 1 MiB | 1 MiB | 14 ms |
| 1 MiB and 1 byte | 1 MiB | 3,007 ms |
| 1 MiB | 2 MiB | 4 ms |

## Options

- **Gather in the client**, with a clock and a buffer of its own.
- **Let Kafka gather**, with limits that cannot contradict each other.

## Decision

Kafka gathers. The user chooses the values. The client has no default for them: it asks for every one, and refuses those that contradict each other. These are the ones that we recommend, and that the consumer of Phase 5 will pass:

- `max_wait_ms`: 5,000.
- `min_bytes`: 1 MiB, which is 1,048,576 bytes.
- `partition_max_bytes` and `max_bytes`: 4 MiB.

The client refuses, before it connects, a `min_bytes` above `partition_max_bytes` or `max_bytes`.

## Consequences

- The client needs no buffer of its own between responses.
- 1 MiB is when Kafka answers, not the size of the save, which may have up to 4 MiB, or more if the first batch alone is larger.
- Kafka may answer earlier with less, for instance at the end of an old segment of the log. A smaller save does no harm.
- The 5 seconds count from each request, so the time of the function comes on top.
