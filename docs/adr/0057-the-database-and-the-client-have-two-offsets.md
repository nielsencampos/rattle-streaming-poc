# 57. The database and the client of Kafka have two offsets

**English** · [Português (Brasil)](0057-the-database-and-the-client-have-two-offsets.pt-BR.md) · [Español (Latinoamérica)](0057-the-database-and-the-client-have-two-offsets.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

Kafka's client asks the function that saves how far it saved, and the proof wants that answer to be exactly the position of the program ([17](0017-the-function-says-how-far-it-saved.md)). But the database always has the offset after the last record that was saved, and never the next offset of the client ([56](0056-the-proof-says-the-commands-the-tables-test-the-sql.md)). The two are different when the end of a response has nothing to read. With the records 10, 11 and 12, and marks of transactions at 13 and 14, the database has 13 and the client goes on from 15.

The program also has to decide what to do after a try that did not say that it saved. The rules are in the decisions [40](0040-a-large-response-is-saved-in-parts.md), [41](0041-the-consumer-recognizes-the-log.md), [42](0042-after-not-known-read-the-offset.md) and [47](0047-a-row-that-is-already-there.md), in words.

## Options

- **Tell the client the offset of the database.** With `TryAgain` it would wait 1 second for nothing, and `Saved` always means the next offset of the client.
- **Write the next offset of the client in the database.** Decision 56 says no: the last record before the offset would no longer be the one next to it.
- **Keep two numbers, and prove that no record is between them.**

## Decision

**Two numbers.** The program keeps the offset of the database, for the `WHERE` of the next part, and the position that it told the client. After a part:

- With all the records saved, it answers `Saved`, and the position is the next offset of the client.
- With some of them saved, the answer has the offset of the first record that is not saved, also when that one is of an unknown version.

**The decisions are functions with no IO**, in `rattle/consumer`: `take_part` cuts the next part, `is_last` recognizes the last record, `settle` is the table of the decisions 42 and 47, and `saved_up_to` is the answer to the client. The program only does what they say.

**The order is not checked while running.** The contract of the client already gives records whose offsets grow, and a lemma says that this is what `take_part` asks for, also of the records that are left after a part. Decision 56 left this open.

## Consequences

- Proved, for any records: a part has the first ones, in order, at least one and at most what was asked. It only ends before that at the end of the records, or before one of an unknown version. The error of an unknown version only comes when it is the first record, and so everything before it is already saved.
- Proved: `settle` only says that a part is saved if the offset that was read is the one after its last record. With an offset in the middle, the records before it are the ones that it counts, and the others, at least one, may be a part after it.
- Proved: what the client is told is between the start and the next offset. All that is saved is before it, and all the rest is at it or after it. After a part of these records is saved, it is never less than the offset of the database, and none of them is between the two.
- Not proved here: that the offset that was read is the one that the database has, and that the program asks these functions. That comes with the program.
- After a restart, the client reads the marks of transactions again, which does no harm.
