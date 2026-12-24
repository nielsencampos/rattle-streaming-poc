# 15. The codec follows Kafka's own readers, and is tested with a real broker's bytes

**English** · [Português (Brasil)](0015-the-codec-follows-kafkas-readers.pt-BR.md) · [Español (Latinoamérica)](0015-the-codec-follows-kafkas-readers.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The schemas of Kafka 4.4.0 say which fields a message has, but not everything that a reader must do with bytes that are wrong. The proofs say that the decoder gives what the spec says. If the spec and the code are wrong in the same way, the proofs still pass, and a test that uses bytes made by hand can be wrong in that way too.

## Options

- **Read only what the schemas say**, and test with bytes made by hand.
- **Do what Kafka's own readers do**, as their sources show: the generated readers, `TaggedFields.java` and `ApiVersionsResponse.parse`. Test with the bytes of a real broker too.

## Decision

The codec does what Kafka 4.4.0's readers do, and in one place a little more:

- A count of items, in an array or of tagged fields, above the bytes that are left is refused with `TooMany`, before any item is read. Kafka's generated readers refuse it too, before they allocate. A count equal to the bytes left is read.
- Tags of tagged fields must rise, as `TaggedFields.java` checks. The reader that Kafka generates for `ApiVersionsResponse` does not check it, so here the codec is stricter.
- An ApiVersions response with error code 35 is refused with `UnsupportedVersion`, and its body, in the format of version 0, is not read.
- Each error has the field and its position.

The tests use bytes that a real Kafka 4.4.0 sent, in `testdata/kafka-4.4.0/`, captured by `scripts/capture_kafka.py`. That script builds each request by hand from the schemas, and shares no code with the codec. Rattle has no `include_bytes!`, so `scripts/rattle_testdata.py` copies the bytes into `captured.rt`, and a test in Python fails if the copy is old.

## Consequences

- An error made the same way in the spec and in the code shows up in a test with real bytes. Reading the header of ApiVersions as version 1, on purpose, made the test with the real response fail.
- That a count above the bytes left is refused is proved. That nothing else is reserved for a count is only the reading of the code: a `Vec::with_capacity(count)` before that check would still pass the proof and the tests.
- That the decoder never panics is proved. That it does not run out of stack is a test and the reading of the code: a valid response with 60,000 APIs ran out of stack while the APIs were read by recursion, so every count from the input is read by a loop with an invariant.
- New messages bring their captures, and the capture script grows with them.
