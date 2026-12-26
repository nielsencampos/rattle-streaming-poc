# 49. How the consumer in Python reads Kafka

**English** · [Português (Brasil)](0049-how-python-reads-kafka.pt-BR.md) · [Español (Latinoamérica)](0049-how-python-reads-kafka.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The consumer in Python uses `confluent-kafka`, which is `librdkafka`, a client in C. It connects, asks and tries again by itself. Its documentation and a real Kafka 4.4.0 show where it does not do what our decisions say:

| What happens | What `librdkafka` does |
|---|---|
| A transaction was cancelled | It hides the records, unless told not to, and [decision 27](0027-records-of-aborted-transactions-come-too.md) hands them over |
| The offset is not in the log | It goes to the end of the log, unless told not to |
| The topic does not exist | It says so only after 30 seconds |
| Kafka stops and comes back | Once, it never read again: 28 seconds after Kafka stopped, with Kafka back and a record waiting, a new client took its place |
| Kafka is down | It gives the same error dozens of times in a second |
| Anything to say | It writes on the standard error, in its own format |

## Options

- **Trust the defaults.** Records would be lost in silence.
- **Set what can be set, and watch the rest.**

## Decision

**The settings** say it all: read everything, stop at an offset that is not there, check the CRC, save nothing in Kafka, and no log of its own. The waits are those of the decisions 19 and 21.

**A reading that stands still.** After 30 seconds with nothing, the consumer asks Kafka, by another connection, where the log ends. If there are records, it changes the client for a new one, at the same offset, and tells it. The time is longer than the 5 seconds that Kafka may hold a reading, so that it does not start again without end.

**The topic** is looked for in the first reading that brings nothing, and the 60 seconds of [decision 21](0021-how-long-to-wait-and-when-to-stop.md) count from there.

**The errors** are those of decision 21. Each kind that passes goes to the log once in an outage, and again after 30 seconds.

**A question that loses its broker** passes too. If Kafka is killed while the consumer asks where the log ends, `librdkafka` may give `_DESTROY_BROKER`: it dropped the broker, with the question in flight. After a connection that breaks it asks again by itself, and after this error it does not. So the consumer tells it in the log, goes on reading, and asks again after at most 30 more seconds with nothing new. This works around a behavior of the library, and does not correct it ([issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)).

**An offset before the last one** stops the consumer. Kafka never does that.

## Consequences

- After an outage of Kafka, up to 30 seconds more may pass before the consumer reads again. Nothing is lost in between.
- The next offset may differ from that of another client where there are marks of transactions, which only some clients count. The topic of the comparison has none.
- A signal waits for the reading under way: about 1 second, or up to 2 while the consumer asks something.
- The reading that stood still looks like the defect of `librdkafka` that [decision 11](0011-confluent-kafka-for-the-producer.md) found in the producer: it forgets its only broker and never connects again. It was seen once here, and the cause was not looked for.
- If the log ends with the mark of a transaction, the consumer opens the reading again and repeats the warning every 30 seconds, without end: the mark counts in the end of the log, and never comes as a record. Nothing is lost, and our producer does not use transactions.
- Not tested: a quota, and a wrong CRC. By the settings, a wrong CRC stops the consumer.
