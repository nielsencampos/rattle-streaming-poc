# 67. A connection has many questions, chosen by their names

**English** · [Português (Brasil)](0067-many-questions-by-their-names.pt-BR.md) · [Español (Latinoamérica)](0067-many-questions-by-their-names.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

[Decision 35](0035-a-signal-does-not-stop-a-save.md) gives one question to `open`, and `read` can only ask that one. The consumer needs no more. The MCP server in Rattle has seven tools and [eight queries](0064-postgresql-writes-the-answer.md), over one connection that stays open.

It also has to prove that it only sends the queries that are written in it. So the client has to say which question went out, and not only that one did.

## Options

- **One connection for each question.** `tremor_mcp` may have 5.
- **Prepare the question again each time.** The SQL would go to `read`, which would have to check it each time.
- **A list where each question is chosen by its number.** Short to prove, but a number says nothing to who reads the program, and a new query in the middle of the list changes the others.
- **A list where each question is chosen by its name,** as each command of `save` already is.

## Decision

**`open` takes a list of questions, and the connection keeps it.** Each one has to start with `SELECT`, or nothing is opened. The program gives the names, and the consumer calls its only question `question`, the name that the client used before.

**`read` takes a name, and looks for it only in that list.** It never looks among the commands of `save`. If the name is not there, nothing is sent, the connection closes, once, and the error is `NoQuestion`. The name of a command gives the same.

**The client does not check that the names are different.** PostgreSQL refuses the second command with the same name, with the error `42P05`, and the connection does not open.

This changes only the part of decision 35 about one question. What a question may be, and what a signal does, stay the same.

## Consequences

- Proved: what `read` sends is the question of the list that has that name, with those values. With a name that is not in the list, nothing goes out. Every question of a connection starts with `SELECT`.
- Proved, for the consumer: any question that its connections ask is the one of the offset, with the name `question`.
- Only tested, with a real PostgreSQL 19: the error `42P05`, for two questions with the same name and for a question with the name of a command.
- A wrong name costs the connection. It is a defect of the program, and not something that happens in good use.
- A `SELECT` may still write, as decision 35 says.
