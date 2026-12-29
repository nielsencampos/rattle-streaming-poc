# 66. A question is repeated once

**English** · [Português (Brasil)](0066-a-question-is-repeated-once.pt-BR.md) · [Español (Latinoamérica)](0066-a-question-is-repeated-once.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

A server stays open as long as the assistant does, maybe for days, with few questions. In the meantime, PostgreSQL may start again, and the connection is dead when the next question comes. The consumers try again for as long as they need. Here somebody is waiting for the answer.

An error of PostgreSQL may also have values, or details of the database, and what goes to the assistant may be repeated to anybody.

## Options

- **Give the error at once.** The first question after each start of PostgreSQL would fail.
- **Try until it works.** The person waits, and does not know why.
- **Repeat once, with a new connection.**
- **For the error:** send all of it to the assistant, or a fixed sentence.

## Decision

**If the connection falls, the server opens another and repeats the question once.** If it also falls, or cannot be opened, the assistant gets an error. Every question only reads, so to ask twice changes nothing.

**The assistant gets one of four fixed sentences,** in the [contract](../mcp.md#when-postgresql-fails). The code of PostgreSQL goes to the log.

**The server starts without PostgreSQL,** and connects at the first question. So the assistant sees the tools, and the error comes with a sentence, and not as a server that did not start.

**The content of a refused record never goes out.** `list_rejected_events` has the reason, the place in Kafka and the size.

## Consequences

- An error that is not of the connection, such as a wrong password, is not repeated.
- In the worst case, the answer takes about 30 seconds: 5 for a connection and 10 for an answer that does not come, twice. With the connection already open, 25.
- A server that is quiet keeps one of the 5 connections of `tremor_mcp`. With 5 open, the sixth gets `the database did not answer`.
- Tested in the three servers, by `scripts/compare_mcp.py`, with the connection cut once, cut twice and silent.
