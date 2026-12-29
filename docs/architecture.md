# Architecture

**English** · [Português (Brasil)](architecture.pt-BR.md) · [Español (Latinoamérica)](architecture.es-419.md)

How the parts fit together. This page grows with each pull request, and says what exists and what is still a plan. If Kafka is new to you, start with the [vinyl record](kafka-on-vinyl.md).

## Context

```mermaid
flowchart LR
    usgs["USGS<br/>public earthquake feeds"]
    poc["<b>rattle-streaming-poc</b><br/>reads, checks and keeps the earthquakes"]
    assistant["AI assistant<br/>asks about the earthquakes"]

    usgs -->|"GeoJSON over HTTPS"| poc
    assistant -->|"MCP, read-only"| poc
```

The USGS publishes each earthquake and changes it later, when a person reviews it. The project follows those changes, keeps the current version of each event, and answers questions about them.

## Containers

Kafka and PostgreSQL run in Docker, on this machine only: no port is open to the network. `docker/docker-compose.yml` has the exact versions.

```mermaid
flowchart LR
    usgs["USGS feeds"]
    producer["Producer<br/>Python"]
    kafka[("Kafka 4.4.0<br/>topic earthquakes")]
    consumer["Consumers<br/>Rattle, Python and Go"]
    postgres[("PostgreSQL 19.0<br/>database tremor")]
    mcp["MCP servers<br/>Rattle, Python and Go"]
    migrations["Migrations<br/>Alembic"]

    usgs --> producer --> kafka --> consumer --> postgres
    migrations --> postgres
    postgres --> mcp
```

Only one consumer runs at a time. Kafka has one node, which is broker and controller, and no password. It never creates a topic by itself: a command creates `earthquakes`, with one partition, no compression and no expiry.

## The producer

One program, which does one thing at a time: it waits for the next feed, reads it, sends what is new and waits for Kafka to confirm. Before the first feed, it checks its [settings](consumer.md#settings), with the rules of the consumer.

```mermaid
flowchart TD
    wait["Wait for the next feed"]
    ask["Ask the USGS, only if it changed"]
    read["Read each event with Decimal"]
    bad["Log and count the malformed one"]
    known{"Sent before?"}
    send["Encode and send to Kafka"]
    confirmed{"Confirmed by the broker?"}
    remember["Remember it as sent"]
    again["Ask for the whole feed next time"]

    wait --> ask
    ask -->|"304"| wait
    ask -->|"no answer, or an error: wait longer"| wait
    ask -->|"200"| read
    read --> bad
    read --> known
    known -->|"yes"| wait
    known -->|"no"| send --> confirmed
    confirmed -->|"yes"| remember --> wait
    confirmed -->|"no"| again --> wait
```

What was sent lives only in memory. If Kafka does not confirm in 30 seconds, the program gives up on that producer and makes another, since the library may never connect again. After a restart, everything in the feeds goes again, and the consumer ignores what it already has. The [message format](message-format.md) describes the bytes, and the decisions [11](adr/0011-confluent-kafka-for-the-producer.md), [12](adr/0012-a-binary-message-of-our-own.md) and [13](adr/0013-two-feeds-the-day-and-the-week.md) say why it is like this.

## The Kafka client

A library in Rattle, which reads one partition of the Kafka on 127.0.0.1. The program that uses it gives a function that saves records and another that hears what happens, and never writes the loop.

```mermaid
flowchart TD
    open["Connect, and ask for the versions,<br/>the leader and, the first time,<br/>the start of the log"]
    ask["Ask for records from an offset on"]
    save["The function of the program saves them"]
    wait["Tell what happened, and wait:<br/>100 ms, up to 5 s"]
    stop["Close, and give back<br/>the offset that is saved"]

    open --> ask
    ask -->|"records, checked"| save
    save -->|"saved"| ask
    save -->|"try again, after a wait"| save
    save -->|"stop"| stop
    open -->|"an error that passes"| wait
    ask -->|"an error that passes"| wait
    wait --> open
    ask -->|"an error that does not"| stop
```

SIGTERM ends any wait at once. While the function works, the client waits for its answer. The offset only moves when the function says that it saved, so after a crash the same records come again, and the function has to save the records and the offset together. Kafka itself waits to gather records, so the client keeps nothing between two requests. The decisions [17](adr/0017-the-function-says-how-far-it-saved.md) to [27](adr/0027-records-of-aborted-transactions-come-too.md) have the reasons, and [22](adr/0022-where-the-client-connects-and-starts.md) has its blind spot.

## The PostgreSQL client

A library in Rattle, with one connection to the PostgreSQL on 127.0.0.1 and one batch at a time. The program gives it all the commands when it opens, and each `save` is one transaction.

```mermaid
flowchart TD
    open["Connect, enter and prepare<br/>the commands and the questions"]
    read["Ask for the offset"]
    send["BEGIN, then the commands<br/>in groups of up to 1,000"]
    commit["COMMIT, alone"]
    saved["Saved"]
    undone["Not saved: close"]
    unknown["Not known: close, and<br/>read the offset again"]

    open --> read --> send
    send -->|"every answer is right"| commit
    send -->|"an error, a wrong number of rows,<br/>or the connection breaks"| undone
    commit -->|"COMMIT"| saved
    commit -->|"ROLLBACK, or an ERROR"| undone
    commit -->|"anything else"| unknown
    saved --> send
```

The client can enter with a password, by `tremor_pg/scram`. It is proved that no command then goes to the server before its right signature ([decision 36](adr/0036-only-a-server-that-signs.md)). With a real PostgreSQL 19, a wrong password stops the client after one try, and the client sends no proof to a server that does not ask for SCRAM. If the program wants it, the client also asks not to read whole tables, as it enters ([decision 55](adr/0055-the-client-asks-not-to-read-whole-tables.md)). The program gives the questions when it opens too, and chooses one by its name. It is proved that only a question of that list goes out ([decision 67](adr/0067-many-questions-by-their-names.md)). SIGTERM stops the opening and the question at once, but not a transaction, which ends by itself or by its time limit. The decisions [28](adr/0028-commit-goes-alone.md) to [35](adr/0035-a-signal-does-not-stop-a-save.md) have the reasons.

### When nobody knows

If anything breaks while `COMMIT` is being sent, or before its answer, the client says "not known". It is proved that it never says "saved" or "not saved" then. What comes next was seen with a real PostgreSQL 19:

```mermaid
sequenceDiagram
    participant A as First connection
    participant P as PostgreSQL
    participant B as New connection

    A->>P: The batch, and next from 0 to 3
    A->>P: COMMIT
    Note over A,P: The connection breaks: not known
    B->>P: What is the offset?
    P->>B: 0
    B->>P: UPDATE … SET next = 3 WHERE next = 0
    Note over P,B: It waits for the first one
    P->>P: The first COMMIT ends: next is 3
    P->>B: UPDATE 0
    Note over P,B: No row had 0: not saved again
```

The new connection read an old offset, so reading it again does not say how the first attempt ended. The `WHERE` does the work: the second attempt finds another number, changes 0 rows, and the client does not send its `COMMIT`. If the first attempt had not been saved, the second one would have gone through. In both cases the batch is there once. The client refuses the wrong number of rows, and that is proved. The `WHERE` is in the SQL of the program: the consumer in Rattle has it in `rattle/consumer`, tested with a real PostgreSQL ([decision 56](adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.md)).

## The consumer

The program that joins the two clients. It is in Rattle, and two others, in Python and in Go, follow the same rules to check it. Only one runs at a time.

```mermaid
flowchart TD
    start["Read the offset and the last record<br/>in PostgreSQL"]
    same{"Does Kafka still have<br/>that same record?"}
    check["Check each record:<br/>save, refuse or stop"]
    part["One transaction: up to 1,000 records,<br/>and the offset after them"]
    again["Open another connection,<br/>and read the offset again"]
    stop["Stop, and say why"]

    start -->|"nothing was ever saved"| check
    start --> same
    same -->|"yes"| check
    same -->|"no: another log"| stop
    check --> part
    check -->|"an unknown version, after<br/>all before it is saved"| stop
    part -->|"saved"| check
    part -->|"not saved, but it may pass,<br/>or not known"| again
    part -->|"an error that does not pass"| stop
    again -->|"it is there, all or<br/>up to the middle"| check
    again -->|"it is not there"| part
    again -->|"somebody else<br/>moved the offset"| stop
```

- **At the start,** it asks Kafka for the last record that was saved, and not for the next one. If the record that comes has another offset, time or key, the log is another one, and the consumer stops ([41](adr/0041-the-consumer-recognizes-the-log.md)).
- **Each part** has up to 1,000 records, and the events, the refusals and the offset go in one transaction ([40](adr/0040-a-large-response-is-saved-in-parts.md)). The one in Rattle has 8 seconds for the whole try, with the new connection ([59](adr/0059-the-eight-seconds-are-of-the-whole-try.md)).
- **After "not known",** and after any other failure that may pass, the offset in the database decides ([42](adr/0042-after-not-known-read-the-offset.md)). The ones in Rattle and Python read it each time. The one in Go only does it when it does not know what is saved, since the `WHERE` of the command refuses a wrong one. If a refusal was already there and the offset did not move, it is another log with the same name, and the consumer stops ([47](adr/0047-a-row-that-is-already-there.md)).
- **In Rattle,** the offset of the database and the position of the Kafka client are two numbers ([57](adr/0057-the-database-and-the-client-have-two-offsets.md)). It is proved that only an answer of PostgreSQL moves them, but for three lines that only the tests see. The log, the waits at the start and the end of the program are only tested ([61](adr/0061-what-the-program-carries-to-the-next-part.md)).

The [page of the consumer](consumer.md) has its settings and every sentence of its log.

## The database

```mermaid
erDiagram
    earthquakes ||--|{ earthquake_revisions : "event_id"
    earthquakes }o--o| earthquakes : "superseded_by"
    consumer_offsets ||--o{ rejected_events : "topic, partition_id"
```

Each program has its own user, with what its job needs and no more. The one of the consumers also has a setting for how PostgreSQL plans their commands ([ADR 62](adr/0062-general-plans-for-the-consumers.md)). The offset is in the database, next to the events ([ADR 5](adr/0005-the-offset-lives-with-the-data.md)).

```mermaid
flowchart LR
    owner(["tremor_owner"])
    consumer(["tremor_consumer"])
    mcp(["tremor_mcp"])
    schema["schema public"]
    events["earthquakes<br/>earthquake_revisions"]
    rejected["rejected_events"]
    offsets["consumer_offsets"]

    owner -->|"creates everything"| schema
    consumer -->|"reads and writes"| events
    consumer -->|"reads and writes"| offsets
    consumer -->|"only adds"| rejected
    mcp -->|"only reads"| events
    mcp -->|"only reads"| rejected
```

The [data model](data-model.md) describes each table, column and permission.

## The MCP server

The program that an AI assistant starts, to ask about the earthquakes. There are three, in Rattle, Python and Go, with the same seven tools and the same SQL. Each one reads lines from its standard input, and writes the answers to its standard output.

```mermaid
flowchart TD
    line["A line comes in"]
    kind{"What does it ask for?"}
    protocol["Answer, with no database"]
    values{"Is each value<br/>within its limits?"}
    wrong["Say what is wrong"]
    ask["One of the eight queries<br/>of the contract, with the<br/>values apart from the SQL"]
    answer["Hand over the text<br/>that PostgreSQL wrote"]

    line --> kind
    kind -->|"the protocol, or<br/>the list of tools"| protocol
    kind -->|"a tool"| values
    values -->|"no"| wrong
    values -->|"yes"| ask --> answer
```

PostgreSQL writes the text of the answer, so the three give the same bytes ([64](adr/0064-postgresql-writes-the-answer.md)). If the connection falls, a question is repeated once ([66](adr/0066-a-question-is-repeated-once.md)). The one in Rattle has its own reader and writer of JSON and its own protocol, and it is proved that a question only goes to PostgreSQL for a good line of the input. Those in Python and Go use the official library of each language. The [page of the servers](mcp.md) has the tools, the errors and how to start one.

## The tree of the project

Every folder of the first two levels, and the files that matter most. `scripts/check_docs.py` fails if a folder is missing here, or if something here does not exist.

```text
.claude/                 for the AI assistants
  skills/                the reviews of this project, and the skills of Rattle
.github/                 what GitHub reads
  ISSUE_TEMPLATE/        says that no issue is read
  workflows/             the CI
    ci.yml               the checks of each pull request
assets/                  the logo
docker/                  Kafka, PostgreSQL and the images, on this machine only
  consumer-go.Dockerfile the image of the consumer in Go
  consumer-python.Dockerfile the image of the consumer in Python
  consumer-rattle.Dockerfile the image of the consumer in Rattle
  docker-compose.yml     the images, the ports and the topic
  mcp-go.Dockerfile      the image of the MCP server in Go
  mcp-python.Dockerfile  the image of the MCP server in Python
  mcp-rattle.Dockerfile  the image of the MCP server in Rattle
  postgres/              creates the three users of the database
  rattle-compiler.Dockerfile the compiler of Rattle, to repeat the proofs
  rattle-compiler.sh     runs the proofs, inside that image
docs/                    the texts, each one in three languages
  adr/                   the decisions, with their reasons
  images/                the charts and the picture of the article
  journal/               what happened in each phase
  consumer.md            the settings and the log of the three consumers
  data-model.md          each table and column
  mcp.md                 the tools, the answers and the errors of the MCP servers
  message-format.md      the message, byte by byte, and what is refused
  metrics.md             the size and the cost of the proofs
  plan.md                the phases, and what was decided
  poc-article.md         the story of the project, told by the maintainer
  poc-report.md          the final report
go/                      what checks the programs in Rattle, in Go
  cmd/                   the consumer, the MCP server and a client for a capture
  internal/              their parts: reading, checking, saving, answering and the log
measurements/            raw numbers and logs of what was measured
  phase-5/               the speed of the consumers
  phase-6/               the rehearsal, with the MCP servers
  phase-7/               the nine runs of the three consumers
notebooks/               looks at the results again, with pandas
python/                  the producer, and what checks the programs in Rattle
  migrations/            the tables, one step at a time
  src/                   the producer, the consumer and the MCP server
  tests/                 their tests, and those of the scripts
rattle/                  what is proved
  consumer/              the consumer: parts, offset, settings and program
  event/                 reads each message, and saves, refuses or stops
  here/                  the first proof, a greeting over TCP
  json/                  reads and writes JSON, for the MCP server
  line/                  the socket of both clients, with a time limit
  log/                   the log lines
  mcp/                   the MCP server: tools, questions, input, output and program
  tremor_kafka/          the Kafka client: messages, CRC32C and the loop
  tremor_mcp/            reads the lines of an AI assistant and writes the answers
  tremor_pg/             the PostgreSQL client: messages, password and session
  wire/                  integers and bytes, never past the end
scripts/                 the checks and the captures
  build_compiler_image.sh the image with the compiler
  build_rattle_image.sh  the two images in Rattle
  check_docs.py          links, languages, and this tree
  check_go.sh            all the checks of Go
  check_rattle.sh        all the proofs, with the compiler
  compare_consumers.py   whether the consumers leave the same
  compare_mcp.py         whether the MCP servers answer the same
  rehearse.py            runs and measures the images of the three consumers, with the whole catalog
  rehearse_mcp.py        asks the MCP servers about the whole catalog
site/                    the site, made from these texts
  src/                   its colors, and what the pages share
  home.md                the home page
testdata/                examples that all the languages share
  kafka-4.4.0/           the bytes of a real Kafka
  mcp-v1/                the questions and answers of the MCP servers
  postgres-19.0/         the bytes of a real PostgreSQL
.env.example             the settings, to copy to .env
CLAUDE.md                the rules of the project, and every command
README.md                where to start
```

## What exists today

| Part | Written in | Phase | State |
|---|---|---|---|
| Checks of the texts and of the docs | Python | 1 | Ready |
| Proofs in one command, and the scan for holes and axioms | Bash and Python | 2 | Ready |
| Bytes on the wire: integers, varints, a reader that never passes the end | Rattle | 2 | Proved |
| CRC32C of a record batch, with a table | Rattle | 2 | Proved |
| Request and response headers, and ApiVersions v3 | Rattle | 2 | Proved, and tested with a real broker |
| Metadata v4 and ListOffsets v1 | Rattle | 2 | Proved, and tested with a real broker |
| Record batch v2, with its CRC32C | Rattle | 2 | Proved, and tested with a real broker |
| Fetch v4 | Rattle | 2 | Proved, and tested with a real broker |
| Kafka, PostgreSQL and the tables | Docker and SQL | 1 | Ready |
| Producer | Python | 1 | Ready |
| Site | Astro and Starlight | 7, started early | Ready |
| Kafka client | Rattle | 3 | Proved, and tested with a real broker |
| The library for the socket of both clients: it opens, waits with a time limit and closes | Rattle | 4 | Proved, and tested through the Kafka client |
| The PostgreSQL messages, as bytes | Rattle | 4 | Proved, and tested with the bytes of libpq and of a real server |
| The rules of a PostgreSQL session, with no IO | Rattle | 4 | Proved, and tested with the answers of a real server |
| PostgreSQL client | Rattle | 4 | Proved, and tested with a real server that stops and dies |
| The log lines of the programs | Rattle | 5 | Proved, and tested with a full pipe, a closed one and a full disk |
| The messages of the topic, from their bytes to their fields | Rattle | 5 | Proved, and tested with the shared examples and with the UTF-8 of Python |
| The validator, which saves, refuses or stops | Rattle | 5 | Proved, and tested with the records of the three consumers |
| What the consumer in Rattle saves in PostgreSQL, in parts | Rattle | 5 | The commands are proved, and their SQL is tested with a real PostgreSQL |
| What the consumer in Rattle does after each part, and what it tells Kafka's client | Rattle | 5 | Proved, with no IO |
| The settings and the log sentences of the consumer in Rattle | Rattle | 5 | The settings are proved, and the sentences are tested with the page |
| How the consumer in Rattle reads its offset, and tries to save a part in 8 seconds | Rattle | 5 | Proved, and tested with a real PostgreSQL behind a bad network |
| The program of the consumer in Rattle | Rattle | 5 | The path of the offset is proved, and the program is tested with a real Kafka and a real PostgreSQL. It was also killed, and its servers stopped, killed and frozen |
| The checks of each record, for the consumer in Python | Python | 5 | Tested with the shared examples |
| What the consumer in Python saves in PostgreSQL, in parts | Python | 5 | Tested with a real PostgreSQL |
| The program of the consumer in Python | Python | 5 | Tested with a real Kafka and a real PostgreSQL, also stopped and killed |
| The checks of each record and the log lines, for the consumer in Go | Go | 5 | Tested with the shared examples |
| What the consumer in Go saves in PostgreSQL, in parts | Go | 5 | Tested with a real PostgreSQL |
| The program of the consumer in Go | Go | 5 | Tested with a real Kafka and a real PostgreSQL, also stopped and killed |
| The images of the three consumers | Docker | 5 | Tested in real containers, also stopped and killed. The CI tests the public one in Rattle, and only the machine that has the compiler builds it |
| The images of the three MCP servers | Docker | 6 | Equal to the contract, in a real container. The CI tests the public one in Rattle, as the one of its consumer |
| An image with the compiler, to repeat the proofs | Docker | 5 | All the proofs ran in it, from zero. The CI does not build it |
| The comparison of what the consumers leave | Python | 5 | The three leave the same, also with the whole catalog of the USGS. Also tested with wrong ones |
| The MCP server in Python | Python | 6 | Tested with a real PostgreSQL, also with the connection cut and silent |
| The comparison of the MCP servers | Python | 6 | The three answer as the contract says. Also tested with wrong ones |
| The MCP server in Go | Go | 6 | Tested with a real PostgreSQL, also with the connection cut and silent |
| Reading and writing JSON, for the MCP server in Rattle | Rattle | 6 | Proved, with its texts always in UTF-8, and tested with shared examples, with the JSON of Python and with a million lists, one inside the other |
| The protocol of MCP, for the server in Rattle: what each line asks for, and the answer | Rattle | 6 | Proved, and tested with the lines of the official clients, the answers of our servers in Python and Go, and the official models |
| What each tool of the MCP server in Rattle takes, asks and says, with no IO | Rattle | 6 | Proved, and tested with the cases, the settings and the sentences of the contract |
| The MCP server in Rattle | Rattle | 6 | Proved, for the whole program: a question goes to PostgreSQL only for a good line of the input. Tested with a real PostgreSQL, with the signals, and with an input and an output that end or get stuck |

The reasons for each choice are in the [decisions](adr/README.md), and the order of the work is in the [plan](plan.md).
