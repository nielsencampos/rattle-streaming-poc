# Journal of Phase 5: the consumer

**English** · [Português (Brasil)](phase-5.pt-BR.md) · [Español (Latinoamérica)](phase-5.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work. The experiments of this page were throwaway programs outside the project: what matters of them is here.

## Before the first pull request: the recon

2026-12-25. This part was not done on the maintainer's mini PC, but in a container in the cloud with 4 cores and 15 GiB. It has Docker and no Rattle compiler, so nothing here was proved. Programs in Python asked a real PostgreSQL 19.0, and Docker 29.10.2. Each case ran once, unless the text says more.

**What surprised:**

- **A valid message could stop the consumer forever.** The format allows an ID of up to 32,767 bytes, and PostgreSQL refuses one of 2,800 in the index. It also refuses extreme times. This is [decision 39](../adr/0039-what-is-refused-and-what-stops.md).
- **A large batch could never be saved.** 10,000 events in one transaction took 10.02 s, above any limit that `docker stop` allows. This is [decision 40](../adr/0040-a-large-response-is-saved-in-parts.md).
- **An index was missing.** Without it, each 1,000 events took longer than the 1,000 before. This and an ID that comes back alone are [decision 43](../adr/0043-an-old-id-points-to-the-current-one.md).

**The rule of the IDs** was compared with a model of about 10 lines, in 150 random histories. None was different.

**What went wrong:** the assistant told the maintainer, from memory, that `on-failure` does not start a program again after Docker itself restarts. The test showed that it does. This is in [decision 44](../adr/0044-when-docker-starts-it-again.md).

**The question about `libpq`.** Phase 4 saw that it enters a server that does not sign. Before that goes into the report, the maintainer asked to check whether PostgreSQL has to be told. It does not: the source of `libpq` already describes it, and there is a setting that refuses such a server. [Decision 36](../adr/0036-only-a-server-that-signs.md) now says so.

| The false server | `libpq` 18.7, by default | With `require_auth=scram-sha-256` |
|---|---|---|
| Asks for SCRAM, and leaves the signature out | Enters | Refuses |
| Sends a wrong signature | Refuses | Refuses |
| Asks for nothing | Enters | Refuses |

**Not tried:** a computer that really restarts, the speed of the program in Rattle, and how often the USGS sends an ID without the others.

**What the review found.** The first text of [decision 42](../adr/0042-after-not-known-read-the-offset.md) would stop the service for good after a restart at a bad moment, with nobody else moving the offset. It was fixed before the pull request.

The maintainer approved the decisions, which are the ADRs 39 to 44.

## Pull request 2: the migration

2026-12-25, in the same kind of container in the cloud. Migration 0004 adds the times of arrival, the last record of each partition and the index of the replaced IDs. The permissions did not change: they are on whole tables.

**The time and the key of the last record are not what they seem.** The first idea is a `timestamptz` and a `text`. But the consumer also goes past the records that it refuses, and [decision 39](../adr/0039-what-is-refused-and-what-stops.md) refuses, among others, a time out of range and a key that is not the ID. Those columns would not take some of them, and the consumer would stop at a record that it had to refuse. So the time is a `bigint` in milliseconds and the key is a `bytea`. A test saves the largest and the smallest number of 64 bits, and a key that is not UTF-8. The maintainer chose the names.

**The rule of the IDs** is now a test: 150 random histories, with fixed seeds, compared with the model after each message, and not only at the end. The rule was broken on purpose in five ways, one at a time:

| What was changed | Histories that failed |
|---|---|
| The oldest version wins | 143 |
| The pointers are not followed | 126 |
| The rows that point to an ID are left out | 58 |
| No rule for a tie | 34 |
| The IDs are in the order of a language, `en-x-icu`, and not byte by byte | 45 |

**What the test cannot see here:** taking `COLLATE "C"` away changed nothing. The image of PostgreSQL is Alpine, whose order is byte by byte even with `en_US.utf8`. The rule keeps it, since another image may have another order.

**The data model** was read again against the ADRs 39 to 44. It still said that an old ID may point to a row that is not there yet, which decision 43 no longer allows.

## The consumers in Python and Go come earlier

2026-12-25. The maintainer suggested making them in this phase, side by side with the one in Rattle, as one more check. The [plan](../plan.md#three-consumers-that-check-each-other) says how.

**What it showed before any code:** [decision 39](../adr/0039-what-is-refused-and-what-stops.md) says that the reason of a refusal is one of a fixed list, and no text had that list, nor which reason wins when a message has two defects. With one consumer, nobody would notice.

The plan also got the columns and the index of migration 0004.
