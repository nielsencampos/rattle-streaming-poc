# 54. Each defect is defined alone

**English** · [Português (Brasil)](0054-each-defect-is-defined-alone.pt-BR.md) · [Español (Latinoamérica)](0054-each-defect-is-defined-alone.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The validator in Rattle says what to do with a record: save its event, refuse it for one of the 18 reasons of the [message format](../message-format.md#what-a-consumer-refuses-and-in-which-order), or stop. The first defect gives the reason ([decision 46](0046-the-first-defect-gives-the-reason.md)). A definition that asks one thing after the other would be the program again, with the same mistakes.

## Options

- **Prove against a list of questions, in order.** Short, but it repeats the program.
- **Define each defect alone, and the order apart,** as the table of the page does.

## Decision

**`check` gets the time, the key and the value of a record,** and gives `Event`, `Refused` with the reason, or `UnknownVersion` with the number. In an `Event`, the depth and the magnitude are always there.

**`specs/Checked.antt` has three parts:** what each of the 18 defects is, with nothing about the others; their order, as a list; and what each answer means:

- `Refused`: the record has this defect, and none of the ones before it in the list.
- `Event`: the value is a valid message, written with exactly those bytes, its fields and the time of the record are in the event, and the record has none of the 18 defects.
- `UnknownVersion`: the first byte is this number, which is not 1.

**The defects from 4 to 18 only exist in a valid message.** So a record of another version has no defect at all, not even with no key and no time, and it always stops the consumer.

It is proved that `check` always gives an answer that fits, that only one answer fits each record, and that every `Event` is inside all the limits, with an id that is the key.

**A record with no time has to come as `None`.** The Kafka client already turns the -1 of Kafka into that. `check` would take -1 as a date, the last millisecond of 1969.

## Consequences

- A good event can't be refused, and a refusal can't have another reason, unless the definition is wrong.
- A wrong limit, order or text in the definition is not seen by the proof. The records of `testdata/records-v1.json` see it, and so do the tests of each limit.
- The texts of the reasons are only tested, against the ones of that file.
- That the program does not run out of memory or stack is only tested.
- The SQL, the line of the log and the stop are up to the consumer.
