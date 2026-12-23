# 2. One flexible Kafka API, and three simple ones

**English** · [Português (Brasil)](0002-kafka-api-versions.pt-BR.md) · [Español (Latinoamérica)](0002-kafka-api-versions.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

Kafka 4.4.0 accepts ApiVersions 0 to 5, Metadata 0 to 13, ListOffsets 1 to 11 and Fetch 4 to 18. Newer versions are "flexible": they have compact lengths and tagged fields, so there is more to prove.

## Options

- **The lowest of each: 0, 0, 1 and 4.** The least code. No tagged field would ever be read.
- **The highest of each.** Topic ids, fetch sessions and leader epochs, which one consumer of one partition does not need.
- **The lowest that helps: 3, 4, 1 and 4.**

## Decision

ApiVersions v3, Metadata v4, ListOffsets v1 and Fetch v4. ApiVersions v3 is flexible, so the proofs about tagged fields serve a real message. Metadata v4 lets the client say that a missing topic must not be created. The other two are the lowest that the broker accepts.

## Consequences

- The response header of ApiVersions is always version 0, even when the body is flexible. It is a special case in the code.
- An unknown tagged field is skipped, never an error.
- The client checks the ranges that the broker announces, and stops with a clear message if one of ours is missing.
- A future Kafka may remove these versions, as 4.0 did with older ones.
