# 23. What the client checks in the records, and what it hands over

**English** · [Português (Brasil)](0023-what-the-client-checks-and-hands-over.pt-BR.md) · [Español (Latinoamérica)](0023-what-the-client-checks-and-hands-over.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

The codec gives every batch and every record that came ([decision 16](0016-the-codec-reads-all-the-client-chooses.md)), and the client chooses. Phase 5 also needs the time of each record, to know when each version of an event entered Kafka. Three questions were open: which time, what to do with numbers that do not make sense, and how much a fault costs.

A repeated offset is not only a theory. For a batch v2 that is not compressed, Kafka's `LogValidator` (`assignOffsetsNonCompressed` and `validateBatch`) checks the count in the header of the batch, but not the `offset_delta` of each record. So, from reading the code, a producer with a bug may send every record with the delta 0, and the broker takes it. Kafka's own consumer, `CompletedFetch`, would hand over the first one and skip the others without a word. A real Kafka 4.4.0 took such a batch, in pull request 6.

## Options

- **A record that is repeated or out of order:** skip it, as Kafka's consumer does; or stop.
- **A sum that does not fit in 64 bits:** let it wrap around, as Java does; use the nearest number; or stop.
- **A record with no time:** refuse it; hand over -1; or say that there is none.
- **After a fault:** hand over the good records before it; or none of the response.

## Decision

**What comes out:** every record at or after the offset asked for, in order, but for those of control batches, each with its offset, time, key, value and headers. The next offset is the one after the last batch, even a control batch or one with no record. A response with no batch and no byte cut is normal: no record, and the same offset again.

**The time**, in milliseconds: with the time of the log, the highest of the batch; without it, the first of the batch plus the delta of the record. Kafka writes -1 for "no time", and the client says that there is none. Any other number comes out as it is, a negative one too.

**What stops the client**, each with its own error, which says the offset:

| Error | When |
|---|---|
| `BatchOrder` | a batch starts before the end of the one before it, or below 0 |
| `BatchEnd` | a batch ends before its start |
| `NextOffset` | the offset after a batch does not fit in 64 bits |
| `RecordOffset` | the offset of a record does not fit in 64 bits |
| `RecordOrder` | a record is repeated, out of order or outside its batch |
| `Time` | the time of a record does not fit in 64 bits |
| `OnlyCut` | only the start of a batch came |
| `Behind` | every batch ends before the offset asked for |

**Where it looks:** a record before the offset asked for is checked too, but for its time, which nobody gets. Of a control batch, only its start and its end are checked, and not what is inside.

**One fault, no record.** The good records that came before it, in the same response, are not handed over either. Nothing is lost, since the offset does not move.

**The settings:** a `max_wait_ms` or a `min_bytes` below 1 is also refused, since the client would ask an empty topic again and again without a pause.

## Consequences

- A bad batch in the log stops the client at the same place each time, until someone looks. The error says where. Kafka's consumer would go on, with records missing.
- Three records with the delta 0 were sent to a real Kafka. `kafka-dump-log.sh`, which reads the file of the broker, shows the three at offset 0. This client stops, and hands over none. The consumer in Java hands over the first, and skips two without a word. `librdkafka` hands over the three.
- The cost of stopping is that one such batch holds the whole partition, and a new run stops at the same place. The way out is by hand: look at the batch with `kafka-dump-log.sh`, decide what to do with its records, and start the client from the offset after it. In the test, that was offset 3, and it went on.
- If the decoder refuses a batch, as with a compressed one, the offset in the error is the one that was asked for, and good batches may come between it and the bad one.
- The good records before a fault wait too, up to a whole response of them.
- `published_at` may not be null in the plan, and a record may come with no time. Our producer always sends one. [Decision 39](0039-what-is-refused-and-what-stops.md) refuses the other case.
- It is proved that `choose` gives exactly this, for any response, and that the records come in order, that none that is wanted is missing, and that the next offset moves on if any batch came. That the broker sent all that it has is an assumption.
