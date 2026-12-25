# 6. An event may change its ID

**English** · [Português (Brasil)](0006-an-event-may-change-its-id.pt-BR.md) · [Español (Latinoamérica)](0006-an-event-may-change-its-id.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The USGS says that the `id` of an event is the preferred one at that moment, and may change. The field `ids` lists all of them. On 2026-12-23, 1,370 of the 10,820 events of the past 30 days had more than one ID.

## Options

- **Ignore it.** The same earthquake would be in the table twice, each time its ID changed.
- **One ID of our own.** The most correct one. It needs a second table, and a merge when two IDs turn out to be the same event.
- **Mark the old row.** `superseded_by` says which ID took its place.

## Decision

We mark the old row. The message carries the other IDs. In the same transaction as the upsert, the row with the latest `updated_at` is the current one, and the others point to it. Queries read only the rows with no `superseded_by`.

## Consequences

- Nothing is deleted, so the history of the change can be seen.
- If the USGS goes back to the first ID, its row becomes current again.
- If an old version arrives late, it is saved already pointing to the current row.
- Every query has to leave out the old rows. A view does it, so that nobody forgets.
- The feed does not say when an event was deleted. In the final version, a deleted event stays in the table.
- [Decision 43](0043-an-old-id-points-to-the-current-one.md) adds what happens when a message does not mention an ID that was linked before, and when two versions have the same time.
