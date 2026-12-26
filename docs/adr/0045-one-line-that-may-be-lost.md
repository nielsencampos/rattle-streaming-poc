# 45. One event, one line, and a line may be lost

**English** · [Português (Brasil)](0045-one-line-that-may-be-lost.pt-BR.md) · [Español (Latinoamérica)](0045-one-line-that-may-be-lost.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The [plan](../plan.md#decisions) says that only the programs write log lines, on the standard error, that a text from outside can never start another line, and that a log that fails neither stops the consumer nor loses an event. It does not say how a line is written, byte by byte. The three consumers write the same lines, and the ones in Python and Go are written only from the texts.

Before the decision, a program in Rattle ran on Linux 7.0 with each kind of standard error, once or twice each:

| Standard error | What happened |
|---|---|
| A pipe that is full, with nobody reading | The program stopped in the `write`, and SIGTERM did not take it out in 5 seconds |
| A pipe whose other end is closed | Error `EPIPE`, and the program went on |
| A pipe with room, after asking with `poll` | 4,096 bytes went at once, and 4,097 waited |
| Closed before the program started | The next thing that the program opened got the number 2 |
| A disk with no space | Error `ENOSPC` |

## Options

- **Write and wait.** Whoever stops reading the log stops the consumer.
- **Make the standard error non-blocking.** That also changes it for whoever shares it with the program.
- **Keep the lines in memory and try later.** More code, a limit to choose, and lines out of order.
- **Ask whether there is room, and lose the line if there is none.**

And for a text that is not printable ASCII: write UTF-8 as it is, which needs a decoder and lets invisible characters in; or write each such byte as a code.

## Decision

### The format

A line has five parts, in this order: the time, a space, the level, a space and the text. A line break, the byte 10, ends it.

```text
2026-12-25T18:59:03.123Z INFO batch saved: 37 records, next offset 120
```

- **The time** has always 24 bytes: `YYYY-MM-DDTHH:MM:SS.mmmZ`, in UTC, with the milliseconds rounded down. A time before 1970 is written as `1970-01-01T00:00:00.000Z`, and so is one that the clock did not give. A time after 9999 is written as `9999-12-31T23:59:59.999Z`.
- **The level** is `INFO`, for what is normal; `WARNING`, for what passes by itself or was left out, such as a lost connection or a refused event; or `ERROR`, for what stops the program. There is no other, and no space to align them.
- **The text** is seen as bytes, in UTF-8 if it has letters outside ASCII. Only its first **512 bytes** go in the line, counted before anything is replaced. The cut may split a letter. If there were more, three dots, `...`, come right after them.
- **Each byte of the text** from 32 to 126 goes as it is, except the backslash, 92. Any other byte, and the backslash too, becomes four characters: `\x` and its two digits in hexadecimal, with small letters. So a line break is `\x0a`, a backslash is `\x5c` and `é` is `\xc3\xa9`.
- **With no text,** the line still has the space after the level.

So the longest line has 2,085 bytes. `testdata/log-lines.json` has examples, each with the time, the level, the bytes of the text and the line. The tests in Rattle and in Python use this file, and the consumer in Go will use it too.

### The way out

`rattle/log` reads the clock, asks Linux with `poll`, without waiting, whether the standard error has room, and only then does one `write` of the whole line. With no room, or with any error, the line is lost and nothing is tried again. `write` returns `true` only if Linux took the whole line.

### What the consumer has to do

- **Count the lines that were lost,** which are the ones for which `write` returned `false`, and say how many in the next line that goes out. The report of Phase 7 compares the log with the database, so a loss has to show.
- **Check that the descriptor 2 is open before it opens anything.** If it is closed, the next file or connection gets the number 2, and the log would be written in it.
- **Never put a password or a SCRAM message in a text.** The library does not know what they are.

The consumers in Python and Go have the same three duties, and the same format. How they write is up to each one, as long as a log that fails neither stops the consumer nor loses an event.

## Consequences

- **The log is not the record of what was refused.** [Decision 39](0039-what-is-refused-and-what-stops.md) says that each refusal is a log line. That line may be lost. The complete record is the table `rejected_events`, which is saved in the same transaction as the offset.
- **The last line may be lost too.** [Decision 44](0044-when-docker-starts-it-again.md) leaves to it the reason why the consumer stopped, and with it goes the count of the lines lost before. A container that is not running still shows that it stopped, but not why.
- A text from outside can still imitate one of our messages, but only inside its own line, after the time and the level.
- A reader of the log sees `\xc3\xa9` and not `é`. In exchange, no byte of a message can move the cursor or change the colors of a terminal.
- A text that ends in three dots looks like one that was cut. Only a text of more than 512 bytes is cut.
- If a disk fills up in the middle of a line, a part of it stays with no line break, and the next line goes on from it. The program counts it as lost.
- Not promised: that a `write` on a terminal or on a slow disk does not wait. For a pipe, it holds if only this program writes on it.
- `logging`, of Python, and `log/slog`, of Go, do not write this format by themselves: `slog` says `WARN`, for example. Each one needs its own formatter.
- The producer writes another format, which stays until a pull request of its own.
- [The page of the consumer](../consumer.md) has the sentences that the three consumers write. It also says how the number of lost lines goes out: in a line of its own.
