# 53. How the consumer in Go reads Kafka

**English** · [Português (Brasil)](0053-how-go-reads-kafka.pt-BR.md) · [Español (Latinoamérica)](0053-how-go-reads-kafka.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The consumer in Go needs a client of Kafka. The one in Python uses `librdkafka`, and once did not read again after an outage, with no known cause ([decision 49](0049-how-python-reads-kafka.md), [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)). `franz-go` 1.22.5 is written in Go, with nothing of `librdkafka`. Throwaway programs put it through outages before any code:

| What was done | What was seen |
|---|---|
| A real Kafka 4.4.0 killed 6 times, stopped 6 and frozen 3, with 8 readers each time | Every reader came back by itself, with every record, in order. The slowest got a new record 6.1 s after it was in the log, and 10.1 s after a freeze |
| A false broker that says that it has no brokers, leaves for 2 s and comes back, 60 times | Every reader came back within 10 s |

Zero in 120 is a good sign, and not a proof. By its code and in tests, the library also does this:

| What happens | What `franz-go` does |
|---|---|
| The offset is not in the log | It jumps to another one, unless told not to |
| Kafka announces an address | It goes there |
| Kafka is away | It says nothing, unless a hook asks |
| A transaction ends | It hides its mark, unless told not to |
| The topic is made again while the consumer runs | It asks by the identity of the topic, so Kafka refuses. No older protocol sees this |
| A batch is compressed | It opens it |
| A batch repeats an offset | By its code, it leaves the repeated records out, in silence |

## Options

- **For the client:** `franz-go`; `confluent-kafka-go`, which is `librdkafka` again; `sarama` or `kafka-go`, which were not measured.
- **For a reader that stands still:** nothing; a new client in its place, as in Python; or leave, and let Docker start the program again.
- **For the marks of transactions:** hide them, or ask for them.

## Decision

**`franz-go`, with every setting written:** read everything, also aborted transactions ([decision 27](0027-records-of-aborted-transactions-come-too.md)); never jump to another offset; only `127.0.0.1`, over IPv4, whatever Kafka announces; and the waits and limits of the decisions 19, 20 and 21.

**A reader that stands still.** After 30 seconds with nothing, the consumer asks Kafka, by a connection of its own, where the log ends. If records are waiting twice in a row, with nothing coming in between, it leaves with code 1. Any record, and a question with no answer, start the count again. So does a topic that is missing, which has its own limit.

**The marks of transactions come too, and only move the position.** They count in the end of the log. Without them, a log that ends with one would look like records that never come, and the program would start again without end.

**An offset never goes back.** Each record that the library hands over, marks included, has to come after the one before it. If not, the consumer stops with `stopped: Kafka: offset N came after M`, and saves nothing of that delivery. Gaps are normal. It neither puts them in order nor leaves one out, which would hide a mistake. This was added on 2026-12-26.

**A topic that was made again** gives the error `UNKNOWN_TOPIC_ID`. A Kafka that starts could also give it, so it has the 60 seconds of a missing topic. Then the consumer stops with `stopped: Kafka: UNKNOWN_TOPIC_ID: …`. At the next start, [decision 41](0041-the-consumer-recognizes-the-log.md) says that it is another log.

**An error that nobody expected** is `broke: KIND at PLACE`, with code 1, as in Python.

**No variable of PostgreSQL itself.** The program takes out of its environment every variable that starts with `PG`, such as `PGSERVICE` and `PGOPTIONS`: `pgx` would read them.

## Consequences

- A reader that is really mute takes about 60 seconds to leave, and comes back by Docker. This was tested by holding the answers of a real Kafka, since the library was never seen mute.
- **A panic inside a goroutine of the library cannot be caught.** It ends the program with code 2 and the text of Go, in many lines and out of our format. Docker starts it again.
- A compressed batch is read, and an offset repeated in a batch is lost in silence: the library leaves it out before our check, which only sees what the library hands over. The client in Rattle stops at both. Our topic has no compression, and our producer repeats no offset. If another one did it at the end of the log, the consumer would find records that never come, and would start again each minute until somebody looks.
- After a mark, the offset in the database is the one after the last record, and not after the mark. The next start reads the mark again.
- An outage is told once for each kind of error, and again every 30 seconds.
- Closing the library may take 2 seconds with a Kafka that does not answer. The program waits only half a second, to stay within the 10 of `docker stop`.
- Not tested: a quota, a wrong CRC and a power cut. Docker starting the program again is tested, with the image that came later.
