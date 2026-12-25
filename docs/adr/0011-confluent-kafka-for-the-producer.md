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

**A producer that gets no answer is replaced.** If any message has no answer after 30 seconds, the program gives up what is left, says so in its log, and makes a new `Producer`. Only what the broker confirmed counts as sent, so the rest goes again at the next reading of the feed.

The reason is a defect of `librdkafka` 2.16.0, [issue 5301](https://github.com/confluentinc/librdkafka/issues/5301), still open. A Kafka that is stopping may say that there are no brokers, and that nobody leads the topic. The library then removes the only broker that it knows, and, depending on a race, never connects again. It gives no error. Its own option for this, `metadata.recovery.rebootstrap.trigger.ms`, did not help.

## Consequences

- The retries of the library do not repeat a message nor change the order, thanks to idempotence.
- That holds for one `Producer`. A new one may repeat a message that Kafka has and could not confirm, and send it after newer ones. The consumer ignores what it already has, and an older version never replaces a newer one.
- After a restart, everything in the feeds goes again, and the consumer ignores what it already has.
- A version of an event counts as sent only when the broker confirms it. Until then, the feed is asked for in full again.
- There is C code in the producer. Nothing about the producer is proved, so no claim of the project depends on it.
- A test reads the files of Kafka and checks that the batches have no compression.
