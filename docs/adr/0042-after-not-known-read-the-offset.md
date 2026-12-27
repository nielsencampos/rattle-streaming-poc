# 42. After "not known", the offset is read first

**English** · [Português (Brasil)](0042-after-not-known-read-the-offset.pt-BR.md) · [Español (Latinoamérica)](0042-after-not-known-read-the-offset.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

`save` may end with "not known": `COMMIT` may have gone out, and no answer came. [Decision 35](0035-a-signal-does-not-stop-a-save.md) says what protects the data, which is the `WHERE` with the offset that was read. It does not say what the function answers to the Kafka client, which only knows `Saved`, `TryAgain` and `Stop`.

There is one more case. The first `COMMIT` may still be waiting. The new connection reads the old offset, tries the same part again, and then changes 0 rows, because the first one ended in the meantime. That is not an error, and nobody else is there.

## Options

- **Stop, and let the next start read the offset.** Each lost connection at a bad moment would stop the service.
- **Try the part again at once.** The `WHERE` protects the data, but the function would never know that the part is saved.
- **Read the offset, and decide by it.**

## Decision

After "not known", and also when the command of the offset changes 0 rows, the function opens a new connection and reads the offset before anything else:

| The offset in the database | What it means | What the function does |
|---|---|---|
| The one after the part | The part is saved | Goes on |
| The one before the part | It is not saved, or not yet | Tries again |
| Inside the part | The records before it are saved | Goes on from there |
| Any other | Somebody else moves the offset | Stops, with an error |

If it cannot read it, it answers `TryAgain`, and the next call starts with that same reading. For the first part of all, "before" is having no row there. If the row is there after all, with exactly the offset of the first record of that part, nothing of the part is saved: the function goes on from there.

The other ends follow [decision 30](0030-which-errors-of-postgresql-pass.md): a lost connection, a time limit or an error that passes gives `TryAgain`, and any other gives `Stop`.

## Consequences

- If another consumer saved exactly the same part, the function says that it is saved. That is true: the records are there, once.
- The offset may be inside the part after a restart. The program is killed while its `COMMIT` waits, the new one reads the old offset, and gets more records from Kafka than the first one had. Then the first `COMMIT` ends. Stopping there would stop the service for good, with nobody else there. This came from reading the rules. On 2026-12-27 it was run, with the program and real servers, and it went on from there: `scripts/check_outages.py` does it each time, in the first part of all, in one with no refused record and in one with them.
- The [plan](../plan.md) says that the consumer stops if the offset is not the one that it confirmed. This decision says when that is.
- Two consumers at the same time may make each other stop. That is better than two that go on without knowing.
- To be proved: the function only says that a part is saved after an answer of PostgreSQL that says so, to `COMMIT` or to the reading of the offset.
- This decision asked for a test that takes the `WHERE` away and sees the same event twice. **Corrected on 2026-12-27:** nobody sees that. In the restart above, the new program waits for the rows of the old one. Then it writes the same events, and a version that is already there changes nothing. A refusal that is already there undoes the part before the command of the offset. So the tables and the log are the same with no `WHERE`, and only the number of connections shows it: the right program opens another one to read the offset. The `WHERE` is still needed, for when somebody else moves the offset. With no `WHERE`, the program writes its own over it and says that the part is saved. With it, the command changes 0 rows, and the program reads the offset and stops. `scripts/check_try.py` sees that difference.
- [Decision 47](0047-a-row-that-is-already-there.md) corrects this one: before the command of the offset, a refusal that is already there would give an error that stops the consumer. So would the row of the first offset.
- [Decision 59](0059-the-eight-seconds-are-of-the-whole-try.md) says how the program does this reading, and how long it may take. The `COMMIT` that ends in the middle of a part was tested there.
