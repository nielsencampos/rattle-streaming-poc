# 7. Chosen MCP tools, and no free SQL

**English** · [Português (Brasil)](0007-chosen-mcp-tools-and-no-free-sql.pt-BR.md) · [Español (Latinoamérica)](0007-chosen-mcp-tools-and-no-free-sql.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

AI assistants will ask questions about the earthquakes, through an MCP server. The question is how much freedom they get.

## Options

- **The server in Rattle.** It would need JSON-RPC and a full JSON parser, with little worth proving.
- **A tool that runs any SQL.** It answers everything. It also lets the model write heavy queries and misread the columns.
- **A few tools, each with one purpose.**

## Decision

A server in Python with the official SDK, `mcp` 2.4.1, and seven read-only tools: search, largest, one event, revisions, counts, rejected events, and how recent the data is. There is no free SQL. The database user can only SELECT, with a time limit, and cannot see `consumer_offsets`.

The [plan](../plan.md) changed a part of this: Phase 6 makes three servers with the same tools, in Rattle, Python and Go, and writes the decisions of the one in Rattle. The tools, and no free SQL, stay as they are here.

## Consequences

- The user of the database is the real protection. The tools only make it comfortable.
- Every parameter is checked, and every list has a maximum size.
- A question outside the seven tools has no answer until somebody adds a tool.
- Place names come from outside. They are data, never instructions, and the descriptions of the tools say so.
