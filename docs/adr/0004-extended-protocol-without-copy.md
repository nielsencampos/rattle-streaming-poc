# 4. The extended protocol, without COPY

**English** · [Português (Brasil)](0004-extended-protocol-without-copy.pt-BR.md) · [Español (Latinoamérica)](0004-extended-protocol-without-copy.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The consumer writes small batches: on 2026-12-23, the feed of the past day had 245 events. Each batch is an upsert, and the values come from outside.

## Options

- **Simple queries.** One message with the whole SQL, so each value would have to be escaped into the text.
- **The extended protocol.** The SQL and the values travel apart: Parse, Bind, Execute and Sync.
- **COPY.** The fastest way to load, but it has no `ON CONFLICT`: it would need a temporary table and a second statement.

## Decision

The extended protocol, version 3.0, and no COPY. Integers and times go in binary format, so nothing has to turn a number into text. The SQL is a constant in the program.

## Consequences

- A value with quotes and semicolons is only a value. A test shows it.
- After an error, the server ignores everything until Sync. The session's state machine has to know that, and it is proved.
- ErrorResponse, NoticeResponse and ParameterStatus are handled wherever the protocol allows them.
- Loading millions of rows would be slow. If that day comes, COPY gets its own ADR. The rehearsals of Phases 5 and 6 loaded 4.9 million records like this, in less than 20 minutes each, and COPY was not needed.
