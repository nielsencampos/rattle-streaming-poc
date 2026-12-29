# 64. PostgreSQL writes the answer

**English** · [Português (Brasil)](0064-postgresql-writes-the-answer.pt-BR.md) · [Español (Latinoamérica)](0064-postgresql-writes-the-answer.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

Three MCP servers answer the same questions, and the [plan](../plan.md#a-rehearsal-of-the-mcp-servers) compares their answers. Each answer is a JSON text with times, decimals and names of places. Each language writes these in its own way: the JSON of Go, for example, always changes the character U+2028, and the one of Python does not. The one in Rattle would also have to read the decimals and the times of PostgreSQL, and write them.

The queries were measured with the whole catalog of the USGS, 4,762,990 events, in a container with 4 cores. There is no index by time or by magnitude.

## Options

- **Each server reads the columns and writes the JSON.** Three programs may differ in each detail, and Rattle has more to prove.
- **Each server has its own SQL, and PostgreSQL writes the JSON.**
- **The three send the same SQL, and PostgreSQL writes the JSON.**
- **An index by time, and another by magnitude,** to answer faster.

## Decision

**The three send the same SQL, from `testdata/mcp-v1/queries/`, and PostgreSQL answers with one text,** which goes to the assistant as it came. Each program has the SQL in its own code, and a test compares it with the file, as in [decision 58](0058-one-command-for-the-rule-of-the-ids.md).

**There is no new index.** These are the times, in milliseconds, of the final SQL:

| Question | Alone | Five at the same time, the slowest |
|---|---|---|
| One event, or its revisions | less than 2 | - |
| Search in a month | 145 | - |
| Search in a year | - | 1,120 |
| Search in everything | 700 | 4,490 |
| The largest of all time | 335 | 1,760 |
| Counts by day, in a year | 155 | - |
| Counts by magnitude, of all time | 525 | 3,740 |
| Refused records | 50 | - |
| How recent the data is | 230 | 1,590 |

The limit is 5 seconds. An index would make some of these faster, and each event that the consumer saves slower.

**Three things in the SQL are there because of the time.** The first draft of the search took 2 seconds, and five of them at the same time passed the limit:

- A limit that comes as a text is inside a `SELECT`, so that PostgreSQL reads it once, and not for each row.
- The list is `MATERIALIZED`. It is used twice, and PostgreSQL ran the whole search twice.
- Only the IDs are put in order. The other columns come after.

**Each query starts with `SELECT`,** since the client in Rattle takes no other as a question ([decision 35](0035-a-signal-does-not-stop-a-save.md)). A `WITH` goes inside it, where PostgreSQL refuses one that writes.

A `WITH` outside, before the `SELECT`, would be easier to read, and gives the same answers in the same time. But the client would then have to take a question that starts with `WITH`, and one of these may change rows:

```sql
WITH changed AS (UPDATE earthquakes SET place = '' RETURNING *) SELECT * FROM changed
```

- **For `tremor_mcp`,** PostgreSQL would still refuse it: this user can only read.
- **For the consumer in Rattle,** it would not. It uses the same client, and its user can insert and update. What the client refuses is the only barrier there.
- **Inside a `SELECT`,** PostgreSQL refuses a `WITH` that writes, for any user.

The price is one more level of indentation. It does not close everything: a `SELECT` may still call a function that writes (decision 35).

## Consequences

- The servers do not check each other in the SQL: a mistake in it is in the three. `cases.json` has the answers over rows made on purpose, and the rehearsal compares with SQL written apart.
- The JSON writer of Rattle still has work: the text of PostgreSQL goes inside another JSON, that of the protocol.
- The examples were tried too: each query was broken in one place, 60 times in all, and the answers of `cases.json` noticed each one.
- To be proved in Rattle: the only SQL that goes out is the one written in the program, and the values go apart from it. What PostgreSQL answers is only tested.
- Search in everything, five at once, is close to the limit. On a slower machine it may pass it, and then the assistant gets a sentence that asks for less.
- **Not checked:** a table that the consumer is writing to, and data that is not in memory with this final SQL. The mini PC was checked later, in the [rehearsal](../journal/phase-6.md#the-rehearsal-the-servers-with-no-ai).
