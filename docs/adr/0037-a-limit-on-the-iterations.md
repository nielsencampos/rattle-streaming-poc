# 37. A limit on the iterations, and the key done once

**English** · [Português (Brasil)](0037-a-limit-on-the-iterations.pt-BR.md) · [Español (Latinoamérica)](0037-a-limit-on-the-iterations.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

SCRAM repeats a calculation over the password, so that guessing it costs more. The server says how many times: 4,096 by default, and from 1 to 2,147,483,647. Nothing in the calculation looks at the clock or hears SIGTERM, so a false server could hold the client for about 40 minutes on this machine.

A small number is a risk too. A false server gets the proof that the client sends, and may then try passwords against it on its own computer. With 1 iteration, each try costs almost nothing.

A prototype in Rattle, with the same results as Python, on this machine. The median of 9 runs, or of 3 from 100,000 on, of the whole program:

| Iterations | The key done once | The key done again each time |
|---|---|---|
| 4,096 | 4.6 ms | 9.7 ms |
| 100,000 | 107 ms | 216 ms |
| 1,000,000 | 1,079 ms | Not measured |

## Options

For the number:

- **No limit.**
- **Only a maximum.**
- **A minimum and a maximum.**
- **Look at the clock during the calculation.** It keeps the time limit of `open`, but the calculation is no longer pure code.

For the key:

- **Do it again each time.** The code is closer to the text of the standard, and takes twice as long.
- **Do it once, and keep the result while the calculation lasts.**

## Decision

**From 4,096 to 100,000.** Any other number is an error that says it, and no proof is sent. 4,096 is the smallest number that RFC 7677 recommends.

**The key is done once.** Its two results stay in memory only during the calculation, and never go to a file. The proof has to show that this gives the same as the text of the standard.

## Consequences

- A server set below 4,096 or above 100,000 is refused, even an honest one. Its administrator changes `scram_iterations` and sets the password again.
- `open` may end later than its time limit, by the time of the calculation: about 0.1 s here, at most, and more on a slower computer.
- The memory is not cleaned after that, and nothing is claimed about it.
