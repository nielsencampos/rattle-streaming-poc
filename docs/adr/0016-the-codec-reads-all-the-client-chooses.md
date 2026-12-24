# 16. The codec reads every batch, and the client chooses what to hand over

**English** · [Português (Brasil)](0016-the-codec-reads-all-the-client-chooses.pt-BR.md) · [Español (Latinoamérica)](0016-the-codec-reads-all-the-client-chooses.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

A Fetch response carries record batches v2, and Kafka 4.4.0 reads them in three places. `ByteBufferLogInputStream.nextBatch` splits the bytes into batches, `DefaultRecordBatch` and `DefaultRecord` read one, and the consumer, `CompletedFetch`, chooses what reaches the application. Three cases need a rule:

- The broker respects its limit of bytes, so the last batch may come cut. `nextBatch` stops there without an error. It still refuses a declared length below 14, and a magic that is not 0, 1 or 2 once it has arrived.
- The broker sends whole batches. A batch may start before the offset asked for, and its first records then come too. The captured response from offset 2 has the records of offsets 0 and 1.
- A control batch marks the end of a transaction. `CompletedFetch` never hands it over, but it moves the next offset past it.

## Options

- **The cut batch:** refuse it, as an error; stop without an error and check what has arrived as Kafka does (a length of at least 14); or stop without an error and check a length of at least 49, since the smallest batch v2 has 61 bytes, 12 of them before the length counts.
- **The records before the offset and the control batches:** the codec drops them, which needs the offset asked for and has to keep the last offset of a dropped batch; or the codec gives everything, and the client of Phase 3 chooses.

## Decision

- A cut last batch is not an error. The codec gives the whole batches, and `cut`, the bytes after them. In those bytes it checks what has arrived: a declared length of at least 49, and a magic of 2 once it is there. That is stricter than Kafka, which takes from 14 to 48 in a cut batch. No broker writes a batch so small.
- The codec gives every whole batch, control batches too, with `control` set, and every record, those before the offset too. The client of Phase 3 skips the records below the offset it asked for, and hides the control batches.

## Consequences

The codec stays bytes in and values out (ADR 1), and the proofs say that it gives exactly what the bytes hold. These rules come from Kafka and nothing proves them. The client of Phase 3 has to follow them:

1. A `cut` above 0 with no whole batch must not lead to the same request again, forever: it is an error. A corrupt length looks the same, since its batch seems cut.
2. The next offset to fetch is `base_offset + last_offset_delta + 1` of the last batch, and not the offset of its last record. That holds even with no record or in a control batch. This sum, and `base_offset + offset_delta` of a record, may not fit in an int64: whoever adds checks.
3. With `log_append_time`, the time of every record is `max_timestamp`. Without it, it is `base_timestamp + timestamp_delta`.

One batch that is bad, with a wrong CRC32C for instance, is an error for the whole response, and no record comes out, not even those of the good batches before it.
