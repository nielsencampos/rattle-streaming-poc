# 12. A binary message of our own

**English** · [Português (Brasil)](0012-a-binary-message-of-our-own.pt-BR.md) · [Español (Latinoamérica)](0012-a-binary-message-of-our-own.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The consumer, in Rattle, has to read each message with a proof that it never reads out of bounds and never gets a field wrong. The simpler the format, the shorter the proof.

## Options

- **The JSON of the USGS, as it came.** Nothing to write in Python. In Rattle, a whole JSON parser, with numbers in text.
- **Avro or Protobuf.** Ready formats, with tools. Their integers have a variable size, and a schema has to live somewhere.
- **A format of our own,** with integers of a fixed size, and strings as in the older versions of the Kafka protocol.

## Decision

A format of our own, described byte by byte in [the message format](../message-format.md). The Rattle code that reads strings and arrays for Kafka also reads them here. [Decision 50](0050-the-proof-is-against-how-a-message-is-written.md) changed this: only the numbers and the bytes are read by the same code. The first byte is the version.

## Consequences

- No number is a float. Each one is rounded once, in Python, by a documented rule.
- Each event has only one way to be written, so "decode and encode again" can be proved to give the same bytes.
- No ready tool reads these messages. The command `show-messages` does.
- The two languages can come to disagree. The file `testdata/message-v1.json` has examples that both have to follow.
- A new field needs version 2, and the consumer has to know it before the producer sends it.
