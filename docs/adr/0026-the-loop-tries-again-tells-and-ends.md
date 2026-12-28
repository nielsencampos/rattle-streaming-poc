# 26. The loop tries again, tells what happens, and ends

**English** · [Português (Brasil)](0026-the-loop-tries-again-tells-and-ends.pt-BR.md) · [Español (Latinoamérica)](0026-the-loop-tries-again-tells-and-ends.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

Decisions 17 to 25 have the parts: what the function answers, how long to wait, how a connection fails. The loop that joins them still had open cases. SIGTERM may come at any point, also while records wait in memory. An error may come from the wait itself. And decision 18 said that the end of the client is not an event, so a program that only writes the events would never say why it stopped.

There was also a problem of the language. In Rattle, a contract about system calls spreads to whoever calls the function. With the first version of the loop, no function that writes to a file or to a database could be used.

## Options

- **The end:** only what the call gives back; or also an event.
- **Records already received, when SIGTERM comes:** throw them away, since the offset did not move; or hand them over once.
- **An error of the clock or of `poll` during a wait:** go on with no wait; or stop.
- **The contracts:** only the one about system calls; only one without it, with a weaker promise about where the records come from; or two contracts for each function that calls Linux.

## Decision

**One connection, one event.** Each connection that closes has exactly one event after it: a new try, or the end. The end is an event too, with the same reason that the call gives back. This corrects [decision 18](0018-the-client-reports-what-happens.md). The only end with no event is a refused configuration: nothing has started, no connection is made, and the program has a mistake to fix.

**The offset.** The client asks ListOffsets for the start of the log once, if nothing is saved. After that, a new connection asks from where the last one was: the offset after the last records that the function took. The offset that is saved only changes with an answer of the function.

**The waits** are those of [decision 21](0021-how-long-to-wait-and-when-to-stop.md). They go back to 100 ms only after a good Fetch, even with no records. A connection, ApiVersions, Metadata or ListOffsets that works does not count, nor does a quota.

**The 60 seconds** of something that does not exist go from the first such answer to the last one, with none of another kind between them. A lost connection or a good Fetch starts the count again.

**A quota** closes the connection and waits as after any error that passes: the longer of the usual wait and the time that Kafka asked for, up to 30 seconds. Its event has that time, the number of the try and the wait.

**SIGTERM:**

| When it comes | What the client does | What is saved |
|---|---|---|
| In a connection, a request or a wait before a new try | leaves at once | as before |
| With a whole response already received | hands it over once, and leaves after the answer | what the function says |
| While the function works | waits for its answer, and leaves without calling it again | what the function says |
| In the wait of a `TryAgain`, with records still in memory | leaves at once, without calling the function again | `saved_to` |

**An interrupted wait**, `EINTR`, goes on for the time that is left. **Any other error of the clock or of `poll` in a wait stops the client.** Without a wait, it would try again thousands of times a second.

**A `TryAgain` with everything saved** waits 1 second like the others, and the client goes on to the next Fetch.

**Two contracts.** Each function that calls Linux has one contract with the list of the system calls, for whoever wants to know exactly what was done, and one without it, for the loop. Both are proved, each with its own proof. The loop and what calls it have no list of calls, so they are marked `#[unconfined]`. This changes [decision 1](0001-raw-system-calls-and-pure-codecs.md), which wanted that only in the thin layer.

What the second one proves is less. The records that the function receives are exactly what a well-formed response, to a request from that offset, would give. It does not prove that Kafka sent that response, nor that a time is the one that the clock gave: with no list of calls, a proof may use a response that never existed. That part is for the tests and for the reading of the code. The contracts with the list still say it, each for its own function.

## Consequences

- The function may write to a file or to a database.
- For the loop itself, the proof does not say which system calls were made, nor that the responses are the ones that Kafka sent. A change in the loop needs the tests and a careful reading, also when the proof passes. The tests look at it from outside: the records that arrive, and one `close` and one event for each connection.
- The proof of each of those functions is longer, since it says some things twice.
- What the function says that it saved is taken as true. That the data really is there is up to whoever writes the function, and the tests of this one save the records and the offset in the same file, at once.
- After SIGTERM with a response in hand, the time to leave depends on the function.
