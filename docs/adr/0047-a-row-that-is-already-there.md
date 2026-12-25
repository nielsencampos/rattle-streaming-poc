# 47. A row that is already there sends the consumer to the offset

**English** · [Português (Brasil)](0047-a-row-that-is-already-there.pt-BR.md) · [Español (Latinoamérica)](0047-a-row-that-is-already-there.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

[Decision 42](0042-after-not-known-read-the-offset.md) has a case that passes by itself: the first `COMMIT` still waits, the new connection reads the old offset and tries the same part again. The decision counts on the command of the offset changing 0 rows.

But that command is the last one of the part. A real PostgreSQL 19, with a `COMMIT` that waited for a standby server that does not exist, answered this to the second try, once for each case:

| What the part has | A plain `INSERT` | With `ON CONFLICT DO NOTHING` |
|---|---|---|
| A refused record | Error `23505`, in `rejected_events` | 0 rows, and then 0 rows in the offset |
| The first offset of all | Error `23505`, in `consumer_offsets` | 0 rows |

By [decision 30](0030-which-errors-of-postgresql-pass.md), `23505` stops the consumer. By [decision 44](0044-when-docker-starts-it-again.md), Docker does not start it again. So a restart at a bad moment would stop the service, with nothing wrong in the data.

## Options

- **Add `23505` to the errors that pass.** It would also hide a real defect, tried again without end.
- **The command of the offset first.** It would find out before the others. But the rule that is going to be proved in Rattle has the offset as the last command ([decision 40](0040-a-large-response-is-saved-in-parts.md)).
- **`ON CONFLICT DO NOTHING`,** and count the rows.

## Decision

Each `INSERT`, of a refusal and of the first offset, has `ON CONFLICT DO NOTHING`. The one of `rejected_events` does not say on which columns: to say it, the user of the consumer would need to read the table, and it may only write.

**0 rows, in a refusal or in the offset, undo the part.** The function then reads the offset in a new connection, as in decision 42, and does what its table says, with one difference: if a refusal was already there and the offset is still the one before the part, the consumer stops with an error.

That last case is not a `COMMIT` that waits. PostgreSQL only answers 0 rows after the other transaction has ended, and the offset moved with it. So the refusal came from another log with the same name, or somebody changed the offset by hand ([decision 41](0041-the-consumer-recognizes-the-log.md)).

## Consequences

- This corrects decision 41, which counted on the error `23505` to stop the consumer. It still stops, now with an error of its own.
- The number of rows of each refusal has to be read, and not only the one of the offset. Without that, a refusal could disappear in silence.
- It is for the three consumers, since the SQL is the same.
- The table above came from throwaway programs, with only the two tables of the case. The tests of the consumer repeat both cases with the real ones, and also the refusal of another log.
