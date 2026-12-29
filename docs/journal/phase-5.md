# Journal of Phase 5: the consumer

**English** · [Português (Brasil)](phase-5.pt-BR.md) · [Español (Latinoamérica)](phase-5.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work. The experiments of this page were throwaway programs outside the project: what matters of them is here.

## Before the first pull request: the recon

2026-12-25. This part was not done on the maintainer's mini PC, but in a container in the cloud with 4 cores and 15 GiB. It has Docker and no Rattle compiler, so nothing here was proved. Programs in Python asked a real PostgreSQL 19.0, and Docker 29.10.2. Each case ran once, unless the text says more.

**What surprised:**

- **A valid message could stop the consumer forever.** The format allows an ID of up to 32,767 bytes, and PostgreSQL refuses one of 2,800 in the index. It also refuses extreme times. This is [decision 39](../adr/0039-what-is-refused-and-what-stops.md).
- **A large batch could never be saved.** 10,000 events in one transaction took 10.02 s, above any limit that `docker stop` allows. This is [decision 40](../adr/0040-a-large-response-is-saved-in-parts.md).
- **An index was missing.** Without it, each 1,000 events took longer than the 1,000 before. This and an ID that comes back alone are [decision 43](../adr/0043-an-old-id-points-to-the-current-one.md).

**The rule of the IDs** was compared with a model of about 10 lines, in 150 random histories. None was different.

**What went wrong:** the assistant told the maintainer, from memory, that `on-failure` does not start a program again after Docker itself restarts. The test showed that it does. This is in [decision 44](../adr/0044-when-docker-starts-it-again.md).

**The question about `libpq`.** Phase 4 saw that it enters a server that does not sign. Before that goes into the report, the maintainer asked to check whether PostgreSQL has to be told. It does not: the source of `libpq` already describes it, and there is a setting that refuses such a server. [Decision 36](../adr/0036-only-a-server-that-signs.md) now says so.

| The false server | `libpq` 18.7, by default | With `require_auth=scram-sha-256` |
|---|---|---|
| Asks for SCRAM, and leaves the signature out | Enters | Refuses |
| Sends a wrong signature | Refuses | Refuses |
| Asks for nothing | Enters | Refuses |

**Not tried:** a computer that really restarts, the speed of the program in Rattle, and how often the USGS sends an ID without the others.

**What the review found.** The first text of [decision 42](../adr/0042-after-not-known-read-the-offset.md) would stop the service for good after a restart at a bad moment, with nobody else moving the offset. It was fixed before the pull request.

The maintainer approved the decisions, which are the ADRs 39 to 44.

## Pull request 2: the migration

2026-12-25, in the same kind of container in the cloud. Migration 0004 adds the times of arrival, the last record of each partition and the index of the replaced IDs. The permissions did not change: they are on whole tables.

**The time and the key of the last record are not what they seem.** The first idea is a `timestamptz` and a `text`. But the consumer also goes past the records that it refuses, and [decision 39](../adr/0039-what-is-refused-and-what-stops.md) refuses, among others, a time out of range and a key that is not the ID. Those columns would not take some of them, and the consumer would stop at a record that it had to refuse. So the time is a `bigint` in milliseconds and the key is a `bytea`. A test saves the largest and the smallest number of 64 bits, and a key that is not UTF-8. The maintainer chose the names.

**The rule of the IDs** is now a test: 150 random histories, with fixed seeds, compared with the model after each message, and not only at the end. The rule was broken on purpose in five ways, one at a time:

| What was changed | Histories that failed |
|---|---|
| The oldest version wins | 143 |
| The pointers are not followed | 126 |
| The rows that point to an ID are left out | 58 |
| No rule for a tie | 34 |
| The IDs are in the order of a language, `en-x-icu`, and not byte by byte | 45 |

**What the test cannot see here:** taking `COLLATE "C"` away changed nothing. The image of PostgreSQL is Alpine, whose order is byte by byte even with `en_US.utf8`. The rule keeps it, since another image may have another order.

**The data model** was read again against the ADRs 39 to 44. It still said that an old ID may point to a row that is not there yet, which decision 43 no longer allows.

## The consumers in Python and Go come earlier

2026-12-25. The maintainer suggested making them in this phase, side by side with the one in Rattle, as one more check. The [plan](../plan.md#three-consumers-that-check-each-other) says how.

**What it showed before any code:** [decision 39](../adr/0039-what-is-refused-and-what-stops.md) says that the reason of a refusal is one of a fixed list, and no text had that list, nor which reason wins when a message has two defects. With one consumer, nobody would notice.

The plan also got the columns and the index of migration 0004.

On 2026-12-26, the maintainer asked for one more step at the end of this phase: a [rehearsal of Phase 7](../plan.md#a-rehearsal-of-phase-7), with one run of each consumer, so that nothing big has to change there. Writing it down already showed one thing: the plan of Phase 7 had a user of PostgreSQL for each consumer, and the texts of this phase give all of them the same one. The maintainer chose a single user. The logs of the runs are kept in the repository too, here and in Phase 7.

## Pull request 3: the log lines

2026-12-25, on the mini PC, with the compiler. `rattle/log` makes a line and hands it to Linux, or loses it. [Decision 45](../adr/0045-one-line-that-may-be-lost.md) has the format and the reasons. The maintainer approved the specification before any code, with the cut at 512 bytes in place of 1,000, so that the longest line goes from 4,037 to 2,085 bytes, well under the 4,096 that Linux writes to a pipe at once.

**What is proved:** whatever the text has, the only line break is the last byte and the rest is printable ASCII; the line is exactly the one of the definition, with at most 2,085 bytes; the date exists in the calendar and is the one of that millisecond; and `write` makes only its three calls, in order, and never panics.

**What is only tested,** by `scripts/check_log.py`, in 14 cases that run at the same time, in less than a second: a pipe that is full, one that fills up, one that nobody reads, a file, a disk with no space, no standard error at all, the calls that `strace` sees, and the time against the one of Python.

**What got stuck:**

- **The date was a tree of 8,029 years.** The definition takes one year away at a time, and the checker opened it whole. The definition is now shut, and the proofs talk about the year, the month and the day that were found.
- **The first experiment with no standard error was wrong.** `strace` gives one to the program that it starts. It was made again without it.
- **`strace` does not see the clock,** which Linux answers without a system call. So a clock that fails is proved, but not tested.

**Broken on purpose.** 22 changes in the program alone: the proof refused all of them. Then 9 with the same mistake in the program and in the definition, which a proof often cannot see:

| The same mistake in both | Who refused it |
|---|---|
| Leap years only by 4 | The proof |
| The byte DEL goes as it is | The proof |
| A line break goes as it is | The proof |
| Hexadecimal with capital letters | The examples and `check_log.py` |
| The backslash goes as it is | The examples and `check_log.py` |
| `WARN` in place of `WARNING` | The examples and `check_log.py` |
| It waits 1 second for room | Only `check_log.py` |
| Another clock | Only `check_log.py` |
| The standard output | Only `check_log.py` |

The last three need `check_log.py`, which does not run in the CI, since the CI has no compiler.

**What the review found:** [decision 44](../adr/0044-when-docker-starts-it-again.md) leaves the reason of a stop to the last line of the log, and that line may be lost too. Decision 45 now says so.

**Time:** about 20 minutes from the first file to the review, with about 18 tries of the proof. The specification and the experiments before it were not timed.

## The consumer in Python: the reasons, and the topic of the tests

2026-12-25, in a container in the cloud with 4 cores and 15 GiB, with Docker and no Rattle compiler. The assistant read only the texts, and none of the code of the consumer in Rattle. Before any code of the consumer, throwaway programs asked a real Kafka 4.4.0 and a real PostgreSQL 19.0.

**What three sessions found by reading the same texts,** before any code of a consumer. The idea of bringing Go and Python forward was the maintainer's.

- **An unknown version with another defect: stop or refuse?** The session of the consumer in Go asked this and five more questions that the list of reasons had to answer. This was the most serious one: two programs could stop at different offsets, both following the texts. This session came to the same gaps, and [decision 46](../adr/0046-the-first-defect-gives-the-reason.md) closes them. `testdata/records-v1.json` has 92 records and the tables that they have to leave.
- **A restart at a bad moment could stop the service.** This session saw that the second try of a part with a refused record gives `23505`, and a real PostgreSQL showed it. A consumer in Rattle that followed the texts would stop too. The mistake was in the decisions 41 and 42, which the assistant wrote and reviewed before the pull request, and the review did not see it.
- **The same in the first row of `consumer_offsets`.** The planning session suspected it when it read the proposal of this one, and PostgreSQL showed it too. Both are [decision 47](../adr/0047-a-row-that-is-already-there.md).
- **The name of the topic could not change.** Decision 41 says to give the topic another name, and the producer has it fixed in the code. It becomes a setting together with the program.

**The limit of this:** it came from reading the texts and from tests with real servers, and not from comparing programs, which do not exist yet. The same assistant works in the three sessions.

**How the file was checked.** A throwaway program made the tables from a simple model. Another one saved the good records in a real PostgreSQL, with the rule of the IDs of the tests of the migrations, and `earthquakes` and `earthquake_revisions` came out equal. The records went to a real Kafka and came back equal, with the null keys and values, the empty ones, and the ones with no time. Kafka refuses a time after the year 9999, unless the topic allows it, and takes one before the year 1.

**What was not explained:** the first time that `librdkafka` read those records, nothing came for 10 seconds, and the program gave up. In more than 130 readings after that, with about 30 new brokers, it did not happen again. The cause is not known.

**The first version of the file let a wrong order pass.** A throwaway validator followed the list, and then the list was changed on purpose, with one reason moved before another. With only pairs of neighbors, 24 wrong orders gave the same reasons. Now each reason also comes with everything after it wrong, and only the five pairs that can never come together are not seen, such as no depth and a depth out of range.

**Not tried yet:** a real consumer, since there is none.

**Time:** about 7 minutes to read, try and propose, and 15 for this part, without the wait for the answers of the maintainer.

### The checks of a record

2026-12-25. A function with no IO, `tremor_consumer/validate.py`, gives the event or the first reason of the list. It uses the decoder of the producer, which already refused all that the page says. The 92 records and the 4 other stops gave what the file expects, on the first run.

**Is the file able to see a mistake?** Each limit was moved by one, to each side, one at a time: 22 changes, and the examples failed in all of them. Then 300,000 messages, made by changing bytes of the examples at random, gave a reason, an event or a stop, and never another error.

**Time:** about 3 minutes for the code and its tests.

### Saving in PostgreSQL

2026-12-25. `tremor_consumer/store.py` saves the records in parts, by the rules of the decisions 5, 41, 42, 43 and 47. [Decision 48](../adr/0048-how-python-sees-time-and-errors.md) says where Python differs from Rattle. The tables of the examples came out as expected, in parts of 1, 7 and 1,000 records.

**The `COMMIT` that nobody heard** was made for real: PostgreSQL waited for a second server that does not exist, the time ended, and the next try arrived while the first transaction was still open. With and without refused records, in the first part and in a later one, nothing was saved twice, and there was no `23505`.

**The shared examples had two holes.** The code was broken on purpose, one place at a time, 17 times. Without the rule that an older version does not replace a newer one, no table changed: a later record hid the mistake. The same happened with a consumer that forgets the IDs that pointed to a replaced one. `testdata/records-v1.json` now has 4 more records, 96 in all, and the offsets after 20 moved. A consumer in Go or Rattle with those mistakes would have passed too.

**One hole was in the tests of this part:** a refusal that was already there had to be forgotten after the offset was read, and nothing failed without that. Now a test does. One of the 17 breaks, a connection that is never closed, did not fail: the tests stood still, waiting for the tables that it held.

**A test that failed 2 times in 12.** PostgreSQL starts to wait for the second server some time after it reads the setting, so some `COMMIT` did not wait. The test now waits until one does. It then passed 12 times in 12.

**What almost went to the log:** the error of PostgreSQL for a refused row has the whole row in its detail. Only the main message goes out now.

**Not tried yet:** PostgreSQL stopped or killed in the middle of a part, and Kafka. Both come with the program.

**Time:** about 20 minutes, with the breaks and the texts.

### The program

2026-12-25 and 26. `consume` reads Kafka and saves in PostgreSQL. [Decision 49](../adr/0049-how-python-reads-kafka.md) says how it uses `librdkafka`, and [the page of the consumer](../consumer.md) has the settings and the sentences of the log, for the three consumers. The maintainer asked for that list, for the test of a cancelled transaction and for the lost lines to have a line of their own.

**With the real feed:** the producer sent the 1,854 events of a week, and the consumer saved all of them in two parts, of 510 and 540 ms. None was refused.

**Tested with a real Kafka and a real PostgreSQL:** the shared examples from end to end, a cancelled transaction, a consumer killed again and again in 8,000 records, each server stopped and killed in the middle of the work, a signal at three moments, another log with the same name, and a topic that does not exist or comes late. With `read_committed` in place of our setting, the test of the cancelled transaction fails, as it should.

**What only a look at the real log showed.** The tests passed, and a short outage of Kafka had filled the log with more than 100 equal lines. And a question to Kafka waited behind a reading that Kafka was holding, so a healthy Kafka looked slow. Now each kind of error goes out once in an outage, and the question has a connection of its own.

**A reading that never came back.** After one outage of Kafka, `librdkafka` did not read again, with Kafka back and a record waiting. It looks like the defect that [decision 11](../adr/0011-confluent-kafka-for-the-producer.md) found in the producer. The consumer already had the check that finds this. It changed the client 28 seconds after the start of the outage, and went on.

**The first run of the CI failed,** in the preparation of 2 of the 34 tests, with the error `_DESTROY_BROKER` of `librdkafka`. The planning session measured it, and the evidence is in [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70). The same error has two cases here. In the tests, the client that creates the topics tried `localhost`, which may have two addresses: it now uses only IPv4, as the programs do. In the program, a Kafka that is killed could give the same error to the question of where the log ends, and the consumer stopped for good. Now it goes on ([decision 49](../adr/0049-how-python-reads-kafka.md)). A test gives it that error, and fails without the change. In the code of the library, no other error of its own that reaches the consumer in an outage was missing from the list.

**A limit that was too short** never let the reading finish: with less than the 5 seconds that Kafka may hold it, the check started it again without end. A test showed it. The limit is now 30 seconds.

**No traceback.** The maintainer saw that an error keeps the one that caused it, with the whole row of PostgreSQL. Only the message of the error goes to the log, and an error that nobody expected gives only its kind and its place.

**Not tested:** a quota, a wrong CRC, Docker starting the program again, and a power cut. There is no image of this program yet.

**Time:** about 35 minutes, with the tests and the texts.

## The consumer in Go: the checks and the log lines

2026-12-26, in a container in the cloud with 4 cores and 15 GiB, with Docker and no Rattle compiler. The assistant read the texts, and none of the code of the consumers in Rattle and Python. This page itself told it that the one in Python uses the decoder of the producer, so it left that code unread too. The rule of the IDs in SQL, which is in the tests of the migrations, was also left unread.

**What is there:** `go/internal/event`, a function with no IO that gives the event, a reason or a stop, with a decoder of its own; and `go/internal/logline`, the handler of `log/slog` for the format of [decision 45](../adr/0045-one-line-that-may-be-lost.md). The program does not exist yet. One command, `scripts/check_go.sh`, checks everything, here and in the CI.

**The first run** gave what the shared files expect, in all the records, the messages and the lines. What failed was in the tests: one had the longest line with 2,085 bytes, and with the level `INFO` it has 2,082. Some lines also had more than 100 characters, and the new test of the rules found them.

**What Go does by itself,** and the format has to know:

- **A pipe that nobody reads ends the program,** if it writes with `os.Stderr`: Go gives it a SIGPIPE. The handler calls `write` directly, and only gets an error. A test starts a program with such a pipe, and it goes on.
- **With no standard error,** Go opens `/dev/null` in its place before the program starts. So nothing else gets the number 2, but the lines count as written.

**Broken on purpose:** 60 changes, one at a time, such as a limit moved by one, a text that is not looked at, or `WARN` in place of `WARNING`. The tests saw all of them. Then each reason was moved before another one, in 105 ways: only 4 were not seen, and they are pairs that can never come together. And about 1,900,000 messages changed at random gave no panic, and each one that was accepted came back equal when it was written again.

**The review found** that a change in the shared files could go unseen. Go keeps the result of a test, and gives it again if nothing changed in `go/`. The files are in `testdata/`, outside of it. When the pull request of the consumer in Python changed `records-v1.json`, the tests in Go said "ok" without reading it. The command now always runs them, and the new records passed too.

**A question for the texts:** decision 45 says to put how many lines were lost in the next line that goes out, and also cuts the text at 512 bytes. If the count comes at the end of a long text, the cut takes it away. This is to be decided with the texts of the lines, before the program.

**Not tried yet:** Kafka and PostgreSQL, which come with the next pull requests.

**Time:** about 10 minutes for the code, its tests and these texts. Before that, about 5 minutes to read and propose. The wait for the maintainer is not counted.

## The Kafka library of Python, and what to look at first

2026-12-26, in the planning session, in a container in the cloud, with Docker. The maintainer stopped the day here: something did not smell right, and nothing else is merged before this is measured.

**The symptom:** in the CI of [pull request 69](https://github.com/nielsencampos/rattle-streaming-poc/pull/69), the program in Python, 2 of its 34 tests failed before they started. `librdkafka`, the C library under `confluent-kafka`, gave the error `_DESTROY_BROKER` while the test created its topic.

**It is not only in the tests.** The planning session stopped or killed Kafka 6 times, with the settings of the consumer, and the same error came twice. The consumer takes it as final: it stops, with code 0, and Docker does not start it again. No data is lost, but nothing is read until somebody starts it. The review of the planning session had passed this pull request without seeing it.

**A known defect fits the CI.** Since 2.16.0, the version used here, a broker whose name has two addresses counts as down when the first one fails, and the library throws the connection away ([issue 5665](https://github.com/confluentinc/librdkafka/issues/5665)). `localhost` is often both `127.0.0.1` and `::1`, and Docker opens the port only on the first. The fix is in the notes of 2.17.0, which has no final version on PyPI yet.

**It does not explain the consumer,** which uses IPv4 only. There, the code of the library shows that it also throws the connection away when Kafka goes down, and the request on its way gets this error. For the requests of administration, the library itself calls it a lost connection, to be tried again.

**The clue was already in the journal,** and the maintainer remembered it. In [Phase 1](phase-1.md), the CI had tried the IPv6 address of `localhost`, and the producer and `show-messages` went to IPv4 only. The tools of the tests, written later, did not. In [Phase 3](phase-3.md), the producer of a test stopped sending after an outage, since `librdkafka` had removed the only broker that it knew. The client in Rattle, tested in the same outages, saved exactly what was in the log. It was not made to avoid this defect: it calls only `127.0.0.1`, over IPv4, so it has no second address to try.

**Not known yet:**

- That the known defect is what happened in the CI. It fits, and nobody proved it.
- Why a read once did not come back after an outage, and whether [decision 11](../adr/0011-confluent-kafka-for-the-producer.md) has the same cause.
- Whether it matters that Kafka announces itself as `localhost` while the consumer calls `127.0.0.1`. The client in Rattle ignores the announced address ([decision 22](../adr/0022-where-the-client-connects-and-starts.md)).

**The plan,** in this order:

1. Measure, one case at a time: `localhost` with IPv4 and IPv6, and with IPv4 only; Kafka announced as `localhost` and as `127.0.0.1`; the library of today and the candidate of 2.17.0, only to compare; and the client in Rattle, which has no `librdkafka`.
2. Decide with the numbers. The guess of today: the consumer waits after this error, and the tests use IPv4 only. The announced address changes only if that helps, since the captures of Rattle have it inside.
3. Correct pull request 69, with a test that fails without the correction.
4. Then the decoder in Rattle, the next part in Go, and the rest. The three programs are compared one at a time, never together.

### It was going to be hidden

The first advice of the planning session was to put `_DESTROY_BROKER` in the list of the errors that pass, with a test. The CI would be green, the pull request merged, and nobody would look for the cause. The consumer would come back by itself, and the known defect, the link with Phase 3 and the read that never came back would stay out of sight.

**The maintainer changed the course, three times:** they said that something was wrong when the assistant was already saying good night; they asked to look at IPv4 and IPv6, which led to the known defect; and they said to read the journal, where the clue had been since Phase 1. The assistant had this journal at hand when it reviewed the pull request, and did not make the link.

**The rule from here on:** an error that comes only sometimes is closed with its cause, or with "cause not known" written in the journal. A way around it is fine, if the text says that it is one.

### The measurements

2026-12-26, in the same kind of container, with 4 cores. The maintainer asked for them before anything is corrected or told to others: at least 1 error in 10 runs, and the whole battery 3 times. All the numbers, and the smallest script, are in [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70), the first one of this project. It stays open.

**There were three problems, and not one:**

| Problem | 2.16.0, used here | 2.17.0-RC2 |
|---|---|---|
| Creating a topic, when `localhost` has two addresses and one refuses | 28 errors in 1,020 | 0 in 1,020 |
| Asking for the offsets while Kafka is killed | in 10 of 30 outages | in 6 of 30 outages |
| A producer that never connects again, after Kafka says that it has no brokers | 28 of 60 | 26 of 60 |

- **The first fits the CI.** It needs the two addresses: with only one, 0 in 1,020. It comes about 3 times in 100, so running the CI again could give green by luck.
- **The second can stop the consumer.** It came in 23 of 45 outages by `docker kill`, and in none of 45 by `docker stop`. Kafka announced as `127.0.0.1` had it too, in 7 of 30, so the announced address stays as it is.
- **The third is the one of Phase 3,** and the candidate did not correct it. A new producer always wrote, so [decision 11](../adr/0011-confluent-kafka-for-the-producer.md) is still needed.

**At its own pace, the consumer did not stop:** 8 readers, in 10 outages, with each version. It asks for the offsets rarely, and the test above asks without pause. The risk is real, and small.

**A first try misled.** With 8 producers of each version, 3 went mute with 2.16.0 and none with the candidate, and the planning session told the maintainer that it was good news. With 60 of each, there was no difference.

**Still not known:** the cause of the read that once did not come back. All the 16 consumers got the new record after each of the 10 outages, with both versions. And nobody confirmed that the second address of the CI is what failed there: here it was simulated with `127.0.0.2`, since the container has no IPv6. The client in Rattle was not measured yet.

### The second round, and the cause of one of them

2026-12-26, the same day. The scripts were written again, complete, so that anybody can run them, and the three problems came again. The numbers and the scripts are in [a comment of issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70#issuecomment-8094830693).

**The cause of the second problem is known.** The log of the library shows it. Kafka dies, the question fails, and the library is going to ask again. Before that, it starts over with its first addresses, and throws away the broker that had the question waiting. The question then fails with `_DESTROY_BROKER`, which it does not try again.

**The consumer of pull request 69, before and after its change,** with 8 readers that ask without pause, and Kafka killed 30 times with each code: before, a reader stopped 6 times. After, none did, and the error came 5 times. Every reader got every new record.

**The producer that goes mute has two corrections,** still open in the library: its pull requests 5714 and 5715. In the same test, no producer went mute with them, 0 of 90 with each. The candidate of 2.17.0, in the runs between them, had 15 of 90. The maintainer allowed this test, since it runs code that the authors of the library did not accept yet. It stayed in the container, and is not in the project.

**A test that almost never fails says little.** With an idle machine, the new script for the mute producer had 1 of 30 with 2.16.0. With a busy one, it had 15 of 30. So the corrections were tested in both.

## The comparison of the consumers

2026-12-26, in a container in the cloud with 4 cores and 15 GiB. `scripts/compare_consumers.py` runs the consumers one after the other, each with an empty PostgreSQL, and compares all that they leave: every column of every table, except the times of the saving, the refusals in the log, how many records it says that it saved, its last line and its exit code.

**The three were not compared yet.** Only the one in Python exists today. The ones in Go and Rattle come in with their command, and nothing in the script changes.

**Two topics.** One has the examples of `records-v1.json` before the unknown version, and then 1,854 real messages. The other one is the whole file of the examples, where the consumer has to stop at offset 94. The real messages are a week of the USGS, kept in `testdata/feed-week.json`: a day has only about 235, less than a part of 1,000 records ([decision 40](../adr/0040-a-large-response-is-saved-in-parts.md)).

**The real messages have an expected result too.** The planning session asked for it, since comparing one consumer with nobody checks little. The script reads each message with a small decoder of its own, and follows the IDs with the simple model that the tests of the migrations already had. With the examples, that model gives exactly the tables of the file.

**The first difference was a mistake of the script.** It had put the rows of the examples and those of the week together as if they had nothing in common. But the first example is a real event, `av94561928`, and it was in the feed of that day. The first arrival is the one that stays, so the consumer was right.

**Broken on purpose.** The tests change a value, a time by one microsecond and the offset, and take away and add a row, in a real PostgreSQL. The script says the table, the row, the column and the two values, or which side has the row. Then the consumer in Python was changed in three ways:

| What was changed | What the script saw |
|---|---|
| One record is dropped from each large part, and the offset goes on | The missing rows, only with the real messages |
| The longitude goes through a floating point of 32 bits | 1,248 differences |
| A repeated version changes its row | PostgreSQL does not allow it, and the consumer stopped before the end |

**The first one passes with the examples alone,** since all of them fit in a small part.

**Leaving.** The command gets one SIGTERM, as from Docker, and has 10 seconds. `uv run` hands it over: the last line of the consumer says so. These give an error of their own, with the end of the log: a consumer that leaves before the end, one whose offset stands still for 60 seconds, one that does not hear the signal, and a command that ends and leaves its consumer running. A log that says that it lost lines is an error too, since it cannot be compared. A SIGTERM to the script itself, in the middle of the work, left no process, container, volume or network.

**Not checked:** a consumer inside a container of its own. If the script has to kill it, it kills the `docker` command, and the container may stay. Nor does it check the other lines of the log, such as the warnings.

**Time:** the script takes about 25 seconds for one consumer, and its tests about 1 minute. They run in the CI after those of the Kafka client, which were the first to end.

**A limit that nobody wrote down then:** 137 of the 1,854 real messages have other IDs, but none of those is another row of the file. So only the examples of `records-v1.json` test the IDs that change.

## A test that failed once in `main`

2026-12-26. The CI of `main` failed after the merge of pull request 71, which only has texts. It was `test_the_right_client_passes` of `check_run.py`: a client that has to wait 100 ms before a new try seemed to wait 41. The planning session had only looked at the CI of the pull request. The session of the consumer in Python saw it.

**The cause, as far as it is known, is in the check, and not in the client.** The check counts from when it reads the line of the client, and not from when the client writes it. If the reading comes late, the wait looks shorter. The limit was 50 ms, and this time it was 59.

| What was run | The shortest wait, seen by the check | The shortest wait, by the clock of the client |
|---|---|---|
| An idle machine, 132 waits | 0.6 ms less than asked | Never less than asked |
| A busy machine, 288 waits | 12 ms less | Never less than asked |
| The line read 60 ms late on purpose, 54 waits | 60 ms less, with the same error as in the CI | Never less than asked |

**What is not known:** nobody saw the late reading in the CI itself, and without forcing it, a delay of 59 ms did not come here.

**The first correction was wrong.** With a limit of 150 ms, a test failed: a client that does not wait at all had passed. That showed an older hole in the check. It looked for the first connection after the line was read, and a client that does not wait may connect before that. So the check took a later connection, or none. On a busy machine, the check as it was in `main` missed that client in 149 of 272 runs.

**The correction** has two parts. The check now takes the next connection by its order, and not by the time. And the limit has a name, and is 90 ms in the tests of the CI, below the shortest wait. With the real client, on the machine that has the compiler, it stays at 50 ms. On a busy machine, it then refused the client that does not wait in all of 152 runs, and none of the 168 waits of the right one. With the real client, it was not run again yet. The client that failed is a small one in Python, which takes the place of the one in Rattle only to test the check.

### The same check, with the real client

2026-12-26. On the machine that has the compiler, the corrected check ran with the client in Rattle: 39 of 40 cases passed. The one that failed was another, `SIGTERM in the connect`, and again the mistake was in the check.

**What happened.** The case makes the queue of a server full, waits until it sees the client trying to connect, and only then sends the SIGTERM. It did not see it in 20 seconds. Meanwhile, the client did what it should: it gave up after 10 seconds, tried again, and stopped at the signal.

**The cause.** The check counts the waiting connections in `/proc/net/tcp` before the client comes, and looks for a higher count. While other connections come and go, Linux may give the same row more than once. Then the first count is too high, and the client is never seen. In the run that failed, nobody wrote down the count: the cause fits its times.

| What was run, with no client of ours | Result |
|---|---|
| 29,280 readings of the table, with 3 connections waiting | 1,944 with repeated rows, and always the same 3 connections |
| The old check, 5,040 times | 10 did not see the new connection |
| The corrected check, 6,720 times | All saw it, and none too early |

**The correction:** the check compares which connections there are, and not how many. A test repeats the rows on purpose, and fails without it. With the real client, `check_run.py` then passed in 40 of 40 cases, and `check_connect.py`, which uses the same function, in 51 of 51.

### The test of that check was wrong too

2026-12-26. The CI failed once more, in a pull request that only had texts. This time the check was right: it refused the client that does not wait. But its test looked for `took 0.` in the message, and it said `took -0.001 s`. The new connection had come before the line was read, which is what the first correction had learned to accept, and the test had not learned it. It is a mistake of the planning session, made in that same correction.

On a busy machine with 4 cores, the old test failed 5 times in 25, and the new one 0 in 24. It now looks for the refusal, and not for the number.

## The consumer in Go: saving in PostgreSQL

2026-12-26, in a container in the cloud with 4 cores, with Docker and no Rattle compiler. As before, the assistant read the texts, and none of the code of the other two consumers.

**What is there:** `go/internal/store` saves the records in parts, by the rules of the decisions 5, 35, 42, 43 and 47. [Decision 51](../adr/0051-how-go-sees-postgresql.md) says how it uses `pgx`. The program and Kafka do not exist yet.

**The texts had two gaps,** and the maintainer closed them before the code. The sentences with `from OFFSET to OFFSET` did not say which offsets they were. And nothing said what the log tells of a part that was already saved up to the middle: it tells the whole part, once. Both are in [the page of the consumer](../consumer.md).

**The first run** gave the tables that the shared file expects, in parts of 1, 7 and 1,000 records, and the rule of the IDs was equal to a model with no SQL in 150 random histories, after each message. Before it, a second reading of the code had found a mistake: a row that was already there, twice in the same try, would stop the consumer.

**The offset inside a part,** which [decision 42](../adr/0042-after-not-known-read-the-offset.md) had only from reading the rules, was made for real: a `COMMIT` waits, a second consumer reads the old offset and has more records, and then the first one ends. The second goes on from there, and tells the whole part.

**A `COMMIT` that runs out of time is saved.** `pgx` asks PostgreSQL to cancel, PostgreSQL stops waiting for the second server, and the row is there. It was seen once with a throwaway program, with a limit of 1 second, and then in each run of the test that repeats it, more than 25. The next try reads the offset and finds the part saved. To keep a `COMMIT` waiting, the other tests go through a relay that breaks the connection and stops the requests to cancel.

**It got slower with each part,** and no test saw it: from 0.25 s for the first 1,000 events to 1.92 s for the eighth. A throwaway measurement did. The index was there, but PostgreSQL had kept a plan from when the table was empty. Now it stays from 0.17 to 0.20 s, and a test counts the rows that were read with no index.

**Broken on purpose:** 31 changes, one at a time. The first round found three holes in the tests: a doubt that never ends, a signal that comes before the first part, and an offset from before the part. Each one has a test now, and 30 of the 31 are seen. The other one is the `COLLATE "C"`, for the reason that is [above](#pull-request-2-the-migration). Two of the changes are the `WHERE` of the versions and the one of the offset, and those stay as tests.

**Tests that failed, and why.** All the causes are known:

- **`pg_stat_activity` stood still:** inside a transaction, it always gives the first answer. The test held a table and asked in the same connection.
- **Unrelated tests failed together** in two of the rounds with broken code. Docker had no more addresses: each test made a network, and it has room for about 30. One of the broken programs had ended with no cleaning up, and left 12. The tests now use the network that Docker already has.
- **The order of a `map` of Go,** which is random, decided whether a test passed.

**Not tried yet:** PostgreSQL stopped or killed in the middle of a part, and Kafka. Both come with the program.

**Time:** about 40 minutes, with the breaks and the texts. The wait for the maintainer is not counted.

## The consumer in Python got slower with each part

2026-12-26, in a container in the cloud with 4 cores and 15 GiB. The session of the consumer in Go found this in its own code, the planning session measured it in the one in Python, and the maintainer asked for the correction. The code in Go was not read, only [decision 51](../adr/0051-how-go-sees-postgresql.md).

**The problem:** PostgreSQL read the whole table `earthquakes` for each event. No wrong data was seen. The risk is a large topic that is read again: a part could pass its limit of 8 seconds and be tried again without end. Nobody made that happen.

Ten parts of 1,000 new events, on one connection, each run with a PostgreSQL of its own and nothing else running:

| | The first part | The last part | Rows read with no index |
|---|---|---|---|
| Before, 2 runs | 0.30 and 0.33 s | 2.27 and 2.13 s | 200,019,910 |
| After, 2 runs | 0.21 and 0.17 s | 0.21 and 0.20 s | 0 |

**The correction** is in [decision 48](../adr/0048-how-python-sees-time-and-errors.md): the session has `enable_seqscan` off, and the rule of the IDs looks for its rows by arrays. Each one alone was measured too:

- **Only `enable_seqscan` off:** no row is read with no index, and it is still slow. The joins read the whole index, 94,755,837 rows.
- **Only the arrays:** it depends on what PostgreSQL knows of the table when it makes the plan. With a table that was never used, it was fast. With an empty one after `ANALYZE`, or one with 5 events, it was slow again. The first measurement here gave only the fast case, and did not agree with the one of the planning session.

**A third cause, which nobody had seen.** With the two corrections, and a table that had 5 events at the start, the index of the replaced IDs was read whole for each event: 1,797,000 rows in 6,000 events, and more with each ID that is replaced. The time did not show it yet. The reason was an `IS NOT NULL` in the rule of the IDs, the same condition that the index has. It was not needed, and left.

**The test counts the rows,** by an index or not, in 1,000 events after a small table: about 3 for each event, with a limit of 10. Each correction was undone, one at a time:

| What was undone | Rows read |
|---|---|
| `enable_seqscan` off | 2,022,000 |
| The arrays | 1,158,172 |
| The `IS NOT NULL` that left | 52,100 |

**The result did not change:** the tables of the shared examples, the 150 random histories of the IDs against the model, and `compare_consumers.py` with the consumer in Python.

**Not tried:** a table with more than 10,000 events, and a topic that is large enough to pass the limit of time.

**Time:** about 15 minutes, with the measurements and the texts.

## The Kafka client in outages, and the case that nobody had foreseen

2026-12-26, on the mini PC. `librdkafka` had failed in outages of Kafka ([issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)). The maintainer asked for the other side: the same outages, with the client in Rattle, which does not use it.

### The measurement

One outage at a time, with nothing else running, and the client as it was in `main` (`bcf6eea`). After each one, its file was compared with what `kafka-dump-log.sh` says of the log. Half of the outages found the client reading, and half waiting for new records.

| Outage | How many | Came back by itself | The longest return |
|---|---|---|---|
| Kafka killed | 30 | 30 | 15.31 s |
| Kafka stopped | 30 | 30 | 4.74 s |
| Kafka killed, announced as `127.0.0.1` | 10 | 10 | 15.22 s |
| Kafka killed, announced as `localhost` | 10 | 10 | 15.21 s |
| A fake broker with error 5, no broker and no leader, gone for 2 s, on an idle machine | 30 | 30 | 1.01 s |
| The same, on a busy machine | 30 | 30 | 1.03 s |

**In the 140 outages, nothing was lost and nothing was repeated.** The time of a real Kafka counts from its start. It needed up to 12.6 of those seconds to be ready after a kill, and the client came back at most 3.0 seconds after that. For the fake broker, the time counts from when it answers again.

**The control of the fake broker:** in 2 runs apart, `strace` saw the exact bytes of the answer with no broker reach the client. In the 2 runs without that answer, the client did not write its line.

**What to keep in mind:**

- The outages use `librdkafka` too: a producer all the time and, after the outage, a consumer that reads the log for a moment. No other client was running.
- One of the three rounds of kills and stops was on the network of the host. The others went through Docker's proxy.
- The fake broker takes connections and drops them. It does not refuse them.

**Not measured:** `librdkafka` in the same outages on this machine, other versions of Kafka, more than one broker, a power cut, a real network and long runs.

### The case that nobody had foreseen

An extra run, which nobody had asked for, changed one number of the fake broker: no error in place of error 5. The client stopped for good, and its test program only said `another fault`.

**The proof was right, and the rule was not.** The client did what the specification says: it stops if there is not exactly one broker. The rule was made for a cluster with more than one, and nobody thought of none. The code of Kafka 4.4.0 allows an empty list with no error for a very short time, so an outage that passes by itself could leave the client stopped. The maintainer decided that it tries again ([decision 52](../adr/0052-no-broker-and-no-error.md)).

**A real Kafka was not seen doing it.** It was frozen for 20 seconds with `docker pause`, 8 times, with 4,000 questions waiting for it each time. Its own log says that it was marked as unavailable each time, and the client came back each time. Each of the 32,000 answers had one broker. The first two versions of this experiment were wrong: one asked nothing that Kafka could read, and the other asked too late.

**The change** is one line of the specification and one of the code. The three laws came first, and with them the old code was refused.

**Broken on purpose:** 9 changes, all refused.

| What was changed | Who refused it |
|---|---|
| The code: the old one, any number of brokers, only one broker, a limit of 60 seconds, and also another leader | The proof of the code |
| The code and the specification, with the same mistake: any number of brokers, a limit of 60 seconds, and also another leader | The three laws |
| The specification without the `import` of `zero`, which then would be any number | The checker itself, and the laws |

**Tested:** `check_run.py` has 5 new cases, and now has 45. With no broker and no error, with the leader -1 and with the leader 1, the old client stops and the new one goes on from the same offset. With 8 of those answers in a row, the waits grow to 5 seconds, and a SIGTERM ends the last one. Two brokers, or another leader, still stop it. `check_kafka.py` has the frozen Kafka, and now has 15 cases. The test program says the reason.

**Not proved:** that Kafka never gives such an answer for another reason. Then the client tries forever, and only its events say so.

### The frozen Kafka failed in the CI

2026-12-26. After the merge of `main` into this pull request, the CI failed in the case of the frozen Kafka: `Kafka never marked the broker as unavailable`. The client, which in the CI is the small one in Python, had come back, with nothing lost and nothing repeated.

**The mistake was in the check.** It required something of Kafka that Kafka does not always do, and that no client decides.

| Where Kafka was frozen for 20 s | Times | Marked as unavailable |
|---|---|---|
| The mini PC, in the experiment above | 8 | 8 |
| The planning session, with no client of ours | 12 | 10 |
| The mini PC, with the client in Rattle and the corrected check | 18 | 18 |

**The probable cause** is the order of two things when Kafka goes on: the heartbeat of the broker, and the check of how late it is. If the heartbeat comes first, there is nothing late to mark. This was not confirmed.

**The correction:** how many times it was marked is now a note of the case, and not a failure. That the client comes back, with nothing lost and nothing repeated, is still required. In the 18 runs, it did. A Kafka that is not marked did not come up on the mini PC, so there the client in Rattle was not seen with one.

## The consumer in Go: Kafka and the program

2026-12-26, in a container in the cloud with 4 cores, with Docker and no Rattle compiler. As before, the assistant did not read the code of the other two consumers.

**The library was chosen by its outages.** `franz-go` went through 15 of a real Kafka before the plan, and no reader stayed behind. [Decision 53](../adr/0053-how-go-reads-kafka.md) has the numbers, and what the library does that our decisions do not want.

**What the maintainer changed in the plan:** a reader that stands still ends the program only after two questions in a row, and the marks of transactions may not look like records that wait. Both have a test.

**A limit that would never end.** The first version stopped for a missing topic after 60 seconds, by reading the code. The test waited without end: each time that our own wait for records ended, the library gave that as an error, and the count started again. The question that was going to confirm it had another problem: the library asks again by itself for the end of a log that does not exist, and never says that the topic is missing. Now it asks for the topic by its name.

**An index that was read whole.** The consumer in Python found in pull request 75 that a condition of the rule of the IDs made PostgreSQL read a whole index for each event, and the planning session measured the same here. [Decision 51](../adr/0051-how-go-sees-postgresql.md) said that turning `enable_seqscan` off was enough, and it was not. The first test for this did not see the condition come back: none of its events had changed its ID, so that index was empty. Now half of the events have another ID.

**The sentence of the offset** now has the offset from before the part, also after one inside it.

**With real servers:** PostgreSQL stopped and killed in the middle of a part, twice each; Kafka killed twice and stopped once with the consumer reading; the program killed up to 8 times; a signal at five moments; a wrong password, with one try; another log; and a topic that is made again. No event was missing or repeated.

**What only a look at the real log showed:** with a frozen Kafka, the program took 2 seconds to leave, all of them to close the library. After a slow save, that could pass the 10 seconds of `docker stop`. Now it waits half a second.

**A test that failed once** showed a defect of the program. While it closed the library, a warning came out after the last line, which has to say why the program stopped ([decision 44](../adr/0044-when-docker-starts-it-again.md)). The library tells of a connection from a goroutine of its own, and it was slower on a busy machine. Now nothing more is told from the moment that the closing starts.

**The first run of the CI failed,** in the test that kills the program: after 8 kills, nothing was saved. The defect was in the test. It killed at most 0.9 s after a transaction started, and a busy computer takes longer for each part. With 50 processes that ask for the processor, 6 of 8 lives saved nothing here too. And the transaction that the test saw was sometimes the one that the program before had left. The planning session had the same failure. Now half of the lives end only after the offset moves, and the others in the middle of the first part, after the transaction of the program before is gone. It passed 3 times in 3 with those 50 processes.

**Broken on purpose:** 22 changes in the reader and in the program, one at a time. The first round missed one, the wait for the library to close. It has a test now, and all of them are seen.

**The consumers in Python and Go were compared** by `scripts/compare_consumers.py`, one after the other: the examples, a week of real earthquakes and the unknown version. Every column of every table, the refusals, the count and the last line were equal, to each other and to what is expected.

**Not tested:** a quota, a wrong CRC, a power cut, Docker starting the program again, and the library mute by itself, which was never seen.

**Time:** about 90 minutes, with the breaks and the texts, without the measurements of the plan.

## The decoder of the messages

2026-12-25, on the mini PC, with the compiler. `rattle/event` turns the bytes of a record into the fields of version 1, or says that they are malformed or of another version. [Decision 50](../adr/0050-the-proof-is-against-how-a-message-is-written.md) has the three answers and what is proved. The maintainer approved the specification before any code. The assistant read only the texts and the examples, and none of the code of the producer or of the other consumers.

**The definition says how a message is written, and not how it is read.** The proof goes through a second definition, which reads, and shows that the two agree in both directions. The loop of the other IDs needed no proof by hand.

**What came out of the texts:** decision 12 and the page of the format said that the strings of the Kafka client could be read by the same code. They can't, since for Kafka a size of -2 is also null.

**UTF-8 against Python.** 413 rows, written by `scripts/rattle_testdata.py`, say which last bytes Python accepts after the first ones. `decode` tries all the 256 in each row, 105,728 texts in all, and gave the same answer in every one.

**Broken on purpose.** 24 changes in the program alone: the proof refused all of them. Then 4 with the same mistake also in the definition that reads, which the one that writes can't say: a size of -2 as null, an unknown flag ignored, a missing number that is not 0, and the last ID lost. The proof refused these too. The last 10 had the mistake in the program and in both definitions, and the proof accepted all of them:

| The same mistake in all | How many tests failed |
|---|---|
| Latitude and longitude swapped | 7 |
| `updated` and `time` swapped | 7 |
| `place` and `magnitude_type` swapped | 8 |
| `event_type` and `status` swapped | 8 |
| The two flags swapped | 4 |
| A missing number is -1 | 2 |
| A null string has size -2 | 4 |
| UTF-8 is not checked | 5 |
| Version 0 is malformed | 2 |
| The number of the unknown version is lost | 2 |

**Two of the 24 were wrong at first:** the build failed because the changed copy did not compile, and not because of the proof. They were made again.

**Time:** about 20 minutes from the first file to the texts, with about 16 tries of the proof. The specification was not timed.

## The validator

2026-12-26, on the mini PC, with the compiler. `check`, in `rattle/event`, says what to do with a record: save its event, refuse it for one of the 18 reasons, or stop. [Decision 54](../adr/0054-each-defect-is-defined-alone.md) has the answers and what is proved. The maintainer approved the specification before any code, and it was compiled alone first: nothing in it had to change. The assistant read none of the code of the other consumers.

**The definition says each defect alone, and their order apart.** The proof goes through a second definition, which finds the first defect, and shows that it is the one of the first definition.

**A gap in the shared file:** no record of `testdata/records-v1.json` has the `time` of the earthquake exactly at a limit. The tests in Rattle now try both limits of each number, and one more on each side. The file did not change, since it belongs to the three consumers.

**Broken on purpose.** 67 changes, each one in a copy:

| Where the mistake was | How many | The proof refused | Only the tests saw |
|---|---|---|---|
| Only in the program | 38 | 38 | 0 |
| Also in the definition that finds | 5 | 5 | 0 |
| In the whole specification too, or in the texts of the reasons | 24 | 1 | 23 |

The first line has the key and the time of the record looked at before the version, each one alone and the two together.

In the last line, the proof refused latitude and longitude swapped. The limits of an `Event` are proved from a list written apart, and a longitude does not fit in the ones of a latitude. It accepted all the others, as it must:

| The same mistake in all | How many tests failed |
|---|---|
| A limit off by one, 9 changes: the two years, the latitude, the longitude, the two of the depth, the two of the magnitude and the bytes of the ID | 2 to 8 each |
| `time` before `updated` | 2 |
| Longitude before latitude | 2 |
| The character zero before a long ID | 1 |
| The time of the record before the key | 5 |
| The character zero not looked for in one of the texts, 7 changes | 1 each, and 2 in `other_ids` |
| The character `0` looked for in its place | 8 |
| `place` and `magnitude_type` swapped | 30 |
| The texts of two reasons swapped | 4 |

**Two changes were wrong at first.** An empty ID after a long one changes nothing, since no ID is both. And latitude and longitude were first swapped in only a part of the lemmas. The first was replaced, the second was completed, and all were run again.

**Time:** about 50 minutes from the first file to the end of the changes, with about 18 tries of the proof. The specification was not timed.

## The earthquake's time exactly at the limits

2026-12-26, on the mini PC. This closes the gap that [the validator](#the-validator) found. `testdata/records-v1.json` has two more records, both saved: an earthquake at the first millisecond of the year 1, and one at the last millisecond of the year 9999. There are 98 in all, and the consumer now stops at offset 96. The three consumers accepted the new records, and no code of theirs changed.

**Broken on purpose:** the limits of the earthquake's time, and only of it, each one wrong by one, in copies of the consumers in Python and Go. The shared tests ran with the new file and with the old one, and gave the same in the two languages:

| The change | With the old file | With the new file |
|---|---|---|
| The first year starts 1 ms late | Not seen | Seen |
| The first year starts 1 ms early | Seen | Seen |
| The last year ends 1 ms early | Not seen | Seen |
| The last year ends 1 ms late | Seen | Seen |

With the new file, the tests of the tables saw the four too.

## The client asks not to read whole tables

2026-12-26, on the mini PC, with the compiler. The SQL of the consumer needs `enable_seqscan` off in its session, as in Python and Go, and the client in Rattle could not do it. Now it asks for it in the first message, if the program wants it. [Decision 55](../adr/0055-the-client-asks-not-to-read-whole-tables.md) has the options and what is proved.

**The bytes are the ones of libpq,** which has its own way to ask, captured with a real PostgreSQL 19. With nothing asked, the message is the one of before.

**In a real PostgreSQL 19,** `current_setting('enable_seqscan')` gives `off` in the session that asked, also after a transaction, and `on` in the others. The user of that session owns no table.

**Broken on purpose.** 13 changes, each one in a copy, and a copy with no change, which passed everything:

| Where the mistake was | How many | The proof refused | Only the tests saw |
|---|---|---|---|
| Only in the program | 7 | 7 | 0 |
| In the specification too | 6 | 0 | 6 |

| The same mistake in both | The bytes of libpq | The real PostgreSQL |
|---|---|---|
| The option when nobody asks, and none when somebody does | Seen | Seen |
| `on` in the place of `off` | Seen | Seen |
| The name of the setting with a wrong letter | Seen | Seen: `42704`, and no connection |
| The option after the name of the program | Seen | Not seen: the order changes nothing there |
| The client never asks | Not seen | Seen |
| The client asks the opposite of what the program wants | Not seen | Seen |

The last two are mistakes of the client, and the bytes of libpq only test the message. So each of the two tests sees something that the other does not.

**One goal stayed open at first,** after the `if` that adds the option. A small function of its own closed it, with no change in the specification.

## A part that ran out of time in the tests in Go

2026-12-26, in a container in the cloud with 4 cores. The CI of `main` failed after the merge of pull request 81, which changes nothing in `go/`. It was `TestLargePart`, with `timeout: context deadline exceeded`: a part did not end in the 8 seconds of the program.

**The probable cause** is the number of tests at the same time. The planning session measured a part of 1,000 records: 0.3 s with the test alone, and up to 2.5 s with all of them, in more than 40 containers. The CI takes almost three times longer, and that was the slowest run of six. The failure was not seen again, neither there nor here, so the cause is not confirmed.

**The correction is in the tests, and the program keeps its 8 seconds.** The tests that are not about the limit now have one of a minute, and one test keeps the 8 of the program. No test is tried again by itself.

**The same dependence was in more places,** all in the tests:

- Some limits of 1 to 3 seconds, which are there to be reached, also had to be enough for what comes before the wait. They now have 5.
- The reader of Kafka counted 1 second with nothing in tests that are not about that. A slow answer would look like a mute library.
- The test of the frozen Kafka compared the time of the closing with a fixed number. A version that compared two closings side by side failed twice in the full runs, also after the first explanation was corrected. By its code, the library only takes that second if it has a reading session open with Kafka, and why it sometimes had none is not known. The test no longer depends on that: it has a library that never ends to close, and no Kafka.

**Two checks had become too loose,** and the planning session found it by breaking the program on purpose. With 20 s for the library to close, the test still passed, since it waited up to 90 s. With a stop 15 s late after a signal, another one passed, since it accepted 30 s. Both now accept 5 s, which fits in the 10 of `docker stop`, and the half second of the library is checked too. With the same two breaks, the tests now fail.

**What was left as it is:** the tests of the whole program use the 8 seconds, since the program itself tries again a part that runs out of time. They only fail if no part fits in it.

**Fewer containers are also faster.** The whole run in Go, with each number of tests at once in each package:

| `-parallel` | Containers at once, at most | Total time of each run |
|---|---|---|
| 16, as it was | 40 | 132 and 122 s |
| 8 | 34 | 121 and 126 s |
| 6 | 28 | 117 s |
| 4 | 20 | 109, 109 and 119 s |
| 3 | 16 | 115 and 111 s |
| 2 | 12 | 103, 113 and 104 s |
| 1 | 6 | 157 s |

It is now 2. With 16, the slowest part of `TestLargePart` took 2.1 and 2.0 s, in two runs. With 2, it took 0.4 and 0.3 s. In the CI, the 10 runs that passed with 16 took from 2 min 13 s to 3 min 45 s, 2 min 52 s on average. The first 6 with 2 took from 2 min 9 s to 3 min 20 s, 2 min 38 s on average. The machine of the CI varies a lot, and these are too few to say that it got faster there.

**Time:** about 50 minutes, most of them for the measurements.

## The SQL of the consumer in Rattle

2026-12-26, on the mini PC, with the compiler. `rattle/consumer` turns the records of a part into the commands of its transaction, with no IO. The maintainer approved the specification before any code. The assistant wrote the SQL from the decisions and from the data model, and read neither the one of Python nor the one of Go. [Decision 56](../adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.md) has what is proved and what is not.

**The tables,** with a real PostgreSQL 19 and the proved program, in 18 seconds: 36 of 36 cases. The shared records leave the right rows in parts of 1, 7 and 1,000, and 150 random histories of the IDs, with 12 messages each, agree with a model that has no SQL.

**Rows read for each event,** over 1,000 events. The program keeps its connection, so its plans are the ones of the first commands:

| The table | Rows read |
|---|---|
| Empty when the plans were made | 4.6 |
| Small, and analyzed | 4.7 |
| Empty, and then 20,000 earthquakes came from another connection | 4.6 |
| Small, analyzed, and then the same 20,000 | 4.7 |

**In two of the first runs, one of the first two tables gave 6.2 or 6.5,** and the mistake was in the script. PostgreSQL publishes what each connection read with some delay, and the script had read whole tables, to check them, in the same connection that counted. Its rows then looked like rows of the program. With the script as it was, 3 of 3 runs gave 6.1 or 6.2. With `pg_stat_force_next_flush()` before each count, 3 of 3 gave 4.6, and the difference was exactly the 1,636 rows that the script had read. The script now does it.

**Broken on purpose.** 35 changes, each one in a copy, and a copy with no change, which passed everything:

| Where the mistake was | How many | The proof refused | Only the tables saw | Nobody saw |
|---|---|---|---|---|
| Only in the program | 13 | 13 | 0 | 0 |
| Only in the SQL | 17 | 0 | 17 | 0 |
| In the specification too | 5 | 1 | 4 | 0 |

- **`occurred_at` and `updated_at` swapped** in the program: the proof refused. Swapped in the SQL, or in the specification too: the tables saw.
- **An old version that takes the place of a new one,** and **the offset with no `WHERE`:** the tables saw both.
- **The offset before the events,** in the specification too: the lemma that says that it is the last command refused. The tables alone could not see it, since all is one transaction. The number of the command that failed shows it.
- **Two mistakes that leave the right tables** were seen only by the count of the rows: a `join` in the place of an array, and a search that no index serves. Each one read more than 260 rows for each event.
- **The order of the IDs with no `COLLATE "C"`** was seen by nobody at first, since our database already has that order. The 150 histories now run in a database made with the order of English, where `a` comes before `B`, and they see it.

**One of the 13 was wrong at first:** the build failed because the copy had lost a loop that its invariant names, and not because of the specification. It was made again.

**The order of the records came after a review.** The text of `rows` said that the records come in order, but its contract did not ask for it, so a caller could have moved the offset back with no complaint. Now the contract asks for it. Nothing changed in what `rows` does. Two places had to change: a test in Rattle, and a case of `scripts/check_sql.py` that sent an offset before the one of the database.

10 more changes broken on purpose, all refused by the proof, and two right copies, which passed:

| Where the mistake was | The first offset is not before the one of the database | The offsets grow | None comes twice |
|---|---|---|---|
| In the specification, which stops asking | Refused | Refused | Refused |
| In the test program, which stops checking | Refused | Refused | Refused |
| In a caller with the wrong records | Refused | Refused | Refused |

The tenth is the test program with no check at all. A specification that accepts the same offset twice would have passed at first. A new lemma, that every record is after all the ones before it, is what refuses it.

## The settings, with the same rules in the three consumers

2026-12-26, in a container in the cloud with 4 cores and 15 GiB. The page of the consumer said which variables there are, and not what each one accepts. So the consumers in Python and Go, each written from the texts, had filled the gap in two ways:

| The value | Python | Go, before |
|---|---|---|
| `TREMOR_TOPIC` with only `.` or `..`, which Kafka refuses | Refused | Accepted |
| A port such as `000009092` | Refused | Accepted, as 9092 |
| The sentences of a missing password, a wrong one and a wrong topic | Its own | Its own |

**The rules and the exact sentences** are now in [the page of the consumer](../consumer.md#settings), in the place of `VARIABLE WHY`. The sentences are those of the one in Python. `testdata/settings-v1.json` has good and wrong values of each variable, and what has to come out. The tests of both programs try all of them, and a test compares its sentences with the page in the three languages. The consumer in Rattle has no settings yet, and will read the same file.

**In the producer,** an empty `TREMOR_KAFKA_PORT` gave the address `localhost:`, with no port. Now it counts as missing, as the page says.

**The page also says two things that both programs already did:** a problem with Kafka goes out once for each kind of error in an outage, and again every 30 seconds; and `trying again` is also for a PostgreSQL that is not there at the start.

**Broken on purpose:** each limit, character, default value, sentence and the order of the checks, one at a time, 46 times in Python and 42 in Go. The tests saw all of them.

## The consumer in Go checks the order of the records

2026-12-26, in a container in the cloud with 4 cores. The one in Python already checked each record, and the one in Rattle proves it. The one in Go believed the library. Now it stops if an offset goes back, and saves nothing of that delivery ([decision 53](../adr/0053-how-go-reads-kafka.md)).

**What it does not see:** by its code, `franz-go` leaves out by itself a record with an offset below the one that it expects. An offset repeated inside a batch never gets to our check. The check is for a library that hands over again what it already gave, which was never seen.

**Tested:** an offset that repeats and one that goes back, in one delivery and from one to the next, also in marks of real transactions, and gaps that pass.

**Broken on purpose,** in three ways: with no check, with one that accepts the same offset twice, and with one that refuses gaps. The tests saw all of them.

**No false alarm in outages.** Each of three real brokers was killed twice and stopped twice, with 8 readers and records arriving until the moment of the outage. In the 12 outages, every reader got every record, in order: about 80,000 in each broker. This ran once.

**Time:** about 25 minutes.

## The decisions of the program in Rattle

2026-12-26, on the mini PC, with the compiler. The program of the consumer comes in five pull requests, and this is the first one: what to do next, with no IO. [Decision 57](../adr/0057-the-database-and-the-client-have-two-offsets.md) has the rules and what is proved.

**First, a draft that did not go to `main`.** The function that saves has to hold a connection to PostgreSQL between two calls, and Kafka's client only lends the program to it. A connection has to be closed exactly once, and the compiler refuses a program that forgets one. Nobody had tried the two together here. It fits: the function takes the connection out, uses it, and puts back what is left. The proof says that the place is empty at that moment, so no connection is lost there. A contract with the system calls says that a turn uses the connection that it has, or opens a new one only if it has none.

- **Broken on purpose:** 8 changes, all refused. The compiler refused 4: the last connection forgotten, closed twice, never taken out, and a new one opened over the old one. The proof refused the other 4.
- **With a real Kafka and a real PostgreSQL:** two runs, each one with the connection cut 3 times and PostgreSQL killed once. `strace` saw 11 connections opened, also the ones that were refused, each one closed once, and no `close` of something that was already closed.

**The decisions,** broken on purpose: 17 changes, each one in a copy, and a copy with no change, which passed.

| Where the mistake was | How many | The proof refused | Only the tests saw | Nobody saw |
|---|---|---|---|---|
| Only in the program | 11 | 11 | 0 | 0 |
| In the specification too | 6 | 3 | 3 | 0 |

- **The proof refused,** also with the specification changed: a part called saved with an offset beyond its end, one more record counted as saved, and the next offset told to the client with records left.
- **Only the tests saw,** with the specification changed: a refusal of another log that is ignored, a last record compared without its key, and a part thrown away because of an unknown version after it.

**Four of the refusals did not count at first.** The change had only taken away a name that the proof used, so the build failed for the wrong reason. They were made again, with the proof adapted. Three were still refused, or shown to be impossible. The fourth, the part that is thrown away, passed the proof, and the tests saw it.

## The settings and the sentences of the consumer in Rattle

2026-12-26, on the mini PC, with the compiler. The second part of the program, still with no IO: what it reads from the environment, and what it writes in the log. The rules and the words are the ones of [the page of the consumer](../consumer.md).

- **The settings are proved.** What is taken is always good, whatever the environment has: a password with something in it and only printable ASCII, a topic from 1 to 249 characters that it may have, and ports from 1 to 65535. If more than one is wrong, the first one of the page gives the error, and the error never has the value.
- **The numbers of the log are proved** to be the ones that they should be, in decimal digits. Rattle's library already says what those are.
- **The words are tested, and not proved.** A script takes each sentence from the page and writes a test for it, as it does with the 66 cases of `settings-v1.json`. If somebody changes the page, or adds a sentence, a test in Python fails until the one in Rattle follows it.
- **Of an error of PostgreSQL, only the code goes out,** if it is 5 capital letters or digits. If not, the log says `connection` in its place. That check is proved. That nothing else of the server goes out is tested, with an error whose text has a password.

Broken on purpose: 28 changes, each one in a copy, and a copy with no change, which passed.

| Where the mistake was | How many | The proof refused | Only the tests saw | Nobody saw |
|---|---|---|---|---|
| In the program, where it is proved | 13 | 13 | 0 | 0 |
| In the words, which are not proved | 9 | 0 | 9 | 0 |
| In the specification too | 6 | 3 | 3 | 0 |

- **The proof refused,** also with the specification changed: port 0, a topic of 250 characters, and a password that is not ASCII. The lemma that says what good settings are has these limits.
- **Only the tests saw,** with the specification changed: a topic called `..`, a port of 6 digits, and a code with small letters. No lemma states these rules, which come from the page.

**A test that failed once, and not because of this.** In one of the complete runs of Python, `test_the_rule_of_the_ids_uses_the_index` failed, and then it passed in all the others. It asks PostgreSQL how it would run the SQL of the consumer in Python on an empty table. If the automatic cleaning of PostgreSQL, called `autovacuum`, goes over the empty table first, the plan changes to another index. The planning session found the cause, and made it happen again with the real cleaning. The SQL of the consumers in Go and Rattle does not have this. The test did not change here.

## The rule of the IDs in Python, corrected again

2026-12-26, in a container in the cloud with 4 cores and 15 GiB. The planning session measured the command of the IDs in the consumer in Python, and it could still read a whole index for each event. The maintainer decided that the three consumers use the one of Rattle, in [decision 58](../adr/0058-one-command-for-the-rule-of-the-ids.md).

**The cause is the moment of the plan.** PostgreSQL keeps the plan of a command that repeats, and makes it with what it knows of the table at that moment. With almost no rows, two indexes seem to cost the same, and it took the wrong one: all of `earthquakes_pkey`, to look for who points to an ID. The rows read in 1,000 events, with nothing cleaning the table in the meantime:

| The table when the session starts | The command of before | The one of Rattle |
|---|---|---|
| New | 3,297 | 3,297 |
| Empty, after `VACUUM` or `ANALYZE` | 3,297 | 3,297 |
| 1 row, after `ANALYZE` | 554,198 | 3,297 |
| 2, 3 or 5 rows, after `ANALYZE` | 3,297 | 3,297 |
| 1, 2, 3 or 5 rows, after `VACUUM` | From 554,198 to 558,198 | 3,297 |

**The test of the first correction did not see it.** It started with 5 rows after `ANALYZE`, which is one of the good cases. Now it has three starts, and the small one has 1 row. With the command of before, it reads 2,109,497 rows in 2,000 events, and fails.

**An empty table does no harm,** since the plan that stays is made after some executions, when there are rows already.

**A test that failed sometimes** has the same cause. `test_the_rule_of_the_ids_uses_the_index` asks for a plan with an empty table, and the automatic cleaning of PostgreSQL could go through it before. After a `VACUUM` made on purpose, it fails each time with the command of before. Now it runs in the three starts, and passes in all.

**Broken on purpose:** the session with no `enable_seqscan` off, the joins of the first version, and two small changes in the text of the command. The tests saw each one.

**The result did not change:** the 150 random histories of the IDs, the tables of the shared examples, and `compare_consumers.py` with Python and Go, which came out equal.

## The check of the waits failed again

2026-12-26, in a container in the cloud with 4 cores and 15 GiB. `test_the_right_client_passes` failed twice more in the CI, in changes that do not touch it. It is the mistake of [the first time](#a-test-that-failed-once-in-main): the line of the client is read late, so its wait looks shorter.

| Where | The wait | What the check saw | How late, if this is the cause |
|---|---|---|---|
| `main`, after pull request 71 | 100 ms | 41 ms | 59 ms |
| `main`, after pull request 90 | 100 ms | 0 ms | 100 ms |
| Pull request 91 | 200 ms | 96 ms | 104 ms |
| Pull request 91 | 1,500 ms | 1,399 ms | 101 ms |

**A larger limit was not the answer.** The first correction accepted 90 ms less than the wait, and the delay had no reason to stay below that. It could not go further either: with 100 ms, a client that does not wait at all would pass. The planning session made the error again by reading the lines 120 ms late, and so did this one.

**The least time now counts from something that is always before the wait,** and not from the line. So a late line only makes the time longer:

- **Before a new connection,** from the last thing that the fake broker did in the one that was lost.
- **When the function asks to try again,** from the Fetch that brought the records. There may be many waits before the next Fetch, so they add up.

The most time still counts from the line. The limit of 50 or 90 ms is gone. What is left is 1 ms for each wait: the clock of the client in Rattle has only whole milliseconds, so a right wait of 100 ms may take 99.1.

**With the lines read 120 ms late on purpose,** in a test, the right client passes, and it failed with the counting of before. These were refused: a client that does not wait, and one that waits half of the time.

**One more case had the same cause,** and the planning session found it: `SIGTERM in the wait of a new try`. It sent the signal when it read the first `retry`, whose wait has only 100 ms. With the line late, the wait was over, and the right client was refused in 10 of 10 runs. Now the signal goes in the fifth wait, of 1.6 seconds, and the case is in the test of the late lines.

**All the 26 cases that run in the CI** were then tried by hand with every line late, 3 times each. With 120 ms, the right client passed in all. With 200 ms, it passed in 25: `SIGTERM in the function, which saved all` was refused once in 3, and 16 times in 20 more runs. With 150 ms, it passed in all of 20. With 400 ms, it passed in 23. The other three send the signal in a moment that is then over: `nobody listens`, `SIGTERM in the function, which saved all`, and `SIGTERM in the wait of the function, with records in memory`. They stay as they are, since the longest delay in the CI was 104 ms.

**On a busy machine,** with 8 programs that never stop on 4 cores: the right client passed in all of 75 runs, the one that does not wait was refused in all of 50, and the one that waits half of what the function asked, in all of 12.

**Where the delay comes from, here.** With nothing forced, the reading was up to 91 ms late with an idle machine, and up to 109 with a busy one. While Python makes a process, nothing else runs in it, not even who reads the lines, and this test makes about 80 in a few seconds. Most of the largest delays were inside one of those moments, and on the busy machine the three longest ones took 100 ms each. Another idea, the turn of each thread, was tried and did not change the delay.

**What is not known:** nobody saw the delay in the CI itself, so this is only the likely cause there. Nor is it known why it stays so close to 100 ms.

**Not tried yet:** the client in Rattle with the new counting. Only the machine with the compiler can do it.

## The consumer in Go uses the SQL of the one in Rattle

2026-12-26, in a container in the cloud with 4 cores. The maintainer decided that the three consumers use the same text for the rule of the IDs, by [decision 58](../adr/0058-one-command-for-the-rule-of-the-ids.md), so that Phase 7 compares the programs. For this, the assistant read that text in the code in Rattle. It also saw the other commands of the same file, and used nothing of them.

**The text in Go had no defect.** The planning session measured both with 200,000 rows and the same client: the median of 1,000 events was 427 ms with the one in Go, and 317 ms with the one in Rattle.

**`pgx` takes the text as it is,** with no type added. A test reads the file in Rattle and compares both. The shared tables, the 150 random histories and `compare_consumers.py`, with Python and Go, came out the same as before.

**The rows that are read** are now counted from four starts: a new table, an empty one after `VACUUM`, and small ones after `ANALYZE`, with 1 and with 6 rows. The test checks how many rows PostgreSQL thinks that there are, and turns its own cleaning off for that table. From the four, 2,000 events read 9,000 rows by the key and none in any other way.

**Each small table sees a defect that the other does not.** The first version had only the one with 6 rows. The planning session saw that the text that the consumer in Python had passes from there, and is only seen from 1 row. With 1 in the place of 6, the condition `IS NOT NULL`, which the text in Go once had, was no longer seen. So both stay.

**A signal has 10 seconds,** the limit of `docker stop`, in the tests of the whole program. They waited up to 90 s, so a program that is slow to leave would pass.

**Broken on purpose,** in five ways, and the tests saw all of them:

| What was changed | What saw it |
|---|---|
| `AND superseded_by IS NOT NULL` in the rule | The comparison with Rattle, and 1,005,000 rows by the pointers, only from 6 rows |
| The text that the consumer in Python had | The comparison with Rattle, and 2,754,177 rows by the key, only from 1 row |
| `enable_seqscan` on | More than 8,000,000 rows with no index, in three of the four starts |
| The oldest version wins | The comparison with Rattle, the histories and the shared tables |
| 15 s to leave after a signal | The test of the signal |

**Time:** about 20 minutes.

## Two cases after "not known", in the consumer in Go

2026-12-26, in a container in the cloud with 4 cores. [Decision 42](../adr/0042-after-not-known-read-the-offset.md) did not speak of one case. Nothing was ever saved, a `COMMIT` ended with "not known", and the database then has exactly the first offset of the part. The consumers in Go and Rattle went on from there, and the one in Python stopped. The maintainer decided that the three go on. The text of the decision changes with the consumer in Python, in another pull request.

**The code in Go does not change:** it already did this, but no test showed it. The new one uses a real PostgreSQL. It loses the first `COMMIT` of a program, and another program saves records in the meantime. The part has the offsets 2 and 3:

| The offset that it then finds | What the test asks for |
|---|---|
| 1, before the part | It stops |
| 2, the first of the part | The whole part is saved, and told once |
| 5, after the end | It stops |

**Broken on purpose,** in three ways, with all the tests of the package:

| What was changed | What saw it |
|---|---|
| The first offset also stops (`<=` in the place of `<`) | Only the new test |
| An offset before the part does not stop | The new test and two others |
| An offset after the end does not stop | The new test: the program panics |

**The second case** is the same offset with another `last_record_time_ms`, when something was already saved. The code only looks at the offset, and tries again. The maintainer decided that this stays, and that the consumer in Python does the same. A new test changes that time in the database after the lost `COMMIT`: the part is saved, and told once. A copy of the code that also compared the time stopped there, and only this test of the package saw it.

## The offset after "not known", the same in the three consumers

2026-12-26, in a container in the cloud with 4 cores and 15 GiB. A point of the general review, made earlier. The one in Python did not do the same as the other two in two cases of [decision 42](../adr/0042-after-not-known-read-the-offset.md).

**The first offset:** nothing was ever saved, the first part ends in "not known", and when the consumer reads again, the database has exactly the offset of the first record of that part. The one in Python stopped. The ones in Go and Rattle go on from there. The sentence of the one in Python contradicted itself: `the offset is 5, and not from 5 to 8`.

**The maintainer decided that the three go on.** Nothing of the part is saved at that moment, so nothing is lost or repeated. The decision now says it, and nothing else in it changed: an offset before the first record, or beyond the part, still stops the consumer.

**The same offset, with another last record.** Something was already saved, a try fails, and the database has the same offset, and not the same last record. The one in Python also stopped here, with a sentence of the same kind: `the offset is 10, and not from 10 to 20`. It compared the whole row, and decision 42 decides only by the offset. Now it does the same, and goes on.

**What this costs:** the one in Python no longer notices that change while it runs. [Decision 41](../adr/0041-the-consumer-recognizes-the-log.md) already says that the last record is only compared when the program starts.

**With a real PostgreSQL,** in a new test the first try fails, and then the offset is put there. The whole part is saved, once. With the code of before, it stops. Another test has a refusal of another log in the same place: the consumer tries once more and stops, and not without end. A third one changes the last record: the part is saved, once, and the last record is then the one of the part.

**Broken on purpose:** 8 changes, such as the two rules of before, accepting the offset before the first one, or one beyond the part. The tests saw all of them.

**Not here:** the ones in Go and Rattle get a test of the first case in their own sessions.

## The consumer in Rattle talks to PostgreSQL

2026-12-26, on the mini PC, with the compiler. The third part of the program: it reads where the last part ended, and tries once to save a part. [Decision 59](../adr/0059-the-eight-seconds-are-of-the-whole-try.md) has the rules and what is proved. The two clients did not change.

**The contract says which calls are made, and in which order.** A part is only called saved after an answer of PostgreSQL, to `COMMIT` or to the question of the offset. With no connection, nothing is saved before that question.

**A new script, `check_try.py`,** has 70 cases in 26 seconds, in eight real servers of PostgreSQL, four at a time. Between the program and PostgreSQL there is a proxy, a program of ours that passes the bytes on. It loses or cuts a `COMMIT`, keeps its answer, cuts the connection after a number of bytes, or lets everything come late. Inside PostgreSQL, locks make it wait in the question, in a command or in `COMMIT`.

| What was done | What was seen |
|---|---|
| The connection cut at 77 points, each one after a `COMMIT` with no answer | Every part saved, once |
| A `COMMIT` that waits for more than 8 seconds, and a next try with one record more | The first `COMMIT` ends in the middle of the new part, which goes on from there |
| The login, the question and a command, all slow | 8 seconds in all, and not for each one |
| SIGTERM in the login and in the question | It leaves in less than 1 second |
| SIGTERM in a transaction | The transaction ends, and is saved |
| SIGTERM right after a `COMMIT` with no answer | It leaves in less than 9 seconds |

**An offset that is already the one of the first record,** with no offset before the part, means that 0 records are saved. That is proved, and tested here: nothing is called saved, and the whole part goes on from that offset.

Broken on purpose: 32 changes, each one in a copy, and a copy with no change, which passed.

| Where the mistake was | How many | The proof refused | Only the tests saw | Nobody saw |
|---|---|---|---|---|
| In the program, where it is proved | 19 | 19 | 0 | 0 |
| In what the specification leaves out | 4 | 0 | 4 | 0 |
| In the specification too | 9 | 4 | 5 | 0 |

- **The specification leaves out** which column is which, the `WHERE` of the question, the name of the user, and the list of commands that the connection prepares.
- **The proof refused,** also with the specification changed: a part called saved after a `COMMIT` with no answer, or with 0 of its records saved, a decision with the offset that the program remembers and not the one that it read, and a row with two offsets that do not follow.
- **Only the tests saw,** with the specification changed: 8 seconds for each step, a limit of 9.5 seconds, a time limit that stops the consumer, 0 rows that stop it, and a refusal of another log that is forgotten.

**One of the 4 passed all the tests at first:** a question that reads the offset of any topic. The table of the tests only had rows of one. Now it also has a row of another topic, and one of another partition.

**The proved client passes the new check of the waits.** After that [change](#the-check-of-the-waits-failed-again), `check_run.py` ran once here with the client in Rattle, with nothing else running: 45 of 45 cases, in 67 seconds. No wait was refused, with a margin of 1 ms for each one.

## The database refuses two offsets that do not follow

2026-12-26, in a container in the cloud with 4 cores and 15 GiB. The general review found that Python and Go could leave out records in silence, if a row of `consumer_offsets` had a gap between its two offsets. The one in Rattle stops. [Decision 60](../adr/0060-the-two-offsets-follow-each-other.md) has the case, and the table now refuses such a row, with the migration 0005.

**A wrong row that is already there** makes the migration fail. A test goes back to the migration 0004, writes the row and runs it: it fails, and the row and the version stay as they were.

**Many tests made that row with no need.** They changed only `next_offset`, to look at another defect. They now change both offsets, and each one was tried against the mistake that it exists for:

| The test | What was broken | Seen |
|---|---|---|
| Python, somebody else moves the offset | Any offset is accepted after a failure | Yes |
| Python, a refusal of another log | The refusal is forgotten | Yes |
| Python, another last record | The one of before stays | Yes |
| Go, the sentence after an offset inside the part | The sentence has the offset inside it | Yes |
| Go, somebody else moves the offset | An offset before the part is accepted | Yes |

`scripts/check_try.py` needs the row, to see that the program in Rattle stops. It takes the rule away in the database of that group only.

**Broken on purpose:** without the migration, 11 tests fail. Three other rules, `>`, `>=` and one that does not look at the rows that are there, were seen too. The first try of the break without the migration did not count: the preparation of the tests failed, and not a test.

**The whole tests of the program in Python** ran with the rule, which the review had not finished: 93 of 93. `compare_consumers.py` with Python and Go came out equal.

**Not tried yet:** `check_try.py` with the proved program. Only the machine with the compiler can do it.

## The producer checks its settings

The producer took any topic and any port. A wrong one appeared only later, as an error of the Kafka library, after the feeds had been read. The port 70000 even became the port 4464, with no warning. Now `produce` and `show-messages` check both first, with the rules, the order and the sentences of the consumer.

- **One place:** `tremor_producer/settings.py` has the rules, and the consumer in Python uses them too.
- **The topic was read when the module was imported.** Now the program reads it when it starts, and gives it to what publishes.
- **The exit code:** 0 without `--once`, as the consumers do, so that Docker does not start it again. With `--once`, and in `show-messages`, 1.
- **The password and the port of PostgreSQL** are not of the producer. A case of `testdata/settings-v1.json` where only one of them is wrong is good for it.

The tests try 65 of the 66 cases of that file in the producer. In the other one everything is wrong, and the sentence is that of the password. The tests see that with a wrong value, no feed is read, and no Kafka client is made. The real commands also ran with wrong values: one line, with no trace of the calls and without the value.

**Broken on purpose:** 24 times, in the rules, in their order, in the sentence, in the exit codes and in what comes first. The tests saw them all.

**The review found one that they did not see.** With `earthquakes` fixed in what publishes, or in what `show-messages` reads, the tests passed: they saw only the name that was given. Now a test uses a real Kafka with a topic of another name. `produce --once` publishes there, `show-messages` reads from there, and `earthquakes` stays empty. With each of the two broken, it fails.

## The server of the site check stays alive after an error

On a machine where the browser did not open, `test_a_full_pipe_waits_for_nobody`, which has nothing to do with the site, failed together with the five browser tests. Alone it passed.

**The cause:** `serve`, in `scripts/check_site.py`, only stopped its server if nothing broke. After an error, its thread went on watching the number of a socket that was closed. Linux gives that number to the next file that is opened. When it was the pipe of the other test, the thread kept it open, and writing with no reader worked.

It depends on the number, so it happens only sometimes. With the number forced, writing worked 3 times in 3, and never with the server stopped. Now it stops in every case, with a `finally`, and a test sees that no thread stays. **Broken on purpose:** without the `finally`, that test fails.

## The program of the consumer in Rattle

2026-12-26, on the mini PC, with the compiler. The fourth part joins the pieces: the settings, the first reading, the parts of each delivery, the log and the signals. [Decision 61](../adr/0061-what-the-program-carries-to-the-next-part.md) has the rules and what is proved. What was approved before did not change.

**The proof joins the ends** that [decision 57](../adr/0057-the-database-and-the-client-have-two-offsets.md) left open. The offset that decides is the one that was read, and the client of Kafka hears what `saved_up_to` gives, and nothing else.

**A test found a mistake that the proof had accepted.** Between two parts, the program looked for a signal with a wait that had already ended, and that wait returned before it asked Linux. So a SIGTERM was only seen after the whole delivery, or in the next wait. The contract said nothing of it. Now the program asks Linux directly, and the contract says that there is no other part without that question.

**The review found a hole of the same kind.** The client calls `save` once for each delivery, and the contract of `save` says nothing of our connection and our offset. So the proof followed the offset inside a delivery, but not from one delivery to the next. Three programs broken there passed the proof and all the tests: one that forgets the offset between two deliveries, one that forgets it when it writes the log, and one that starts with the wrong one. Now the work is in functions of ours, whose contracts have both, and the proof refuses the three. The new contract also says which record is taken as already saved, which only the tests saw before.

**A new script, `check_consumer.py`,** starts the program with a Kafka and seven servers of PostgreSQL of its own: 44 cases, in about 40 seconds.

| What was done | What was seen |
|---|---|
| A delivery with only the record that is known | Nothing is written, and the next record is saved |
| The known record and a new one together | Only the new one is saved |
| Another record in the place of the last one | It stops, and nothing is written |
| An unknown version in the first record of all | It stops, and nothing is written |
| SIGTERM while the offset is read, and right before that | It leaves in less than 10 seconds, and does not say that it will try again |
| SIGTERM in the first part of 1,500 records | That part ends with 1,000 records, and the rest is for the next program |
| The connection lost, at the start and at each `COMMIT` | Each wait of the log is the time until the next connection, with a margin of 0.5 s |

**From SIGTERM to the end,** in 10 rounds of the cases, 90 exits in all, with five groups at a time and nothing else running:

| When SIGTERM came | Exits | The longest |
|---|---|---|
| Right after a `COMMIT` with no answer, before the offset is read | 10 | 8.006 s |
| In a part that waits for a lock, which the test lets go after 0.3 s | 10 | 0.614 s |
| While the offset is read | 10 | 0.001 s |
| In any other wait, also with no Kafka | 60 | 0.001 s |

The first one is the limit of 8 seconds of the try, and `docker stop` waits for 10.

**The three consumers leave the same,** in `compare_consumers.py`, with the examples and real earthquakes, and with an unknown version.

**The rule of [decision 60](../adr/0060-the-two-offsets-follow-each-other.md)** was missing one check, which only this machine can do: `check_try.py` with the proved program. It ran with the migration 0005: 70 of 70 cases, in 26 seconds.

Broken on purpose: 38 changes, each one in a copy, and a copy with no change, which passed. After the contract changed, all of them ran again.

| Where the mistake was | How many | The proof refused | Only the tests saw | Nobody saw |
|---|---|---|---|---|
| In the path of the offset, in the record that is known, and in the question about the signals | 24 | 24 | 0 | 0 |
| In what the specification leaves out | 11 | 0 | 11 | 0 |
| In the three lines that the contracts cannot reach | 3 | 0 | 3 | 0 |

- **The proof refused,** for example: the offset of before kept after a part that was saved, all the delivery told as saved, "not known" taken as saved, and a question about the signals that asks for another thing.
- **The specification leaves out** the lines of the log, the waits at the start and the end of the program. A specification of that would repeat the code.
- **One of the 24 passed all the tests at first,** and the proof too, before the new contract: the whole first delivery taken as known, which loses its new records. The case with the known record and a new one together exists because of it.
- **Three lines are out of reach of the contracts:** where `save` and `report` call our functions, and where the program passes on what it read at the start. At first, nobody saw a program that forgets the offset there. It loses nothing: the command of the offset changes 0 rows, the transaction is undone, and the program opens another connection, reads the offset and saves the part, with the same log. So a new test counts the connections: with no failure, there is only one, for all. It sees the mistake in each of the three lines.
- **Two of the 11** are only seen by the tests of the package: the count of a part that was saved to the middle. That case with real servers is for the next part.
- **Two others do not count.** They also changed the specification, and the proof stopped only because its steps did not fit. The one without the question about the signals is the mistake above, which the proof had really accepted.

**`test_check_kafka.py` failed once,** when `check_consumer.py` ran beside it. At its end, it asked Docker for any container with `tremor-check-kafka` in its name, to see that nothing was left behind, and it found the Kafka of the other check. The two take the name from the same function. Now it only looks for the number of its own process, which is in the name. In the CI, the new test would have made it fail in the same way.

**In the CI,** which does not have the compiler, the consumer in Python takes the place of the one in Rattle in three of the seven groups. A wrong program goes through all of them, and each one sees it.

## Failures and speed, with the program in Rattle

2026-12-27, on the mini PC. This is the last part of the program. No code in `rattle/` changed, and no specification.

**A new script, `check_outages.py`,** kills the real program, a real Kafka and a real PostgreSQL. It has six groups, each one with servers of its own, and all run at the same time: 107 cases, in about a minute. In each group, all the columns of all the tables are compared with a model, also the refused records and the offset.

| Group | What happens | What was seen |
|---|---|---|
| The program dies | `SIGKILL`, 20 times, in a load of 40,000 records with a third refused | 10 deaths with rows written and no `COMMIT`, by what PostgreSQL says of each transaction, and 10 after the offset moved. 11 came after a record with no time, and the next program recognized it. 25,000 records were left after the last death |
| A `COMMIT` that ends late | The program dies while its `COMMIT` waits, and more records come | The next program finds 600 of its 1,000 records already saved, and goes on from there |
| PostgreSQL goes away | `docker stop` and `docker kill`, in a transaction with rows written | The same process saves the rest, and what came after. 2 lines of log for each outage |
| PostgreSQL freezes | `docker pause`, for longer than two tries of 8 seconds | The same, with 2 lines |
| Kafka goes away | `docker stop` and `docker kill`, with more to read | The same, with 3 lines |
| Kafka freezes | `docker pause`, until the request runs out of time | The same, with 1 line |

**SIGTERM in an outage** always ended with the code 0. The slowest was with PostgreSQL frozen in the middle of a transaction: from 7.8 to 7.9 seconds in 5 exits, one in each run, since the transaction has its 8 seconds to end. The limit is the 10 seconds of `docker stop`. In the other 29 exits, at most 0.3 seconds.

**The log of an outage,** with `docker kill` in Kafka:

```text
2026-12-27T13:41:12.882Z INFO batch saved: 1000 records, next offset 25600, 256 ms
2026-12-27T13:41:13.135Z INFO batch saved: 1000 records, next offset 26600, 251 ms
2026-12-27T13:41:13.135Z WARNING Kafka: request 1 broke: the other side closed the connection
2026-12-27T13:41:13.235Z WARNING Kafka: it did not connect: error 111 of Linux
2026-12-27T13:41:13.436Z WARNING Kafka: request 18 broke: error 104 of Linux
2026-12-27T13:41:29.838Z INFO batch saved: 1000 records, next offset 27600, 369 ms
```

And with `docker stop` in PostgreSQL:

```text
2026-12-27T13:40:55.941Z INFO batch saved: 1000 records, next offset 1000, 331 ms
2026-12-27T13:40:56.193Z WARNING trying again in 1 s: PostgreSQL 57P01: it was told to stop
2026-12-27T13:40:57.194Z WARNING trying again in 2 s: PostgreSQL connection: error 111 of Linux
2026-12-27T13:40:59.615Z INFO batch saved: 1000 records, next offset 2000, 416 ms
```

The client waits at most about 5 seconds between two tries, so at least 11 of the 16 seconds of the first one are Kafka starting again after a sudden death.

**The late `COMMIT`** is the case that [decision 42](../adr/0042-after-not-known-read-the-offset.md) had only from reading the rules. The lines are the ones that the [page of the consumer](../consumer.md) promises: a line for each refused record of the whole part, and one `batch saved` with 1,000, also for the 600 that the first program had saved.

**The `WHERE` of the offset, taken away on purpose:** in this case, neither the tables nor the log showed it, with refused records or with none. The new program waits for the rows of the old one, writes the same events, which changes nothing, and says the same. The only sign was the number of connections: with the `WHERE` there is a second one, to read the offset again. So the case counts them. The `WHERE` is for something else: somebody who moves the offset. With no `WHERE`, `check_try.py` saw 4 wrong cases of its 70: the program wrote its own offset over the other one, and said that the part was saved.

### Speed

`measure_consumer.py` runs the program alone, with nothing else working. The topic is full before, and each round has an empty PostgreSQL of its own, with the configuration of the project. The mini PC has a Ryzen 5 7430U with 12 threads and 61 GiB of memory, and all of it is in the same machine.

**The load** repeats the 1,854 messages of a week, each time with new IDs. A week has 137 messages with another ID, and none of them is another event of the same week. So a part of the load is invented:

| | In 64 parts | In 300 parts |
|---|---|---|
| Records | 64,001 | 300,000 |
| Events of the week, with a new ID | 55,782 | 261,000 |
| Of them, with a real other ID | 4,117 | 19,282 |
| Of them, with an invented other ID | 25,938 | 121,351 |
| Events that change their ID, and fill `superseded_by` (invented) | 5,479 | 26,000 |
| New versions of saved events (invented) | 2,740 | 13,000 |

**Events per second,** from the start of the program to the last `COMMIT`. It counts the opening of the connections and the first read, which took 0.05 seconds or less. **The load is not a real one:** almost all the other IDs, and all the changes of ID and new versions, are invented, as the table above says:

| Round | Records | Seconds | Per second |
|---|---|---|---|
| 1 | 64,001 | 24.76 | 2,585 |
| 2 | 64,001 | 24.80 | 2,581 |
| 3 | 64,001 | 24.94 | 2,566 |
| 4 | 300,000 | 132.53 | 2,264 |

**Corrected later: rounds 1 to 3 have a mistake of the measurement.** Their time includes 5 seconds in which the program only waited. Without them, it is about 3,200 per second. Kafka answers when there is 1 MiB to read, or after 5 seconds ([decision 19](../adr/0019-checkpoints-that-kafka-waits-for.md)), and the last 7,001 records of this load have 1,027,449 bytes, a little less. The program does what it should, and round 4 does not have this wait. It was found when [the three consumers were measured](#the-step-in-the-three-consumers): 64 parts of about 280 ms are 18 seconds, and the round took 23. The times of the log then showed 5.006 seconds with nothing between two parts, always in the same place.

**What is left out:** the producer, a network between machines, a limit of processor or memory for the program, and refused records. Python and Go were measured [later](#the-step-in-the-three-consumers).

**The long round,** at each 50 parts:

| Parts | Median of a part | Memory | Peak so far |
|---|---|---|---|
| 1 to 50 | 279 ms | 24,748 KiB | 24,748 KiB |
| 51 to 100 | 481 ms | 27,756 KiB | 27,756 KiB |
| 101 to 150 | 487 ms | 27,856 KiB | 27,856 KiB |
| 151 to 200 | 484 ms | 27,860 KiB | 27,860 KiB |
| 201 to 250 | 488 ms | 27,912 KiB | 27,912 KiB |
| 251 to 300 | 489 ms | 27,920 KiB | 27,920 KiB |

**The memory still goes up, a little.** After the first part, the peak rose 15 times: from 19,616 to 27,756 KiB until part 87, and 164 KiB more in the 200 parts after part 100.

**A part does not get slower with the table, but there is a step.** PostgreSQL read 3.43 rows for each record, with 64 parts and with 300. But in all the rounds, near part 57, a part went from about 280 to about 500 ms at once, and stayed there.

**The cause** is in PostgreSQL, and five rounds of 64 parts, one at a time, showed it:

| What changed | What happened |
|---|---|
| Nothing | The step came less than 2 seconds after PostgreSQL analyzed the tables by itself |
| No automatic analysis | No step |
| No automatic analysis, and one `ANALYZE` in part 15 | The step came right after it |
| Only general plans, `plan_cache_mode = force_generic_plan` | No step, also after the automatic analysis |
| Only plans for each call | Slow from the first part |

After the analysis, PostgreSQL thinks that a new plan for each call of the command of the IDs is worth it. It made 24,090 plans in 24,355 calls, which took 3.6 seconds, more than the 1.4 of running them. The other two commands kept their general plan. It reads no more rows, so [decision 48](../adr/0048-how-python-sees-time-and-errors.md) does not see it.

**`force_generic_plan` was only an experiment,** in one round of 64 parts, which started with empty tables, as all the others did. It was not measured with tables that are already full when the program starts, nor in a longer round. All that came [later](#the-step-in-the-three-consumers), with the three consumers.

### Broken on purpose

| Where the mistake was | How many | The proof refused | The new checks saw | Nobody saw |
|---|---|---|---|---|
| In copies of the program in Rattle | 14 | 3 | 11 | 0 |
| In the consumer in Python, from outside, for what the proof in Rattle does not let be built | 2 | | 2 | 0 |

- **The proof refused** a try of 12 seconds, a session that may read whole tables, and a program that starts after the last record, and not in it.
- **Two mistakes escaped at first,** and the check changed. A log with a line for each try of Kafka passed, since up to 8 lines were accepted: now a line may not repeat in 30 seconds. And a record with no time that is saved with the time 0 left the check waiting for a program that had already stopped.
- **Two of the 11 are only seen by the number of connections:** the `WHERE` of the offset, and the first offset of all, written over the one that is there.

### Not checked

- **The small rises of the memory:** cause not known.
- **More than 300 parts,** for the memory and for the time of a part.
- **A log that repeats lines while Kafka is frozen:** there is only one try before it comes back. The same mistake is seen when Kafka stops or dies.
- **The step of the time in Python and in Go:** measured [later](#the-step-in-the-three-consumers).

**In the CI,** which does not have the compiler, the consumer in Python goes through the deaths of the program and the outages of PostgreSQL. The late `COMMIT` and the two groups of Kafka look at what is only of the one in Rattle, and the frozen PostgreSQL takes too long. A wrong program goes through all six, and each one sees it. `measure_consumer.py` runs there with 3 parts, to check its counts and not the speed.

**The job of the tests was divided.** With the two new tests in the job `test`, it took 8 min 54 s, with a limit of 10. In the runs before this pull request, it took from 5 min 44 s to 7 min 42 s. Now they have a job of their own, `outages`, on another machine:

| Job | Before the division | After |
|---|---|---|
| `test` | 8 min 54 s | 7 min 19 s |
| `outages` | | 1 min 59 s |

These are one run of each, and the time changes from one run to another. The slowest part of `test` has the same 809 tests in both: it took 8 min 34 s with the new tests beside it, and 7 min 2 s without them. The probable cause is that they compete for the processor. The two new tests mostly wait, so they run at the same time.

**No file is left without coverage.** The job `test` leaves `check_outages.py` and `measure_consumer.py` out of its count, and `outages` asks for 95% of each one: they have 96.46% and 98.89%. On a computer, `uv run pytest --cov` still counts everything together.

## The step in the three consumers

**The three have the step.** So `tremor_consumer` now always uses general plans, from one line in `create-users.sql` ([decision 62](../adr/0062-general-plans-for-the-consumers.md)). It is for the comparison of Phase 7, and not for real use. No program, migration or specification changed.

54 rounds on the mini PC, one program at a time and nothing else running: three of each case, with the order of the programs changed. "As before" is without the setting, and "general" is with it, given from outside. The records per second are the median of three rounds:

| Load | Plans | Rattle | Python | Go |
|---|---|---|---|---|
| 300,000 records, empty tables | As before | 2,279 | 2,304 | 2,393 |
| 300,000 records, empty tables | General | 3,462 | 3,380 | 3,651 |
| 64,001 records, with 300,000 already there | As before | 2,017 | 1,914 | 2,079 |
| 64,001 records, with 300,000 already there | General | 3,475 | 3,307 | 3,661 |
| 64,001 records, empty tables | As before | 2,582 | 3,354 | 3,670 |
| 64,001 records, empty tables | General | 2,797 | 3,396 | 3,564 |

- **What the step takes away:** from 32% to 34% in the long load, and 42% or 43% with full tables, where a part is slow from the first one.
- **A part in the long load, as before:** from 275 to 484 ms in Rattle, from 248 to 463 in Python and from 269 to 463 in Go. These are the medians of the first and of the last 10 parts. With general plans, all of them stay between 246 and 292 ms.
- **The rows read** were 3.43 for each record in the 54 rounds. The tables had the right counts at the end, and the three programs left the same content.
- **The short load says little.** Python and Go end before the step comes, and the program in Rattle has the 5 seconds of wait in it. The probable cause of not seeing that wait in Python and Go is that they ask for the next records while they save.

**The three libraries prepare the command of the IDs.** One round of each case, with one `ANALYZE` in the middle, showed it with `pg_stat_statements`. After the `ANALYZE`, PostgreSQL made a new plan in about 98% of the calls. With general plans, it made 2 in about 11,700 calls.

**Cause not known:** in one of the three long rounds of Rattle with general plans, 10 parts took from 457 to 1,416 ms. It ended in 91.6 seconds, and the other two in 85.5 and 86.6.

**The measurements are in the repository:** the [log of each round](../../measurements/phase-5/plan-step/logs), what was printed in the [first](../../measurements/phase-5/plan-step/rounds-1.log) and in the [second](../../measurements/phase-5/plan-step/rounds-2.log) series, the [raw numbers](../../measurements/phase-5/plan-step/rounds.jsonl) and the [plans](../../measurements/phase-5/plan-step/prepared.log). In them, `as it is` is what this text calls "as before". `long` is the load of 300,000 records, `full` the one that starts with full tables, and `empty` the short one.

**To repeat them,** `measure_consumer.py` takes any of the three programs: the one in Rattle, `.venv/bin/consume`, or the one that `go build ./cmd/consume` makes. It uses general plans now. To measure as before, take the line out of `create-users.sql` in a copy of the project. **Three things cannot be repeated yet with only what is in the repository:** the rounds with full tables, the change of the order and the count of the plans. Their scripts come with the rehearsal of Phase 7.

**Not checked:** a load of real earthquakes only, more than 364,001 records, the containers with 2 CPUs of Phase 7, and general plans for other commands.

## The rehearsal takes the whole catalog

2026-12-27, in the planning session, in a container in the cloud. The maintainer changed the idea of the [rehearsal of Phase 7](../plan.md#a-rehearsal-of-phase-7) before any code of it.

**What was wrong with the plan:** it asked for "a part" of the catalog of the USGS, and did not say how much. The planning session proposed 300,000 events, and a small part with new versions. The maintainer refused both. A rehearsal with a part says little of how long the whole takes, and Phase 7 will not read recent changes. So the rehearsal takes everything, up to an end that is the same for the three, one image at a time and with nothing else running. Its times then say whether Phase 7 needs a cut.

**How large it is:** about 4 to 5 million events. This is an estimate, from the counts of some years: 60,557 in 1990, 129,529 in 2008, 189,121 in 2019 and 140,723 in 2025. The question about the whole catalog failed, with error 503, so nobody insisted. At about 3,400 per second, each consumer would take from 20 to 25 minutes. Nothing above 364,001 records was measured.

**The old events are read.** Six samples of the catalog, with 5,512 events, went through the reader of the producer and the validator in Python. None was malformed, also the ones before 1970, whose time is negative:

| Sample | Events | Refused |
|---|---|---|
| 1906 – 1911 | 512 | 144 |
| 1965 | 1,000 | 31 |
| 1985 | 1,000 | 207 |
| 2003 | 1,000 | 20 |
| 2019 | 1,000 | 1 |
| 2025 | 1,000 | 0 |

- **The reasons:** 264 with no magnitude, 138 with no depth, and 1 with a magnitude out of range. The old ones are refused more, so the rehearsal will also use the table of the refused much more than the feed does.
- **No ID came twice,** and about 1 event in 10 has another ID.
- **Not checked:** the whole catalog, and these samples in Go and in Rattle.

**The limits stay:** 2 CPUs and at most 16 GiB of memory for each image, as the plan says. What the maintainer asks is that no consumer competes with another: there is one producer and one partition, and the three never run at the same time.

## Why the consumer in Rattle stops

2026-12-27, on the mini PC. The sentences with which the program stops were in `docs/consumer.md`, but no test of the real program had seen some of them. A new script, `check_stops.py`, now does: 65 cases, in about 80 seconds. It has eight groups at the same time, each one with a Kafka and a PostgreSQL of its own. No defect was found in the program.

**What is tested now, with real servers:**

| What | What was seen |
|---|---|
| Offset out of the log | It stops with the right sentence if the start of the log was deleted, and if the log is shorter than what was saved |
| Shorter by exactly one record | For Kafka that is no error, so it waits. It stops when another record comes |
| Another log with the same name, and no saved offset | It stops at the refused records that are already there |
| Topic that does not exist | It stops after a minute, and does not make the topic |
| Two programs at once | One stands still with a record in its hands, and the other saves it. When the first one wakes up, it stops and writes nothing, and the other goes on |
| Row of the offset deleted | It stops, and the sentence says `missing` |
| No permission, and a table that is missing | `42501` and `42P01`: it stops and saves nothing. When all is right again, the next one saves everything |
| Wrong password | One entry in the log of PostgreSQL, also 3 seconds later ([ADR 44](../adr/0044-when-docker-starts-it-again.md)) |
| Cancelled transaction | Its records are saved ([ADR 27](../adr/0027-records-of-aborted-transactions-come-too.md)) |
| Log that nobody reads | 10,000 records, twice with a full pipe. The lines that went out and the ones that it says that were lost give 6,679, the right total, and no record is lost |
| PostgreSQL away at the start | It waits 1, 2, 4, 8, 16, 30 and 30 seconds, in the log and by the clock |
| Kafka away for a long time | The same warning goes out again after 30 seconds, and not before |
| SIGINT | It leaves as with SIGTERM |

**The log has no secret.** Every program that these scripts start is looked at when it ends, not only the ones of this script. If its log has a password, or a marked word that is in the messages, the script fails. In the test of the full log, that word is in refused messages: in the key of some, and inside others that end too early.

**A mistake of the check, not of the program.** In the first run, the log of the wrong password came empty. The check read it as soon as the program ended, before the last line got to it. Now it waits for the end of the log.

**Seen failing:** 19 wrong consumers, each with one mistake, went through the group that has to see it, and all were seen. One more did not even compile: it started at the next offset, without looking at the last record, and the proof refused it. Not every case was broken on purpose. Two that were not: that nobody makes the topic, and that nothing is saved without permission.

**In the CI,** the consumer in Python goes through three groups: the missing topic, the full log and the cancelled transaction. The others look at sentences that are only of the one in Rattle, or measure waits. A wrong program goes through all eight. Those tests are in the job `outages`.

**Not tested with the program:** a quota and a compressed batch. Only the reader, which is a part of it, was tested with them, by `check_kafka.py`.

**Still without a test:**

- Docker starting the program again: there is no image yet.
- The whole catalog with 2 CPUs: that is the rehearsal.
- Kafka sending a record from before the offset, or a list with no brokers. A real Kafka never did it here. The empty list was tested with a fake one.
- A failure of the clock, or of the registration of the signals: no simple way to provoke it was found.
- A power cut, or days of work without stopping.
- A log exchanged while the program runs only shows at the next start, as [ADR 41](../adr/0041-the-consumer-recognizes-the-log.md) accepts.

**Only proved, and never seen with a real server:**

- No sum of offsets or times goes over its limit, also with the largest values.
- The code never panics, whatever comes in. The tests only show the inputs that they tried.
- If the clock fails in the middle of a try, it ends without saying that it saved.

## One file of Rattle with the comments of the Python

2026-12-27, on the mini PC. The maintainer wants the comments of Rattle in the layout of the Python ones: `Args:`, `Returns:` and `Raises:`, in blocks. Other lists, such as `System calls:`, get blocks of their own. For now only `rattle/tremor_kafka/client/src/connection.rt` changed, as an example. The [plan](../plan.md) leaves the other files for the general review.

- **The formatter keeps the blocks.** `rattle_format` ended with no error and changed nothing in the file. It did correct a copy with one line out of place, so it does look at the file.
- **One sentence said more than what is proved,** also before the change: that after any error of `connect` the socket is closed. If Linux gives no socket, there is nothing to close, and the specification says so. Now the comment does too.
- **Only comments changed.** The code, the contracts and the proofs are the same.

## The consumer in Python warns of a missing topic

2026-12-27. The last comparison of the three consumers found a difference. With a topic that does not exist, `docs/consumer.md` asks for the line `WARNING Kafka: WHY` once in an outage, and again every 30 seconds. The one in Python waited its 60 seconds with no line at all, and only then said why it stopped.

- **The cause:** `judge`, in `reader.py`, only marked the time for the errors of a missing topic, and did not tell them.
- **Why the test did not see it:** the group `no_topic` of `check_stops.py` threw away every line that starts with `WARNING Kafka: `, since each consumer has its own words there. So no line was as good as the right ones.
- **What changed in the program:** these errors go out by the rule of the others. The 60 seconds and the last sentence are the same.
- **What changed in the check:** it asks for a line at the start, another one after 30 seconds, and none before that. The words are free. A third one may come together with the stop, after 60 seconds: the ones in Python and Go do it.

**One more thing that the new check saw.** Asking Kafka and reading from it give two different codes for the same missing topic. With one warning for each code, two lines came out almost together. Now these codes count as one kind of error.

**Seen failing:** the group `no_topic` with the old code, 4 of 6 cases right, and with the new one, 6 of 6. Four other wrong copies were seen too: one warning for each code, one at each question, only one, and one every 20 seconds. The program in Go passes with no change.

**Not checked:** the program in Rattle with the new check. Only the machine with the compiler can do it.

## The final comparison of the three consumers

2026-12-27, on the mini PC. Rattle, Python and Go read the same topics, one at a time and never together. This checks that they leave the same, and says nothing of speed. There were two rounds, since the first one found a difference.

| | First round | Second round |
|---|---|---|
| Commit of `main` | `2973683` | `35bfe91` |
| `compare_consumers.py`, in three orders | 30 comparisons, all equal | 30 comparisons, all equal |
| `no_topic`, `full_log` and `cancelled`, with Python | 19 of 19 | 21 of 21 |
| The same, with Go | 19 of 19 | 21 of 21 |
| The same, with Rattle | not run | 21 of 21 |

- **The three orders:** each consumer was the first one once. The programs in Go and in Rattle were built from the commit of the round.
- **What is compared:** all the columns of all the tables but the times of saving, the lines of the refused records, the count of the records, the last line and the exit code. There are two topics: the examples with a week of real earthquakes, and one with a message of an unknown version.
- **The difference of the first round:** the one in Python gave no warning while the topic was missing. The check did not see it, since it threw those lines away: it was seen by reading the logs. The [correction](#the-consumer-in-python-warns-of-a-missing-topic) came before the second round, and the check has two more cases since then.
- **In the second round** the three warned at once and again after 30 seconds. The ones in Python and Go also warned as they stopped, which is allowed. So the program in Rattle, which that correction had left to check, passes too.
- **The lost lines:** with the log full, the sum was 6,679 in the three.

**Which test covers each case.** The cases are those of [why the consumer in Rattle stops](#why-the-consumer-in-rattle-stops), and H, which was left out there. The letters come from the pull request 104. The table comes from reading the tests at the second commit. The names with no other place are groups of `check_stops.py`, or tests of the consumer of that column.

- **(part):** only a part of the program, such as the reader or what saves.
- **(hand):** run by hand in this comparison, and not in the CI.
- The CI does not have the compiler of Rattle, so all of its column runs only on the mini PC.

| Case | Python | Go | Rattle |
|---|---|---|---|
| `A` start of the log deleted | None | `TestNotInLog` (part) | `another_log` |
| `A` log shorter than what was saved | `test_another_log`, which changes the saved offset | `TestNotInLog` (part) | `another_log` |
| `B` topic that does not exist | `no_topic`, `test_a_topic_that_never_comes` (part) | `TestTopicThatIsNotThere` (part), `no_topic` (hand) | `no_topic` |
| `C` two programs at once | None. With the offset changed by hand: `test_somebody_else_moves_the_offset` (part) | `TestSomebodyElseMovesTheOffset` (part) | `together` |
| `C` row of the offset deleted | `test_somebody_else_moves_the_offset` (part) | `TestSomebodyElseMovesTheOffset` (part) | `together` |
| `D` refusal of another log | `test_another_log_with_the_same_name` (part) | `TestSomebodyElseMovesTheOffset` (part) | `another_log` |
| `E` no permission, `42501` | `test_which_errors_pass` (part), with no database | None | `refused_by_postgres` |
| `E` missing table, `42P01` | `test_which_errors_pass` (part), with no database | `TestWhichErrorsPass` (part), with no database | `refused_by_postgres` |
| `F` cancelled transaction | `test_records_of_a_transaction_that_was_cancelled`, `cancelled` | `TestMarksOfTransactions` (part), `cancelled` (hand) | `cancelled` |
| `G` lost lines are counted | `full_log`, `test_a_full_pipe_waits_for_nobody` (part) | `TestLostLines` (part), `TestPipeThatFillsUp` (part), `full_log` (hand) | `full_log` |
| `H` quota | None | None | `check_kafka.py` (part) |
| `H` compressed batch | None | None | `check_kafka.py` (part) |
| `I` wrong password, one try | `test_a_wrong_password` | `TestStops` | `refused_by_postgres`, also 3 seconds later |
| `J` Kafka warning again every 30 s | `no_topic`, only for a missing topic | `no_topic` (hand), only for a missing topic | `kafka_long`, `no_topic` |
| `K` wait that doubles up to 30 s | None. Only the wait of 1 second: `test_the_program_in_this_process` | None. Only up to 2 seconds: `TestSignal` | `postgres_late` |
| `L` SIGINT | `test_a_signal_during_an_outage`, `cancelled` | `cancelled` (hand) | `cancelled` |
| `M` no password in the log | `test_a_wrong_password`, every program that the scripts start | `TestWrongPassword` (part), every program that the scripts start (hand) | every program that the scripts start |
| `M` no text of a refused message in the log | `full_log` | `full_log` (hand) | `full_log` |

**The tests that are missing were not written.** The general review decides which ones are worth it.

## The audit of the whole project

2026-12-27, on `main` at `a3d19e9`. The whole project was read against its texts: the producer and the three consumers, the clients and the specifications in Rattle, the tables, the scripts, the tests, the CI and the docs. The audit only reports. Each correction is a pull request of its own.

**No defect was found that loses, repeats or saves wrong data,** and no secret in a file or in the log. What was found is weak tests, texts that stayed behind and repeated code.

| What was found | Who corrects it |
|---|---|
| Nothing shows that `no_topic` sees a consumer that gives no warning. The CI would pass if somebody took that check away again | The session of Python |
| `check_try.py` with the name of a group that does not exist said `0 of 0 cases`, and left with code 0. `check_consumer.py`, `check_outages.py` and `check_stops.py` leave out a wrong name in silence | The session of Python |
| The lists of the errors of Kafka that pass are tested only in part, in Python and in Go. In Go, the limits of 5, 30 and 60 seconds are not tested either | The sessions of Python and of Go |
| The job `test` takes up to about 8 minutes of its 10, and two of its three parts end 90 to 200 seconds before the other | The session of Python |
| No shared check runs with the consumer in Go in the CI | The session of Go |
| A feed that is all wrong puts a piece of its text in the log of the producer, in several lines | The session of Python |
| Comments in Rattle that say more than what is proved | The session of Rattle, with the new layout |
| `docs/metrics.md` has old numbers, and counts the helper programs in two ways | The session of Rattle, after the comments |
| The README, the site and other pages spoke of the consumer as something to come. Three decisions did not say that later ones changed them. The architecture did not explain the consumer | The pull request of this section |

**The comments that said more than the proof:** `save`, of the PostgreSQL client, said "not saved" if no byte of `COMMIT` went out, and what is proved is "not known". `run`, of the Kafka client, and `say`, of the log of the consumer, promised things that only the tests see. The code of the three is right. The compiler proves the code, and nobody proves a comment: it was found by reading each one beside its contract.

**The grammar of the comments** was checked once with LanguageTool, in about 460 files. The only real error was a wrong article, in two places. It does not go to the CI: it gave almost 1,900 warnings, nearly all about names in the code.

**Not checked:** no container and no proof ran in the audit. A part of the tests and most of the proofs were not read, nor the translations word by word. The cause of the memory that still rises a little was looked for in the code and not found: it is not known.

## The comments of the Rattle code

2026-12-27, on the mini PC. The general review starts here. The comments with a list take the layout of the Python ones, in three pull requests. Each contract was read before its comment was written again.

- **Only comments change.** Without the lines that start with `///`, each file is identical to the one in `main`.
- **What Python has no name for** has a block of its own, always with the same name: `System calls:`, `Always:`, `Time:`, `Signals:`, `Not proved:`, `Not checked:` and `Up to who calls:`.
- **`Always:`** has what is proved of every call, such as that it never panics. Whatever the contract does not say is in `Not proved:`.
- **A function that cannot fail** says `Nothing.` in `Raises:`, as the old comments said it too.

**Kafka: 25 comments in 15 files.** The three packages, `client`, `codec` and `crc32c`, had lists. No defect was found in the code or in the contracts. These 11 old comments said more than what is proved:

| Function | What it said | What is proved |
|---|---|---|
| `run` | Wrong settings are refused before any connection and with no event | Only that they give `Refused`, with the reason. The contract does not say that good settings are never refused |
| `run` | `asked` is the offset of the last request or of the next one, and after an error that passes the client connects again from there | Only that nothing for the program is between `saved` and `asked` |
| `save` | After a signal there is no other call | Nothing about signals |
| `open` | After any error the socket is closed | With no socket from Linux, no `close` is needed |
| The six decoders of the codec | Each error has the field and the position | `Trailing` and eight errors of a batch, a record or a tag have only the position, and `UnsupportedVersion` has neither |
| `api_versions_request` | The fields are those of Kafka's JSON files | The fields are those of the specification, which was written from the files |
| `crc32c` | The definition matches the CRC of Kafka | It gives the examples of RFC 3720. The one of Kafka is a test |

One comment said less than it should: `ask` also gives `Broken` after a signal, or if the time passes.

**PostgreSQL: 34 comments in 15 files.** The four packages, `client`, `codec`, `scram` and `session`, had lists. No defect was found in the code or in the contracts. These 8 old comments said more than what is proved, or something else:

| Function | What it said | What is proved |
|---|---|---|
| `save` | `NotSaved` if no byte of COMMIT was handed to Linux, and no signal stops it | `NotSaved` only if COMMIT was never handed over to be sent, or if PostgreSQL refused it. After that it is `NotKnown`, even if no byte went out. That `poll` ignores a descriptor of -1 comes from Linux |
| `lost` | `NotKnown` if COMMIT was sent, also in part | The same as in `save`: also if no byte went out |
| `answer` | A wrong number of iterations is seen before a wrong random text or a wrong `Salt` | It is seen after them |
| `open` | A wrong password gives `28P01` | That comes from PostgreSQL, and is only tested |
| `close` | No signal stops the goodbye | The same as in `save`: it comes from Linux |
| `passes` | With any other code, the same error would come back | Only which codes are in the list |
| `first_message` | PostgreSQL takes the name from the first message of the connection | Only that the name goes empty |
| `write_bind` | Nothing in the values is read as SQL | They go in their own part of the message. What PostgreSQL does with them is not proved |

- **Some said less than they should.** `next` left out some reasons of `Body`, `open` and `read` left out the time that passes, and `hear_entry` left out the client with no password.
- **The standards:** the comments of SHA-256, HMAC, PBKDF2, Base64 and SCRAM now say that the specification was compared with the standard only by examples.

**The rest: 51 comments in 18 files.** `consumer` has 14 in 10 files, `wire` 24 in one, `line` 8 in two, `log` 2 in two, `event` 2 in two, and `here` one. No defect was found in the code or in the contracts. These 9 old comments said more than what their contract proves:

| Function | What it said | What is proved |
|---|---|---|
| `say` | It gives `true` if the line went out whole | Only that `true` goes with a count of 0 lost lines. Not that the line is this one, nor that it went out |
| `connect` of `line` | After any error the socket is closed | With no socket from Linux, no `close` is needed |
| `start` | 8 seconds for all of it, and no place if nothing was ever saved | The end may come a little later: the goodbye alone has 1 second. And only that the database answered with no row |
| `try_part` | Only two things may make it end later, and no signal stops a transaction | The calculation of the password may too. That `poll` ignores a descriptor of -1 comes from Linux |
| `write` of `log` | The part of a line that Linux took stays there, and the next line goes on from it | Only which calls it makes. The rest comes from Linux |
| `rows` | Any other number of rows undoes the part | Only that the command asks for exactly 1 row. What undoes the part is the client and PostgreSQL |
| `saved_up_to` | What the database has is always the offset after the last saved record | Nothing about the database |
| `take_part` and `read` | The consumer stops at an unknown version | Only that they give the number of the version. To stop is up to who calls |

- **Some said less than they should.** `write` left out the clock before 1970, `deadline_in` the largest moment, `wait_for_it` an answer of `poll` that means nothing, and `try_part` that the connection may be closed also after `Saved`.
- **Three comments of the first two parts changed again,** in three files: `close` and `save` of the Kafka client and `save` of the PostgreSQL one had no `Raises:`. If a failure is one of the answers, it says `Nothing besides those answers.`
- **One specification changes, only in a comment:** `a RST` is now `an RST` in `line/specs/Socket.antt`.

**In all: 110 comments in 48 files,** and 28 of them said more than what is proved, or something else.

**What this taught.** The new layout was asked for only to make the comments easier to read. But in a paragraph, a sentence that is proved and one that is only true look the same. With `Returns:`, `Raises:` and `Not proved:`, each line needs a place, and to choose it one has to ask what the contract says. That question found most of the 28.

- **A second reading helped too.** An audit read the comments beside the contracts, and found the refused settings of `run`, the COMMIT of `save` and the `true` of `say`. After the one of `save`, the same mistake was found in `lost`.
- **Nobody proves a comment.** The compiler proves that the code does what the contract says. It does not read the `///`, so a comment can be wrong with every check green. Only a person or a review that reads both sees it.
- **None of the 28 hid a defect in the code.** The code did what the contract says, and the comment promised more, or something else. But whoever trusts the comment and does not read AnTT would count on a promise that nobody proved.

## The checks refuse a group that does not exist

2026-12-27. The audit of the project found no defect in the data. It found some in the checks, and each one was confirmed in the code first.

- **A wrong name of a group.** `check_try.py` with only a wrong name said `0 of 0 cases` and left with code 0. `check_consumer.py`, `check_outages.py` and `check_stops.py` broke with an error of Python. With a right name beside the wrong one, the four ignored the wrong one. Now a name that is of no group ends the check before it starts anything, and zero cases is a failure.
- **One function.** The lines that show `ok` or `WRONG` and choose the exit code were in five scripts. They are in `verdict`, in `check_sql.py`, and the choice of the groups is in `named`.
- **A silent consumer.** No test showed that `no_topic` sees it. Now one does, with no server: a small program writes a log with the times that the test says. It also tries warnings that come too early, too late or only once, and logs of `kafka_long` and `postgres_late`. In `check_consumer.py`, `without_kafka` got the same. The other groups need a real server to say anything, so they stay as they were.
- **`docker()` was not the same twice.** The two functions failed with different errors, and `check_kills.py` waited for one of them while PostgreSQL comes back. It now waits for the one that stayed. `free_ports` is also only one.
- **Small things:** 12 inner functions got a docstring, and three entries that had no more use are out of `text_check.toml`. `a RST` is still in a comment of `rattle/line/specs/Socket.antt`, since `rattle/` did not change here.

**Seen failing:** with the `no_topic` of before the [correction](#the-consumer-in-python-warns-of-a-missing-topic), the four wrong logs of a missing topic pass, and the test fails. Seven other breaks were seen: the names not refused, zero cases as right, a wrong case as right, the time between two warnings of Kafka, the real waits for PostgreSQL, repeated warnings with no Kafka, and the old error in `check_kills.py`.

## Three small corrections in the consumer in Go, after the audit

2026-12-27, in a container in the cloud with 4 cores. The audit at the end of the phase found three points in Go. All three were true in the code.

- **The errors of Kafka that pass:** the tests had tried only one of the 8 of [decision 21](../adr/0021-how-long-to-wait-and-when-to-stop.md). `TestEveryErrorOfKafka` now gives every error of Kafka to the reader, by its number: the 8 pass, the 3 of a missing topic wait for their limit, and the others stop it. The number 1 is left out, since it asks a real Kafka, and `TestNotInLog` has it. `TestDefaultLimits` has the 5, 30 and 60 seconds of the program.
- **A line that promised another try:** if the signal came during a try that failed, the log said `trying again in 1 s`, and then that the program stopped. Now there is no such line, as in Rattle ([decision 61](../adr/0061-what-the-program-carries-to-the-next-part.md)). The test breaks the connection of a part that is being saved, after the signal.
- **A test of a text that nobody reads:** a comment said that `unknown version 2 of the message` goes to the log. The log has another sentence, `offset 96: version 2 is unknown`, which `TestSharedTopic` checks. So the test is gone.

**Broken on purpose,** one at a time:

| What was changed | What saw it |
|---|---|
| Each of the 8 errors and of the 3, taken out of its list | `TestEveryErrorOfKafka`, all 11 times |
| A corrupt message passes | `TestEveryErrorOfKafka` |
| Each of the three limits, with 1 second more | `TestDefaultLimits` |
| The code of before, with the line after the signal | The new test of the signal, and no other of its package |
| Another number of the unknown version | `TestSharedTopic`, with no need of the test that is gone |

## The comments of the Go code

2026-12-27, in a container in the cloud. The maintainer wants the layout of the Python comments in Go too, as in Rattle. The code of each function was read before its comment was written again.

- **41 comments in 13 files** have now `Args:`, `Returns:` and `Raises:`, and blocks such as `Time:` and `Up to who calls:` where they are needed. An obvious function keeps its one sentence, and so do the tests and the package `servers`, which only they use.
- **Only comments change.** The parser of Go read the 35 files with no comments, before and after, and what it printed is the same.
- **No defect was found in the code.** These 6 old comments were wrong, or left something out:

| Function | What the comment said | What the code does |
|---|---|---|
| `kafka.New` | Each problem that passes goes to `warn` | Each kind goes only once in an outage, and again after 30 seconds |
| `kafka.New` | The reader starts after a position | It starts at the last record that was saved, and does not hand it over |
| `Reader.Close` | It ends the connections | It waits 500 ms, and the library may still be closing |
| `Reader.question` | The count starts again in two cases | There is a third one: the topic is missing |
| `Reader.problem` | It gives no error if this one passes | Nor while the topic is missing for less than 60 seconds |
| `Store.savePart`, `Store.write` | A row that is already there leads to a new reading of the offset | So does an offset that somebody else moved, with no such row |

**What is not checked:** no tool compares a comment with the code. Only somebody who reads both sees a mistake.

## What the audit found in the consumer and in the producer

2026-12-27. Four things, each one confirmed in the code first. The last one came from the CI, and not from the audit.

- **The errors of Kafka had no test.** Nothing checked the 8 codes that pass, by [ADR 21](../adr/0021-how-long-to-wait-and-when-to-stop.md), nor the ones that count as a missing topic. Now a test of the consumer in Python reads the codes from the ADR. It also tries the ones that stop, a fatal error, and that the 60 seconds start again if Kafka has another problem.
- **A line about a try that would not come.** If a signal came during a save that failed, the one in Python wrote `trying again in 1 s`, and then left. Now it writes nothing, as the one in Rattle ([ADR 61](../adr/0061-what-the-program-carries-to-the-next-part.md)), and `docs/consumer.md` says it. The one in Go had the same line, and its part came [before](#three-small-corrections-in-the-consumer-in-go-after-the-audit), in pull request 109.
- **A piece of the feed in the log.** If the whole feed came wrong, the producer wrote the error of `pydantic` as it was: many lines, with a part of the text. Now `explain` writes it, in one line and with no value, as it already did for one event. The other errors of a reading also start with their kind, such as `HTTPError`.
- **A batch that came in two.** In the CI of pull request 111, the case `5 an unknown version` of `check_kafka.py` wanted three records in one batch and found 2 batches. `flush` does not wait for `linger.ms`, so `librdkafka` may send the first record alone. With its simulated broker that came in 52 of 60 tries, and in 48 of 60 with the topic already known and a busy processor. With a real Kafka here it never came in 300 tries, most of them with a busy processor, so the CI is the only place where the case failed by itself. Now the script writes the bytes of the batch, and nothing can divide it.

With a producer that sends each record alone, which is the worst case, `5 an unknown version` and `9 a compacted topic` failed before and pass now. The second one had the same problem: with no batch of more than one record there were no holes. `11 compression` passes in both, since it does not count batches.

**Seen failing:** 17 breaks, all in Python, among them each one of the 8 codes and each one of the 3 of a missing topic.

## The comment of every function in Go

2026-12-27, in a container in the cloud. The new rule of the maintainer: every function has a comment with the blocks that apply to it, with no exception for the internal ones, the package `servers` and the tests. And who changes a function changes its comment in the same pull request.

- **147 functions had no block,** or not all of them. They have them now. The code of each one was read first, and no defect was found in it.
- **The only code that changed is the check,** in `go/internal/style`. The other files with no comments are the same before and after.
- **`scripts/check_go.sh` now fails** if a comment or a block is missing, or if a block is there for nothing. It also compares the names in `Args:` with the parameters, in their order: one that is missing, that is too many or that changed fails.
- **Some arguments do not count:** the `t`, the `b` and the `m` of `testing`, and the ones with no name, which the function does not use.
- **`Raises:` is for what the function itself fails with.** A function that only makes an error for somebody else to give has it in `Returns:`. A helper that stops the test says so in its sentence.

**Broken on purpose.** `TestWrongComments` has 14 functions with a wrong comment and 3 with a right one. Each rule of the check was then taken out, one at a time, and the test failed each time. In the real files, an argument that changed its name, one that was missing, one too many and a missing `Returns:` were all seen.

**The check does not see if a sentence is true.** Only somebody who reads the code beside it does.

## The consumer in Python goes through all the groups of check_stops.py

2026-12-27. In the CI, it went only through three of the eight groups. The other five looked at sentences that are only of the one in Rattle, or measured waits. Now it goes through all of them, with real servers.

| Group | What it needed |
|---|---|
| `postgres_late` | Nothing |
| `kafka_long` | To leave out the end of a warning of `librdkafka`, which has a time that changes |
| `refused_by_postgres` | Its own words for three errors of PostgreSQL |
| `another_log` | Its own words for an offset out of the log, and the warnings that may come before it stops |
| `together` | To see what its client asks Kafka |

- **The words are in one place,** `Words`, in `check_stops.py`. The ones of the program in Rattle are the default, to the letter, so it is checked as before. The test puts the ones of Python in their place. Each one is a sentence that `docs/consumer.md` allows.
- **The client left the relay.** Two groups look at what goes by between the program and Kafka. `librdkafka` goes on to the address that Kafka gives, so it left the relay after the first question. For it, the relay now changes that port for its own. For the one in Rattle it still changes nothing.
- **In the CI,** four groups run at a time, so that there are 8 servers and not 16.
- **`together` failed once in the CI,** in its third run, and the mistake was of the check. It stops one program in the middle, and took a new question to Kafka as the sign that the first three records were done. `librdkafka` asks by itself, before the program has them. That program had started 1.3 seconds after the other, so it was stopped too early, and later got four records together. It said the right sentence for that: `not from 0 to 4`, and not `from 3 to 4`. With the same delay, the group failed 3 times in 3. Now the check first waits for the program to say that it is past the three, and passes 3 times in 3. The one in Rattle asks only after it saved, so nothing changes for it.

**Seen failing:** seven wrong copies of the program, each one by the case that looks at that. They had the longest wait of 20 seconds, the warning again after 20, no comparison with the last record, no limits in the sentence, no look at an offset that somebody else moved, and a new try after no permission and after a wrong password.

**Not checked:** the program in Rattle with the script as it is now. Its words and its relay are the same, but only the machine with the compiler can run it.

**Not checked either:** a very busy machine. `postgres_late` measures the waits with 0.5 seconds to spare, and in the CI it runs beside three other groups. The rule is that what measures time runs alone, so this may be too short there. It passed in the first run, when the whole job took 240 seconds.

## The comment of every function in Rattle

2026-12-27, on the mini PC. The same rule as in Go, for the 1,011 functions of `rattle/`.

- **483 functions had no block that applies to them,** or not all of them, and 14 of these had no comment at all. They have them now, in four pull requests of comments and this one. The code and the contract of each one were read first, and no defect was found in them.
- **The code is the same.** Without the lines that start with `///`, each file is identical to the one before.
- **What is not proved goes in `Not proved:`,** also for the internal functions. The sentences of the log and most of `program.rt` have no contract about what they do, and their comments say so.
- **`scripts/scan_rattle.py` now fails** if a comment or a block is missing, or if a block is there for nothing. It also compares the names in `Args:` with the arguments, in their order. It needs no compiler, so the CI runs it too.
- **What it does not count:** `self` and the arguments with no name. A block that only says `Nothing` may stay, since a public function that cannot fail has to say it in `Raises:`.

These 7 old comments were wrong:

| Function | What it said | What the code does |
|---|---|---|
| `work` of the consumer | A signal is only looked at between two parts | It also stops a try that opens a connection and reads the offset |
| `next_part` of the consumer | The part has to be after the offset of the database | It may be at that offset, which is the next one to save |
| `reason` of `line` | An error is of a lost connection, or a defect | `Lost` is also for what Linux lacks for now, such as memory |
| `told_offset` of `saver` | A text that says that there is no offset | It says `null` for one row with anything else, or how many rows there are |
| `with`, in the tests of `event` | The bytes change from a place on | Only as many change as the new ones are |
| `with_headers`, in the tests of the Kafka codec | It makes a record, with an argument that does not exist | It makes a whole batch |
| `refused`, in the tests of Base64 | The text has no bytes | It says whether `decode` refuses the text |

Three others were not wrong, but not complete: `decode_records`, `skip_tagged_fields` and the reader of ApiVersions named only one of the two errors of a varint. It may be too long, and its value may also not fit in the number.

**The new comments had mistakes too.** Two said more than what is proved: where `input` is after an error, in `wire`, and that the offset only moves if something was saved, in `after` of the consumer. Two others said that a function has no contract, and it has a small one. The first was seen in a second reading of the contracts, and the others by the maintainer. No check sees that.

**Broken on purpose.** The test of `scan_rattle.py` has 15 functions with a wrong comment and 11 texts that have to pass. Each of 20 parts of the check was then taken out, one at a time. The first time, the test did not see one of them, the block with a title and nothing under it, and now it does. In a copy of a real file, an argument that changed its name, one that was missing, one too many, a missing `Returns:` and a file with no comments were all seen.

**The programs in Rattle were tested again,** with real servers, on the `main` of commit `eed756c`. The checks ran one at a time, with nothing else beside them:

| Check | Program | Cases that passed |
|---|---|---|
| `check_kafka.py` | `reader` | 15 of 15 |
| `check_stops.py` | `consume` | 67 of 67 |
| `check_outages.py` | `consume` | 107 of 107 |

This closes the first "Not checked" of the section before this one: the program in Rattle passes with `check_stops.py` as it is now.

## The consumer in Go goes through all the groups of check_stops.py too

2026-12-27, in a container in the cloud with 4 cores. The audit saw that no group of `check_stops.py` ran in the CI with the program in Go: they had only been run by hand. Now all eight do, with real servers.

- **No difference was found in the program.** It passed the 68 cases the first time, and nothing in `go/` changes.
- **Its own words** are in the test, next to the ones of Python: five sentences of `franz-go` and of `pgx`, which `docs/consumer.md` allows. It gets no other exception. In 14 runs of `another_log`, 12 of them four at a time, it gave no warning before it stopped, so the test does not allow any.
- **`together` waits for it too.** `franz-go` also asks for more by itself, as `librdkafka` does. But it never leaves the port that it got, so the `relay` changes nothing for it, as for the one in Rattle. These are now two fields of `Words`, `asks_ahead` and `leads`. The lines that the check waits for, with `next offset 3` or `from offset 3` at the end, are the ones that the program in Go writes.
- **Where it runs:** in the job `go`, after `check_go.sh` and not beside it, since `postgres_late` and `kafka_long` measure how long the program waits. Four groups run at a time, so there are 8 servers, a Kafka and a PostgreSQL for each group.
- **What it costs:** in the CI, the job `go` took 342 seconds, and 159 of them are of the new step. Before, it took 152 and 185 in two runs. The longest one is still `test`, with 378, so the whole CI does not take longer.

**Seen failing:** ten wrong copies of the program, each one by the group that looks at that:

| What was changed | What saw it |
|---|---|
| The longest wait is 20 seconds | `postgres_late` |
| The same warning of Kafka goes out again after 20 seconds | `kafka_long` |
| It never goes out again | `no_topic` |
| The first record is not compared with the last one that was saved | `another_log` |
| The sentence has no limits of the log | `another_log` |
| An offset after the end of the part is not looked at | `together` |
| An error of no permission passes | `refused_by_postgres` |
| A wrong password passes | `refused_by_postgres` |
| The lost lines are counted only up to 9 | `full_log` |
| Only the records of finished transactions are read | `cancelled` |

**Not checked:** the program in Rattle with the two new fields of `Words`. Only the machine with the compiler can run it.

## The comment of every function in Python

2026-12-27, in a container in the cloud. The same rule as in Go: every function has a comment with the blocks that apply to it, also the internal ones, the helper programs and the tests. A fixture of `pytest` is an argument like any other.

- **696 functions had something missing:** 287 in `python/`, almost all of them tests, and 409 in `scripts/`. They have it now, in two pull requests. The functions of `check_rattle.sh` and of the site have the same blocks.
- **Only comments changed.** Without its comments, each file is equal to the one of `main`, also in its layout. A script compared them at each commit.
- **`scripts/check_comments.py` now fails** if a file, a class or a function has no comment, or if a block is missing or does not apply. It also compares the names in `Args:` with the ones of the function, in their order. It runs in the CI in less than a second.
- **`Raises:` also says what comes from a function that is called,** as in the producer, where the error of `on_delivery` comes out of `flush`. This was looked for once, by following the calls, and the check does not do it.
- **From the scan of Rattle** it has the shape and the words. The code that reads a function is another one, since Python itself can read Python, with `ast`.

A few old comments were wrong:

| Function | What the comment said | What the code does |
|---|---|---|
| `at_commit` in `check_try.py` | It says whether the connection goes on | It never goes on |
| `load` in `measure_consumer.py` | It makes this many records | It may make up to two more |
| `test_physical_limits_are_not_checked_here` | The validator in Rattle refuses the value | The three consumers do |

**Seen failing:** each rule of the check was broken, one at a time, in 22 ways, and a test failed each time. One of them passed at first: a title with nothing under it counted as a block. Now it does not.

**What is not checked:** if a sentence is true, and if a function that only calls something that fails says so in `Raises:`. The functions of `check_rattle.sh` and of the site have no check: only who reads them sees if a block is missing.

## The repeated code in Rattle that the audit found

2026-12-27, on the mini PC. Seven repetitions were on the list. Six are gone, in a commit each, with 115 lines in and 197 out. No specification changes, and no `ensures` of the consumer is weaker.

| What was repeated | What was done | Lines |
|---|---|---|
| The end of a response of Kafka, where nothing may be left | `nothing_left`, in `compact.rt`, for the four responses and for the one of a broker that does not take ApiVersions v3, which had the same end | 1 less |
| Four readings of a number in `classic.rt` | They use `read_i16_field` and `read_i32_field` | 29 less |
| Whether a text is printable ASCII, in the consumer and in the client of PostgreSQL | The consumer calls `usable`, which the client now makes public. It needed no new lemma | 21 less |
| The limit of a message, in two files of the consumer | It is only in `place.rt` | 1 less |
| `told_broken`, in the four programs of the tests | A small library, `rattle/line/telling`, only for them | 22 less |
| The lemma `some_same`, in two files | The library of AnTT already has it, as `some_inj`. A third copy, in `event`, went too | 8 less |

**What stays: `read_answer` looks at the number of the response again.** In the client of today this never finds anything, since `heard` has already refused a response with another number. That was proved, but in a draft that is not in the repository: there is no such lemma to look for. It stays because `read_answer` is public, and has to protect itself with no help from who calls it. To take it out would also change an approved specification.

**Broken on purpose,** and refused by the compiler: `nothing_left` that lets one byte pass, a Fetch that does not call it, and a consumer that asks about no password at all.

**Tested again,** one at a time: the 13 checks of the programs, with fake and with real servers, passed in all their cases. Then `check_stops.py` ran once more, alone, with its two new fields of `Words`: 67 of 67. This closes the "Not checked" of the section "The consumer in Go goes through all the groups of check_stops.py too".

### The speed, before and after

**It did not change.** The old program is the one of `d36c719`, and the new one is the one of `0c0e341`. `measure_consumer.py` ran alone, and all the tables were right at the end:

| Start | Program | Load | Three rounds of 64,001 records, a second | One of 300,000, a second | Peak of memory, in KiB |
|---|---|---|---|---|---|
| 18:39 | old | 0.93 | 2,741, 2,752, 2,769 | 3,444 | 26,580 |
| 18:43 | old | 0.92 | 2,782, 2,792, 2,749 | 3,480 | 29,276 |
| 19:07 | new | 0.94 | 2,650, 2,720, 2,670 | 3,320 | 28,952 |
| 19:11 | new | 1.46 | 2,702, 2,676, 2,694 | 3,370 | 27,220 |
| 19:16 | new, lost | 0.88 | 2,707, 2,779, 2,764 | 3,458 | 27,312 |
| 19:19 | old | 0.84 | 2,747, 2,733, 2,762 | 3,469 | 29,276 |
| 19:23 | old | 0.99 | 2,763, 2,726, 2,760 | 3,450 | 28,180 |
| 19:26 | new | 0.95 | 2,756, 2,753, 2,756 | 3,444 | 27,948 |
| 19:30 | new | 0.84 | 2,742, 2,724, 2,753 | 3,458 | 27,400 |
| 19:33 | old | 0.96 | 2,750, 2,749, 2,747 | 3,314 | 27,984 |
| 19:37 | old | 0.97 | 2,577, 2,601, 2,579 | 3,429 | 29,304 |

- **Before the first line** there was another measurement of the old program. It was thrown away, because a script of mine was using a processor at the same time.
- **The two first ones of the new program were about 3% slower** than the two before them. So both were measured again, in turns.
- **The one marked as lost does not count:** at its start, a script that counts lines ran beside it. The six after it are the ones compared, all with a load under 1.
- **In these six, the medians are** 2,747 records a second for the old and 2,753 for the new in the short rounds, and 3,440 and 3,451 in the long one. The differences are 0.2% and 0.3%. The averages differ by 1.5% and 1.0%, also in favor of the new, but only because of the two last ones of the old program.
- **The machine changes more than the code.** In its last measurement, the old program lost 6% in the short rounds, with nothing else running that I know of. The cause is not known.
- **The peak of memory is not a gain or a loss either.** The same old program had 26,580 KiB in one measurement of the start and 29,276 in the other. The new one is between them.

**`docs/metrics.md`** now counts the helper programs always in the same way, as tests, and `consumer/program` as program. It also says that the totals are the ones of the end of each phase.

## The second review of the whole project

2026-12-27, on `main` at `566fef0`, after the corrections of the first one and before the images. The whole project was read again against its texts, in four parts: the three consumers side by side, the specifications of Rattle since Phase 2, the texts in the three languages, and the rest.

**No defect was found that loses, repeats or saves wrong data.** No specification got weaker without a reason written down. What was found is corrected in one pull request, as the maintainer asked:

| What was found | What was done |
|---|---|
| The consumer in Python obeyed the variables of PostgreSQL itself. With `PGHOSTADDR=127.0.0.2`, it went to that address | It takes them out, as the one in Go already did |
| `check_rattle.sh` looks for the word `axiom` in what the build prints, and Bazel prints nothing when it reuses a result. A second run said `no axiom` without having looked | The summary now says that the output is only of what was proved now. To look at everything, `bazel clean` comes first |
| `scan_rattle.py` passed if it found no file at all | It fails |
| Five texts said more than what is proved, such as the README about the end of a connection. That one comes from the type, which the compiler does not let a program forget, and not from a contract | Each text says what it is |
| The rule about changing the message left out the consumer in Go | It has it |
| Decision 56 did not say that decision 58 changed it, and some sentences of the README, the plan and the architecture were no longer true of the three consumers | Corrected |
| Three rare differences between the consumers were written nowhere | The [page of the consumer](../consumer.md) has them |

**So the lines `no axiom` of the runs before this one do not count,** if Bazel reused the result. `scan_rattle.py` reads our own files each time, and found none. Then everything was proved from nothing, after a `bazel clean`, in 7 min 42 s, and the build printed no axiom.

**The first correction was wrong.** It was an option that Bazel 9.3.1 does not have, and it stopped every build of `rattle/`. A helper had said that it was tested, and I wrote that without testing it myself. The machine that has the compiler refused it, before the merge.

**A case of `check_outages.py` failed once,** on `main` at `566fef0`, in one of the 107. After a `docker stop` of Kafka, nothing was left to save when the log told of the outage. The program was right, and so were the tables. The test had a wrong count: it said that 15,000 records are more than two deliveries of 4 MiB, and one of them had 9,500. If all of them come before Kafka closes, nothing is left.

It did not happen again in 30 measurements, 10 of them with the other groups at the same time. In all of them the program had received 12,000 records, and saved them before it told of the outage, up to 2.5 seconds after Kafka closed the connection. So how that one run received all the 15,000 is not known. Now there are 40,000, more than four full deliveries: in 10 of those measurements, 28,000 were still left each time. With them, `check_outages.py` passed in its 107 cases, in 86 seconds.

**Not checked:** no container ran in this reading. The bodies of the proofs were not read again, nor the translations of decisions 1 to 38.

## The image of the consumer in Go

2026-12-28, in a container in the cloud with 4 cores, with Docker 29.10.2. It is the first of the three images, as [decision 44](../adr/0044-when-docker-starts-it-again.md) asks, and the other two take its form. Nothing in `go/` changed.

- **What is in it:** the program and nothing else, with no shell. It runs as a user with no name, the number 65532. The program has 19.9 MB, and the image 10.1 MB compressed.
- **How it is built:** in two steps, with the Go of `go.mod`. A list beside the `Dockerfile` says what Docker gets: four items of `go/` and nothing else, so `.env` and `.git` never go in.
- **The first form failed in the CI.** Docker got only the folder `go/`, and the `Dockerfile` was outside of it. The Compose of the CI does not read a file from outside with no permission, unless the command runs from a folder above it. Here that did not come up, with a newer Compose. Now Docker starts from the root of the project, with that list.
- **How it starts:** `consume-go`, a service of Compose with a profile of its own. A normal `up` does not start it.

**The test** builds the image, and starts it with that same service, a `.env` with quotes, and a Kafka and a PostgreSQL of its own. This is also the test that decision 44 left for the consumer itself:

| What happened | What the consumer did | What Docker did |
|---|---|---|
| 3,000 records | Saved them all, and refused the ones that it had to | |
| `docker stop` | Left with code 0, in less than 5 seconds | Nothing |
| A wrong password | Left with code 0, after one refused connection in the log of PostgreSQL | Nothing |
| `kill -9` in the middle of a part | Went on from offset 1,000, with nothing lost or repeated | Started it again, once |

- **`kill -9` goes to the process,** from outside. After `docker kill`, Docker does not start it again, since somebody asked for that end.
- **No password** is in the image or in its history, and neither is the name of the variable of one.
- **In the CI,** it is a job of its own, beside the others. Here, it takes 43 seconds, with the image built in them.
- **For the other two,** the test has a list of services: one more name goes through all of it.

**Seen failing:** ten changes, one at a time: `restart: always`, `restart: no`, a shell around the program, the user `root`, a password in the image, a network of its own, the topic not handed over, an image with no digest, another version of Go in `go.mod`, and the program leaving with code 1.

**Not checked:** a computer that really starts again, another architecture than `amd64`, and the image with limits of CPU and memory, which are of the rehearsal.

## The image of the consumer in Python

2026-12-28, in the same place. It has the form of the one of Go, and nothing in `python/src/` changed.

- **What is in it:** Python 3.15.3 on Debian, the packages of `uv.lock` with no development tools, and the code of the consumer and of the producer, since the first one uses the message and the settings of the second. It runs as `nobody`, which cannot write in the folder of the program.
- **Its size:** 68.1 MB compressed, and 283 MB on the disk. The packages have 73 MB. It is not Alpine because `confluent-kafka` has nothing ready for it.
- **The code is copied, and not installed.** To install the project would bring `hatchling` and what it needs, and `uv.lock` does not fix the versions of these.
- **`uv` only builds.** It comes from an image of its own, with a digest too, and does not go to the final one. The program starts with nothing in front of it, so the signal of `docker stop` goes straight to it.

**The test is the one of Go,** with one more name in the list. The consumer in Python passes all of it the first time: 3,000 records, `docker stop`, a wrong password, `kill -9` in the middle of a part, and no password inside. Here it takes 37 seconds. The test changed in two places:

- **A line that only takes files away may have a `*`.** The list beside the `Dockerfile` leaves out the `__pycache__` that Python makes beside the code. The lines that let something in still may not.
- **The version of Python** has to be the one of `.python-version`.

Before that, `compare_consumers.py` ran the image and `uv run consume` in its two topics, and both left the same.

**Seen failing:** 13 changes, one at a time. In the list: `.env`, `.git`, everything of `python/`, and no first line that refuses all. In the image: another version of Python, no digest, a shell around the program, the user `root`, a password, and no code of the producer. And `restart: always`, `restart: no`, and the program leaving with code 1.

**Not checked:** the same as in the one of Go. Also, the build ran here with the network of the machine, through a proxy. The normal one is in the CI.

## The image of the consumer in Rattle

2026-12-28, on the mini PC, with Docker 29.10.2. It takes the form of the other two. Nothing in `rattle/` changed, so the proofs of [pull request 129](https://github.com/nielsencampos/rattle-streaming-poc/pull/129) are of this same program.

- **What is in it:** the program and nothing else. It has 356,512 bytes, and the image 128 kB compressed. The program needs no library and opens no file, so nothing else has to be there. It runs as the user 65532.
- **Nothing is compiled in Docker.** `scripts/build_rattle_image.sh` copies the program that Bazel made to a folder that is not in Git, and builds the image. The link of Bazel goes out of the project, and Docker does not follow it.
- **The command refuses** a change with no commit, another compiler or another Rattle than the ones of `check_rattle.sh`, and a program that is missing. It also refuses a program that is older than the code, since the commit in the label would be wrong. Bazel says that, without building anything.
- **Compose alone does not build it:** with no labels, the `Dockerfile` stops with the name of the command.

**The test is the one of the other two,** with one more name in its list, and the three passed:

| What happened | What the consumer did | What Docker did |
|---|---|---|
| 3,000 records | Saved them all, and refused the ones that it had to | |
| `docker stop` | Left with code 0, in less than 5 seconds | Nothing |
| A wrong password | Left with code 0, after one refused connection in the log of PostgreSQL | Nothing |
| `kill -9` in the middle of a part | Went on from offset 1,000, with nothing lost or repeated | Started it again, once |

- **It is the first time that it runs as process 1,** which gets no signal that it did not ask for. It gets SIGTERM, since it reads it from a `signalfd`.
- **The program inside** has the same SHA-256 as the one of Bazel and as the label. A test of its own takes it out of the image and compares them.
- **The CI neither builds nor tests this image,** since it has no compiler. There the tests are skipped, and the log says why. The image is only published in Phase 7.

**Seen failing:** twelve changes in the image, one at a time: `restart: always`, `restart: no`, a shell around the program, the user `root`, a password in the image, a network of its own, the topic not handed over, another program, the SHA-256 of another file, the label of another commit, `.env` in the list of what Docker gets, and Compose without the command. The command also refused the five cases that it has to.

**Not checked:** a computer that really starts again, another architecture than `amd64`, and the image with limits of CPU and memory, which are of the rehearsal. The refusals of the command were seen by hand, and no test has them.

## The image with the compiler

2026-12-28, on the mini PC. Rattle has no ready binary, and its compiler took hours to build. So almost nobody could repeat our proofs. The image of [decision 63](../adr/0063-an-image-with-the-compiler.md) has the finished compiler and everything else that `scripts/check_rattle.sh` needs. That script did not change.

**Everything was proved from zero inside it,** with no folder and no cache of the mini PC, and with the command of the README:

| | 12 jobs, the default here | 4 jobs |
|---|---|---|
| Result | Passed | Passed |
| Time, with the downloads | 8 min 26 s | 8 min 31 s |
| Peak of memory, all processes | 18.9 GiB | 16.7 GiB |
| Disk, besides the image | 12 GB | 11.7 GB |

- **The program is the same.** The `consume` made there has the SHA-256 of the one of the mini PC, byte for byte.
- **Size:** 455 MB compressed and 1.72 GB on the disk. The biggest layer has 514 MB on the disk.
- **The isolation of Bazel** is `processwrapper-sandbox`, with no `--privileged`. It is the same as on the mini PC. It gives each action a folder of its own, but does not cut the network or hide the rest of the disk.

**What was found:**

- **The ready `antt` had the personal folder of who built it.** Cargo writes the path of each library in the program. So `antt` is made again inside Docker, in a folder that is nobody's. In our 200 `.antt` files, the two gave the same output or the same refusal.
- **There are two `antt`.** The ready one only checks the layout: none of the 1,932 actions of the proofs names it, and the package `here` was proved in a copy without it. Bazel builds the other one from the code of Rattle, and 53 of those actions use it. That one takes part in the proofs.
- **A library was withdrawn.** `serde_core` 1.0.229 left crates.io after the commit of Rattle. The lock file still brings it, but the script of Rattle that gathers the licenses does not use the lock file, and stopped. The `Dockerfile` changes a copy of that script, which now looks first at what the lock file brought.
- **The lock file changes only in the allocator,** which Rattle replaces: `mimalloc` stays at the same version, and four packages that only it used leave. No other version changes.
- **Our test of the images was too strict:** it asked for a digest also in a stage that starts from another one of the same file. Now it does not, and it still fails for a base with no digest.

**Seen failing:** a wrong proof, another compiler when it runs, a change with no commit when the image is built, and the image started without the project.

**Not checked:** another computer, a computer with only 16 GB of memory, another architecture, and the download from the registry, since the image is not published. The CI does not build it.

## The images are public

2026-12-28. The maintainer published the image with the compiler, and decided to publish the ones of the three consumers on the same day, and not only in Phase 7. A container in the cloud downloaded the four with no login, and the digests are the ones that the mini PC sent:

| Image | To download | SHA-256 |
|---|---|---|
| `tremor-consumer-rattle:phase-5` | 128 kB | `sha256:91ed75808798aee5a346b20768ae7411449196c22434397fbb2c957f7e09980e` |
| `tremor-consumer-go:phase-5` | 10.1 MB | `sha256:c5474d52ed121875dc011f23c876482f90c659a9b3902601670a32ed22ea6ced` |
| `tremor-consumer-python:phase-5` | 68.1 MB | `sha256:bdcc18c40ed1dd1e57b3ef19cf24c6bd43633b7de210b4b1257d6f727352d3a2` |
| `tremor-rattle-compiler:3237c14` | 455 MB | `sha256:d6d72292a6a29a271c6321447b57538633eeccb6dd742ddb68de988ce6195041` |

- **Personal data:** every layer, label and history of the four was searched for the personal folder, the name of the computer and the email of the maintainer, for tokens of GitHub and for the passwords of the servers, by the name of their variables. Nothing was found. The values of the passwords were not searched, since only the mini PC has them.
- **The one in Rattle ran on another computer,** downloaded, with no compiler: a container in the cloud, with a real Kafka and a real PostgreSQL. It saved a whole topic, stopped at a wrong password, and went on after being killed in the middle of a part.
- **What was missing: the licenses.** The images in Go and in Rattle had only the program, which has code of other projects inside. Those licenses ask to go with it. Now `/licenses` has them: the ones of Go and of each module, or the ones of the library of Rattle. A new test looks for them, and it failed with the two images of the table. The one in Python and the one with the compiler already had theirs.
- **The new ones have the tag `v0.3.0-rc.1`,** and passed the same search. The one in Rattle has the same program, byte for byte, and went from 128 kB to 182 kB, because of the licenses. The other two have almost the same size.
- **The CI now tests the image in Rattle too,** as the plan asked for when it became public. It downloads it by its digest, runs the same tests of the other two, and fails if `rattle/` changed after the commit of its label. So each change to `rattle/` needs a new public image. The proofs stay on the mini PC.

**Not checked:** the image with the compiler, downloaded, on another computer. Its proofs ran on the mini PC.

## The catalog of the USGS, in one file

2026-12-28, in a container in the cloud. The [rehearsal of Phase 7](../plan.md#a-rehearsal-of-phase-7) needs the same load for the three consumers. `scripts/capture_catalog.py` downloads the whole catalog, up to a day, to one file outside of Git.

- **It keeps what the USGS answered,** and not our messages. The only change is in the line breaks: each answer goes on one line. So anyone can compare the file with its origin.
- **Nothing is left out in silence.** The USGS refuses a period with more than 20,000 events, and the script asks for its two halves. Each answer says how many events it has, and the script stops if another number came.
- **It goes on from where it stopped.** Each answer is a file until the end. After an error it waits and tries again, up to five times in all.

**A real piece,** everything before 1975, took 45 seconds: 97,246 events, 7 MB compressed. It is the number that the USGS counts for the same period. The reader of the producer took all of them: none was malformed, no ID came twice, and they were in the order of time. A message has 110 bytes on average.

**The whole catalog,** up to the end of 2026-12-27, was downloaded on the mini PC on the next day: 4,937,093 events in 416 answers, 402,418,555 bytes. The USGS cut the connection once, and the script asked again by itself. The SHA-256 is in [catalog.sha256](../../measurements/catalog.sha256).

**Not checked:** whether another download gives the same bytes. It should not, since the USGS changes its events.

## The program of the rehearsal

2026-12-28, in a container in the cloud with 4 cores. `scripts/rehearse.py` does the whole [rehearsal of Phase 7](../plan.md#a-rehearsal-of-phase-7) with one command: it fills the topic with the catalog, runs the three public images one at a time, measures them and compares the tables.

- **The programs do not change.** The administrator says which schema `tremor_consumer` uses, with `search_path`, and the migrations go to the same schema. Each run has its own: `go_1`, `python_1` and `rattle_1`.
- **Each consumer has two processors for itself:** one thread of each of two cores, and the other thread of those cores stays idle. Kafka and PostgreSQL have the others. With fewer than three cores that is not possible, and the results say which ones were used.
- **PostgreSQL compares the tables,** with `EXCEPT ALL`, since millions of rows do not fit in the memory of the program.
- **Each record of the topic is looked for in the tables.** The maintainer asked how a loss would be seen, and equal tables were not enough: the three could lose the same record. Each record has a time that says its offset, and the tables keep it. So PostgreSQL looks for every offset, among the saved and the refused, and each one has to be there once.
- **The tables stay, with `--keep`,** in a PostgreSQL that is only of the rehearsal. The maintainer wants to review the data.
- **What is strange fails:** a line of the log that a good run does not have, a count that is not the one of the tables, a consumer that stands still for 2 minutes, or an exit code that is not 0.

**What came up while it was made:**

| What | What was done |
|---|---|
| Docker counted zero bytes written by PostgreSQL, which had just written its files. The Docker of this container uses the old version of the control groups of Linux | The program does not start where nobody counts, unless `--without-disk` says so |
| Docker refused `-1` as the limit of a log, which was meant to be no limit | The limit is 1,000 GB |
| A consumer gathers records for up to 5 seconds, or 1 MiB ([decision 19](../adr/0019-checkpoints-that-kafka-waits-for.md)), so the last part may wait for records that never come | That wait is counted in the total time, and the results also give it apart |

**Checked:** 15,182 real events, everything before 1944, in 25 seconds for all of it. The three saved 11,983 and refused 3,199, with equal tables, and the count of each log is the one of its tables. A test sends one consumer to a port where nobody is, and the program says what is missing.

**Not checked:** the whole catalog, the mini PC, and the bytes written to disk, which this container cannot count. A load this small does not say which one is faster.

## A notebook looks at the rehearsal again

2026-12-28, in a container in the cloud. The maintainer asked for another look at the tables of the rehearsal, in the way that they know from data work: first the shape of each table, and then the rows of the same business key side by side. [notebooks/rehearsal-phase-5.ipynb](../../notebooks/rehearsal-phase-5.ipynb) does it with pandas, and also gives the losses and the times. It only reads. Its packages are in a group of their own, so the programs and the images do not have them.

**With 97,246 real events** it found the same as the program: no difference in the four tables, and no lost record. With tables that a test changed on purpose, it counts what is missing.

**What it showed:** the results of the program give the wait before the last part, and that is not always the wait for records that never come. The last answer of Kafka may have more than one part, and in the one in Rattle the 5 seconds were one part earlier. The notebook gives the longest wait of all. It is in the total time of the three, up to 5 seconds, which matters in a run of 20 seconds and not in one of 20 minutes.

**Not checked:** the memory and the time that it needs for the 4,937,093 events.

## The rehearsal of Phase 7, with the whole catalog

2026-12-28, on the mini PC. The maintainer ran it, and then looked at the tables in the notebook. **It is a rehearsal: one run of each, always in the same order. It does not say which one is faster. The final results come only in Phase 7.**

### What it shows

**The three left the same tables, and lost nothing.** They read the same 4,937,093 real events, everything that the USGS had from 1568 to 2026-12-27. Two programs say it, each in its own way: `rehearse.py`, inside PostgreSQL, and the [notebook](../../notebooks/rehearsal-phase-5.ipynb), with pandas.

|  | Go | Python | Rattle |
|---|---|---|---|
| Saved | 4,762,990 | 4,762,990 | 4,762,990 |
| Refused: no magnitude | 171,360 | 171,360 | 171,360 |
| Refused: no depth | 1,948 | 1,948 | 1,948 |
| Refused: magnitude out of range | 795 | 795 | 795 |
| Lost, or there twice | 0 | 0 | 0 |
| Rows different from the ones of Go |  | 0 | 0 |

Only the times of the saving were left out of the comparison. No image and no program had to change during the rehearsal.

### What it measured

|  | Go | Python | Rattle |
|---|---|---|---|
| Total time | 18 min 14 s | 18 min 57 s | 19 min 52 s |
| Records per second | 4,513 | 4,343 | 4,144 |
| Processor time of the consumer | 44 s | 731 s | 131 s |
| Peak memory of the consumer | 66 MiB | 127 MiB | 28 MiB |
| Processor time of PostgreSQL | 1,071 s | 1,068 s | 1,152 s |
| Written to disk by PostgreSQL | 24.0 GB | 11.2 GB | 11.3 GB |
| Time of a batch: half take up to, and 99 in 100 up to | 222 and 242 ms | 219 and 242 ms | 241 and 267 ms |
| Between two batches, median | 1 ms | 12 ms | 1 ms |

**Corrected on 2026-12-29:** the bytes written to disk are about three times too large, since each write was counted in the three layers of the disk. The 289 MB below are about 96. The proportions between the runs are the ones that Docker gives, and the double of the first to run is probably a mistake of counting too, as most of it was in the nine runs of Phase 7 ([journal](phase-7.md#the-nine-runs)).

- **PostgreSQL is the limit.** It used almost one whole core in the three runs, so the total times are close: 9% between the first and the last. The language shows in the processor and in the memory of the consumer.
- **The time of a batch, in the log, is only the saving.** It does not have the time to decode and to check, which is where Python takes longer. To compare, use the records per second.
- **The speed goes up and down at the same places in the three,** so most of that comes from the data. In the smaller rehearsal, a batch with many refused events was faster: a refused event goes to one small table, and a good one to two large ones.
- **The memory stops growing** in the three. The one of Rattle stops in the first minute.

The numbers of each second, the whole logs and the machine are in `measurements/phase-5/rehearsal/`, as they came out. Some programs of the desktop were open during the runs.

### Questions for Phase 7

| What was seen | What is known | What is missing |
|---|---|---|
| PostgreSQL wrote twice as much to disk in the run of Go | The tables have the same size, and the log of changes of PostgreSQL almost the same. The extra goes on during the whole run, and not only at its start | The cause. Go was also the first to run, and only another order separates the two |
| A batch of Rattle takes 9% longer, during the whole run | PostgreSQL used 80 s more of processor. Rattle sends integers, and the SQL makes them decimals ([decision 56](../adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.md)) | To measure whether that is the cause |
| One batch of Rattle took 2.6 s | PostgreSQL used no processor for 2 seconds, right after it wrote 289 MB in one second. It waited for the disk | Nothing |

**What it decides: Phase 7 uses the whole catalog, with no cut.** Each run takes about 20 minutes, so the nine take about 3 hours.

### What each one cost

The same result, with a very different effort. The lines are counted as in the [metrics](../metrics.md), with the comments and without the tests.

|  | Program | Specification | Proof | Code from outside |
|---|---|---|---|---|
| Python | 1,580 lines | none | none | the clients of Kafka and PostgreSQL |
| Go | 2,663 lines | none | none | the clients of Kafka and PostgreSQL |
| Rattle | 16,179 lines | 7,289 lines | 16,999 lines | none |

**Corrected on the same day:** the line of Go said 3,401. It counted the 738 lines of `go/internal/servers`, which only the tests use.

**The line of Python is only of its own folder,** `tremor_consumer`. It also uses two files of the producer, with 383 lines: `message.py`, which reads the message, and `settings.py`. The line of Go has its own code for both. A part of `message.py` only writes the message, and the consumer does not use it.

**It is not a comparison of languages.** Python and Go use ready clients, and the one in Rattle has its own, written from zero. A good part of the difference is that. What the effort buys is in the parts that are proved, and the journals say which ones.

**Not checked:** the delay between Kafka and the table, since the time in Kafka is invented here. It needs the producer running live.

## The end of the phase

2026-12-28. The phase took from 2026-12-25 to this day. What the plan asked for, and where it is:

| Asked | Delivered |
|---|---|
| The consumer in Rattle, as a service that always asks for the password | `rattle/consumer`, with the path of the offset proved |
| The consumers in Python and Go, to check it | The three leave the same tables, also with the whole catalog |
| A crash test | The program and its servers killed, stopped and frozen: nothing lost or repeated |
| A record with no time, and how many events a second | Both above, in this page |
| The rehearsal of Phase 7 | [Passed](#the-rehearsal-of-phase-7-with-the-whole-catalog). Phase 7 uses the whole catalog |

**The audit of the end of the phase found no defect in the programs,** and two old sentences in the README: one said that the images and the rehearsal were missing, and the other that the consumer in Rattle only runs where the compiler is. Both are corrected. It read what changed since the reading before the images, and the core of the consumer in Python. It did not read the whole project again.

**A test failed twice in the CI, and its cause is not proved.** In `TestKafkaGoesAway`, of Go, Kafka did not start again, [once](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52310331833/attempts/1) after it was killed and [once](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52327688031/attempts/1) after it was stopped. Both times, the second run passed. Docker may still list a container as running for up to about 160 ms after it ends, and Compose could then leave it as it is. After the first failure nothing was changed, since 101 kills followed by a start, here, never failed. After the second one, the test waits until Docker no longer lists the container as running, and only then starts it again. `test_outages`, of Python, does the same thing and got the same wait. The failure never came outside the CI, so only the next runs there can show that this was the cause.

**Left for Phase 7:** the [three questions](#questions-for-phase-7) of the rehearsal, and the final measurements.
