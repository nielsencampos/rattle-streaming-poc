# 58. One command for the rule of the IDs

**English** · [Português (Brasil)](0058-one-command-for-the-rule-of-the-ids.pt-BR.md) · [Español (Latinoamérica)](0058-one-command-for-the-rule-of-the-ids.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The three consumers wrote their SQL apart, each one from the texts, so that a mistake of one would not be in all ([decision 56](0056-the-proof-says-the-commands-the-tables-test-the-sql.md)). It worked: the tables came out the same, and the differences showed what each one had missed.

The rule of the IDs ([decision 43](0043-an-old-id-points-to-the-current-one.md)) is the hardest of the commands, and its three texts were different. That matters now for two reasons:

- **The one in Python could read a whole index for each event.** PostgreSQL keeps the plan of a command. If the table had almost no rows when `VACUUM` or `ANALYZE` looked at it, the plan of a session that started after that went through all of `earthquakes_pkey`, and not to `earthquakes_superseded_by_idx`. From a table with 1 row after `ANALYZE`, 2,000 events read 2,109,497 rows. The data was right.
- **Phase 7 compares the programs.** With a different SQL in each one, it would compare the SQL too.

The time of each 1,000 events, with each command in the consumer in Python, 9 runs of 6,000 events:

| The command | Median | From | To |
|---|---|---|---|
| Of Python, before | 0.223 s | 0.190 s | 0.252 s |
| Of Go | 0.217 s | 0.192 s | 0.232 s |
| Of Rattle | 0.201 s | 0.178 s | 0.229 s |

## Options

- **Each one with its own,** and only correct the one in Python. Phase 7 would compare different commands.
- **One text for all the commands.** The others are simple, and nothing showed that they need it.
- **One text only for the rule of the IDs.**

## Decision

**The three consumers use the command of the one in Rattle,** `IDS_SQL` in `rattle/consumer/src/statements.rt`. It was the fastest of the three, by little: the times overlap. Only the form of the parameter changes, and `::text[]` where PostgreSQL needs to know the type. The other commands stay as each one wrote them.

**The text is compared by a test in each language,** which reads the file in Rattle. It leaves out the spaces, the form of the parameter and `::text[]`.

## Consequences

- For this command, this decision replaces the choice of decision 56 of not copying the SQL and not comparing its text.
- **A mistake in this command is now in all three,** and comparing the consumers does not see it. What still sees it does not come from any consumer: the tables of `testdata/records-v1.json`, and a simple model with no SQL, in 150 random histories.
- A change in this command is made in the three consumers in the same pull request, or the test fails.
- In Python, a test counts the rows that are read, by an index or not, from three starts: a new table, an empty one after `VACUUM`, and one with 1 row after `ANALYZE`. With the command of before, the third one fails.
- The other commands of the three do the same. Only Rattle turns the integers into decimals inside the SQL ([plan](../plan.md#a-rehearsal-of-phase-7)).
