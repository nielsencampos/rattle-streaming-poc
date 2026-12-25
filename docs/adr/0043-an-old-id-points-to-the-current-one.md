# 43. An old ID always points to the current one

**English** · [Português (Brasil)](0043-an-old-id-points-to-the-current-one.pt-BR.md) · [Español (Latinoamérica)](0043-an-old-id-points-to-the-current-one.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

[Decision 6](0006-an-event-may-change-its-id.md) marks the row of an old ID with the one that took its place. It looks only at the IDs of the message. If A becomes B, and then A comes back in a message that does not mention B, both rows would be current, and the same earthquake would show up twice. A real PostgreSQL 19 showed it.

It also did not say what happens when two versions have the same `updated_at`.

## Options

- **Accept it.** We do not know how often it happens.
- **A table of groups of IDs.** The most correct, and one more table with its own rules.
- **Follow the pointers that are already there.**

## Decision

The group of a message is its `event_id`, its other IDs, the rows that these point to, and the rows that point to any of them. In the group, the row with the latest `updated_at` is the current one, and all the others point straight to it. In a tie, the smallest ID wins, byte by byte.

It is one command for each event, after the one that writes its row, in the same transaction.

The migration of Phase 5 makes an index on `superseded_by`, only for the rows that have one.

## Consequences

- No pointer goes to a row that also points to another. So one step is enough to find the whole group, however long the history is.
- The result does not depend on which row was there first. In 150 random histories, with 6 IDs and 12 messages each, it was always the same as that of a simple model in Python.
- An ID that a message mentions, and that has no row yet, is not remembered. If it arrives later in a message that mentions no other, it is a separate event. The USGS usually sends all the IDs each time.
- Without the index, the time for each 1,000 events grew from 0.26 to 0.78 s in the first 6,000. With it, it stayed from 0.21 to 0.26 s. It was one run, with a client in Python.
- Nothing about this is proved: it is SQL. The tests repeat the random histories.
