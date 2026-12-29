# Message format

**English** · [Português (Brasil)](message-format.pt-BR.md) · [Español (Latinoamérica)](message-format.es-419.md)

Each message of the topic `earthquakes` is one version of one earthquake, in bytes. The producer, in Python, writes it, and the consumers, in Rattle, Python and Go, read it. This page is the contract between them.

The key of the message is the `event_id`, in UTF-8. The value is version 1 of this format: big-endian numbers, only integers, and the fields in this order, with nothing between them.

| Byte | Field | Type | What it is |
|---|---|---|---|
| 0 | `version` | `u8` | Always 1. |
| 1 | `flags` | `u8` | Bit 0: there is a magnitude. Bit 1: there is a depth. The others are 0. |
| 2 | `updated` | `i64` | When the USGS last changed the event, in ms since 1970, in UTC. |
| 10 | `time` | `i64` | When the earthquake happened, in ms since 1970, in UTC. |
| 18 | `latitude` | `i32` | Millionths of a degree. Negative is south. |
| 22 | `longitude` | `i32` | Millionths of a degree. Negative is west. |
| 26 | `depth` | `i32` | Meters. Negative is above the reference level. 0 if bit 1 is off. |
| 30 | `magnitude` | `i16` | Hundredths. It may be negative. 0 if bit 0 is off. |
| 32 | `event_id` | string | The preferred id, equal to the key. |
| - | `other_ids` | array of strings | The other ids of the same event, in the order of the USGS, with no repetition. |
| - | `place` | string or null | A place near the event. |
| - | `magnitude_type` | string or null | How the magnitude was calculated, such as `ml`. |
| - | `event_type` | string | Such as `earthquake` or `quarry blast`. |
| - | `status` | string | `automatic` or `reviewed`. |
| - | `network` | string | The network that is the preferred source, such as `us`. |

- **String:** the size in bytes, as an `i16`, and then the text in UTF-8. A null one has size -1 and no text. An empty one has size 0.
- **Array:** how many items, as an `i32`, and then each one. An empty one has 0 items, and is never null.

These are the strings and arrays of the older versions of the Kafka protocol, with one difference: here only -1 is null, and any other negative size is an error. So the Rattle code that reads the strings of Kafka does not serve here, and only the one that reads numbers and bytes is shared ([ADR 50](adr/0050-the-proof-is-against-how-a-message-is-written.md)).

## What a decoder refuses

Each event has only one way to be written. A decoder refuses the whole message in these cases:

- The version is not 1, or a flag other than bits 0 and 1 is on.
- A missing number is not 0.
- A string or an array has a negative size, except -1 in the strings that may be null.
- A text is not UTF-8.
- The message ends too early, or there is any byte left at the end.

A text may have any character of Unicode, even the character zero, which PostgreSQL refuses in a `text`. The consumer has to check it.

An ID that is repeated among the `other_ids`, or that is the `event_id` itself, is not refused. The producer never writes one, and it would change nothing in the tables.

## What a consumer refuses, and in which order

The three consumers follow this list from top to bottom. The first defect found gives the reason, and nothing after it is looked at. The order is: the value, the message, the key, the time of the record, and then the fields in the order of the bytes. The limits themselves are accepted.

| | Reason | When |
|---|---|---|
| 1 | `no value` | The record has no value. |
| 2 | `empty message` | The value has 0 bytes. |
| 3 | `malformed message` | The decoder refuses it, for any of the cases above. |
| 4 | `no key` | The record has no key. |
| 5 | `key is not the event id` | The key and the `event_id` do not have the same bytes. |
| 6 | `no record time` | The record came with no time, which is -1 in Kafka. |
| 7 | `record time out of range` | The time of the record is before the year 1 or after the year 9999. |
| 8 | `updated out of range` | The same, for `updated`. |
| 9 | `time out of range` | The same, for `time`. |
| 10 | `latitude out of range` | Below -90 or above 90 degrees. |
| 11 | `longitude out of range` | Below -180 or above 180 degrees. |
| 12 | `no depth` | The flag says that there is no depth. |
| 13 | `depth out of range` | Below -10 or above 1,000 km. |
| 14 | `no magnitude` | The flag says that there is no magnitude. |
| 15 | `magnitude out of range` | Below -3 or above 10. |
| 16 | `empty event id` | The `event_id` has 0 bytes. |
| 17 | `event id too long` | The `event_id` has more than 255 bytes. They are bytes, and not characters. |
| 18 | `character zero in a text` | Any text has the character zero, also one of the `other_ids`. |

**The version comes between 2 and 3.** If the first byte is not 1, the consumer stops at that message and refuses nothing, even if the rest is also wrong ([ADR 39](adr/0039-what-is-refused-and-what-stops.md)).

The years 1 to 9999 go from -62,135,596,800,000 to 253,402,300,799,999 ms. The reason goes to `rejected_events` exactly as it is here, in English. [ADR 46](adr/0046-the-first-defect-gives-the-reason.md) says why it is like this.

## From the feed to the message

- **Numbers** are read as decimals, never as floating point, so what is rounded is exactly what the USGS wrote.
- **Rounding:** latitude and longitude to 6 decimal places, depth to 3 and magnitude to 2. A tie goes to the even digit: 2.345 is 234 hundredths, and 2.355 is 236.
- **The rounding comes before the limits.** A latitude of 90.0000004 arrives as 90, which is valid.
- **Impossible values** go on: a magnitude of 99 is refused by the consumer, and not by the producer.
- **An event that does not fit,** because it lacks a required field or a number is too large, or its message has more than 900,000 bytes, is logged, counted and left out. The others go on.

## An example

The event `av94561928`, with a negative magnitude, takes 110 bytes:

| Bytes | Field | Value |
|---|---|---|
| `01` | `version` | 1 |
| `03` | `flags` | magnitude and depth |
| `000001a2a0537c0a` | `updated` | 1,797,986,155,530 ms |
| `000001a2a028b858` | `time` | 1,797,983,352,920 ms |
| `03939f17` | `latitude` | 60.006167° |
| `f6dff743` | `longitude` | -153.094333° |
| `00001388` | `depth` | 5,000 m |
| `ff9d` | `magnitude` | -0.99 |
| `000a 61763934353631393238` | `event_id` | 10 bytes: `av94561928` |
| `00000000` | `other_ids` | no items |
| `001e 3631206b6d20454e45206f6620506564726f204261792c20416c61736b61` | `place` | 30 bytes: `61 km ENE of Pedro Bay, Alaska` |
| `0002 6d6c` | `magnitude_type` | 2 bytes: `ml` |
| `000a 65617274687175616b65` | `event_type` | 10 bytes: `earthquake` |
| `0008 7265766965776564` | `status` | 8 bytes: `reviewed` |
| `0002 6176` | `network` | 2 bytes: `av` |

`testdata/message-v1.json` has this example and others: `valid` has the event of the feed, the fields and the bytes, and `invalid` has bytes that must be refused. The tests in Python, in Go and in Rattle use this file.

`testdata/records-v1.json` has a whole topic for the three consumers: records to save and to refuse, with the reason of each one, records with two defects, IDs that change, and an unknown version near the end. It also has the tables that they have to leave in an empty database.

To see the messages of the topic, run `uv run --env-file ../.env show-messages --last 5` in `python/`.
