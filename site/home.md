# Can we trust the code that an AI writes?

**English** · [Português (Brasil)](home.pt-BR.md) · [Español (Latinoamérica)](home.es-419.md)

A laboratory to find out, still being built: a real stream of earthquakes, and programs that carry a proof of what they do.

- [Read the journal](../docs/journal/phase-0.md)
- [Why this project](../docs/why.md)
- [Kafka on a vinyl record](../docs/kafka-on-vinyl.md), for people who never worked in IT

> [!WARNING]
> This is a study project. Rattle is a research preview: it is not maintained, not security audited and not meant for production. Neither is this.

## The journal

What was tried, what got stuck, how it was solved and how long it took.

- [Phase 0](../docs/journal/phase-0.md): Rattle built from source on two machines, in 3 h 42 min on a mini PC with a desk fan, and the first proof.
- [Phase 1](../docs/journal/phase-1.md): Kafka, PostgreSQL, and the producer that reads the earthquakes.
- [Phase 2](../docs/journal/phase-2.md): the messages of Kafka, proved in Rattle and tested with a real broker, and the two blind spots of the proofs that review found.
- [Phase 3](../docs/journal/phase-3.md): the Kafka client, proved in Rattle and tested with a real Kafka that stops, dies and comes back, what the review could make the proof accept, and the defect that the tests found in our producer.
- [Phase 4](../docs/journal/phase-4.md): the PostgreSQL client, proved in Rattle, the entry with a password, only in a server that signs, the kills in the middle of batches with a real PostgreSQL, and what to do when nobody knows if a batch was saved.
- [Phase 5](../docs/journal/phase-5.md): the earthquake consumer, in Rattle, with the path of the offset proved, and two others, in Python and Go, to check it. The three read the 4,937,093 events of the whole catalog of the USGS and left the same tables, with none lost or repeated. Their [images](../docs/consumer.md#in-a-container) are public.
- [Phase 6](../docs/journal/phase-6.md): the MCP servers, in Rattle, Go and Python. The three give the same answers, and right ones, with the whole catalog of the USGS, and an AI assistant used them. Their [images](../docs/mcp.md#start-one-in-a-container) are public.
- [Phase 7](../docs/journal/phase-7.md), in progress: the site, notes for the report, and nine runs with the whole catalog. The three consumers left the same tables, and Rattle was the slowest and the lightest in memory. The [final report](../docs/poc-report.md) has it all.

## What it is

The USGS publishes the earthquakes of the whole world. A producer, in Python, reads them and sends them to Kafka. A consumer checks each one and keeps it in PostgreSQL. This consumer and its Kafka and PostgreSQL clients are written in [Rattle](https://github.com/anthropics/rattle), a language that proves programs correct down to the executable.

## Where it is now

Phases 0 to 6 are done, and the [plan](../docs/plan.md) describes them all. Phase 7, the last one, is in progress: the measurements and the report are done, and an article is left.

| Phase | What it brings | State |
|---|---|---|
| 0 | Rattle built, and the first program proved | Done |
| 1 | Kafka, PostgreSQL, the message and the producer | Done |
| 2 | The messages of Kafka, in Rattle | Done |
| 3 | Kafka client, in Rattle | Done |
| 4 | PostgreSQL client, in Rattle | Done |
| 5 | Earthquake consumer, in Rattle, checked by others in Python and Go | Done |
| 6 | MCP servers, to ask about the earthquakes, in Rattle, Go and Python | Done |
| 7 | Measurements, report, article and final review | In progress |

## What is proved, and what is not

**Proved:** one small program, [`rattle/here`](../rattle/here/src/main.rt), which opens a TCP connection, sends a greeting and reads the reply.

- It makes at most four system calls, in order, and nothing else. It never panics.
- If its exit code is 0, the reply was the same greeting.

**Proved:** the messages of Kafka that the client uses, in [`rattle/tremor_kafka`](../rattle/tremor_kafka): ApiVersions v3, Metadata v4, ListOffsets v1 and Fetch v4, with record batches v2 and their CRC32C.

- Decoding gives exactly what the spec gives, for any bytes, with an error that says which field, at which byte. It never panics and never reads past the end.
- A count above the bytes that are left is refused, and a batch with a wrong CRC32C always is.
- Decoding what was encoded gives the same value back.

**Proved:** the Kafka client, in [`rattle/tremor_kafka/client`](../rattle/tremor_kafka/client), which reads one partition and hands the records to a function that saves them.

- Each call has exactly the records that a well-formed response would give from that offset on, in order. None is skipped between what is saved and the next request.
- The offset that it gives back is the one up to which the function said that it saved. It never panics.

**Proved:** the PostgreSQL client, in [`rattle/tremor_pg`](../rattle/tremor_pg), which saves a batch and its offset in one transaction, whatever the server answers and wherever the connection breaks.

- `COMMIT` goes alone and at most once, only after every command was answered, with no error and with the number of rows that it had to change.
- It says "saved" only if PostgreSQL answered `COMMIT`. If nobody can know, it says so, and never "saved" or "not saved". It never panics.
- With a password, no command goes to the server before its right signature. That nobody makes this signature without knowing the password is supposed, and not proved.

**Proved:** the path of the offset in the consumer, in [`rattle/consumer`](../rattle/consumer).

- Only an answer of PostgreSQL moves the offset, or the count of what is saved, and the Kafka client is told that number, and no other.
- Each try gets the next records, in order, and the offset that the try before it left.

**Proved:** what the MCP server asks, in [`rattle/mcp`](../rattle/mcp), whatever the assistant sends. It has its own reader and writer of JSON, in [`rattle/json`](../rattle/json).

- What goes to PostgreSQL is one of eight questions written in the program, all of which start with `SELECT`, and only for a good call of a tool that exists. The values go apart from the SQL.
- The answers go out in the order of the requests, and the text of a good one is the one that PostgreSQL gave, byte by byte. It never panics.

**Tested, but not proved:**

- That those responses are the ones that Kafka sent. A real Kafka was stopped, killed and limited, and the client was killed 689 times in one run: nothing was lost, repeated or out of order.
- That PostgreSQL keeps what it confirmed, and undoes a transaction whose connection closed before `COMMIT`. In one run with a real one, the client was killed or told to leave more than 600 times, and the server went away 12 times: nothing was lost or repeated.
- The rest of the consumer: its SQL, its log, its waits, and what happens when it is killed, or its servers are killed, stopped or frozen. Two other consumers, in Python and in Go, leave the same tables, also with the whole catalog of the USGS.
- The rest of the MCP server: that its SQL asks the right thing, its times, its log and how it ends. Two others, in Python and in Go, give the same answers.
- The producer, which is in Python. Its first real run published 1,812 earthquakes in Kafka.
- That a decoder keeps the same stack and reserves no memory before its checks, however many items. Tests with a million items show it, and the code uses loops, with no recursion.
- What the values of Kafka mean, such as an offset of -1 with an error. The specs say which bytes come, not what Kafka means by them.

**Not proved:**

- What the Kafka client cannot see: if the topic is made again, or Kafka loses the end of the log, and the log then grows past the saved offset, [records are missed with no warning](../docs/adr/0022-where-the-client-connects-and-starts.md).
- The compiler. The one built here comes with no proof about itself, and we trust it.
- The world outside: the network, Kafka and PostgreSQL. A proof covers what our code does with what they answer.

A green CI does not mean that the proofs passed: [they run outside GitHub](../docs/adr/0008-proofs-run-outside-github.md).

## Credits

Earthquake data: U.S. Geological Survey (USGS), public domain. Credit: U.S. Geological Survey.

The code is on [GitHub](https://github.com/nielsencampos/rattle-streaming-poc), under the [MIT license](../LICENSE), and the [README](../README.md) says how to run it.
