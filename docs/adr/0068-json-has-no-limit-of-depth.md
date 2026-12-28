# 68. Rattle reads JSON with no limit of depth

**English** · [Português (Brasil)](0068-json-has-no-limit-of-depth.pt-BR.md) · [Español (Latinoamérica)](0068-json-has-no-limit-of-depth.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

The MCP server in Rattle gets one line of JSON from the assistant for each request, and Rattle has no library for it. So `rattle/json` reads JSON by itself, and what it accepts has to be written down before it is proved.

[RFC 8259](https://www.rfc-editor.org/rfc/rfc8259) says how JSON is written, and leaves some choices open: how many lists may be inside one another, what a name that comes twice means, and what to do with half of a character, such as `"\ud800"`.

A reader that calls itself for each list inside another uses more stack for each one, and a long line of `[` can end the program. The proofs do not see the stack.

## Options

- **A limit of depth.** It keeps the stack small. But it is one more rule, with a number that nobody asked for, and a good line would be refused. The libraries of the other two servers do not agree on one: the one of Python refused 200 lists, one inside the other, and the one of Go accepted 250.
- **No limit, and a reader that calls itself.** It is short, but a longer line may take more stack.
- **No limit, and a loop.** The lists and objects that did not end are kept in memory, and not in the stack. It takes more work to prove.

## Decision

**There is no limit of depth, and the reader is a loop.** A value is also kept as one flat list, so looking in it and freeing it are loops too.

**The size of the line is up to the caller.** The memory grows with the line and with nothing else, so who limits the line limits the memory. The library does not know the 64 KiB of the MCP servers.

**Half of a pair is refused.** The grammar of the RFC allows it, and says that what programs do with it cannot be foreseen. It is no character, and has no UTF-8. The library of the server in Python refuses it too, and the one in Go accepts it. The two halves together are one character.

**A name that comes twice is kept twice, and the last one is found.** The standard libraries of Python and Go find the last one too.

**There is only one answer for a bad line:** it is not JSON. It does not say where or why, because nobody reads that. What is not UTF-8 is a bad line too.

**Numbers keep the bytes that were written.** So `20`, `20.0` and `2e1` stay different, and none is too large.

## Consequences

- Proved: a line is accepted only if the whole of it is one JSON value in UTF-8, with this one difference from the RFC, and a line like that is never refused. The value is the one that is written. It never panics, and always ends.
- Only tested: a million lists, one inside the other, are read and freed without running out of stack.
- Only measured: the time doubles when the line doubles. In the worst case found, a line of only `[`, the memory is 48 bytes for each byte of the line: about 3 MB for 64 KiB.
- The texts and the names of a value are in UTF-8, and its numbers are numbers of JSON. The types guarantee it, and it is proved that this never refuses a good line. The first version left the UTF-8 not proved. Who writes JSON needs both.
- A caller that does not limit the line does not limit the memory.
