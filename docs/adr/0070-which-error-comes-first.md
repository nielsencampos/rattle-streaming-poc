# 70. Which error of MCP comes first, in Rattle

**English** · [Português (Brasil)](0070-which-error-comes-first.pt-BR.md) · [Español (Latinoamérica)](0070-which-error-comes-first.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

A line can be wrong in more than one way, and gets one error. The [contract](../mcp.md) says the codes, but not which one comes first. The official libraries do not agree: with a version that nobody speaks and no `clientCapabilities`, Go answers `-32022` and Python `-32602`. Before `initialize`, Go answers `-32600` and Python `-32602`.

The server in Rattle has no library to choose for it. Its specification needs one answer for each line, or there is nothing to prove.

## Options

- **Copy one of the two libraries.** Then the specification is what a program of others does, with its accidents: the one of Go changes `1.5` into `1` in the `id`.
- **Leave the order open.** Then a proof accepts any of the errors, and says less.
- **One order, ours.** Each step only looks at what the ones before it found good.

## Decision

**A line with no good `id`, or with no `method`, gets no answer.** A good `id` is a text, or a whole number of any size, written only with digits and maybe a minus sign. `null`, `1.5`, `1.0` and `1e2` are not good, and a call with one of them does not run. A line that is not JSON gets no answer either.

**For all the others, the first of these errors:**

| Step | Error | When |
|---|---|---|
| 1 | `-32600` | It is not a request of JSON-RPC 2.0: another `jsonrpc`, or a `method` that is not a text |
| 2 | `-32022` | Its `_meta` asks for a version that the server does not speak |
| 3 | `-32602` | Its `_meta` is not an object, its version is not a text, or it is of `2026-07-28` with no object in `io.modelcontextprotocol/clientCapabilities` |
| 4 | `-32601` | Its version has no such method |
| 5 | `-32600` | It is `tools/list` or `tools/call` of `2025-11-25`, and no `initialize` came |
| 6 | `-32602` | Its `params` is not an object, or has not what the method needs |

**A request with no version is of `2025-11-25`,** and so is one that says it. If `params` is not an object, there is no version in it: the error is the one of step 6, after the ones of steps 4 and 5.

**A good `initialize` has a text in `protocolVersion`,** and any text is good: the answer offers `2025-11-25`. Without it, the error is `-32602`, and the conversation does not start. The rest is not used, so nothing is asked of it. A second `initialize` gets the same answer.

**Whether the conversation started only matters to `2025-11-25`.** A request of `2026-07-28` is taken before and after an `initialize`. Go does this too, and Python refuses it after one.

**`null` is the same as nothing,** also in `arguments`. The library does not know which tools exist: it hands over the name, and the server says if there is one.

This order is only of the server in Rattle. It is not in the contract, since the other two differ from it and from each other.

## Consequences

- Proved: each line gets the decision of its row in the table, no line has two, and a line that is not JSON gets nothing. What a call hands over is what the line says. The conversation starts only with a good `initialize`. `decide` never panics, and always ends.
- Only tested: that the names in the table are the ones of the protocol. If the table and the program had the same wrong name, the proof would pass, and the lines of the official clients would not.
- The comparison of the servers has only cases where the three agree. It now has a request with no `clientCapabilities`.
- The server cuts the input in lines and limits their size. The library does not.
