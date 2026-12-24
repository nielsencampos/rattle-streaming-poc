# 24. How the bytes of a message go out and come in

**English** · [Português (Brasil)](0024-how-the-bytes-of-a-message-move.pt-BR.md) · [Español (Latinoamérica)](0024-how-the-bytes-of-a-message-move.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

One call to Linux may take or give only a part of a message. In between, the server may go silent, close, or send one byte at a time, and SIGTERM may come. [Decision 21](0021-how-long-to-wait-and-when-to-stop.md) gives each request one time limit, and says that a lost connection is tried again. It does not say which errors of Linux are a lost connection.

## Options

- **The wait:** a time limit on the socket, which starts over at each byte and does not see a signal; or `poll` before calls that never wait.
- **An error of Linux:** always connect again, which hides a defect of ours forever; or only for a list of errors.
- **Each receive:** 4 KiB, 64 KiB or 1 MiB at a time.

## Decision

**Each turn** reads the clock, waits with `poll` for the socket and for a signal at once, and moves bytes with a call that never waits. What is sent is all that is left of the message. `MSG_NOSIGNAL` makes a closed connection an error, and not a SIGPIPE.

**The time limit** is one moment, made once for the request and its whole response. The clock is `CLOCK_MONOTONIC`, which setting the time of the computer does not move. `poll` counts milliseconds, so what is left is rounded up: the last millisecond is a wait of 1 ms, and not many of 0. The two readings of the clock drop their part of a millisecond, so the limit may end up to 1 ms early, or the wait less than 1 ms after it, plus the time that Linux takes to wake the program. A wait is cut at 2,147,483,647 ms, or 24 days, since `poll` takes a larger number as negative, and waits forever.

**What `poll` answers.** No answer leads to another wait with nothing changed:

| Answer | What the client does |
|---|---|
| A signal | Leaves, before any other byte. The signal is not consumed: it is still there for the program |
| The socket is ready | Moves bytes |
| `POLLERR` or `POLLHUP`, which come without being asked | Tries to move the bytes, and the error of that call says why. If Linux then says "not ready", it is a lost connection |
| `POLLNVAL`, a descriptor that is not valid, or an answer with nothing in it | Stops |
| Nothing in that time | Reads the clock again |

**What an error of Linux means:**

| Errors | What the client does |
|---|---|
| `EINTR` (4), and `EAGAIN` (11) after a socket that was ready | Another turn, with the same limit |
| `ENOMEM` (12), `EPIPE` (32), `ENETDOWN` (100), `ENETUNREACH` (101), `ENETRESET` (102), `ECONNABORTED` (103), `ECONNRESET` (104), `ENOBUFS` (105), `ETIMEDOUT` (110), `ECONNREFUSED` (111), `EHOSTDOWN` (112), `EHOSTUNREACH` (113) | Connects again. `ENOMEM` and `ENOBUFS` mean that Linux lacks memory, which may pass |
| Any other, such as `EBADF` (9) and `EINVAL` (22) | Stops, since it is a defect of ours |

**The size** of a response goes from 4 to the limit of [decision 20](0020-a-limit-on-each-response.md). Any other stops the client before one more byte is asked for. Kafka's own client accepts 0 to 3, but every response has the 4 bytes of the `correlation_id`.

**Each receive** asks for what is missing, up to 65,536 bytes. 100 MiB on this machine, the median of 5 runs:

| Asked each time | Time | Turns |
|---|---|---|
| 4 KiB | 79 ms | 25,870 |
| 16 KiB | 41 ms | 6,607 |
| 64 KiB | 15 ms | 1,685 |
| 256 KiB | 15 ms | 1,443 |
| 1 MiB | 14 ms | 1,383 |

More than 64 KiB gains nothing, and the buffer lives on the stack.

## Consequences

- After any error, the connection may have a part of a message in it, and must not be used again. For now, only the text of the functions says so. Pull request 4 makes it a type: the function takes the connection, gives it back only on success, and closes it on an error.
- `ask` does not look at the `correlation_id`. The rules of Fetch already do, and pull request 4 does it for the other requests.
- An error that is not in the list stops a healthy client. That is on purpose: it shows up, and the list can grow.
- The descriptors come in as numbers. Nothing proves that they are the right ones, only the tests.
- That the clock never goes back, and what Linux means by each answer, are assumptions.
- [Decision 25](0025-how-a-connection-opens-and-closes.md) is that type, and adds two errors to the list of the lost connections: `ENFILE` (23) and `EADDRNOTAVAIL` (99).
