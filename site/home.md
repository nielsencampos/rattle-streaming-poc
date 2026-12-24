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

## What it is

The USGS publishes the earthquakes of the whole world. A producer, in Python, reads them and sends them to Kafka. The plan is that a consumer checks each one and keeps it in PostgreSQL, and that this consumer and its Kafka and PostgreSQL clients are written in [Rattle](https://github.com/anthropics/rattle), a language that proves programs correct down to the executable.

## Where it is now

Phases 0 and 1 are done. Phase 2 is the next one, and the [plan](../docs/plan-1.0.md) describes them all.

| Phase | What it brings | State |
|---|---|---|
| 0 | Rattle built, and the first program proved | Done |
| 1 | Kafka, PostgreSQL, the message and the producer | Done |
| 2 to 4 | Kafka and PostgreSQL clients, in Rattle | Not started |
| 5 | Earthquake consumer, in Rattle | Not started |
| 6 | MCP server, to ask about the earthquakes | Not started |
| 7 | Report and final review | Only this site |

## What is proved, and what is not

**Proved:** one small program, [`rattle/here`](../rattle/here/src/main.rt), which opens a TCP connection, sends a greeting and reads the reply.

- It makes at most four system calls, in order, and nothing else. It never panics.
- If its exit code is 0, the reply was the same greeting.

**Tested, but not proved:** the producer, which is in Python. Its first real run published 1,812 earthquakes in Kafka.

**Not proved:**

- The clients and the consumer. They do not exist yet, so the tables of PostgreSQL are empty.
- The compiler. The one built here comes with no proof about itself, and we trust it.
- The world outside: the network, Kafka and PostgreSQL. A proof covers what our code does with what they answer.

A green CI does not mean that the proofs passed: [they run outside GitHub](../docs/adr/0008-proofs-run-outside-github.md).

## Credits

Earthquake data: U.S. Geological Survey (USGS), public domain. Credit: U.S. Geological Survey.

The code is on [GitHub](https://github.com/nielsencampos/rattle-streaming-poc), under the [MIT license](../LICENSE), and the [README](../README.md) says how to run it.
