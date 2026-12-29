# 71. The answers of MCP are specified by what a reader finds

**English** · [Português (Brasil)](0071-an-answer-is-what-a-reader-finds.pt-BR.md) · [Español (Latinoamérica)](0071-an-answer-is-what-a-reader-finds.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

After saying what a line asks for ([decision 70](0070-which-error-comes-first.md)), `rattle/tremor_mcp` writes the answer. The two versions of the protocol ask for different things. In the code of the official libraries, `2026-07-28` needs `resultType` in every result, and `ttlMs` and `cacheScope` in the ones of `server/discover` and `tools/list`. In `2025-11-25` none of them exists.

The answer has many fixed words, so a specification can easily be a copy of the program, and then it proves nothing.

## Options

- **The specification gives the whole value,** in the order of the program. It is short, and it is the program again.
- **It says what a reader finds under each name, and which names there are.** Nothing in it says how the value is put together.

## Decision

**The second one,** in `specs/Answers.antt`. The list of names is exact, so nothing else goes out, and an answer never has a result and an error.

**All that the server says of itself comes from who uses the library:** the name, the version, the instructions and the tools. The library does not check the tools.

**What the library chooses:**

| What | Choice | Why |
|---|---|---|
| `ttlMs` and `cacheScope` | `0` and `private` | Nobody keeps an old answer. The library of Python does the same |
| `supportedVersions`, and `supported` of `-32022` | Both versions | They are the ones that the server answers |
| `serverInfo` in `_meta` | In every result of `2026-07-28` | The protocol says that servers should |
| `isError` | Only when it is an error of the tool | As the contract says |
| The message of an error | One fixed sentence for each reason | It repeats nothing that came in the request. Only `requested`, in `-32022`, does, because the protocol asks for it |

**The server says that a tool does not exist, and the library writes the error,** with `no_such_tool`.

## Consequences

- Proved: every answer has the `id` of its request, and a line with no good `id` never gets one. The code of each error is the one of decision 70. Who reads the answer of a tool finds the same bytes that the server handed over. Each answer is one line of JSON, with no byte below 32.
- Only tested: that the names of the fields are the ones of the protocol. The proof would not see the same wrong name in the program and in the specification. The official models of Python, and the answers of our servers in Python and Go, do.
- `-32603`, for an error that nobody expected, is not here: the library has no such case. The server in Rattle does not need one ([contract](../mcp.md)).
