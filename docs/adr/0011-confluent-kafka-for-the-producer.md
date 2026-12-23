# 11. confluent-kafka for the producer

**English** · [Português (Brasil)](0011-confluent-kafka-for-the-producer.pt-BR.md) · [Español (Latinoamérica)](0011-confluent-kafka-for-the-producer.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The producer is in Python, and the client that this project writes in Rattle only reads. The batches have to arrive with no compression, since the client in Rattle does not decompress.

## Options

- **`kafka-python`.** All in Python, easy to read and to install.
- **`aiokafka`.** For programs with `asyncio`. Ours does one thing at a time.
- **`confluent-kafka`.** A Python layer over librdkafka, a C library that many languages use.

## Decision

`confluent-kafka` 2.16.2, with `acks=all`, `enable.idempotence=true` and `compression.type=none`. The topic also has `compression.type=uncompressed`, so another producer cannot bring compressed batches either.

## Consequences

- The retries of the library do not repeat a message nor change the order, thanks to idempotence.
- That holds while the program runs. After a restart, everything in the feeds goes again, and the consumer ignores what it already has.
- A version of an event counts as sent only when the broker confirms it. Until then, the feed is asked for in full again.
- There is C code in the producer. Nothing about the producer is proved, so no claim of the project depends on it.
- A test reads the files of Kafka and checks that the batches have no compression.
