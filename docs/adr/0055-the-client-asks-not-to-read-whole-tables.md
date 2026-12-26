# 55. The client asks not to read whole tables, as it enters

**English** · [Português (Brasil)](0055-the-client-asks-not-to-read-whole-tables.pt-BR.md) · [Español (Latinoamérica)](0055-the-client-asks-not-to-read-whole-tables.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The consumers in Python and Go turn `enable_seqscan` off in their session, so that PostgreSQL looks for the rows of each event by an index, also after it made a plan with an empty table (decisions [48](0048-how-python-sees-time-and-errors.md) and [51](0051-how-go-sees-postgresql.md)). The client in Rattle had no way to do it: it refuses `SET` ([decision 34](0034-only-our-commit-ends-the-transaction.md)), and its first message had only the user, the database, the name of the program and the encoding.

## Options

- **Accept `SET` among the commands.** It would open the door to `SET ROLE` and to others, for one setting.
- **In the user of the database, with `ALTER ROLE`.** The consumers would then depend on something that is not in their code.
- **Any setting in the first message.** The caller could also change who enters, since `user` is a name in the same list. More to prove, and only one setting is needed.
- **Only this setting, in the first message.**

## Decision

`Who` has one more field, `whole_tables`. With `false`, the first message has `options` with `-c enable_seqscan=off`, byte for byte as libpq sends it. With `true`, the message is the one of before. The consumer will use `false`.

## Consequences

- Proved: the first message has the option when it is asked for, and only then, and it is the only thing that changes in it. Not proved: that PostgreSQL obeys. A test asks a real PostgreSQL 19 in the same session, before and after a transaction.
- The setting starts with the session, so no command runs without it, and it ends with it.
- It is a preference: with no index that serves, PostgreSQL still reads the whole table. The test that counts the rows comes with the SQL of the consumer.
- Another setting needs another field, and a change in the specification.
