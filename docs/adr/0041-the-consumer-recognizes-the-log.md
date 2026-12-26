# 41. The consumer recognizes the log where it stopped

**English** · [Português (Brasil)](0041-the-consumer-recognizes-the-log.pt-BR.md) · [Español (Latinoamérica)](0041-the-consumer-recognizes-the-log.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

[Decision 22](0022-where-the-client-connects-and-starts.md) left a blind spot. If the topic is made again, or Kafka loses the end of the log, and the log then grows past the saved offset, the client goes on from there and misses records, with no warning. The offset lives in PostgreSQL, so it may outlive the Kafka that it came from.

While the log is shorter than the offset, Kafka answers with error 1 and the client stops. The problem is only a log that has grown.

## Options

- **Accept it, and only write it down.** Records would be lost in silence, which is what this project does not do.
- **Ask Kafka for the identity of the topic.** It needs a newer version of Metadata, with its codec and its proofs. It would not see a log that lost its end, since the topic is the same.
- **Read again the last record that was saved**, and compare it.

## Decision

`consumer_offsets` also keeps the last record before the offset: its offset, its time and its key. They change in the same command as `next_offset`.

When the consumer starts and there is a saved offset, it asks Kafka from that last record, and not from the next one. The first record that comes has to have the same offset, time and key. If it does, the consumer leaves it out and goes on. If not, it stops with an error of its own, and saves nothing.

**The way out is by hand.** The topic gets another name, in the producer and in the consumer, and the producer starts again, so that it sends the past week again. The new name has no offset, so it is read from the start.

## Consequences

- The versions that come again change nothing in the tables, since the first arrival counts.
- With a new name, the refused records of the two logs do not mix. With the same name, two of them could have the same offset, and the second one would give error `23505` and stop the consumer.
- It only looks when the consumer starts. If Kafka loses the end of the log while the consumer runs, and the log grows before it connects again, nothing shows it until the next start.
- If the last record is no longer in the log, the consumer stops, even with nothing lost. Our topic keeps everything and has no compaction, so that does not happen here.
- Two different records with the same offset, time and key would not be told apart.
- The producer remembers in memory what Kafka confirmed. After Kafka loses records, it has to be started again.
- [Decision 47](0047-a-row-that-is-already-there.md) changes how it stops at a refusal that is already there: with an error of its own, and not with `23505`.
- The name of the topic is `TREMOR_TOPIC`, for the producer, the consumers and `create-topic` ([settings](../consumer.md#settings)).
