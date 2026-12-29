# Plan

**English** · [Português (Brasil)](plan.pt-BR.md) · [Español (Latinoamérica)](plan.es-419.md)

Status: **approved** by the maintainer on 2026-12-23. Phases 0 and 1 are done, in the release [v0.0.0](https://github.com/nielsencampos/rattle-streaming-poc/releases/tag/v0.0.0), and Phases 2 to 6 are done too. Only Phase 7 is left.
The final version will be `v0.5.0`, with the name `Yes, it was myyyyyyy waaaaaaay!`.
Every execution session reads this file before it starts.

## Rules for every phase

- One branch and one pull request per change, kept small. Nothing goes straight to `main`. The description says what changed and why. Only the maintainer approves merges and tags.
- Every file, class and function has a docstring, in English: `"""` in Python, `//!` and `///` in Rattle, a header comment in each AnTT file and a comment on each definition and lemma.
- No `latest`: images by tag and digest, packages by exact version, Rattle by commit.
- No secret in the repository, no SQL built from strings, no FFI, no `proved = False`, no axioms, no hole (`?`) in a finished phase.
- Before each pull request: ADRs, the phase's journal, proof metrics and `docs/architecture.md`, in en, pt-BR and es-419.
- ADR numbers: 0001 to 0009 belong to Phase 0, 0010 to 0013 to Phase 1, 0014 to 0016 to Phase 2, 0017 to 0027 to Phase 3, 0028 to 0038 to Phase 4, 0039 to 0063 to Phase 5, 0064 to 0072 to Phase 6, and Phase 7 starts at 0073.
- Checks: `bazel build` of all Rattle targets, ruff, mypy, pytest with coverage, codespell, LanguageTool.
- The text checks come first: codespell and LanguageTool are the first thing that Phase 1 sets up, before any other code, and they also check the docs that already exist.
- Two review skills, `ponytail-review` and `ponytail-audit`, live in `.claude/skills/`, adapted from Dummy User Manager to this stack. `ponytail-review` runs on each pull request before the maintainer reads it, and `ponytail-audit` runs at the end of each phase. In Phase 7, both run on each pull request. They only report. Phase 1 brings them, and Phase 2 adds what Rattle needs.

## Phases

- [x] **0. Recon.** Rattle built on two machines, three of its examples and the TCP example proved, the journal. Done on 2026-12-23 ([journal](journal/phase-0.md)).
- [x] **1. Infra and producer.** Compose, migrations, producer, message format in Python, data catalog. Done on 2026-12-23 ([journal](journal/phase-1.md)).
- [x] **2. Kafka codec** (Rattle). Primitives, headers, the four APIs, record batch v2, CRC32C. Done on 2026-12-24 ([journal](journal/phase-2.md)).
- [x] **3. Kafka client** (Rattle). Socket shell, one partition, manual offset, integration test. It connects to `127.0.0.1`, over IPv4, since Docker does not open the port on `::1`. Whoever uses the library never writes the loop: they hand over what to do with a batch, and the library fetches, waits, connects again and stops cleanly. Its rules are [below](#rules-of-the-kafka-client). Done on 2026-12-24 ([journal](journal/phase-3.md)).
- [x] **4a. PostgreSQL codec, session and client** (Rattle). Messages, extended protocol, transaction states, errors, and the client on a real socket, with no password yet. Done on 2026-12-25 ([journal](journal/phase-4.md)).
- [x] **4b. SCRAM-SHA-256** (Rattle). SHA-256, HMAC, PBKDF2, Base64, the exchange, integration test. A wrong password stops the client: it does not try again. Done on 2026-12-25 ([journal](journal/phase-4.md)).
- [x] **5. Earthquake consumer** (Rattle). First, a small library for the [log lines](#decisions). Then the validator, which also refuses a text with the character zero (U+0000), since PostgreSQL does not accept it, transaction per batch, crash test, SQL queries, and a migration with the [times of arrival](#times-of-arrival). It runs as a service: it starts with one command, stays up, and on SIGTERM finishes the batch and leaves. It always requires the password of PostgreSQL: if it is missing or empty in the configuration, it stops with a clear error before it opens a connection. Two more tests: a record with no time, sent on purpose, since our producer always sends one, and how many events a second it saves in the real tables, with real earthquakes, to prepare the comparison of Phase 7. The consumers in Python and Go also come in this phase, to [check the one in Rattle](#three-consumers-that-check-each-other). The last step is a [rehearsal of Phase 7](#a-rehearsal-of-phase-7). Done on 2026-12-28 ([journal](journal/phase-5.md)).
- [x] **6. MCP servers** (Rattle, Go and Python, read-only). Three servers with the same tools. The one in Rattle speaks through its standard input and output, and needs a JSON reader and writer of our own, with proofs and no recursion, and a PostgreSQL client that takes more than one question for each connection. To be proved: whatever the assistant sends, it only sends to PostgreSQL the queries that are written in it. Those in Go and Python use the official library of each language. The [order](#the-order-of-phase-6) says what comes when. The last step is a [rehearsal](#a-rehearsal-of-the-mcp-servers). Done on 2026-12-29 ([journal](journal/phase-6.md)).
- [ ] **7. Delivery.** [Report and article](#the-final-report), speed of the three consumers side by side, READMEs, release notes, final review of the data catalog. Code, tests and images are frozen ([ADR 73](adr/0073-nothing-that-runs-changes.md)), and each pull request goes through both reviews, `ponytail-review` and `ponytail-audit`. The site came early, right after Phase 0 ([journal](journal/phase-7.md)).

## Findings of the recon

### Rattle, commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`

- The only commit, with no tag. No prebuilt binary or official image was found.
- The bootstrap uses Cargo and AnTT, not Bazel. Its README asks for 32 GiB of memory and gives 4 to 6 hours on 12 cores. Using the finished compiler asks for 16 GiB, AVX2 and about 10 GB of disk.
- The maintainer's mini PC (Linux, Ryzen 5 7430U with 6 cores and 12 threads, 61 GiB of memory) meets these, with more than 300 GB of free disk. It built the compiler for Phases 2 to 6 in 3 h 42 min 48 s, in `~/rattle`, outside the project.
- TCP needs no FFI. `std::os::linux` wraps `socket`, `connect`, `read`, `write` and `close`, and their contracts state the exact bytes that each call sent and received. `specs/Allows.antt` limits the calls that a module may make.
- `std::net::TcpStream` has no contract about its bytes and needs `#[unconfined]`. So the clients use the raw calls.
- Codecs and state machines can be `#[total]`: they never panic and always end. Code that does IO cannot be total.
- `rattle/logic/semantics/denotation/src/Sha256.antt` has the SHA-256 round and schedule as a specification (Apache-2.0: keep the notice if copied). The zlib example has no CRC32C.
- A verified program may still abort for lack of stack or heap. Nothing is claimed about timing, so SCRAM is not proved constant-time.

### Kafka 4.4.0 (`apache/kafka:4.4.0`)

| API | Broker accepts | Flexible from |
|---|---|---|
| ApiVersions | 0 to 5 | 3 |
| Metadata | 0 to 13 | 9 |
| ListOffsets | 1 to 11 | 6 |
| Fetch | 4 to 18 | 12 |

- The response header of ApiVersions is always v0, even when its body is flexible.
- The CRC32C covers everything after the CRC field. The magic byte is read before it.
- A batch may be empty after compaction, and control batches never reach the application.

### PostgreSQL 19.0

- Protocol 3.0 is still supported, and libpq still asks for it by default. We use 3.0.
- After an error, the server discards messages until `Sync`, and answers each `Sync` with exactly one `ReadyForQuery`.
- SCRAM-SHA-256 uses 4,096 iterations by default. The server ignores the username inside the SCRAM message.

### USGS feed, measured on 2026-12-23

- Every summary feed is updated each minute, with `cache-control: max-age=60`.
- In the past 30 days (10,820 events), the last update came more than 1 hour after the event in 76.7% of them, more than 24 hours in 53.0%, and more than 7 days in 20.0%.
- The `id` is the preferred one and may change over time. `ids` lists all of them, and 1,370 events had more than one.
- 3 events had no magnitude and 2 had no place. 310 places had non-ASCII text, and nearly all have commas.
- Observed: magnitude -1.33 to 7.4, depth -3.44 to 662.493 km. USGS gives [-1, 10] and [0, 1000] as typical, not as limits.
- Coordinates come with up to 13 decimal places, so the producer has to round them.

## Decisions

1. **Names:** `tremor_kafka` and `tremor_pg`.
2. **Message** ([format](message-format.md)): a versioned binary record, big-endian, with integers only: `updated` and `time` (i64, ms), latitude and longitude (i32, millionths of a degree), depth (i32, meters), magnitude (i16, hundredths, with a flag for missing), then length-prefixed UTF-8 strings (event ID, other IDs, place, magnitude type, event type, status, network).
3. **Kafka versions:** ApiVersions v3, Metadata v4, ListOffsets v1, Fetch v4.
4. **Authentication:** SCRAM-SHA-256, as its own phase (4b). Passwords in printable ASCII, where SASLprep changes nothing.
5. **PostgreSQL scope:** as in the brief, without COPY, which has no `ON CONFLICT`. Integers and timestamps travel in binary format.
6. **MCP:** curated tools, no free SQL tool, the same in the three servers. The one in Python uses `mcp` 2.4.1, and the one in Go uses `modelcontextprotocol/go-sdk` 1.9.1. The three answer the version 2026-07-28 of the protocol, which has no opening exchange, and 2025-11-25, which has one. The decisions of the one in Rattle are ADRs 67 to 72.
7. **Producer library:** `confluent-kafka` 2.16.2, `compression.type=none`, and `compression.type=uncompressed` on the topic.
8. **Feed:** `all_day` each minute and `all_week` each hour. The producer skips an (`id`, `updated`) pair that it already sent.
9. **Changed IDs:** the row under an old ID is marked with `superseded_by`, in the same transaction.
10. **Limits:** latitude ±90, longitude ±180, depth -10 to 1,000 km, magnitude -3 to 10. An event with no magnitude is rejected, with the reason.
11. **CI:** Python, docs and site on GitHub. The Rattle proofs run where the compiler was built, and their output goes into the pull request. Phase 2 brings one command, `scripts/check_rattle.sh`, that builds and proves everything in Rattle on the mini PC and writes the summary to paste there: the result, the time, the commit of Rattle and the SHA-256 of the compiler. A measurement at the end of Phase 2 kept this ([ADR 8](adr/0008-proofs-run-outside-github.md)). Once the image with the compiled Rattle programs is published, the CI also runs them against a real Kafka and a real PostgreSQL, and fails if the image was not made from that code. From Phase 6 on, this comparison leaves out `rattle/json`, `rattle/tremor_mcp` and `rattle/mcp`, which the consumer does not use, and a test fails if it starts to use them. The proofs stay on the mini PC. An image with the finished compiler lets anyone repeat the proofs on a machine of their own, without building it ([ADR 63](adr/0063-an-image-with-the-compiler.md)). The maintainer published it in Phase 5, with the images of the consumers. Phase 7 uses the ones of Phase 6, unchanged ([ADR 73](adr/0073-nothing-that-runs-changes.md)).
12. **Logs:** the libraries write none. Each failure is an error with its own case and its values, and the client reports what happens, such as a lost connection. Only the programs write log lines: the consumer of Phase 5 and the MCP server in Rattle, with a small library, `rattle/log`. Each line has the time, a level, such as information, warning or error, and what happened: a batch saved, a connection lost, an event rejected. A text that comes from outside can never start another line. The lines go to the standard error, since the standard output of an MCP server belongs to its protocol, and Docker keeps them in files. The programs in Python and Go write the same lines with what comes with each language. The one in Go uses `log/slog`. The producer in Python uses `logging`, but its consumer writes each line by itself, since a line may not make it wait ([ADR 45](adr/0045-one-line-that-may-be-lost.md)). No log ever has a password or a SCRAM message, and a log that fails neither stops the consumer nor loses an event.

### Three consumers that check each other

A proof covers only what its specification says: if the specification is wrong, the proof passes all the same. So the consumers in Python and Go, which were for Phase 7, come in Phase 5, while the one in Rattle is made. Phase 7 keeps the measurements of speed.

- **Written from the texts:** each one comes from the decisions, the [message format](message-format.md) and the [data model](data-model.md), without reading the code of the other two. What the texts do not make clear is a question for the maintainer, and the answer goes to the texts.
- **The same reasons:** the first of them to be made writes down the list of reasons to refuse a message and the order of the checks, for all three. A message with two defects has to give the same reason in each one.
- **The same test:** the three read the same topic, with good messages, messages to refuse and IDs that change, each one into an empty PostgreSQL. In the end the tables have to be equal, except `ingested_at` and `rejected_at`, which are the time of the saving. With a message of an unknown version, the three have to stop at the same offset.
- **The order:** first Python, since the project already has the tests for it, and then Go. Neither waits for the one in Rattle.
- **What this does not say:** the same AI assistant writes the three, and may make the same mistake in all of them. It is one more check, and not a proof.

### A rehearsal of Phase 7

Phase 7 measures the speed of the three consumers. Before Phase 5 ends, each one runs once, almost as it will run there, so that what has to change shows up while the code is still being made.

- **Before it, a review of everything.** When the three consumers are done and leave the same tables, `ponytail-audit` reads the whole project, and small pull requests fix what it finds. The SQL of the three was put side by side before, on 2026-12-26: the maintainer decided that all use the same command of the IDs, the one of Rattle, which was the fastest. Only then come the Docker images, each one reviewed in its own pull request.
- **The comments of Rattle, laid out as in the Python.** In the same step, every `///` with a list changes to `Args:`, `Returns:` and `Raises:`, in blocks, in all the packages of `rattle/`. What has no such name in Python, such as the system calls and what is not proved, gets a block of its own. Only the comments change: not the code, the contracts or the proofs, and everything is proved again after it. It starts with one file, to see that `rattle_format` keeps the blocks, and `CLAUDE.md` gets the rule in the same pull request.
- **A tree of the project, in `docs/architecture.md`.** Also in this step, with every folder of the first two levels and the files that matter most, each with one sentence that says what it is for. Not every file: a complete list gets old at each pull request. `check_docs.py` fails if the tree names something that is not there, or leaves out one of those folders. Whoever makes, moves or deletes a folder or a file of the tree updates it in the same pull request, and `CLAUDE.md` gets this rule.
- **As in Phase 7:** one at a time, on the mini PC, each in its own container with 2 CPUs and at most 16 GiB of memory. There is one PostgreSQL and one database, with the schemas `go_1`, `python_1` and `rattle_1`, and it starts again before each run.
- **The load:** the whole historical catalog of the USGS, up to the day of the download. It is downloaded once and kept in a file, outside of Git, and the repository has its SHA-256 and the program that downloads it. The same messages go to the three, and the topic is full before, so the end is the same for all. Nothing new comes in during a run.
- **Before measuring:** `SHOW plan_cache_mode`, asked as `tremor_consumer`, has to answer `force_generic_plan`, or the run stops. Without it, PostgreSQL takes a good part of the time to make plans again ([ADR 62](adr/0062-general-plans-for-the-consumers.md)).
- **The measurements:** events saved per second, CPU time, peak memory and bytes written to disk.
- **The files that stay:** the whole log of each consumer, compressed, and the raw numbers, in `measurements/phase-5/`, in this repository. Nobody edits them after the run.
- **It passes if** nothing strange fails, the three leave the same tables, except the times of the saving, the count of each log is the one of its tables, and every record of the topic is in the tables of each one, saved or refused, once. Equal tables alone would not show a record that the three lost. A time that is very different from the others has its cause looked for, and it does not have to become equal: it may be the result. Everything that had to change goes in a list, in the journal.
- **The tables stay for a review,** in a PostgreSQL that is only of the rehearsal. A Jupyter notebook, in `notebooks/`, looks at them again with pandas: the shape of each table, the rows of the same business key side by side, the losses, the total time and the time of each batch. Phase 7 compares its tables with SQL instead ([ADR 73](adr/0073-nothing-that-runs-changes.md)).
- **If an image has to change,** the work goes back: correct, review, make the image again and test. If the change may affect the measurements, the three run again, and not only the one that changed.
- **What it decides for Phase 7:** how long each run takes with everything, and so whether the load needs a cut, and where. **Decided on 2026-12-28: the whole catalog, with no cut.** Each run takes about 20 minutes ([journal](journal/phase-5.md)).
- **What stays for Phase 7:** the three runs of each with the order changed, the MCP servers and the report.
- **What this does not say:** which one is faster. It is one run of each, and the journal gives the numbers with that warning.

### Rules of the Kafka client

- **No loop for the user.** The library runs it. The user hands over a function, which receives the records and answers whether it saved them. The client only moves on after a yes. How this looks in Rattle is in [ADR 17](adr/0017-the-function-says-how-far-it-saved.md).
- **Checkpoints by time or size.** The user chooses how long to wait and how many bytes to gather, for example 5 seconds or 1 MB, and whichever comes first triggers the save. Kafka does this itself, with `max_wait_ms` and `min_bytes` of Fetch. The records and the next offset are saved together, never the offset alone by the clock. The recommended values are in [ADR 19](adr/0019-checkpoints-that-kafka-waits-for.md).
- **"Saved" means saved.** The worst failure here is an offset that moves on while the data was not written. The client believes the answer of the function, so the consumer of Phase 5 protects it in three ways. It reads the answer to `COMMIT`, since PostgreSQL answers `ROLLBACK`, with no error, when something in the transaction had failed. It writes the new offset only if the one in the database is still the last that it confirmed, and stops if not. And if the connection drops before the answer to `COMMIT`, it reads the offset in the database again before it says anything to the client. That reading alone is not enough, since it may still give the old offset: what protects the data is the second way ([ADR 35](adr/0035-a-signal-does-not-stop-a-save.md)).
- **Only what was asked for.** Kafka sends whole batches, so the client skips the records before the offset it asked for and hides the control batches. The next offset comes from the batch, not from its last record ([ADR 16](adr/0016-the-codec-reads-all-the-client-chooses.md)).
- **Stop and warn, never skip in silence.** The client stops with an error if the saved offset points to a part of the log that Kafka already discarded, if a batch is corrupt, or if only a cut batch arrives. It neither jumps to another offset by itself nor repeats the same request forever.
- **The network is another story.** When the connection drops or the broker is away, it connects again, waiting longer each time, and goes on from the same offset.
- **A limit on each message.** The size that the broker declares is checked against a maximum before any memory is reserved for it.
- **Another log under the same offset.** If the topic is made again, or Kafka loses the end of the log, and the log then grows past the saved offset, the client misses records with no warning ([ADR 22](adr/0022-where-the-client-connects-and-starts.md)). At the start, the consumer looks for this, and stops ([ADR 41](adr/0041-the-consumer-recognizes-the-log.md)).
- **The time of each record.** The client hands it over with the record, since the consumer saves it. Phase 5 needs it.
- **A clean stop.** On SIGTERM, it finishes the records already handed over, closes the connection and leaves.

### MCP tools

`search_earthquakes` (period, region, magnitude, limit), `largest_earthquakes` (days, limit), `get_earthquake`, `earthquake_revisions`, `earthquake_counts` (by day or magnitude range), `list_rejected_events`, `data_freshness`.

- **The region** is a box: the smallest and the largest latitude and longitude. There is no search by the text of the place.
- **Only `earthquake`** counts in `largest_earthquakes` and `earthquake_counts`, since the table also has explosions and quarry blasts. `search_earthquakes` brings every kind, and says which one each event is.
- **The same rules in the three servers.** The libraries of Go and Python check the values and write the errors in different ways, so each server checks the values by itself. The contract has the limits, the answers and the errors.

### The order of Phase 6

One pull request for each line. After the contract, the work in Python, Go and Rattle can go on at the same time, in separate sessions. What is in Rattle is done on the machine that has the compiler.

1. **The contract:** `docs/mcp.md`, with the examples in `testdata/`, and the decisions, from ADR 64 on.
2. **The server in Python,** and the program that asks the three the same things and compares the answers.
3. **The server in Go.**
4. **The PostgreSQL client in Rattle, with more than one question.** It changes the consumer, so it needs a new public image of it. The image is made from the commit of the pull request, after the proofs, and the maintainer publishes it. Its digest goes in the same pull request, and only then comes the merge.
5. **The JSON in Rattle,** in `rattle/json`.
6. **The protocol in Rattle,** in `rattle/tremor_mcp`: a library that knows nothing about earthquakes.
7. **The server in Rattle,** in `rattle/mcp`: first what it decides, with no IO, and then the program.
8. **A review of everything,** with `ponytail-audit`, as before the rehearsal of Phase 5. Small pull requests fix what it finds.
9. **The images,** with these fixes: the ones of the three servers, and new ones of the consumers in Go and Python.
10. **The rehearsal.** First the consumers fill the tables, in the order Rattle, Python and Go, and then the servers answer.

### A rehearsal of the MCP servers

Before Phase 6 ends, the three servers answer the same questions, almost as they will in Phase 7, so that what has to change shows up while the code is still being made.

- **The data:** the tables that the consumers leave with the whole catalog of the USGS, 4,762,990 events. The database is only of the rehearsal, and the servers enter as `tremor_mcp`.
- **Before it, the time of the queries.** Each query of `tremor_mcp` stops after 5 seconds, and there is no index by time or by magnitude. The SQL is measured with the whole catalog before it is final. A new index would also weigh on the consumers, so it is a decision of the maintainer.
- **First, with no AI.** A script asks the three the same questions, in the two versions of the protocol. The answers have to be the same, and the same as those of an SQL query written apart.
- **Questions that are wrong on purpose:** an earthquake that does not exist, a value outside the limits, SQL in the place of a value, a tool that does not exist, a broken JSON and a very large line. Each one gets a clear error or an empty list, and the server goes on or leaves as the contract says.
- **Outages:** PostgreSQL stops and comes back between two questions, and in the middle of one.
- **Then, with an AI assistant,** the questions that the [report](#the-final-report) has. The maintainer runs them, and the conversations are kept.
- **The measurements:** the time of each answer, and the peak of memory of each server.
- **The files that stay:** the questions, the answers and the raw numbers, in `measurements/phase-6/`. Nobody edits them after the run.
- **It passes if** the answers with no AI are all the same and right, nothing strange fails, and the tables are the same before and after. An answer of the assistant that is wrong has its cause looked for: the server, the description of the tool or the model.
- **If something has to change,** the work goes back, and the three answer again.
- **What this does not say:** which one is faster, nor that an assistant always understands the answers.

## Schema

```sql
CREATE TABLE earthquakes (
    event_id      text PRIMARY KEY,
    occurred_at   timestamptz NOT NULL,
    updated_at    timestamptz NOT NULL,
    latitude      numeric(8, 6) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude     numeric(9, 6) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    depth_km      numeric(7, 3) NOT NULL CHECK (depth_km BETWEEN -10 AND 1000),
    magnitude     numeric(4, 2) NOT NULL CHECK (magnitude BETWEEN -3 AND 10),
    magnitude_type text,
    event_type    text NOT NULL,
    status        text NOT NULL,
    network       text NOT NULL,
    place         text,
    superseded_by text
);

COMMENT ON TABLE earthquakes IS
    'One row per earthquake, with the latest version that the USGS published.';
COMMENT ON COLUMN earthquakes.event_id IS
    'USGS id of the event, the preferred one when it was read. Also the key of the Kafka message.';
COMMENT ON COLUMN earthquakes.occurred_at IS
    'When the earthquake happened, in UTC.';
COMMENT ON COLUMN earthquakes.updated_at IS
    'When the USGS last changed this event, in UTC. A newer version replaces an older one, never the reverse.';
COMMENT ON COLUMN earthquakes.latitude IS
    'Latitude of the epicenter in decimal degrees (WGS84). Negative is south.';
COMMENT ON COLUMN earthquakes.longitude IS
    'Longitude of the epicenter in decimal degrees (WGS84). Negative is west.';
COMMENT ON COLUMN earthquakes.depth_km IS
    'Depth of the event in kilometers. Negative is above the reference level, such as inside a volcano.';
COMMENT ON COLUMN earthquakes.magnitude IS
    'Magnitude that the USGS considers official. Very small earthquakes have a negative one.';
COMMENT ON COLUMN earthquakes.magnitude_type IS
    'Method used to calculate the magnitude, such as ml, md or mww. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.event_type IS
    'Kind of seismic event, such as earthquake, quarry blast or explosion.';
COMMENT ON COLUMN earthquakes.status IS
    'Review state given by the USGS: automatic (not checked by a person) or reviewed.';
COMMENT ON COLUMN earthquakes.network IS
    'Code of the seismic network that is the preferred source, such as us, ak or nc.';
COMMENT ON COLUMN earthquakes.place IS
    'Text that describes a place near the event. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.superseded_by IS
    'Id that replaced this one, when the USGS changed the preferred id. Null while this row is current.';

CREATE TABLE earthquake_revisions (
    event_id   text NOT NULL,
    updated_at timestamptz NOT NULL,
    magnitude  numeric(4, 2) NOT NULL,
    status     text NOT NULL,
    PRIMARY KEY (event_id, updated_at)
);

COMMENT ON TABLE earthquake_revisions IS
    'One row per version of an event that the consumer read, to show how its magnitude changed.';
COMMENT ON COLUMN earthquake_revisions.event_id IS
    'USGS id that the event had in this version.';
COMMENT ON COLUMN earthquake_revisions.updated_at IS
    'When the USGS published this version, in UTC.';
COMMENT ON COLUMN earthquake_revisions.magnitude IS
    'Magnitude in this version.';
COMMENT ON COLUMN earthquake_revisions.status IS
    'Review state in this version: automatic or reviewed.';

CREATE TABLE rejected_events (
    topic         text NOT NULL,
    partition_id  integer NOT NULL,
    record_offset bigint NOT NULL,
    reason        text NOT NULL,
    payload       bytea NOT NULL,
    rejected_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (topic, partition_id, record_offset)
);

COMMENT ON TABLE rejected_events IS
    'One row per Kafka record that the validator refused, kept so that nothing disappears in silence.';
COMMENT ON COLUMN rejected_events.topic IS
    'Kafka topic of the record.';
COMMENT ON COLUMN rejected_events.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN rejected_events.record_offset IS
    'Offset of the record in the partition. With the topic and the partition, it identifies the record.';
COMMENT ON COLUMN rejected_events.reason IS
    'Why it was refused, such as a missing magnitude or a latitude out of range.';
COMMENT ON COLUMN rejected_events.payload IS
    'Value of the record, byte for byte as it came from Kafka.';
COMMENT ON COLUMN rejected_events.rejected_at IS
    'When the transaction that refused it started, in UTC.';

CREATE TABLE consumer_offsets (
    topic        text NOT NULL,
    partition_id integer NOT NULL,
    next_offset  bigint NOT NULL,
    PRIMARY KEY (topic, partition_id)
);

COMMENT ON TABLE consumer_offsets IS
    'Where the consumer resumes in each partition. It changes in the same transaction as the events. The MCP user cannot read it.';
COMMENT ON COLUMN consumer_offsets.topic IS
    'Kafka topic.';
COMMENT ON COLUMN consumer_offsets.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN consumer_offsets.next_offset IS
    'Offset of the next record to read: every record before it is already saved or refused.';

ALTER TABLE earthquake_revisions
    ADD COLUMN published_at timestamptz NOT NULL,
    ADD COLUMN ingested_at  timestamptz NOT NULL DEFAULT now();

COMMENT ON COLUMN earthquake_revisions.published_at IS
    'When the producer sent this version to Kafka, in UTC. It is the time that the record carries.';
COMMENT ON COLUMN earthquake_revisions.ingested_at IS
    'When the transaction that saved this version started, in UTC.';

ALTER TABLE consumer_offsets
    ADD COLUMN last_record_offset  bigint NOT NULL,
    ADD COLUMN last_record_time_ms bigint,
    ADD COLUMN last_record_key     bytea;

COMMENT ON COLUMN consumer_offsets.last_record_offset IS
    'Offset of the last record before next_offset, saved or refused. When the consumer starts, it reads that record again, to know that the log is the same.';
COMMENT ON COLUMN consumer_offsets.last_record_time_ms IS
    'Time of the last record, in milliseconds since 1970, as it came from Kafka. Null when the record has none.';
COMMENT ON COLUMN consumer_offsets.last_record_key IS
    'Key of the last record, byte for byte as it came from Kafka. Null when the record has none.';

ALTER TABLE consumer_offsets
    ADD CONSTRAINT consumer_offsets_follow CHECK (next_offset = last_record_offset + 1);

CREATE INDEX earthquakes_superseded_by_idx ON earthquakes (superseded_by)
    WHERE superseded_by IS NOT NULL;
```

- Every table and column has a `COMMENT ON`, so the description lives in the database. A test fails if one is missing.
- The upsert overwrites only when the new `updated_at` is later.
- A view, `current_earthquakes`, leaves out the rows with `superseded_by`. The row with the latest `updated_at` is the current one, whatever the order of arrival ([ADR 6](adr/0006-an-event-may-change-its-id.md)).
- The two offsets of a row follow each other, and the table refuses any other row ([ADR 60](adr/0060-the-two-offsets-follow-each-other.md)). With a gap between them, a consumer could leave out records with no word.
- The offset moves with `UPDATE ... WHERE next_offset = <the one read>`. If no row changes, another consumer got there first, and the transaction rolls back.
- Migrations: Alembic 1.20.1 with plain SQL, as in Dummy User Manager.

### Times of arrival

Phase 5 adds two columns to `earthquake_revisions`, in a new migration, before the consumer writes its first row:

- `published_at timestamptz NOT NULL`: when the producer sent this version to Kafka. It is the time that the record carries.
- `ingested_at timestamptz NOT NULL DEFAULT now()`: when the transaction that saved this version started. PostgreSQL fills it, so the consumer cannot forget it.

If the same version comes again, the row does not change: the first arrival is the one that counts. With `updated_at`, they say whose delay it is: up to `published_at`, the feed and the producer; from there to `ingested_at`, Kafka and the consumer.

### Data catalog

`docs/data-model.md`, in the three languages, on the model of the one in Dummy User Manager. Phase 1 creates it with the migrations, any phase that changes the schema updates it, and Phase 7 reviews it.

- **Each table:** what a row is, who writes it, and when it changes or goes away.
- **Each column:** type, whether it can be empty and what empty means, default, unit, limits, and where the value comes from (the USGS field, Kafka or the consumer). The text starts with the column's `COMMENT ON`.
- **Also:** indexes and keys with the reason for each, the ER diagram, and which database user can read or write each table.
- **A test** compares the page with the migrated database, in the three languages, so it cannot get old in silence.

## Folders

The [tree of the project](architecture.md#the-tree-of-the-project) has the folders of today. Still to come: `measurements/phase-7/`, `docs/poc-report.md` and `docs/poc-article.md`.

## The final report

Phase 7 writes `docs/poc-report.md`, with:

- **What each layer caught:** the proofs, the bugs planted on purpose, the tests, the review between two sessions, and the maintainer, with the examples of the journals. Also what a layer let through.
- **Rattle, Go and Python, side by side:** three consumers read the same topic and save to the same database of PostgreSQL, each to its own schema, with the same limits for each batch. The load is real earthquakes from the historical catalog of the USGS, since the feed is too small. It is downloaded once and kept in a file, because the USGS revises its events. Only the whole path is measured, where PostgreSQL may be the limit: measuring the reading and the decoding apart would need new code, and the report says so. The numbers go in as they are, even if Rattle loses.
  - **One at a time, on the mini PC:** each consumer runs alone, in its own container with 2 CPUs and at most 16 GiB of memory. The topic is filled before, and each one reads until the end of it. What runs it all also keeps the computer awake until the end.
  - **Three cycles, in one PostgreSQL and one Kafka, since 2026-12-29:** a cycle is one run of each program. There is one database, with a schema for each run: `go_1`, `python_1`, `rattle_1` and so on, nine in all, so that SQL can compare their rows. PostgreSQL is restarted before each run, so that nobody starts with what the run before left in memory. In both rehearsals, the first to run in a new PostgreSQL wrote twice as much to disk ([journal](journal/phase-6.md#the-rehearsal-the-load)). Here only `go_1` runs in a new one, and the report says so next to its numbers.
  - **One user for the consumers, and the administrator,** each with its own password, in `.env`. The three use `tremor_consumer`, as in Phase 5, so the programs do not change. Only one runs at a time, and the `search_path` of the user has only the schema of that run. No consumer uses the administrator, which creates the users and the schemas, says which schema each run uses, clears what PostgreSQL still has to tidy up between two runs, and checks the data of all nine at the end. The migrations create the tables, as `tremor_owner`.
  - **Each image runs three times,** once in each cycle, with the order changed, since the machine warms up: Go, Python, Rattle; Python, Rattle, Go; Rattle, Go, Python. There is no run before them only to warm up. The times are compared inside each cycle, and the tables of the other eight runs with the ones of `go_1`, row by row. The report shows the three numbers of each one, and not only the average.
  - **The same for all:** the SQL, the limits of the batches, the validation, what stays in the tables, empty tables at the start, and fixed CPUs, apart from those of Kafka and PostgreSQL. The containers use the network of the machine, since the client in Rattle only connects to 127.0.0.1.
  - **The same SQL, since 2026-12-26.** Each consumer wrote its own first, from the same decisions and without reading the others, so that one mistake would not be in all. The tables were equal, and the command of the IDs had three texts with three speeds. In the cloud, with the same client, 200,000 rows and 9 rounds of 1,000 events, the median was 317 ms with the text of Rattle, 427 with the one of Go and 563 with the one of Python. From here on, all use the one of Rattle, so that the comparison is of the programs. The other commands do the same. Only Rattle turns the integers into decimals inside the SQL, and the report says so.
  - **Batches that are almost the same:** at most 1,000 records in each transaction. The one in Go also ends a batch where a response of Kafka ends, and the one in Python does not. With 60,000 records, that was 61 transactions against 60, in one run of each. The report says how many each one made.
  - **The same care in the code:** Go and Python follow the rules of this repository, each with its own libraries: a doc comment in every file, type and function, short functions, an automatic check of the code, tests, and exact versions. So the comparison is between three programs written with the same care.
  - **Measured:** messages saved per second, CPU time per million messages, the peak of memory, and the bytes written to the disk and the space that the tables take. The time of each batch and the total time come from the log.
  - **The comparison and its reports are in Python:** it reads the schema of each run, as the administrator, for the messages, and Docker, during the run, for memory, disk and CPU. It measures each consumer apart from PostgreSQL, and keeps the raw numbers.
  - **A log in all three,** in the same format: one line for each batch saved, with the time, how many messages and how long it took, and nothing else, so that the log does not weigh on the run. The maintainer may follow it on the screen, in the same way in all nine runs, and Docker may not throw away its first lines. The report compares its count with the one of PostgreSQL. The nine logs are kept whole, with the raw numbers, in `measurements/phase-7/`.
  - **The MCP servers too,** after the nine runs, with the schemas still there. First with no AI: a script asks the same thing of the three servers, on the same schema, and the answers have to be the same, and the same as those of an SQL query. The questions to an AI assistant are the ones of the [rehearsal of Phase 6](journal/phase-6.md#the-rehearsal-with-an-ai-assistant), which the report shows as an example, and not as a comparison: the servers gave it the same bytes, so asking again would measure the model. They run again only if a server or the description of a tool changes: which was the largest earthquake of the week, how many there were yesterday, whether one changed its magnitude. And some questions that are wrong on purpose, such as an earthquake that does not exist, or a request to delete the table: the server has to answer with a clear error or an empty list, and change nothing.
  - **Anyone can run it again:** the three images are published in the GitHub registry, with a fixed tag, and the report has their digests. The one of Rattle has the compiled program, so nobody has to build the compiler. The repository has the `Dockerfile` of each one and what fills the topic, and the report has the short program that does the nine runs with `scripts/rehearse.py`, unchanged. The images are for x86-64, and another machine gives other numbers. The catalog has to be downloaded again, and the USGS revises it, so the load is not identical.
  - **Said in the report:** which library each one uses. The one for Kafka in Python is written in C underneath.
  - **The price of the proofs:** how long each consumer took to write, with its tests, and how many bugs each layer caught. The times of Rattle are in the journals, and those of Go and Python are written down while they are made. An AI assistant writes all three, in the same weeks, with the decisions already made and with the clients of Kafka and PostgreSQL in Rattle already done. The report says so, and counts the time of those clients apart.
  - **The choice of Go and Python:** they are what the maintainer would use to deliver a service like this. Rust and Java also serve for that, and stayed out so that the comparison fits one person and one mini PC. It is a choice, and says nothing about those languages.
  - **The guesses, written on 2026-12-25, before any run.** The maintainer: Rattle beats Go, since its libraries are made for this project and compiled together with the program. The AI assistant: Go and Rattle close, and Python behind but not far, since PostgreSQL may be the limit. If Rattle wins, the report says that the reason may be the library made to measure, and not the language.
- **The language, seen from this project:** what helped in Rattle, what got in the way and what it still lacks, each with an example of the journals: learning it, writing the proofs, the time to compile, the errors of the compiler, the libraries that do not exist yet and the speed.
- **What it takes to repeat this:** the two machines that built the compiler in Phase 0, against what the README of Rattle asks for. One was below it, with a third of the cores and less than half of the memory, and both made the same compiler, byte for byte.
- **What this is not:** a laboratory, with no promise of stability or security, and not for production. No specialist in infrastructure, DevOps or security has reviewed it, so nobody should use it in production without that. The proofs cover what the contracts say, and not the whole project.
- **The conclusions of the maintainer,** in their own words and signed, are in the article. The assistant only points out typos and translates them.
- **An article, in `docs/poc-article.md`:** the story of the project, for developers and for anyone who is curious. The maintainer writes it in English, and the assistant helps to update and review it. The translations to Portuguese and Spanish only come after the maintainer approves the English text, in the same pull request, which stays open until the three are there. It is not reviewed by peers, and says so. It also says how AI was used. The numbers come from the same files as the report. The dedication and the thanks are the maintainer's choice, and the maintainer approves each word.

## What the proofs will and will not say

- **Proved:** codecs round-trip and never read out of bounds, a bad CRC is always rejected, every event sent to PostgreSQL is within the limits, and the session never sends `COMMIT` before the offset update of the same transaction.
- **Assumed:** that Kafka and PostgreSQL behave as documented, the Linux and x86 models, AnTT, and Rattle's front end. So "exactly once" is a proof about what we send, plus a crash test.
