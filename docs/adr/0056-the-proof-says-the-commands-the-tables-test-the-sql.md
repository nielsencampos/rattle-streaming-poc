# 56. The proof says which commands a part has, and the tables test the SQL

**English** · [Português (Brasil)](0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md) · [Español (Latinoamérica)](0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The consumer in Rattle turns a part of the topic into the commands of one transaction. The rules are in the decisions [5](0005-the-offset-lives-with-the-data.md), [40](0040-a-large-response-is-saved-in-parts.md), [43](0043-an-old-id-points-to-the-current-one.md) and [47](0047-a-row-that-is-already-there.md). A proof can speak of the commands and of their values, but not of what PostgreSQL does with a text of SQL. And the SQL is where the consumers in Python and Go had their slowest mistakes ([48](0048-how-python-sees-time-and-errors.md) and [51](0051-how-go-sees-postgresql.md)).

## Options

- **Copy the SQL of Python or of Go.** A mistake in one would be in all, and the comparison would not see it.
- **A test that compares the texts of the SQL.** Two different texts may do the same, and what matters is what stays in the tables.
- **A model of PostgreSQL in the proof.** Much more to write and to trust than the six commands.
- **SQL written again from the texts, commands with proof, and tables tested with a real PostgreSQL.**

## Decision

`rattle/consumer` has no IO. `read` asks the validator what to do with a record, `rows` gives the commands of a part, and `STATEMENTS` has the six texts of SQL, written from the decisions and from the [data model](../data-model.md), without looking at the ones of Python and Go.

- **An event** has three commands: the earthquake, if it is newer, the version, and the rule of the IDs. **A refusal** has one, which has to add exactly 1 row. A record with no value is refused with a `payload` of 0 bytes, and not with a null.
- **The offset** is the last command, and has to change exactly 1 row. It is always the one of the last record of the part plus 1. If the last record has no time or no key, a null goes in its place.
- **The records of a part come in order,** and who calls `rows` has to prove it: the first offset is not before the one that the database has, and each other one is after the one before it. Gaps are allowed. `rows` does not sort them and does not look for the largest offset, since that would hide a mistake.
- **The numbers go as integers,** as in the message, and the SQL makes them decimals. The IDs go as one `text[]` in binary.
- **The rows are looked for by arrays,** and not by `join`, and nothing says `IS NOT NULL` about `superseded_by`.

## Consequences

- Proved: each record has all its commands in the part, in order; a command that saves an earthquake always has the values of an event inside all the limits; the offset is the last command, and no other one is of the offset; the values are the ones of the record, with the times in microseconds since 2000, and none overflows. A record of an unknown version never enters a part.
- From the order it is proved that no record is in a part twice, and that the new offset is after the one that is there. If the contract of the Kafka client does not give the order, the program of the consumer has to check it, and to stop with a clear error.
- [Decision 58](0058-one-command-for-the-rule-of-the-ids.md) changes this for the command of the IDs: the three consumers use the same text, the one in Rattle, and tests compare it.
- The SQL is fixed, in constants of the program. What comes from Kafka is only in the values.
- Not proved: what PostgreSQL does with the SQL, and which column each `$` goes to. The text of the reason of a refusal is not proved either, only tested. With `occurred_at` and `updated_at` swapped in the SQL, the proof accepts. `scripts/check_sql.py` sees it, with a real PostgreSQL 19: the tables of `testdata/records-v1.json` in parts of 1, 7 and 1,000 records, 150 random histories of the IDs, in a database that orders texts in another way, the parts that have to be undone, and how many rows each event reads, also in tables that grew after the plans were made.
- The CI has no compiler of Rattle, so a test program in Python runs these same cases there, with the SQL that it reads from the file in Rattle.
- `rattle/consumer/keeper` is a program only for these tests. Reading Kafka, reading the offset, trying again and the log come with the program of the consumer.
