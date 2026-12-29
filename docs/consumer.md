# The consumer: settings and log

**English** · [Português (Brasil)](consumer.pt-BR.md) · [Español (Latinoamérica)](consumer.es-419.md)

The three consumers, in Rattle, Python and Go, read the same settings and write the same sentences in the log. This page is the contract between them.

## Settings

They are environment variables. `.env.example` has them. An empty one counts as missing. They are checked in the order of the table, and the first wrong one stops the consumer, with one of [these sentences](#why-it-stopped). `testdata/settings-v1.json` has good and wrong values of each one, and the tests of the consumers try them all.

The producer and `show-messages` use the topic and the port of Kafka too, and check them with the same rules, order and sentences, before they read a feed or connect. With a wrong one, `produce` leaves with code 0, as the consumers do ([decision 44](adr/0044-when-docker-starts-it-again.md)). `produce --once` and `show-messages`, which a person or a script runs, leave with code 1.

| Variable | Default | What it is |
|---|---|---|
| `POSTGRES_CONSUMER_PASSWORD` | none | The password of the user `tremor_consumer`. Without it, the consumer stops before it connects. Only printable ASCII ([decision 3](adr/0003-scram-written-in-rattle.md)). |
| `TREMOR_TOPIC` | `earthquakes` | The topic: from 1 to 249 letters with no accent, digits, `.`, `_` or `-`, but not only `.` or `..`. It only changes when the log is another one ([decision 41](adr/0041-the-consumer-recognizes-the-log.md)). |
| `TREMOR_KAFKA_PORT` | `9092` | The port of Kafka on this computer: from 1 to 5 digits, and from 1 to 65535. |
| `TREMOR_POSTGRES_PORT` | `5432` | The port of PostgreSQL on this computer, with the same rule. |

The address is always `127.0.0.1`, the database is `tremor` and the partition is 0. No variable of PostgreSQL itself, such as `PGHOSTADDR`, changes the connection. To start the one in Python, in `python/`: `uv run --env-file ../.env consume`. The one in Go, in `go/`: `(set -a; . ../.env; go run ./cmd/consume)`. The one in Rattle, in `rattle/`, on the computer that has the compiler: `bazel build //consumer/program:consume`, and then `(set -a; . ../.env; bazel-bin/consumer/program/consume)`. Only one consumer runs at a time.

### In a container

The three also have an image: `consume-go`, `consume-python` and `consume-rattle`. From the root of the project, with Kafka and PostgreSQL running and `.env` ready, these commands build and start the one in Go, show its log, and stop it. For the one in Python, only the name changes:

```bash
docker compose --env-file .env -f docker/docker-compose.yml up --detach --build consume-go
docker compose --env-file .env -f docker/docker-compose.yml logs --follow consume-go
docker compose --env-file .env -f docker/docker-compose.yml stop consume-go
```

The image of the one in Rattle has a command of its own, since the program comes from the compiler and not from Docker. It only works on the computer that has the compiler, with everything committed and the program already made. The log and the end are as above, with `consume-rattle`:

```bash
scripts/build_rattle_image.sh consume-rattle
docker compose --env-file .env -f docker/docker-compose.yml up --detach consume-rattle
```

Its labels say where the program comes from: the commits of this project and of Rattle, the SHA-256 of the compiler and of the program, and the pull request with the output of the proofs. The CI does not build this image. It tests the public one, and fails if what it uses of `rattle/` is not the same as in the commit of its label.

The three are also public in the [packages of the project](https://github.com/nielsencampos?tab=packages&repo_name=rattle-streaming-poc), for x86-64, and the [journal](journal/phase-6.md#the-six-images-are-public) has the digests of the ones of today. So the one in Rattle also runs on a computer with no compiler. The second command gives it the name that Compose looks for:

```bash
docker pull ghcr.io/nielsencampos/tremor-consumer-rattle:phase6-pre-rehearsal
docker tag ghcr.io/nielsencampos/tremor-consumer-rattle:phase6-pre-rehearsal tremor-consumer-rattle:phase-6
docker compose --env-file .env -f docker/docker-compose.yml up --detach consume-rattle
```

None of them starts with the others: each one only does by its name. Docker starts it again if it dies or breaks, and leaves it alone after `stop`, or if it stops by itself, as in [decision 44](adr/0044-when-docker-starts-it-again.md). `docker run --env-file` does not do the same: it keeps the quotes of `.env` as a part of the password, and Compose takes them out.

## Sentences of the log

[Decision 45](adr/0045-one-line-that-may-be-lost.md) says how a line is written. These are the texts, after the level. The words in capitals change.

| Level | Sentence | When |
|---|---|---|
| `INFO` | `started: topic TOPIC, from the start` | Nothing was ever saved from this topic. |
| `INFO` | `started: topic TOPIC, from offset OFFSET` | It goes on from where it stopped. |
| `INFO` | `batch saved: RECORDS records, next offset OFFSET, MS ms` | One line for each part, when all of it is saved. A part has up to 1,000 records, and is normally one transaction ([decision 40](adr/0040-a-large-response-is-saved-in-parts.md)). `RECORDS` counts the saved and the refused ones. |
| `INFO` | `stopped: a signal asked for it` | SIGTERM or SIGINT. |
| `WARNING` | `refused: offset OFFSET, REASON` | One line for each refused record, before the line of its part. `REASON` is one of the [list](message-format.md#what-a-consumer-refuses-and-in-which-order). |
| `WARNING` | `trying again in SECONDS s: WHY` | PostgreSQL did not take a part, or is not there when the consumer starts, and that may pass. After a signal there is no line, since there is no other try. If the answer to a `COMMIT` is lost, the one in Rattle tries again at once with no line, and only writes this and waits the second time in a row. The ones in Python and Go do it the first time. If only a refusal, or the row of the offset, turns out to be there already, it is the other way round: the one in Python writes this and waits, and the others try again at once ([decision 61](adr/0061-what-the-program-carries-to-the-next-part.md)). |
| `WARNING` | `Kafka: WHY` | A problem with Kafka that passes. The client connects again by itself. Each kind of error goes out once in an outage, and again every 30 seconds while it lasts. For the one in Rattle, an outage ends with any good reading, also an empty one. For the ones in Python and Go, it ends when something new comes from the topic: a second outage before that is the same one. |
| `WARNING` | `LINES log lines lost` | Lines that found no room, as said below. |
| `ERROR` | `stopped: WHY` | It stopped for good, and somebody has to look. |

`MS` is the time of the last try, in whole milliseconds, rounded down: from its start, with the new connection if it needed one, to the answer to `COMMIT`. If the try only found out that the part was already saved, it ends when that is known.

**A part that was already saved up to the middle** ([decision 42](adr/0042-after-not-known-read-the-offset.md)) has its lines only when the rest is saved too: one for each refused record, and one `batch saved` that counts all of them.

## Why it stopped

What comes after `stopped: `, as an error. The code of the program is 0 in all of them ([decision 44](adr/0044-when-docker-starts-it-again.md)).

| Sentence | When |
|---|---|
| `POSTGRES_CONSUMER_PASSWORD is missing or empty` | There is no password. |
| `POSTGRES_CONSUMER_PASSWORD has a character that is not printable ASCII` | Any character that is not from the space to `~`. |
| `TREMOR_TOPIC is not a name of a topic` | It does not follow the [rule](#settings). |
| `TREMOR_KAFKA_PORT is not a port` | The same. |
| `TREMOR_POSTGRES_PORT is not a port` | The same. |
| `offset OFFSET: version VERSION is unknown` | A message of another version. Everything before it is saved. |
| `the record at offset OFFSET is not the one that was saved: the topic was made again, or lost its end` | Another log ([decision 41](adr/0041-the-consumer-recognizes-the-log.md)). |
| `offset OFFSET is not in the log, WHY` | The log is shorter than what was saved, or its start is gone. If no record came yet, the one in Python writes `of the start` in the place of the number. |
| `there is no partition 0 of a topic TOPIC` | For 60 seconds. |
| `a refused record from OFFSET to OFFSET is already there, and the offset is not: is it another log with the same name?` | Another log too ([decision 47](adr/0047-a-row-that-is-already-there.md)). The two are the first and the last record of the part. If the part was already saved up to the middle, the one in Rattle starts at the first record that is left. |
| `the offset is OFFSET, and not from OFFSET to OFFSET: somebody else moves it` | Two consumers at the same time. The first `OFFSET` is the one in the database, or `missing` if the row is gone. The second is the one that was saved before the part, or the one of its first record if nothing was. The third is the one after its last record. If the part was already saved up to the middle, the second is where it stopped, but in the one in Go it is still the one from before the part. |
| `Kafka: WHY` | Kafka or its client gave an error that does not pass. |
| `PostgreSQL CODE: WHY` | PostgreSQL gave an error that does not pass. `CODE` has 5 characters, or is `connection` if there is none. |

Where there is `WHY`, each consumer has the words of its own client. No sentence has a password, nor anything of a message, and the one of a wrong variable never has its value. Of an error of PostgreSQL, the ones in Python and Go only write the main message: its detail has the whole row.

The one in Rattle writes nothing of that message, since it may have values too. Its `WHY` has words of its own, by the code: `the password is wrong` (`28P01`), `it was told to stop` (`57P01`), `it is starting or stopping` (`57P03`), `a table is missing` (`42P01`), `the user may not do this` (`42501`), and `it gave this error` for any other. If the code is not 5 capital letters or digits, `connection` takes its place.

Two more sentences, also as an error, are for what a new start may fix. The program leaves with code 1, and Docker starts it again:

| Sentence | Program | When |
|---|---|---|
| `broke: KIND at PLACE` | Python and Go | An error that nobody expected. It has only the kind and the place, and nothing of the error itself. |
| `broke: records are waiting from offset OFFSET, and the client of Kafka does not bring them` | Only Go | Twice in a row, with 30 seconds between them, Kafka said that there are records, and none came ([decision 53](adr/0053-how-go-reads-kafka.md)). |

The one in Rattle has no sentence for this. It leaves with code 1, and no line, if the standard error is closed or if it cannot listen to the signals ([decision 61](adr/0061-what-the-program-carries-to-the-next-part.md)).

## Lines that were lost

This completes [decision 45](adr/0045-one-line-that-may-be-lost.md), for the three consumers. It says that the number of lost lines goes in the next line that goes out. It goes in a line of its own, since the end of a long text is cut at 512 bytes:

- Before the next line, the consumer writes `LINES log lines lost`, such as `3 log lines lost`.
- The count goes back to 0 only if that line goes out.
- If it does not, the next line is not tried, and is one more in the count. The line of the count itself never counts.
