# 65. Each server checks the values, and decimals are texts

**English** · [Português (Brasil)](0065-each-server-checks-the-values.pt-BR.md) · [Español (Latinoamérica)](0065-each-server-checks-the-values.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

The libraries of MCP for Python and Go can check the values against the schema of the tool. They do not agree. The one of Python took the text `"3"` as a number, and both took `3.0` as a whole one. Their errors have different words, and may repeat what came in.

A JSON number is also a problem in itself. Python reads `5.1` as floating point before our code sees it, so what was written is already lost.

## Options

- **Let the libraries check.** The three servers would answer in different ways.
- **Each server checks, and decimals are JSON numbers.** The three would have to agree on rounding.
- **Each server checks, and decimals are texts.**

## Decision

**Each server checks every value by itself, by the rules of the [contract](../mcp.md#what-each-tool-takes),** through the low-level part of the libraries, which hands over the values as they came. The schema is only for the assistant to know what to send.

**Latitude, longitude and magnitude come and go as texts,** such as `"7.40"`. What the assistant reads is what is in the table, with all its digits. `days` and `limit` are JSON numbers, only with digits.

**Each problem has one fixed sentence.** It names the argument and says the rule, and never repeats the value. The first problem, in a fixed order, gives the sentence.

## Consequences

- An assistant that sends `4.5` and not `"4.5"` gets an error, and has to ask again. The sentence shows how. How often that happens is still not known: in the [rehearsal](../journal/phase-6.md#the-rehearsal-with-an-ai-assistant), the assistant sent no decimal.
- `cases.json` has the wrong values that the three have to refuse, also SQL in the place of a time.
- Small programs, made only for this and thrown away, showed that the low-level part of both libraries hands over the values, and lets the server choose the errors.
- To be proved in Rattle: only values inside these rules go to PostgreSQL.
