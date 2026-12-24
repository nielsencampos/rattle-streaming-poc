# 25. How a connection opens, fails and closes

**English** · [Português (Brasil)](0025-how-a-connection-opens-and-closes.pt-BR.md) · [Español (Latinoamérica)](0025-how-a-connection-opens-and-closes.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

"It did not connect" hides different causes. Nobody listens at the port, somebody listens and does not answer, or, as the port of Docker does while Kafka restarts, somebody takes the connection and drops it. Whoever reads the error has to know which one it was.

There is also a case where Linux says that all is well, but no server is there. When a client connects to a port of its own computer, and Linux gives the client that same port, the socket is connected to itself. Linux only does this with the ports that it gives to clients, 32768 to 60999 on this machine, so not with 9092. Trying a port of that range where nobody listens, it took from 279 to 20,675 tries.

[Decision 21](0021-how-long-to-wait-and-when-to-stop.md) and [decision 24](0024-how-the-bytes-of-a-message-move.md) say what to try again, but not all that can happen before the first record.

## Options

- **The error:** one for any lost connection; or one that says at which step it was.
- **A socket connected to itself:** do nothing, and talk to ourselves until the time limit; close it as usual, which keeps the port taken for a minute; or close it with a `RST`.
- **The descriptor:** closed by whoever calls, as the text of the function asks; or by a type that can't be forgotten.

## Decision

**Each error says its step:** while connecting, with the error of Linux or the end of the time limit, or after it connected, with the number of the API of the request that was on its way. The events of pull request 5 carry the same.

**To connect**, the client calls `connect` once, on a socket that never waits. Linux may answer that it is done, that it is in progress, or `EINTR` (4), after which it goes on by itself. All three lead to the same wait with `poll`, up to 10 seconds, and then to `SO_ERROR`, which says how it ended. `connect` is never called again on the same socket.

**A socket connected to itself** is found by its own address, which is the one it connected to. The client closes it with `SO_LINGER` on and 0 seconds, so Linux frees the port at once and Kafka can take it. Then the client connects again, as after a lost connection.

**The connection is a type** that Rattle does not let a program forget or use twice. A request takes the connection, and gives it back only if all went well. After any error the socket is already closed, once.

**Two more errors of Linux are a lost connection**, besides those of decision 24: `ENFILE` (23), no more files in the whole computer, and `EADDRNOTAVAIL` (99), no free port for the client. Both may pass, and neither is ours. `EMFILE` (24), too many files in this program, stops the client, since that would be a leak of ours.

**The first questions**, in this order:

1. ApiVersions. The client goes on only if the broker takes the four versions that it uses. If not, the error says the API, the version that the client wanted and the ones that the broker takes.
2. Metadata, with the error codes before the rule of the leader ([decision 22](0022-where-the-client-connects-and-starts.md)).
3. ListOffsets, for the start of the log if the user chose it. After error 1, it asks for the start and then for the end.

**When the broker does not know the version of ApiVersions itself**, it answers error 35 in the format of version 0. A second decoder reads it. Kafka from 2.4 on puts the versions there. An older one sends an empty list, and the error then says that the broker informed no version.

**A partition that Metadata does not list**, in a topic that exists, is as error 3: tried again for up to 60 seconds. A topic that is growing may not show it yet.

**A negative offset with no error** stops the client. The same goes for any answer about something that was not asked for.

**Port 0** is refused in the settings, before any connection, since no server can have it.

**The name of the client** is always `tremor`. It is what the logs and the quotas of Kafka show.

## Consequences

- Reading the error is enough to know where to look: a refused connection, a silent machine, or a Kafka that is still starting.
- There is one decoder more, for one answer of 16 bytes.
- An older broker is refused at the first question, and not later by a closed connection.
- `EADDRNOTAVAIL` and `ENFILE` could come from another program that is broken. The client then tries forever, and each try is reported.
- What Linux does with `SO_LINGER`, and that `close` frees the descriptor also when it gives an error, is not proved.
