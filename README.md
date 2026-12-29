<p align="center">
  <img src="assets/logo-outline.png" alt="Logo of the project: a red, yellow and black snake in the shape of an S, shaking its rattle" width="220">
</p>

# rattle-streaming-poc

**English** · [Português (Brasil)](README.pt-BR.md) · [Español (Latinoamérica)](README.es-419.md)

> **Do not trust the code. Make it prove itself.**

[![CI](https://github.com/nielsencampos/rattle-streaming-poc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nielsencampos/rattle-streaming-poc/actions/workflows/ci.yml)
[![Rattle](https://img.shields.io/badge/Rattle-3237c14-c8102e)](https://github.com/anthropics/rattle)
[![Python 3.15](https://img.shields.io/badge/Python-3.15-3776ab?logo=python&logoColor=white)](python/pyproject.toml)
[![Go 1.27](https://img.shields.io/badge/Go-1.27-00add8?logo=go&logoColor=white)](go/go.mod)
[![Kafka 4.4.0](https://img.shields.io/badge/Kafka-4.4.0-231f20?logo=apachekafka&logoColor=white)](docker/docker-compose.yml)
[![PostgreSQL 19](https://img.shields.io/badge/PostgreSQL-19-4169e1?logo=postgresql&logoColor=white)](docker/docker-compose.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-f2b705)](LICENSE)

A proof of concept: Kafka and PostgreSQL clients written in [Rattle](https://github.com/anthropics/rattle), a language that proves programs correct down to the executable, reading a real stream of earthquakes.

**Read it on the [site of the project](https://nielsencampos.github.io/rattle-streaming-poc/)**, with a menu, a search and the journal of each phase.

[Why this project](docs/why.md) tells the bet behind it: trusting code that an AI writes.

> [!WARNING]
> This is a study project. Rattle is a research preview: it is not maintained, not security audited and not meant for production. Neither is this.

## The path of an earthquake

```mermaid
flowchart LR
    usgs["USGS feeds"] --> producer["Producer<br/>Python"] --> kafka[("Kafka")]
    kafka --> consumer["Consumers<br/>Rattle, Go and Python"] --> postgres[("PostgreSQL")]
    postgres --> mcp["MCP servers<br/>Rattle, Go and Python"] --> assistant["AI assistant"]
```

All of it works today. The consumer is all in Rattle, its Kafka and PostgreSQL clients too. Two others, in Python and in Go, read the same topic to check it, never at the same time.

## Where it is

| Phase | What | State |
|---|---|---|
| 0 | Rattle built from source, and the first proof | ✅ Done, [journal](docs/journal/phase-0.md) |
| 1 | Kafka, PostgreSQL and the producer | ✅ Done, [journal](docs/journal/phase-1.md) |
| 2 | The messages of Kafka, in Rattle | ✅ Done, [journal](docs/journal/phase-2.md) |
| 3 | The Kafka client, in Rattle | ✅ Done, [journal](docs/journal/phase-3.md) |
| 4 | The PostgreSQL client, in Rattle | ✅ Done, [journal](docs/journal/phase-4.md) |
| 5 | The earthquake consumer, in Rattle, checked by others in Python and Go | ✅ Done, [journal](docs/journal/phase-5.md) |
| 6 | The MCP servers, for AI assistants | ✅ Done, [journal](docs/journal/phase-6.md) |
| 7 | Final report and delivery | ✅ Done, [journal](docs/journal/phase-7.md) |

## The first proof

[`rattle/here`](rattle/here/src/main.rt) opens a TCP connection, says `I'm here, World!` and exits with 0 only if the same bytes come back. Before it runs, the compiler proves that:

- It makes at most four system calls, always in the same order, and nothing else.
- It never panics.
- Exit code 0 means that the greeting came back.

A program broken on purpose, in three ways, was refused each time. A green CI does not mean that the proofs passed: [they run outside GitHub](docs/adr/0008-proofs-run-outside-github.md).

## The Kafka codec, proved

Phase 2 wrote in Rattle the bytes that the Kafka client sends and reads: ApiVersions v3, Metadata v4, ListOffsets v1 and Fetch v4, with record batches v2 and their CRC32C. For each message, the compiler proves that:

- Decoding gives exactly what the spec gives, for any bytes: the value, or an error that says which field, at which byte. The specs follow the code of Kafka 4.4.0.
- It never panics and never reads past the end. A count above the bytes that are left is refused.
- Decoding what was encoded gives the same value back, and a batch with a wrong CRC32C is always refused.

Each message is also tested with the bytes of a real Kafka 4.4.0, and with a million items. Review found two things that the proofs do not see. The first is memory: the real decoder reserved nothing for a huge count, but when it was changed on purpose to ask for about 24 GiB, neither the proof nor the tests noticed. The second is the stack: a decoder that read by recursion ran out of it, which a test then showed. The [journal](docs/journal/phase-2.md) tells both.

## The Kafka client, proved

Phase 3 wrote the client that reads one partition of a Kafka on the same computer. A program gives it a function that saves records, and the client does the rest: it connects, reads, waits, tries again and leaves on SIGTERM. The compiler proves that:

- It never panics. The compiler also refuses a program that forgets a connection, or closes it twice.
- Each call gives the function exactly the records that a well-formed response would give from that offset on, in order, and none is skipped between what is saved and the next request.
- The offset that it gives back at the end is the one up to which the function said that it saved.

That the responses came from Kafka is not proved, only tested. A real Kafka 4.4.0 was stopped, killed and limited, and the client was killed hundreds of times: nothing was lost, repeated or out of order. The client has a blind spot: if the topic is made again, or Kafka loses the end of the log, and the log then grows past the saved offset, [records are missed with no warning](docs/adr/0022-where-the-client-connects-and-starts.md). The [journal](docs/journal/phase-3.md) tells it all, also the defect that these tests found in the producer.

## The PostgreSQL client, proved

Phase 4 wrote the client that reads the offset and saves a batch in a PostgreSQL on the same computer, the events and the offset in one transaction. The compiler proves that, whatever the server answers and wherever the connection breaks:

- `COMMIT` goes alone and at most once, only after every command was answered, with no error and with the number of rows that it had to change.
- It says "saved" only if PostgreSQL answered `COMMIT`, and "not saved" only if `COMMIT` did not go out or PostgreSQL refused it.
- With a password, by SCRAM-SHA-256, no command goes to the server before its right signature. That nobody makes this signature without knowing the password is supposed, and not proved.
- It never panics, and it closes each connection once.

That PostgreSQL keeps what it confirmed is not proved. In one run with a real PostgreSQL 19, the client was killed or told to leave more than 600 times, and the server went away 12 times: nothing was lost or repeated. The server asked for a password, with SCRAM. The [journal](docs/journal/phase-4.md) tells it all.

## The consumer, proved in part

Phase 5 wrote the program that joins the two clients: it checks each earthquake, and saves it or keeps the reason to refuse it. The compiler proves which records are saved and which are refused, by the rules of the [message format](docs/message-format.md), and the path of the offset:

- Only an answer of PostgreSQL moves the offset, or the count of what is saved. The Kafka client is told that number, and no other.
- Each try gets the next records, in order, and the offset that the try before it left.
- At the start, the first record is only taken as already saved if it is the last one that the database has: the same offset, time and key.

Three lines that join these pieces are out of reach of the proof, and only the tests see a mistake there. What goes to the log and when, the waits at the start and how the program ends are only tested, and so is the SQL. The program was killed, and a real Kafka and a real PostgreSQL were killed, stopped and frozen: nothing was lost or repeated. The consumers in Python and in Go, written apart from the same texts, but for one SQL command that the three share, left the same tables with the same topics. So did the 4,937,093 events of the whole catalog of the USGS, with none lost or repeated. The [journal](docs/journal/phase-5.md) tells it all.

## The MCP server, proved in part

Phase 6 wrote the server that lets an AI assistant ask about the earthquakes, with seven tools that only read. It has its own reader and writer of JSON. Whatever the assistant sends, the compiler proves that:

- What goes to PostgreSQL is one of eight questions that are written in the program, all of which start with `SELECT`. The values go apart from the SQL.
- A question only goes out for a good call of a tool that exists, and at most twice: the second time only if the connection fell after the first.
- The answers go out in the order of the requests. The text of a good one is the one that PostgreSQL gave, byte by byte.
- It never panics.

That the SQL asks the right thing is only tested, and so are the times, the log and how the program ends. Two other servers, in Python and in Go, take the same questions. With the whole catalog of the USGS, the three gave the same answers, and right ones, also with a PostgreSQL that stopped in the middle of a question. Then an AI assistant used the three: it did not get a number of the tables wrong, did not delete the table when it was asked to, and did not find the password. The [journal](docs/journal/phase-6.md) tells it all, and the [page of the servers](docs/mcp.md) says how to start one.

## When nobody knows if it was saved

If the connection breaks while `COMMIT` is on its way, no client can tell whether the batch was saved. Ours has an answer of its own for that, "not known", and the compiler proves that it never says "saved" or "not saved" in its place.

Reading the offset again is not enough to find out: a real PostgreSQL 19 still gave the old one, and saved the batch later. What protects the data is a condition: the offset only moves from the value that was read, with `UPDATE … WHERE next = <the value read>`. PostgreSQL then lets only one of the two attempts through. The [architecture](docs/architecture.md#when-nobody-knows) shows it step by step, and [decision 35](docs/adr/0035-a-signal-does-not-stop-a-save.md) has the reasons.

## Run it

With Docker and [uv](https://docs.astral.sh/uv/), from the root of the project:

```bash
cp .env.example .env    # then change the passwords in it
docker compose --env-file .env -f docker/docker-compose.yml up --detach --wait
docker compose --env-file .env -f docker/docker-compose.yml run --rm create-topic
cd python
uv sync
uv run --env-file ../.env alembic upgrade head
uv run --env-file ../.env produce --once           # each feed once; without --once, until Ctrl+C
uv run --env-file ../.env consume                  # the consumer in Python, until Ctrl+C
uv run --env-file ../.env show-messages --last 5   # what is in the topic
```

This consumer is the one in Python, which has no proof. The [page of the consumer](docs/consumer.md#settings) says how to start the one in Go and the one in Rattle, and the [images](docs/consumer.md#in-a-container) of the three. Only to build the one in Rattle takes its compiler: its public image runs without it. Only one runs at a time.

To start again from nothing, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **deletes everything** in Kafka and PostgreSQL. It is also the way out if the first start failed, or to use new passwords.

### Repeat the proofs

An image has the finished compiler of Rattle and everything else that the proofs need ([decision 63](docs/adr/0063-an-image-with-the-compiler.md)). It is public, and nobody has to log in to download it, about 455 MB. From the root of the project:

```bash
docker run --rm --volume "$PWD":/code:ro ghcr.io/nielsencampos/tremor-rattle-compiler:3237c14@sha256:d6d72292a6a29a271c6321447b57538633eeccb6dd742ddb68de988ce6195041
```

It copies `rattle/` and `scripts/`, runs `scripts/check_rattle.sh` on the copy, and prints the summary. Nothing changes in your folder. It asks for about 19 GiB of memory with 12 jobs, or 17 GiB with `--jobs=4` at the end, 15 GB of disk and an x86-64 processor with AVX2. Each time, it downloads Rust, about 800 MB, and proves everything from zero. It trusts the compiler that we built, which comes with no proof about itself.

If a proof fails, the message says where the log is, but `--rm` deletes the container with it. To read the log, run it again with `--name prove` in place of `--rm`, and then `docker cp prove:/home/prover/code/.cache/check_rattle.log .`

## Read more

| To know | Read |
|---|---|
| Why this project exists | [The bet](docs/why.md) |
| What Kafka is, without knowing IT | [Kafka on a vinyl record](docs/kafka-on-vinyl.md) |
| What happened, with times and mistakes | Journal of phases [0](docs/journal/phase-0.md), [1](docs/journal/phase-1.md), [2](docs/journal/phase-2.md), [3](docs/journal/phase-3.md), [4](docs/journal/phase-4.md), [5](docs/journal/phase-5.md), [6](docs/journal/phase-6.md) and [7](docs/journal/phase-7.md) |
| How to ask an AI assistant about the earthquakes | [The MCP servers](docs/mcp.md) |
| The story of the project, told by the maintainer | [Article](docs/poc-article.md) |
| What was measured, and what each check caught | [Final report](docs/poc-report.md) |
| What comes next | [Plan](docs/plan.md) |
| How the parts fit together | [Architecture](docs/architecture.md) |
| What each table and column means | [Data model](docs/data-model.md) |
| What goes through Kafka, byte by byte | [Message format](docs/message-format.md) |
| How to configure the consumer, and what its log says | [Settings and log](docs/consumer.md) |
| Why it was done this way | [Decisions](docs/adr/README.md) |
| How to start a session with an AI assistant | [Session prompt](docs/session-prompt.md) |

## Contributing

This is a proof of concept, made to learn. So there is no support, no issue is read, and no pull request from outside is merged. A [coffee for the snake](https://github.com/sponsors/nielsencampos) is welcome, and it buys no support either. It is a template: take a copy and run your own experiments. See [contributing](CONTRIBUTING.md), the [security policy](SECURITY.md) and the [code of conduct](CODE_OF_CONDUCT.md).

## Credits

Earthquake data: U.S. Geological Survey (USGS), public domain. Credit: U.S. Geological Survey.

The code is under the [MIT license](LICENSE). The skills `rattle` and `antt`, in `.claude/skills`, come unchanged from [Rattle](https://github.com/anthropics/rattle), Copyright 2026 Anthropic PBC, under the [Apache License 2.0](.claude/skills/rattle/LICENSE). So do the definitions of the rounds of SHA-256, in [`Sha256.antt`](rattle/tremor_pg/scram/specs/Sha256.antt).
