# 21. How long to wait, what to try again and when to stop

**English** · [Português (Brasil)](0021-how-long-to-wait-and-when-to-stop.pt-BR.md) · [Español (Latinoamérica)](0021-how-long-to-wait-and-when-to-stop.es-419.md)

**Accepted**, on 2026-12-24 · [All decisions](README.md)

## Context

The client has to tell a problem that passes from one that does not. The code of Kafka 4.4.0 has two answers. Each error has a class that may be "retriable", and the consumer has its own list, in `FetchCollector`. They differ: a corrupt message is "retriable" by class, and the consumer stops at it.

A real Kafka 4.4.0 showed what happens when it goes away. Stopped cleanly, it first answered 6 to Fetch and 5 in Metadata. It took about 3 seconds to come back after a restart, and 12.5 after being killed. During the restart, the port of Docker took connections and dropped them. On the network of the host, with no proxy of Docker, they were refused until Kafka was back. So a connection does not mean that Kafka is back.

## Options

- **Follow the class of each error**, or **follow the list of the consumer.**
- **Start the wait over after a connection**, or **only after a good answer.**

## Decision

**The errors**, as the consumer treats them, but for 3 and the unknown ones in ListOffsets, which it tries forever:

| What to do | Error codes |
|---|---|
| Try again | 5, 6, 9, 56, 74, 75, 78 and -1 |
| Try again for up to 60 seconds, then stop | 3, the topic or the partition does not exist |
| Stop | 1, 2, 17, 29, 35, 76 and any other |

**A response that arrives whole, but wrong**, stops the client with no new try, since the same answer would come again or something is broken. The error says which case it was, and the offset, if there is one yet:

- The `correlation_id` is not the one of the request.
- The decoder refuses the bytes: a wrong CRC, a compressed batch, bytes left at the end.
- There is a cut batch and no whole one.
- A topic or a partition that was not asked for, or one that was and is missing.

A response that stops midway, because of a lost connection or a time limit, is not in this list: the client tries again, as after any lost connection.

**The exception is a quota.** When a client goes over one, Kafka answers Fetch with no error, no topic at all and a `throttle_time_ms` above 0. It means "wait, then ask again". Only that exact response is tried again, as an error of the broker that passes. The wait is the longer of the usual one and `throttle_time_ms`, up to 30 seconds, since the number comes from the network. It does not count as a good answer. Its event says that it was a quota, the `throttle_time_ms` that came and how long the client will wait, so that it does not look like Kafka being down.

**The time limits**, each for a whole response: 10 seconds to connect and for each request, and for Fetch 10 more than `max_wait_ms`, which is 15 with the recommended value.

**The wait before a new try** is the same for a lost connection, a time limit and an error of the broker: 100 ms, then twice as long each time, up to 5 seconds, forever. After any of them the client connects again and starts from the beginning, from the same offset. The wait starts over only after a response to Fetch with no error. Each new try is an event ([decision 18](0018-the-client-reports-what-happens.md)).

**Error 1**, an offset out of the log, also comes for one above the end. Before it stops, the client asks ListOffsets where the log starts and ends, and puts both in the error:

- Below the start: the offset was discarded, and the difference is how many offsets are gone.
- Above the end: the offset never existed in this log, or the log was made again.
- Between them: the log changed in the meantime, and the error says only the two numbers.

If that question fails, for any reason, the client stops all the same, with no numbers and no new try.

## Consequences

- A broker that never comes back is tried forever, once every 5 seconds, and each try is reported.
- With a quota, the client should still move on: the broker lowers each Fetch to what fits in the window of the quota. Tested with a real Kafka and 10 kB a second: 300 kB in batches of 5 kB all came, in about 47 seconds that were almost only waits.
- But the first batch comes whole, so one that is larger than the window, by default about 10 seconds of the quota, never comes. Tested too: a batch of 200 kB did not come in 60 seconds, neither for this client nor for `librdkafka`. Who runs it sees only events of quota, without end, and no records. The way out is to raise the quota: the client goes on by itself, from the same offset.
- A wrong name of a topic takes a minute to stop the client. In exchange, a topic that is still being created does not stop it.
- The offsets that are gone are not a count of records: compaction and control batches leave gaps.
- With one client and one broker, the wait needs no random part, which Kafka's own client has.
- That a good offset is never answered with error 1 while Kafka comes back was seen in one restart and one kill. It is not proved.
- [Decision 25](0025-how-a-connection-opens-and-closes.md) adds what happens before the first record: a partition that does not exist is as error 3, and each error says at which step it was.
- [Decision 52](0052-no-broker-and-no-error.md) adds one more case that is tried again: Metadata with no error and no broker.
