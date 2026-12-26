# 50. The proof is against how a message is written

**English** · [Português (Brasil)](0050-the-proof-is-against-how-a-message-is-written.pt-BR.md) · [Español (Latinoamérica)](0050-the-proof-is-against-how-a-message-is-written.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The decoder in Rattle turns the bytes of a record into the fields of [version 1](../message-format.md). [Decision 46](0046-the-first-defect-gives-the-reason.md) needs three cases apart: a message, a malformed one and an unknown version, which stops the consumer. A proof says that the program does what a definition says. If the definition is another decoder, the same mistake may be in both, and a decoder that refuses good bytes also passes.

[Decision 12](0012-a-binary-message-of-our-own.md) says that the Rattle code that reads strings and arrays for Kafka also reads them here. When the decoder was made, that turned out to be wrong: in the messages of Kafka any negative size is a null string, and here only -1 is.

## Options

- **Prove against a definition that reads.** Short, but it repeats the program.
- **Prove against a definition that writes,** and show that reading finds what was written, and nothing else.
- **For UTF-8:** a definition of our own, or the one of Rattle's library.

## Decision

**Three answers.** `decode` gives the message, `UnknownVersion` with the number, or `Malformed`, which does not say what is wrong. No bytes at all are also `Malformed`, but their reason is another one, `empty message`: whoever calls it looks at that first.

**The definition only writes.** `specs/Written.antt` follows the table of the format, field by field, and says which messages are valid: the numbers and the sizes fit, and the texts are UTF-8. It is proved that:

- A message that is given is valid, and is written with exactly the bytes that came.
- Every valid message is found in its bytes, so good bytes are never refused, and two messages never have the same ones.
- `Malformed` means no bytes, or a first byte 1 with no valid message that has those bytes.

**The definition of UTF-8 is the one of Rattle's library,** which follows section 3.9 of the Unicode standard. A mistake in it would be in the program and in the proof. So the tests compare `decode` with Python: all the sequences of 1 and 2 bytes, and the limits of those of 3 and 4.

**Only `rattle/wire` is shared with the Kafka client,** the numbers and the bytes. The strings are read by code of their own. This is what changes in decision 12.

**What is not a defect here:** the character zero, an empty or repeated ID, a number out of the limits and any `status`. The character zero, an empty `event_id` and the limits have a reason in decision 46, and the validator gives it.

## Consequences

- A mistake in the definition, such as two fields in the wrong order, is not seen by the proof. The examples of `testdata/message-v1.json` see it.
- The count of the IDs comes from the message, and it reserves no memory.
- That the program does not run out of memory or stack is only tested, with 100,000 IDs.
