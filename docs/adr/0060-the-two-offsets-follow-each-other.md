# 60. The two offsets of a row follow each other

**English** · [Português (Brasil)](0060-the-two-offsets-follow-each-other.pt-BR.md) · [Español (Latinoamérica)](0060-the-two-offsets-follow-each-other.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

A row of `consumer_offsets` has the next offset to read, and the last record before it ([decision 41](0041-the-consumer-recognizes-the-log.md)). The three consumers always write the second plus 1 in the first ([decision 56](0056-the-proof-says-the-commands-the-tables-test-the-sql.md)). But nothing in the database asked for that, and somebody may change a row by hand.

The general review tried a row with `next_offset` 9 and `last_record_offset` 4, with a real Kafka and a real PostgreSQL:

| Consumer | What it did |
|---|---|
| Python and Go | Read from offset 4, left out the records from 5 to 8 with no word, and said in the log that 7 records were saved, when only 3 were |
| Rattle | Stopped |

So records could be lost in silence, which is what this project does not do.

## Options

- **Leave it as it is.** No consumer writes such a row.
- **Each consumer checks the row when it starts,** as the one in Rattle does. It is the same rule in one more place for each program, and a new program may forget it.
- **The database refuses the row.**
- **Count in the log only the records that went to the database.** The number would be right in this case, and wrong in another: a part that goes on from its middle is told whole, once ([decision 42](0042-after-not-known-read-the-offset.md)).

## Decision

**The table refuses the row:** `CHECK (next_offset = last_record_offset + 1)`, in the migration 0005. It is for whoever writes there, also by hand.

**If there is already a wrong row, the migration fails** and changes nothing. It does not correct the row, since it cannot know which of the two offsets is right, and records may be missing.

**The code that counts the records in the log does not change.**

## Consequences

- The row of the table above can no longer be made while the rule is there. Python and Go still have no check of their own: whoever drops the rule brings the problem back.
- Whoever changes the offset by hand has to change both numbers. If the last record is not the one of the log, the consumer stops at its next start (decision 41).
- The one in Rattle still stops at such a row. To test it, `scripts/check_try.py` takes the rule away in the database of that one group of cases.
- If the migration fails, somebody has to look at the row. The way out of decision 41 also works here: another name for the topic, and the producer starts again.
