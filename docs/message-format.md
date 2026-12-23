# Message format

**English** · [Português (Brasil)](message-format.pt-BR.md) · [Español (Latinoamérica)](message-format.es-419.md)

Each message of the topic `earthquakes` is one version of one earthquake, in bytes. The producer, in Python, writes it, and the consumer, in Rattle, will read it. This page is the contract between them.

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

These are the strings and arrays of the older versions of the Kafka protocol, so the Rattle code of the Kafka client can be used here again.

## What a decoder refuses

Each event has only one way to be written. A decoder refuses the whole message in these cases:

- The version is not 1, or a flag other than bits 0 and 1 is on.
- A missing number is not 0.
- A string or an array has a negative size, except -1 in the strings that may be null.
- A text is not UTF-8.
- The message ends too early, or there is any byte left at the end.

A text may have any character of Unicode, even the character zero, which PostgreSQL refuses in a `text`. The validator has to check it.

## From the feed to the message

- **Numbers** are read as decimals, never as floating point, so what is rounded is exactly what the USGS wrote.
- **Rounding:** latitude and longitude to 6 decimal places, depth to 3 and magnitude to 2. A tie goes to the even digit: 2.345 is 234 hundredths, and 2.355 is 236.
- **The rounding comes before the limits.** A latitude of 90.0000004 arrives as 90, which is valid.
- **Impossible values** go on: a magnitude of 99 is refused by the validator, in Rattle, and not by the producer.
- **An event that does not fit,** because it lacks a required field or a number is too large, is logged, counted and left out. The others go on.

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

`testdata/message-v1.json` has this example and others: `valid` has the event of the feed, the fields and the bytes, and `invalid` has bytes that must be refused. The tests in Python use this file, and the ones in Rattle will use it too.

To see the messages of the topic, run `uv run --env-file ../.env show-messages --last 5` in `python/`.
