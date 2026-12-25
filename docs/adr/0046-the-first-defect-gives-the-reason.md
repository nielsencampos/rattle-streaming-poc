# 46. The first defect gives the reason

**English** · [Português (Brasil)](0046-the-first-defect-gives-the-reason.pt-BR.md) · [Español (Latinoamérica)](0046-the-first-defect-gives-the-reason.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

[Decision 39](0039-what-is-refused-and-what-stops.md) says that the reason of a refusal is one of a fixed list of texts. No text had the list, nor which reason wins when a message has two defects. Three consumers now read the same topic, and their tables have to be equal ([plan](../plan.md#three-consumers-that-check-each-other)).

The page of the format also said that a decoder refuses a version that is not 1, while decision 39 says that it stops the consumer.

## Options

- **All the defects of a message,** in one text. More to read, and more to keep equal in three languages.
- **Only the first one,** in an order that is written down.
- **For what the decoder refuses:** a reason for each case, or one for all.

## Decision

**Only the first defect counts.** The list has 18 reasons, and is in the [message format](../message-format.md#what-a-consumer-refuses-and-in-which-order), with the order: the value, the message, the key, the time of the record, and then the fields in the order of the bytes. The character zero comes last, with one reason for all the texts.

**One reason for all that the decoder refuses:** `malformed message`. The bytes `01 07` have an unknown flag and also end too early. Which of the two a decoder sees first depends on how it was written, and not on the format.

**The version is looked at before anything else in the message.** If it is unknown, the consumer stops, even with no key and no time.

**A record with no value and one with 0 bytes** have different reasons, since the `payload` is the same in both.

## Consequences

- With `malformed message`, the table does not say what was wrong. The bytes are in `payload`, and can be decoded again.
- A message with two defects shows only one. After the producer is fixed, the other one may show up.
- `testdata/records-v1.json` has each reason alone, and each one with everything after it wrong too. A test compares the reasons of the file with the list of the page, in the three languages.
- A new reason, or another order, changes the page, that file and the three consumers.
