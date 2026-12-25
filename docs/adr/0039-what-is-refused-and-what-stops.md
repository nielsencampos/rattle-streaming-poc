# 39. What is refused, and what stops the consumer

**English** · [Português (Brasil)](0039-what-is-refused-and-what-stops.pt-BR.md) · [Español (Latinoamérica)](0039-what-is-refused-and-what-stops.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The validator may refuse an event, and [the message format](../message-format.md) says which bytes a decoder refuses. Nothing said which of them go to `rejected_events` and which stop the consumer. The difference matters: whatever stops it does so again at each start, and what PostgreSQL refuses stops it too, by [decision 30](0030-which-errors-of-postgresql-pass.md).

A real PostgreSQL 19 was asked, once for each case, what it does with values that the message allows:

| Value | Answer |
|---|---|
| An ID of 2,600 random bytes | Saved |
| An ID of 2,800 random bytes | Error `54000`: it does not fit in the index |
| The largest time of 64 bits | Error `22008`: out of range |

The message may also come with no depth, and the column does not accept that. And a record may come from Kafka with no time, while `published_at` may not be null ([decision 23](0023-what-the-client-checks-and-hands-over.md)).

## Options

- **Stop at anything strange.** One bad message holds all the others.
- **Refuse everything strange, and go on.** With a new version of the message, every event would be refused until somebody looked.
- **Stop only at what the next messages will also have.**
- **For a record with no time:** the time of the consumer in its place; a column that may be null; or refuse it.

## Decision

**An unknown version stops the consumer.** It is a message that a newer producer wrote, and the others will be like it. The offset stays at that message, as [decision 17](0017-the-function-says-how-far-it-saved.md) says.

**Everything else is refused, with its reason, and the consumer goes on:**

- A message with no bytes, or of version 1 that the decoder refuses.
- A record with no value, whose `payload` is saved with no bytes.
- A key that is missing or is not the `event_id`.
- A record with no time.
- An event with no magnitude or no depth, or with a number outside the limits of the [plan](../plan.md).
- An `event_id` that is empty or has more than 255 bytes.
- A text with the character zero, also among the other IDs.
- A time before the year 1 or after the year 9999: the one of the event, of its version or of the record.

The reason is one of a fixed list of texts. It never has a part of the message.

## Consequences

- This narrows decision 17, which spoke of any message that cannot be read.
- The version is only the first byte. So a message of random bytes, from another program, may also look like an unknown version and stop the consumer, until somebody looks. Only our producer writes to this topic.
- Nothing disappears: the bytes are in `rejected_events`, and each refusal is a line of the log.
- A producer that writes every message wrong would fill `rejected_events`, and the consumer would not stop. The log and the table show it.
- An earthquake whose record has no time is not in `earthquakes`. Our producer always sends one, so it would be a defect to look at.
- The IDs of the USGS seen so far have about 10 characters. The limit of 255 is ours, and far below what the index takes.
- To be proved: only an event inside all these limits becomes a command that writes in `earthquakes`.
- [Decision 46](0046-the-first-defect-gives-the-reason.md) has the list of the reasons, and which one counts when there are two.
