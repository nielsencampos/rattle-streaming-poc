# 52. With no broker and no error, the client tries again

**English** · [Português (Brasil)](0052-no-broker-and-no-error.pt-BR.md) · [Español (Latinoamérica)](0052-no-broker-and-no-error.es-419.md)

**Accepted**, on 2026-12-26 · [All decisions](README.md)

## Context

The client in Rattle stops if Metadata does not have exactly one broker ([decision 22](0022-where-the-client-connects-and-starts.md)). That rule was about clusters with more than one, and it also caught an empty list. A Kafka that is stopping gives error 5 with that list, and the errors come first, so the client tries again. But with no error at all, it stopped for good, and somebody had to start it again.

A fake broker showed it. The code of Kafka 4.4.0 says how a real one could do the same. To answer Metadata, `KafkaApis.scala` reads the topic first and the list of brokers later. Each one reads the state of the cluster at its own moment, in `KRaftMetadataCache.java`. If the broker is marked as unavailable between the two, the topic has no error and a leader, and the list is empty.

**That was read, and not seen.** A real Kafka was frozen for 20 seconds with `docker pause`, 8 times. Its own log says that it was marked as unavailable each time, and as available again in the same millisecond. That does not always happen: on other machines, a Kafka frozen for as long was sometimes never marked. None of the 32,000 answers that waited for it to come back had an empty list. Nor did any of the 80 outages of the [journal of Phase 5](../journal/phase-5.md) stop the client.

In the code that was read, a leader of -1 always comes with an error. So the answer of the fake broker, with -1 and no error, is not one that this code gives.

## Options

- **Stop**, as before: the rule is simple, but an outage that passes by itself leaves the client stopped.
- **Try for 60 seconds, then stop**, as with a topic that does not exist.
- **Try again forever**, as with error 5.

## Decision

- With no error in the topic and in the partition, and with no broker in the list, the client tries again forever. The waits are the ones of error 5, from the same offset ([decision 21](0021-how-long-to-wait-and-when-to-stop.md)).
- The leader in that answer does not matter.
- Each try is an event, with the reason: `Brokers`, and a count of 0.
- The error codes still come first.
- The client still stops with more than one broker, and with a leader that is not the only broker.

## Consequences

- The proof was right, and the rule was not: the client did exactly what the specification said, and the specification had not thought of this case.
- Three laws in `rattle/tremor_kafka/client/lemmas/LoopLaws.antt` say it for every number: none tries again, any other number stops, and so does any other leader.
- A broker that always gives an empty list is tried forever, once every 5 seconds, and each try is reported. Whoever runs the client has to watch the events.
- The consumers in Python and Go use other libraries. This decision is not about them.
