# 62. General plans for the consumers, for the comparison

**English** · [Português (Brasil)](0062-general-plans-for-the-consumers.pt-BR.md) · [Español (Latinoamérica)](0062-general-plans-for-the-consumers.es-419.md)

**Accepted**, on 2026-12-27 · [All decisions](README.md)

## Context

PostgreSQL may keep one general plan for a prepared command, or make a new plan for the values of each call. After it analyzes the tables by itself, it makes a new plan in almost every call of the command of the IDs. That takes longer than running it. The three consumers prepare this command, and the three have the problem.

It was measured on the mini PC, one program at a time, three times each, with `plan_cache_mode` as it was and with `force_generic_plan`. These are records per second, the median of three rounds:

| Load | Plans | Rattle | Python | Go |
|---|---|---|---|---|
| 300,000 records, empty tables | As before | 2,279 | 2,304 | 2,393 |
| 300,000 records, empty tables | General | 3,462 | 3,380 | 3,651 |
| 64,001 records, with 300,000 already there | As before | 2,017 | 1,914 | 2,079 |
| 64,001 records, with 300,000 already there | General | 3,475 | 3,307 | 3,661 |

The new plans take away from 32% to 34% of the speed in the long load, and 42% or 43% with full tables. PostgreSQL read 3.43 rows for each record in every round, so the general plan is not faster by reading more. The [journal](../journal/phase-5.md#the-step-in-the-three-consumers) has the rest.

**This does not matter in real use.** With about 250 events a day, it is about 0.05 seconds a day. That is a calculation, not a measurement. It matters in Phase 7, which compares the three programs with a long load: about a third of the speed would go to the plans of PostgreSQL.

## Options

- **Change nothing, and only write it down.** It is enough for real use. But Phase 7 would measure, in a large part, PostgreSQL making plans.
- **A migration.** The migrations run as `tremor_owner`, and PostgreSQL does not let it change another user. It may only use `ALTER DATABASE`, which is for everybody. The user of the MCP servers would also get general plans, for queries that do not exist yet.
- **Each program asks for it, when it connects,** as with `enable_seqscan` ([decision 55](0055-the-client-asks-not-to-read-whole-tables.md)). In Rattle, that changes the specification, the proofs and the captured bytes, for a gain that real use does not feel.
- **One line in `create-users.sql`,** which the superuser runs when the database is made. The file already has settings for `tremor_mcp`.

## Decision

**The user `tremor_consumer` has `plan_cache_mode = force_generic_plan`,** from `docker/postgres/create-users.sql`. No program, migration or specification changes.

**Why `ALTER ROLE` serves here, and did not in decision 55.** Both settings are about plans, but what happens without each one is different:

| If it is missing | What happens |
|---|---|
| `enable_seqscan = off` | PostgreSQL may keep a plan that reads the whole table for each event. A test without it read 8,004,000 rows for 2,000 events, and it gets worse as the table grows |
| `plan_cache_mode = force_generic_plan` | PostgreSQL reads the same 3.43 rows for each record, and spends more time on plans. A part takes about 480 ms, and not 280, and does not get worse as the table grows |

So the consumer needs the first one to work well in any database, and each program asks for it in its own code. The second one only makes a comparison fair. It may stay in the database, where one line serves the three programs, and where Phase 7 can check it. In both cases, what is saved is the same.

**Phase 7 and its rehearsal check it before they measure.** They ask `SHOW plan_cache_mode` in a connection of `tremor_consumer`, and stop if the answer is not `force_generic_plan`. They use long loads, and say if the wait at the end of the topic is counted.

## Consequences

- **A risk for a new command.** The setting is for every command of the consumer, also those that do not exist yet. A general plan does not look at the values, so it may be bad for a command whose best plan depends on them. Whoever adds a command has to count the rows that it reads, with full tables.
- **A database that already exists does not change,** since the file runs only when the volume is empty. The [data model](../data-model.md#who-may-do-what) has the command for it, and the one to check.
- A test asks each of the three users: only `tremor_consumer` has the setting.
- **Not checked on that date:** a load of real earthquakes only, more than 364,001 records, and the containers with 2 CPUs of Phase 7. Almost all the other IDs of this load are invented. The [rehearsal of Phase 7](../journal/phase-5.md#the-rehearsal-of-phase-7-with-the-whole-catalog) did the three later.
