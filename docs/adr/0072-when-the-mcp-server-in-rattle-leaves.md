# 72. When the MCP server in Rattle leaves

**English** · [Português (Brasil)](0072-when-the-mcp-server-in-rattle-leaves.pt-BR.md) · [Español (Latinoamérica)](0072-when-the-mcp-server-in-rattle-leaves.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

The assistant starts the server, and ends it by closing its input, or with a signal. The server in Rattle has one thread, and answers one line at a time. While it waits for PostgreSQL, or for somebody to read its output, it does not read its input, so it would not see the end. The client of PostgreSQL ends a wait when one descriptor is ready, and only one ([decision 35](0035-a-signal-does-not-stop-a-save.md)).

## Options

- **See the end only after the question.** It is simple, but a closed assistant could leave a server behind for up to 30 seconds, with one of the 5 connections of `tremor_mcp`.
- **A second thread,** which reads the input. The proof would have to be about two threads.
- **One `epoll` descriptor,** which Linux makes ready when a signal came, or when nobody can write in the input from then on.

## Decision

**The third one.** The client gets the `epoll` descriptor in the place of the one of the signals, and does not change. If both things happened, the signal wins, and the log says so.

**What came before the end is answered in order, until the first question to PostgreSQL.** There the server leaves, without asking: nobody waits for the answer. A last line with no line break is a line too.

**A file is different.** `epoll` cannot watch it, and it has no writer to lose. So all its lines are answered, also the questions.

**When nobody reads the output,** a write waits for room, at most 4,096 bytes at a time:

| What happens | What the server does |
|---|---|
| A signal comes | It leaves at once |
| The input is still open | It waits, with no limit. The assistant is there, and is only slow |
| The input ended | It waits up to 5 times, 1 second each. Each piece that goes out starts the count again. After it, it leaves with code 0 |
| The reader is gone | It leaves at once, with code 0 and `stopped: the input ended` |

So after the end of the input it never gets stuck forever: each piece waits 5 seconds at most, and the answers that are left are a fixed number of pieces. That is for pipes and sockets, which assistants use. A terminal that nobody reads may say that it has room, and then never let the server go on, not even to see a `SIGTERM`.

**With no line in the log, it leaves with code 1** if the descriptor 0, 1 or 2 is closed when it starts. The next one that it opened would get that number, and an answer could go to PostgreSQL. It is the same if Linux refuses the signals or `epoll`, or if the contract inside the program is wrong.

## Consequences

- A `ping` waits for the question before it: up to 30 seconds, if the connection opens slowly and falls, twice.
- `Ctrl+D` in a terminal is seen only after the question. Closing the terminal is seen at once.
- Proved, for all the system calls of the process: each question to PostgreSQL comes from a line of the input that is a good call of a tool, with good arguments. It goes at most twice, and the second time only if the connection fell. Each answer goes out whole before the next line is handled, but for the last one. After an error of the client there is no connection left, and one that is there at the end closes once.
- Only tested, by `scripts/check_mcp.py`: the times, the exit codes, which line of the log goes out, and that the server leaves. A program that never ends would pass the proof.
- The connection prepares the eight questions when it opens, as the client does. So a table that is missing gives the error in every question.
