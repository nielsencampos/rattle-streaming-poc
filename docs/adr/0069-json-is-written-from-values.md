# 69. JSON is written from values that are always good

**English** · [Português (Brasil)](0069-json-is-written-from-values.pt-BR.md) · [Español (Latinoamérica)](0069-json-is-written-from-values.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

The MCP server in Rattle answers each request with one line of JSON. So `rattle/json` has to write too, and what it writes has to be JSON that `read` accepts, with no line break in the middle: a line break is where the answer ends.

Three things can go wrong: a text that is not in UTF-8, bytes that are not a number, and a list or an object that does not hold together. Someone has to make sure that none of them gets to the writing.

## Options

- **`write` may fail.** Each caller then needs an answer for an error that should never happen.
- **`write` asks for good values.** Each caller then has to prove it, and a program that is not proved can break it.
- **A bad value cannot be made.** The work is done once, in the library.

## Decision

**A value is always good, and `write` cannot fail.** A text is made from a `&str`, which is in UTF-8. A number is made from an `i64`, or is one that was read. A list is made from values, and an object from names and values. No function takes the bytes of a number, and none asks the caller for anything.

**`copy` takes a part of a value that was read.** The server needs it to answer with the same `id` as the request, and a number keeps the bytes that it had.

**There is one way to write each value:** no spaces, and an escape only for the quote, the backslash and the 32 control characters. The characters outside ASCII go out as they are, `U+2028` too.

**The line break at the end is not written.** Who sends the line adds it.

**A name that comes twice in an object stays twice.** The library does not prevent it. To look for it would cost time in each object, and the names of the server are fixed.

## Consequences

- Proved: what `write` gives is JSON of the same value, by the same grammar that `read` follows, which did not change. So `read` gives the same value back. It has no byte below 32. The digits of a number made from an integer are the ones of that integer. The writing never panics, and always ends.
- Only tested: a million lists, one inside the other, are copied and written with no lack of stack. The bytes are the ones that Python writes, for the tools of the MCP servers and for lines made at random.
- Only measured: to put a value in a list or in an object moves its texts, and does not copy their bytes. It still moves the nodes of the value at each level.
- A number with a fraction can only come from a line that was read. The answers of the servers have decimals as texts ([decision 65](0065-each-server-checks-the-values.md)), so nothing else is needed today.
