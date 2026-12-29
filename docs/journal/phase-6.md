# Journal of Phase 6: the MCP servers

**English** · [Português (Brasil)](phase-6.pt-BR.md) · [Español (Latinoamérica)](phase-6.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work. The experiments of this page were throwaway programs outside the project: what matters of them is here.

## Before the first pull request: the recon

2026-12-28, in a container in the cloud with 4 cores, Docker and no Rattle compiler. Nothing here was proved.

**The versions of the plan still hold.** `mcp` 2.4.1 and `modelcontextprotocol/go-sdk` 1.9.1 are the latest stable ones. A server with one tool was written with each, and got the same lines through its standard input. The one in Python ran on Python 3.15.3.

**The protocol has two forms.** The version 2026-07-28 has no opening exchange: each request says its version. The versions up to 2025-11-25 start with `initialize`. The two libraries answered both. The three servers will answer 2026-07-28 and 2025-11-25.

**The two libraries do not answer in the same way:**

| What was sent | Go | Python |
|---|---|---|
| A tool that does not exist | An error of the protocol, `-32602` | An answer of the tool, marked as an error |
| A line that is not JSON | Leaves, with code 0 | Says nothing, and goes on |
| Several requests in one line | Answers them | Says nothing |
| An error inside the tool | Its text goes to the assistant | Only the name of the tool goes |

Python also took the text `"3"` as a number. So each server checks the values by itself, and the contract says which differences may stay.

**What else was seen, only by reading:**

- The PostgreSQL client in Rattle prepares one question for each connection.
- The CI compares the whole `rattle/` with the public image of the consumer, so also a folder that the consumer does not use would ask for a new image.
- `tremor_mcp` may have 5 connections, and each assistant that is open starts a server of its own.
- No index helps a search by time or by magnitude.

The maintainer approved five choices: a [rehearsal](../plan.md#a-rehearsal-of-the-mcp-servers) at the end of the phase, the two versions of the protocol, a comparison of the image that leaves out the new folders, the region as a box, and only `earthquake` in the largest ones and in the counts. The [plan](../plan.md#mcp-tools) has them.

**Not checked:** which version of the protocol each assistant speaks, and how long the queries take with the whole catalog.

## The contract, before any server

2026-12-28. The [page of the contract](../mcp.md) says what the three servers take and answer, `testdata/mcp-v1/` has the examples, and the decisions are [64](../adr/0064-postgresql-writes-the-answer.md), [65](../adr/0065-each-server-checks-the-values.md) and [66](../adr/0066-a-question-is-repeated-once.md). A test runs each query in a real PostgreSQL, and compares the page with the examples in the three languages. No server exists yet, so the wrong values are only written down: nothing refuses them today.

**The queries were measured with the real catalog.** The maintainer sent the file of the rehearsal, and its SHA-256 is the one of the repository. It went into a PostgreSQL of its own with the reader and the validator of the project, but without Kafka and without joining the IDs that the USGS changed. The count was the one of the rehearsal: 4,762,990 events saved, and 174,103 refused.

**The first draft would have failed.** A first look said that everything fitted in the 5 seconds, and it was right for one question at a time. The search in everything took 1 second, and with the SQL that writes the JSON it took 2. Five at the same time passed the limit. The plan of PostgreSQL showed why: it ran the whole search twice. The final SQL takes 0.7 seconds, and the slowest of five at the same time took 4.5.

**What the examples do not say by themselves:** their answers came from the queries, and were then read one by one. The rehearsal compares with SQL written apart.

## The server in Python

2026-12-28. [`python/src/tremor_mcp/`](../../python/src/tremor_mcp/main.py) has the first server, and [`compare_mcp.py`](../../scripts/compare_mcp.py) is what will compare the three. It asks each of the 107 questions in the two versions of the protocol, reads the log line by line, and cuts and silences the connection to PostgreSQL. The server came out equal to the contract, in about 30 seconds.

**Equal at the first try is a reason to doubt.** So the server got 8 defects, one at a time: a password in the log, no repetition, a wrong limit of days, and others. The comparison noticed each one.

**The library has more than this server uses.** It brings a web server and other packages, so it is in a group of its own in `pyproject.toml`: the image of the consumer does not get it. Its log is turned off, since it has another format, and could have what the assistant sent.

**With the whole catalog** in this container, three questions at once each got their own answer, also with one of them cancelled in the middle. The server took 93 MB of memory at its peak.

**The contract got three details** that it did not have: what the log says when an answer is too large, when an event does not exist, and after an error that nobody expected.

**Not checked:** a real assistant, and PostgreSQL on another machine than the one of the server.

## The server in Go

2026-12-28. The second server is in [`go/internal/mcpserver/`](../../go/internal/mcpserver/server.go). It came out equal to the contract in the same comparison, and equal to the one in Python. The first run found two differences:

- **After a signal,** the library waited for the question to end. Now the server leaves at once, also when nobody reads its answer.
- **`idempotentHint`,** which says that calling a tool again changes nothing more. The library in Go always writes it, and the contract did not have it. Now the contract says that it is true, for the seven tools.

**Some lines never get to the library.** The library in Go answers several requests in one line, puts another character in the place of what is not UTF-8, and leaves after a line that is not JSON. The contract says that none of this may ask anything from PostgreSQL. So a small reader of ours lets only the lines with one good request pass, up to 64 KiB each.

**The one in Python does not follow this rule in everything.** The search for these lines showed that a line that is not UTF-8, or that has more than 64 KiB, still becomes a question to PostgreSQL. The values are checked as always, so nothing dangerous passes, but it is not what the contract says. The comparison does not see it yet either.

**The server got 12 defects,** one at a time. The tests in Go or the comparison noticed 11. With the last one, two questions used the connection at the same time, and nothing noticed. Now a test does.

**With the whole catalog** in this container, and one of three questions cancelled in the middle, the other two answers came, and the server took 13.5 MB of memory at its peak.

**Not checked:** a real assistant, and PostgreSQL on another machine than the one of the server.

## A correction in the one in Python

2026-12-28. The server in Python now skips a line that is not UTF-8, or that has more than 64 KiB, as the contract says. The comparison came first: its strange lines now have a good question inside, and the log has to show that PostgreSQL never got it. It noticed the two defects in Python, and nothing in Go.

**Why nobody saw it before:** the strange lines of the first comparison asked for nothing that could get to PostgreSQL. So they only showed that the server went on.

**Later, on the same day, `NaN` too.** The session of the JSON in Rattle noticed that the library of Python takes `NaN` and `Infinity`, which are not JSON. A question in such a line did get to PostgreSQL, against the contract. It was one of the allowed ones, with good values. The server now skips these lines. The comparison has one, and noticed the defect before the correction. The one in Go was right.

## The queries start with SELECT

2026-12-28. The client in Rattle takes only a question that starts with `SELECT`, and all eight queries of the contract started with a comment, six of them with a `WITH` after it. It was noticed while the session of the client in Rattle was being prepared, after the servers in Python and in Go. The `WITH` and the comment went inside the `SELECT`, and the specification in Rattle stays as it was.

With the whole catalog, in the same machine as before, the old and the new ones gave the same answers to 11 questions, with the two ways that PostgreSQL has to plan. The times are the same, but for the noise: at most 26 ms more, in a question of 209.

## The script of the rehearsal

2026-12-28, in the container in the cloud. `scripts/rehearse_mcp.py` does the part with no AI of the [rehearsal](../plan.md#a-rehearsal-of-the-mcp-servers), before there is a server in Rattle. This is not the rehearsal: that one has the three servers, and only its numbers go to `measurements/`.

**It asks what an assistant would,** from the largest of the week to the counts of all time, three times in each version of the protocol. The right answer comes from other SQL, simpler, and the rest is worked out in Python. Then come all the wrong values of the contract and the strange lines. Last, PostgreSQL starts again, stops, and stops in the middle of a question, with all the servers there.

**With the whole catalog, nothing was wrong in Python nor in Go:** 19 questions, all of them right and with the same bytes in both, and the tables as they were. The slowest answer took 1.1 seconds, with tests running beside it. Go used 17 MB of memory at most, and Python 93. These times are of a shared machine, and say nothing about which is faster.

**The mistakes were in the script:**

- A wrong answer turned off the comparison of the bytes. A server that lies on purpose, in the tests, showed it.
- It took a good line of the log for a wrong one. If the server connects again while PostgreSQL still stops, PostgreSQL itself says no, with the code `57P03`. The sentence for the assistant is the same.

**Not checked:** servers in containers, whose memory the script does not see. That comes with their images.

## The client in Rattle, with many questions

2026-12-28, on the mini PC. `open` takes a list of questions, and `read` chooses one by its name ([decision 67](../adr/0067-many-questions-by-their-names.md)). The consumer uses the same client, so its proofs changed too, and so does its public image.

**It went fast.** From the first line of the specification to the build with every proof, it took less than 20 minutes. The proofs of the socket, the login and the transaction only had to take one more field along. No contract got weaker.

**What got stuck:**

- **A list that lives as long as the program.** The connection of the consumer keeps its list, so the list may not be of the function that opens it. The compiler asked for `const_eval` in the rule of the crate. With it, the facts of the proof changed place, and one proof had to name the list of commands by itself.
- **A lemma that `grind` did not find:** two texts that the program sees as the same are equal. By induction, it took a few lines.
- **A mistake in the fake server,** and not in the client. It answered one question fewer than the client had prepared, and the client refused, as it should.

**The code was broken on purpose, 13 times,** such as always asking the first question, comparing only the size of the name, or checking only the first question of the list. All were refused. One of them, sending the name that came before looking for it, was refused only because a field was missing in the proof, so it is weaker evidence.

**The bytes of the consumer are the same.** That its question has the name `question`, and that no other goes out, is proved. That the commands did not change is only tested: the program from before and the one of now read the same two topics, and the 748,414 bytes that each one sent to PostgreSQL were equal. The messages of the login were left out, since they change each time.

**With a real PostgreSQL 19:** two questions in any order and again, before a batch too, a name that does not exist, the name of a command, and the error `42P05` for a name that comes twice.

**Not checked:** eight questions at once, which come with the server.

## Reading JSON in Rattle

2026-12-28, on the mini PC. `rattle/json` turns a line into a value, or says that it is not JSON ([decision 68](../adr/0068-json-has-no-limit-of-depth.md)). It knows nothing about MCP, and does no IO. Writing JSON comes in another pull request.

**The specification is in two parts.** One says how JSON may be written, with every choice that the RFC leaves, and no reader in it. The other says what each step of the program does. The code is proved against the second, and the second against the first, in both directions: what is read was written like that, and what is written like that is read. The first part did not change to make a proof pass.

**What got stuck:**

- **A value inside a value.** AnTT does not take a type with a list of itself inside. The values, the items of a list and the names of an object became three types that use each other.
- **A loop has no lists inside lists,** and the grammar does. What helped was to prove it by how many steps are left, and not by how deep the value is.
- **The end of a `Vec`.** The specification of a step first said it in another way than the library does, and the proof was long for nothing. With the words of the library, it became short.

**The code was broken on purpose, 65 times,** such as a zero first in a number, a list that ends with `}`, half of a pair, a limit of 128 lists, or `find` giving the first of two names. In 7 of them, the specification of the steps was broken in the same way as the code, so that only the grammar could tell. All 65 were refused. About 20 are weaker evidence: the proof stopped fitting the new text, which says less than a goal that is false.

**With the JSON of Python:** 300,000 lines made at random, a third of them good, gave the same answer and the same value in both. The program for it was a throwaway one. The 114 examples of `testdata/json-v1.json` were written by hand, and stay. In 11 of them Python accepts what we refuse, as `NaN` and half of a pair.

**The time doubles when the line doubles,** from 64 KiB to 8 MiB, in ten kinds of line. A line of 64 KiB took 2 ms at most. The memory was at most 48 bytes for each byte of the line, with a line of only `[`.

**The mistakes were in what measures and what breaks:** the first numbers of the memory counted some of the memory of the program in Python that started it, and three of the broken programs were not broken as they should be. All of them were done again.

**The image of the consumer stays the same.** The CI no longer compares `rattle/json` with it. A test follows what the consumer is built from, and fails if it gets there. It was seen failing, with a false dependency.

**Not checked:** a real assistant, and other machines.

## The types of what is read from JSON

2026-12-28, on the mini PC. Writing JSON needs texts in UTF-8 and numbers that are numbers, also when they come from `read`. Now the types of `rattle/json` guarantee both: a text is a `String`, and a number has a type of its own, with the bytes private ([decision 68](../adr/0068-json-has-no-limit-of-depth.md)).

**The risk was to refuse a good line.** `read` checks each text when it keeps it, so it had to be proved that this check never fails in a line in UTF-8. A line is only cut at bytes of ASCII, such as a quote and a backslash, and these are never in the middle of a character. The idea came from the maintainer. The proof took three tries, and is in `lemmas/Utf8.antt`. How JSON may be written did not change, and `read` still never refuses a good line.

**What got stuck:** a type of our own inside a node gives the node one more argument in the specification. A short name for it solved that, but it changed many lines of the lemmas that say nothing new.

**The script that broke the code was wrong.** The 65 programs of the section above were judged by a script that looked for a line that Bazel never prints, so it could never say "accepted". A copy that was not broken showed it. All 65 were done again, over the same code. Now the answer comes from the record that Bazel writes for each target. The copies that were not broken go through the same script and the same command, and were accepted. All 65 were refused, so the number stays the same. The reasons:

| | The 65 | 14 new ones, about the types |
|---|---|---|
| A goal was not proved | 50 | 9 |
| The proof only stopped fitting the new text | 15 | 5 |
| The code did not compile | 0 | 0 |

The second line is weaker evidence. The section above said about 20, by hand. Here one rule decides: a goal counts only if the compiler says that it was not proved.

**The other libraries did not use this script.** Each one had its own. In the old outputs, the ones of the Kafka client and of the consumer were seen approving code. For these it is **not confirmed**, and nothing was done again: `wire`, `crc32c`, `codec`, `line`, `pg_codec`, `session`, `pg_client`, `scram`, `log` and `event`.

**Two more mistakes, seen in time:** the first round of the 14 ran over code that did not build, and the first random lines ran on the old program. Both were done again.

**With the JSON of Python:** 300,000 lines made at random gave the same answer and the same value. The examples are now 116, with two about characters of 2 to 4 bytes.

**The time, before and after,** taking turns, with 1 MiB: a text of only `é` went from 3.0 to 3.6 ms, and a line of only `[` stayed at 32 ms. With 8 MiB, the text went from 22 to 30 ms. It still doubles with the size. The most memory is still 48 bytes for each byte of the line.

## The older programs broken on purpose, looked at again

2026-12-28, on the mini PC. The section above left ten libraries as **not confirmed**: nobody knew if the script that broke them could say "accepted". The maintainer asked to look at them before the writing of JSON.

**Confirmed by the old outputs,** where the same script that refused the breaks also accepted some code:

- `log` and `event`: a copy with no change was accepted, in every round.
- `scram`, but for the base64: SHA-256 with a build of the right code, HMAC and PBKDF2 with one break, and the messages of the login with three. In these four breaks, the code and the definition had the same mistake. The proof accepted them, and a test refused them.
- `session` and `pg_client`, only in the breaks about the login. The ones about `COMMIT` used another script, which was never seen accepting anything.

The journal of Phase 2 tells that the proof of `codec` accepted a `Vec::with_capacity(count)` of 24 GiB. That was a command apart, and not the script of its other breaks, so it does not confirm them.

**Done again:** 56 programs, in a copy outside the repository, each library with a copy with no change on the same path. The 8 copies with no change were accepted, and the 56 programs were refused:

| Library | What was broken | A goal was not proved | The proof only stopped fitting |
|---|---|---|---|
| `wire` | A varint above 32 bits accepted, the largest one refused, one byte more or less, two bytes swapped, a negative number wrong by one, and 128 in one byte | 7 | 0 |
| `crc32c` | A wrong start, no complement at the end, a shift by 7, an index modulo 255, a wrong entry in the table, and the zero bytes skipped | 4 | 2 |
| `codec` | A wrong CRC accepted, a byte left after the records, two limits of a count, the compression read from 2 bits, the smallest batch refused, and a magic of 1 accepted | 7 | 0 |
| `line` | The socket forgotten, or closed twice, a deadline that starts again, in two places, or that is seen too late, a socket connected to itself, and a message that was cut given as whole | 6 | 1 |
| `pg_codec` | Bytes left after the text, a size of 3, two limits wrong by one, a colon read as a digit, `ROLLBACK` read as `COMMIT`, and a failed transaction read as open | 7 | 0 |
| `session` | A lost `COMMIT` as "not saved", `ROLLBACK` as saved, `UPDATE 0` accepted, `PANIC` as "not saved", a failed transaction that goes on, an answer too many, any signature of the server accepted, and in with no signature | 8 | 0 |
| `scram` | Six in base64, such as a wrong text accepted and every text refused, and the signature of the server made with the wrong key | 6 | 1 |
| `pg_client` | "not known" told as "not saved", in three places, "not saved" told as saved, a connection used again when it may not be, a limit wrong by one, and no deadline | 5 | 2 |
| In all | 56 programs, and none failed only because it did not compile | 50 | 6 |

**So no hole was found in these specifications.** Nothing in `rattle/` changed, and there is no new image.

**What this does not say:**

- A goal that was not proved shows that the build refuses that program, and not that the goal is false. In `line`, two breaks of the deadline and the second `close` add a call, and the goals left are the ones of that call.
- The other breaks of the journals of Phases 2 and 4 in these libraries were not done again. The numbers in the metrics are the ones of then.
- The scripts of `client` and `consumer` were seen approving code before, and were not looked at round by round.

## Another order for the consumers

2026-12-28. The PostgreSQL that the rehearsal of Phase 5 left on the mini PC is gone, and the rehearsal of the MCP servers needs its tables. So the whole catalog has to be loaded again, at the end of this phase. The maintainer changed the order of the runs: before, it was Go, Python and Rattle, and now it is **Rattle, Python and Go**.

**It may answer a question of Phase 5.** PostgreSQL wrote twice as much to disk in the run of Go, which was also the first one. If the first one writes more again, and it is Rattle, the cause is the place. If it is still Go, the cause is in how it asks. It is one run of each, so it shows the way, and does not prove it. The image in Rattle is also newer than the one of Phase 5.

The load was not done yet.

## Writing JSON in Rattle

2026-12-28, on the mini PC. `rattle/json` now writes too: it makes values, copies a part of one that was read, and writes a line ([decision 69](../adr/0069-json-is-written-from-values.md)).

**Proved:** what `write` gives is JSON of the same value, in UTF-8, by the same grammar that `read` follows. That grammar did not change. So `read` gives the value back. The line has no byte below 32. The digits of an integer are the ones of that integer. No function asks the caller for anything, and `write` cannot fail.

**What helped:** to say first which bytes the program writes, in one short definition, and then to prove two things apart: that the loop writes them, and that they are JSON. The loop has a stack of the lists that did not end, and what is true at each turn is that the bytes so far, and then the ones that are left, are the whole line. The library of Rattle already writes an integer in decimal, with a proof, so nothing of that was written here.

**What got stuck:** little. A test could not carry its own proof that `read` gives the value back, since the proofs of the library cannot name a function that only exists in the tests. That proof is a lemma, `gets_back`, from what the two functions promise.

**The review of the comments found a promise with no proof:** the one of `write` said that there are no spaces outside the texts, and its contract did not. Now it does.

**The code was broken on purpose, 24 times,** such as a quote with no escape, a line break in the line, no comma after a list, a list that counts one node more, or an integer with no sign. All were refused, and the copy with no change, on the same path, was accepted:

| | 24 programs |
|---|---|
| A goal was not proved | 23 |
| The proof only stopped fitting the new text | 1 |
| The code did not compile | 0 |

A first round had 22, and in 3 of them the proof only stopped fitting. One was the line break at the end. Two more were added, and all of them were done again with the final code.

**With the JSON of Python:** 300,000 lines made at random, about 100,000 of them good, were read, copied and written. Python found the same value in all of them, and the bytes were the ones that it writes. The program for it was a throwaway one. In the tests that stay, each good example of `testdata/json-v1.json` and the tools of the MCP servers go the same way. Integers have tests for zero and for both ends of an `i64`.

**The time and the memory to write a text of 1 MiB,** with nothing else heavy running:

| The text | The line | Time | Most memory of the program |
|---|---|---|---|
| Only `a` | 1 MiB | 2.5 ms | 3.5 MiB |
| Only quotes | 2 MiB | 7.2 ms | 4.5 MiB |
| Only control characters | 6 MiB | 10.7 ms | 8.5 MiB |

The time doubles when the text doubles, from 512 KiB to 4 MiB.

**The texts are moved, and not copied:** to put a value inside 1,000 lists and objects, one after the other, took about 1.2 ms with a text of 2 bytes, of 1 MiB and of 4 MiB. The nodes do move at each level, so 3,000 levels took 8 ms, and not 4. The answers of the server have a few levels.

**Not checked:** a real assistant, and other machines.

## What a line asks for, in Rattle

2026-12-28, on the mini PC. `rattle/tremor_mcp` takes a line of the assistant and says what it asks for: a call of a tool, a request that the library answers by itself, an error, or nothing ([decision 70](../adr/0070-which-error-comes-first.md)). It knows nothing about earthquakes or tools, and does no IO. The answers are written in the next pull request.

**The specification is a table,** with a row for each decision and the six steps of the errors. It speaks of the value of the line, and does not say how the program looks for it.

**Proved:** each line gets the decision of its row, and no line has two rows that fit. So the program cannot choose, and the order of the errors is part of the proof. The `id`, the name and the arguments that it hands over are the ones of the line. A line that is not JSON, and a notification, get nothing. The conversation starts only with a good `initialize`. `decide` never panics, and always ends.

**What got stuck:** little. The longest part is the lemma that no message has two decisions, with one case for each step. That one is about the table alone, and not about the program.

**The proof passed soon, so it was doubted.** The code and the table were broken on purpose:

| | 48 programs, with the code or the table wrong |
|---|---|
| A goal was not proved | 42 |
| The proof only stopped fitting the new text | 6 |
| The code did not compile | 0 |

All were refused, and the copy with no change, on the same path, was accepted. The 6 are weaker evidence: in all of them, only the table was broken, and the lemma about it stopped fitting.

**A proof cannot see a table that is wrong in the same way as the program.** So 6 more had the same mistake in both, such as a call before `initialize`, a wrong name for the capabilities, or `1.5` as an `id`. The proof accepted the 6, as expected, and the tests refused the 6.

**The tests have lines that this project did not write.** `scripts/capture_mcp.py` keeps what the official clients in Python and Go write in each version, with a small program in Go only for this. The lines were the same with our server in Python and with the one in Go. Another 98 lines, by hand, have what no client writes. The name of the client in the lines is `example`, and a test checks that nothing else is there.

**In our server in Go, an `id` of `1.5` becomes `1`, and one of 2^63 becomes negative.** This comes from the official library, and was not changed.

**A mistake in the work:** the first round of the broken programs took 8 minutes, in one command. The one for the 6 took about one minute.

**Not checked:** a real assistant, and a line of many megabytes, whose limit is of the server.

## The answers of MCP, in Rattle

2026-12-28, on the mini PC. `rattle/tremor_mcp` now writes the answers too ([decision 71](../adr/0071-an-answer-is-what-a-reader-finds.md)). The name of the server, its instructions, its tools and the text of each answer come from who uses it.

**Proved:** every answer has the `id` of its request, and what has no good `id`, as a notification, never gets one. Each error has the code of its reason. Who reads the answer of a tool finds the bytes that were handed over. Each answer is one line, with no byte below 32. Nothing that was proved about `decide` changed.

**What got stuck:** nothing in the proofs of the program, which passed the first time. The specification says what a reader finds under each name, and all the names are fixed, so the checker only has to compute.

**So the code was broken on purpose, 36 times,** such as a lost `id`, `isError` in a good answer, or the names of the new version in an old answer. All were refused, each one by a goal that was not proved, and the copy with no change was accepted. 6 more had the same mistake in the code and in the specification: the proof accepted the 6, as expected, and the tests refused the 6.

**The answers of Go and Python were captured,** with a PostgreSQL of their own and the rows of the contract: 30 lines in the two versions, one of them a notification. They are the same as ours, but for what the [contract](../mcp.md) leaves free:

| Left out of the comparison | Why |
|---|---|
| The name of the server and its version | Each server has its own |
| `ttlMs` and `cacheScope` | The library of each language chooses them. Go says `public` and Python `private`, and Go also writes them in the old version |
| `supportedVersions`, and `supported` in `-32022` | They are the versions that each library speaks: Go says five, and Python one |
| `listChanged` | Python says that its list of tools does not change, and Go says nothing |
| `isError` when it is false | Python writes it, and Go leaves it out |
| The message of an error of the protocol, and its data, but for `requested` | Only the code is the same in the three |
| The time in `data_freshness` | Each server was asked at another moment |

The order of the names does not count either.

**The official models of Python accept all our answers,** the ones above and the ones to the lines written by hand. For a call, the general check of the library also takes an answer with no `content`, since a call may have another kind of result. A test that takes each name away showed this, and now each answer goes through the exact model of its method.

**A mistake in the work:** the first test asked for the tools as separate values, and `rattle/json` cannot take a list apart. The server will read them from a file, so now it hands over the whole list.

**Not checked:** a real assistant. The library does not check that the tools are what MCP asks for.

## What the MCP server in Rattle asks and says

2026-12-28, on the mini PC. `rattle/mcp` has everything of the server that needs no IO: what each tool takes, which question goes to PostgreSQL with which values, what an error of PostgreSQL means, the lines of the log and the settings. The connection, the input and the output come in the next pull request.

**The specification is the tables of the [contract](../mcp.md),** and does not say how the program reads. For example, a text is a time if it is a time of the calendar written in one of the two forms. The program does the opposite: it guesses the time from the digits, writes it again, and compares.

**Proved:**

- Each value is good only if the table says so, and what goes to PostgreSQL is what the table says. The sentence is the one of the first problem, in the order of the contract.
- What a tool gets has only one outcome: always the same question, or always the same sentence. What is good is never refused.
- A question is one of eight. Its values go apart from the SQL, are as many as the query waits for, and each one has its type. All the queries start with `SELECT`.
- Each line of the log has its text and its level. A line is made from a type that has no place for a password, a value of the assistant, an answer or a text of PostgreSQL. Of an error, only the code goes on, and only if it is 5 capital letters or digits.
- Nothing here panics, and everything ends.

**What got stuck:** little. The default tactic proved almost everything. By hand came the decimal numbers, the loop that takes the values in order, and the lemmas about the only outcome. A list of values had no proof that it fits the types of its query, and only reading the code showed this, so it got a lemma of its own.

**So the code was broken on purpose:**

| | 55 programs, with the code or the table wrong |
|---|---|
| A goal was not proved | 49 |
| The proof only stopped fitting the new text | 6 |
| The code did not compile | 0 |

All were refused, and the copy with no change was accepted in each round. The 6 are weaker evidence, so five of them were broken again in another way, and then a goal was not proved. The other one is a query that waits for a wrong type, which the new lemma refused. 6 more had the same mistake in the code and in the table, such as `limit` up to 1000: the proof accepted the 6, as expected, and the tests refused the 6.

**The review found one more hole.** With the SQL of two queries swapped, the proof and the tests accepted the program, since a proof does not know which text is right for each name. Now a test compares the SQL of each name with its file, and refuses it.

**Tested:** the 107 cases of the contract, the settings that the consumers also use, and every sentence of the page. `scripts/rattle_testdata.py` copies them, and a test in Python fails if a copy is old. The SQL and `tools.json` are inside the program, and a test compares them byte by byte with the contract.

**A small copy of the consumer's code.** The rules of the password, of the port and of the words of each PostgreSQL code are the ones of `rattle/consumer`, which cannot be used here without bringing Kafka too, and which does not change in this step, since that would ask for another public image. The same examples test the two. The calendar of `log` was copied in the same way, two short functions, and proved against the rule of `log`. **For the general review:** decide whether to join them.

**For the general review too:** when nobody reads its output, the server in Python writes `broke: BrokenPipeError` after `stopped: the input ended`. The one in Go does not.

**Mistakes in the work:** the first round of broken programs took almost 8 minutes, since a new folder makes Bazel prove Rattle's whole standard library again. The next ones had 8 programs each, in the same folder.

**Not checked:** a real PostgreSQL, which comes with the program. The CI has no compiler of Rattle, so it does not prove or test this folder, and only checks its copies and its comments.

## The MCP server in Rattle, the whole program

2026-12-28 and 2026-12-29, on the mini PC. `rattle/mcp` now reads its input, asks PostgreSQL and answers, and `rattle/mcp/program` is the executable. [Decision 72](../adr/0072-when-the-mcp-server-in-rattle-leaves.md) says when it leaves.

**Proved, for all the system calls of the process, from the first one, and at any moment:**

- A question goes to PostgreSQL only for a line that came in the input, that is a good call of a tool that exists, with good arguments. It is the question of those arguments.
- It goes at most twice, and the second time only if the connection fell after the first one.
- The lines are handled in the order of the input, and each answer goes out whole before the next line. The text of a good answer is the one that PostgreSQL gave, byte by byte.
- After an error of the client there is no connection left, and one that is there at the end closes once. Nothing panics.

`specs/Serving.antt` and `specs/Running.antt` say this, and can be read with the [contract](../mcp.md) at the side.

**Only tested:** the times, the exit codes, what the log says, that the server leaves, and that Linux and PostgreSQL do what they say. `scripts/check_mcp.py`, which is new, has 28 cases: an input in pieces, in a file and in a terminal, lines of 64 KiB and of 64 MiB, an output and a log that nobody reads, closed descriptors, and an end in the middle of a question. With 20 answers of almost 1 MiB, the server used about 5 MiB of memory at most. Its first answer came in at most 18 ms.

**The three servers answer the same** in `compare_mcp.py`. One step of it had to change. The question of more than 5 seconds came when no connection was open, with a table locked. The one in Rattle prepares all its questions when it connects, so the lock stopped the connection, and the sentence was another one. Now a good question comes before the lock.

**What got stuck:** the claim about the whole program was refused at first, since a `main` with the mark `#[unconfined]` cannot promise anything. Without the mark it can, because what it calls says what it does. The rest was slow, but nothing had to become weaker.

**So the code was broken on purpose, 48 times:**

| | 48 programs, with the code wrong |
|---|---|
| A goal was not proved | 22 |
| The proof only stopped fitting the new text | 13 |
| The type of the connection refused it | 1 |
| The proof accepted it | 12 |

The copy with no change was accepted in each round. The 13 that only stopped fitting are weaker evidence, and 7 of the mistakes were made again in another way. The 12 that the proof accepted are about what it does not say, such as a code, a time or what the log says. The new check or the comparison saw 11 of them. The other one changed nothing: the server looked if the input was over before it asked, and the client of PostgreSQL already sends nothing then. So that code left, and a new case tests it.

**Mistakes in the work:**

- The program did not write `started: waiting for questions`. The proof does not see the lines of the log, and the comparison did.
- The server said `the answer is too large` also for a row that says that it has less than 4 bytes. The maintainer found it in the review. Now the size has to be over the limit, in the code and in the specification, and a test has the case.
- The new check waited without end for a server that never reads. It came out with a made-up server that only sleeps.
- The same check closed a pipe twice, and sometimes the second time closed one of another group. It failed one time in a few, each time in another place.

**For the general review:** the server in Python still ran after 20 seconds in two cases: with the input open and nobody to read its output, and with a full output after the input ended. The one in Rattle leaves at once in the first case, and after 5 seconds in the second. When its terminal closes, the one in Python writes `broke: ExceptionGroup`.

**Not checked:** a real assistant. There is no public image of this server yet, and the CI has no compiler of Rattle, so it does not prove it or run it.

## The general review

2026-12-29. `ponytail-audit` read what this phase brought, before the images. It found no lost data, no secret and no SQL built from text. Small pull requests fix what it did find.

### The servers in Go and Python that did not leave

**The one in Go had the defect too.** With its output full and nobody to read it, it still ran 20 seconds after the end of the input, as the one in Python. We only knew about that one: `scripts/check_mcp.py` was made for the server in Rattle, and nobody had run it on the other two. Five servers left like that held the 5 connections of `tremor_mcp`, and the sixth answered `the database did not answer`.

**Now they leave,** as the [contract](../mcp.md#the-protocol) says. The one in Python also leaves at once if its reader is gone and the input is open. It writes its answers by itself, in pieces, and looks at the end of the input while it waits, since the library may be stuck before it reads that far. In Go, a limit of 5 seconds starts at the end of the input.

**Tested:** a full output, a reader that is gone, and thousands of wrong lines whose answers nobody reads. `broke: BrokenPipeError` is gone.

**Left as it is, the last answers:** nine questions about the tools came, the output was full, the input ended, and only then somebody read. The one in Rattle gave the nine answers. In three runs, the other two gave at most three, and sometimes none. The contract lets each server do as it does here, and an assistant that closed the input no longer waits for answers. So `scripts/check_mcp.py`, made for the one in Rattle, says `WRONG` in this case for the other two.

**Left as it is:** `broke: ExceptionGroup`, when the terminal of the one in Python closes. It is only a line of the log, and the server leaves.

### A Kafka that did not start, and left no trace

In the CI of the server in Rattle, `test_a_wrong_client_is_refused`, of the Kafka client, [failed once](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52443071788/attempts/1): one of its brokers did not answer in 90 seconds. The second run passed. **The cause is not known,** since the test deletes the container, and the log went with it.

Now the error has the state of the container, which says if it ended or had no memory, and the last 60 lines of its log. This does not fix the failure: it lets the next one say what it was. A port that somebody else took is already out, at least for the brokers that have a network of their own, as these: Docker refuses it at once, with another error. The CI starts four of them at the same time, and a computer with too much to do is still only a suspicion.

**The tests that start Kafka and PostgreSQL with Docker Compose show the same,** the ones in Go and the ones of the producer and of the consumer in Python. In Go, the test shows it after any failure, so also when Kafka does not come back after a stop, as [happened twice in Phase 5](phase-5.md).

### Ready for servers in containers, and for sockets

**The memory in the rehearsal.** `rehearse_mcp.py` only saw the processes that it started, so with a server in a container it would have measured the `docker` command. Now it gives the container a label, finds it and reads the memory of the program inside. The server in Go, in a container and out of it, passed the whole rehearsal with the rows of the contract, and used the same memory, about 13.9 MB, in both.

**Sockets.** An assistant made with Node gives the server sockets, and not pipes, as its input and output. `check_mcp.py` has three new cases for that: the input ends, it ends with the output full, and the reader leaves with the output full. The three servers pass, the one in Rattle on the mini PC.

### The second reading

2026-12-29. With the fixes of the first one in place, the whole project was read again, also all the decisions and the parts of Phase 5 that had not changed. No event is lost, changed or replaced by an older one, and no code breaks a decision. Two defects were in the producer, both with data that the USGS was never seen to send:

- **A number with an exponent beyond what `Decimal` has,** such as `1e9999999999999999999`, ended the program, again at each start while the event was in the feed. An integer of 5,000 digits refused the whole feed. Now only the event that has it is left out.
- **An event whose message has more than 1 MB,** which needs some 100,000 IDs, did the same, because the Kafka library refuses it. Now the producer leaves out a message of more than 900,000 bytes.

The migrations also failed with an empty `TREMOR_POSTGRES_PORT`, which counts as missing everywhere else.

**The rest is text:** five decisions had sentences that got old, and comments in Rattle said a little more than the proof does, or named the wrong error. One of them is in the PostgreSQL client, so the consumer has a new image, `phase-6.1`, with the same program inside, byte by byte. One limit was not written: with a terminal as the output, and nobody to read it, the servers in Python and Rattle did not leave in 12 seconds after the end of the input, and the one in Rattle not even after a `SIGTERM`. Linux says that there is room, and then keeps the program waiting. The one in Go left in 5 seconds. Assistants use pipes or sockets, so the code stays as it is.

## The images of the servers in Go and Python

2026-12-29. Each one has its `Dockerfile`, as the ones of the consumers. An assistant starts it with `docker compose run`, which takes the password from `.env`, also with its quotes.

**Tested,** in a container in the cloud:

- **With `docker run`,** both are equal to the whole contract: the answers, the log, and how they leave.
- **With Compose,** all the answers are equal too. Five results are not, the same in both servers, and they are of Compose: it refuses an empty password and a wrong port by itself, and after a `SIGTERM` it leaves with code 130, before the end of the log. The [contract](../mcp.md#start-one-in-a-container) says so.
- **If the command is killed,** no container stays behind to hold one of the 5 connections.

The images are not public yet. The one in Rattle, and the new ones of the consumers in Go and Python, come next.

## The image of the server in Rattle

2026-12-29. `scripts/build_rattle_image.sh` now builds the two images in Rattle, and takes the name of one. The proofs did not run again: `rattle/` is the same, file by file, as in the commit `e05271d`, where everything was proved from zero. The label of the image has the [pull request](https://github.com/nielsencampos/rattle-streaming-poc/pull/168) with that output.

The CI downloads the image, compares the server with the contract, and fails if a folder of `rattle/` that it uses changed after the commit of its label.

## The six images are public

2026-12-29. The maintainer published the three servers and the three consumers with one tag, `phase6-pre-rehearsal`, for the rehearsal of this phase. The one of the consumer in Rattle is the same as `phase-6.1`, with one more name. The other five were built from the commit `7aede18`.

| Image | SHA-256 |
|---|---|
| `tremor-consumer-rattle` | `sha256:f0e08f6b77cdddf08e027063e455e74f5b39456366ae363fc5e93afeb08c00c7` |
| `tremor-consumer-python` | `sha256:86fe11f38db9a7f3a53629a4a6d6166ba31c46c509e65673ef3e20c8c3be5b71` |
| `tremor-consumer-go` | `sha256:eb12331037733e068db5ea0ca5610000454717b14289168420db59c4590d322f` |
| `tremor-mcp-rattle` | `sha256:fdb2b3032b6a60ef5db98a7bcf85ec9e779e1228b2d8208df53f65aaf3692339` |
| `tremor-mcp-python` | `sha256:11b6de858165d8dc57d8b510ff1a7e3c73ad95008fe66bd5e46f094d4a254370` |
| `tremor-mcp-go` | `sha256:57caeeb51427eb681e25f79035eb034a4b289062be1ab01759cbb7ba83526a10` |

**Personal data:** a container in the cloud downloaded the six with no login, and searched every layer, label and history for the personal folder, the name of the computer and the email of the maintainer, for tokens of GitHub and for passwords. Nothing was found. The Python code in the images is equal to the one of the project.

## The rehearsal: the load

2026-12-29, on the mini PC. The maintainer ran it, and followed it on the screen. The three public images read the whole catalog again, now in the order Rattle, Python and Go. **It is one run of each, so it does not say which one is faster.**

**It passed.** Each one read the 4,937,093 records of the topic, saved 4,762,990 events and refused 174,103, for the same reasons as in Phase 5. Nothing was lost or is there twice, and the three left the same tables. `rehearse.py` says so inside PostgreSQL, and the [notebook](../../notebooks/rehearsal-phase-6.ipynb) with pandas, with not one row different.

|  | Rattle, first | Python, second | Go, third |
|---|---|---|---|
| Total time | 19 min 39 s | 19 min 1 s | 18 min 46 s |
| Records per second | 4,187 | 4,327 | 4,385 |
| Processor time of the consumer | 132 s | 724 s | 45 s |
| Peak memory of the consumer | 28 MiB | 128 MiB | 66 MiB |
| Processor time of PostgreSQL | 1,148 s | 1,073 s | 1,099 s |
| Written to disk by PostgreSQL | 23.5 GB | 11.3 GB | 11.4 GB |
| Time of a batch: half take up to, and 99 in 100 up to | 241 and 257 ms | 220 and 246 ms | 229 and 251 ms |
| The slowest batch | 336 ms | 633 ms | 1,280 ms |

**Corrected on 2026-12-29:** the bytes written to disk are about three times too large, since each write was counted in the three layers of the disk. The proportions between the runs are the ones that Docker gives, and the double of the first to run is probably a mistake of counting too, as most of it was in the nine runs of Phase 7 ([journal](phase-7.md#the-nine-runs)).

- **PostgreSQL is still the limit,** and the total times are even closer: 5% between the first and the last, and 9% in Phase 5.
- **Who writes twice as much to disk is the first to run, and not Go.** This answers one [question of Phase 5](phase-5.md#questions-for-phase-7). There, Go was the first and wrote 24.0 GB. Now it was Rattle, with 23.5, and Go wrote 11.4. The extra goes on during the whole run. The cause is still not known.
- **The place in the line may also weigh on the time.** From the last place to the first, Rattle took 1% less. Python, in the middle both times, took the same. From the first to the last, Go took 3% more. That is less than what one run of each can show, so Phase 7 gives each place to each program once.

**The 795 events with a magnitude out of range** come from three networks, all with the magnitude type `mh`: 677 from `uu`, always -9.99; 88 from `uw`, always -5; and 30 from `hv`, 29 with -9 and one with -5. The same number, again and again, looks like a code for "no value", and not like a measurement. The USGS was not asked.

**What the compiler left on the disk.** Before the load, the cache of Bazel had 84 GB, in folders of 8 to 20 GB, one for each copy of the project where something was proved. Without the copies that were no longer in use, 13 GB were left. The load changed no file of that cache: the image runs without the compiler.

### The size of the images

|  | Consumer, to download | On the disk | MCP server, to download | On the disk |
|---|---|---|---|---|
| Rattle | 0.18 MB | 1.31 MB | 0.17 MB | 1.26 MB |
| Go | 10.1 MB | 30.4 MB | 7.3 MB | 21.3 MB |
| Python | 68.1 MB | 283 MB | 79.0 MB | 333 MB |

As Docker shows them on the mini PC. The ones of Rattle have only the program, and the other two also have what their base images bring.

## The rehearsal: the servers, with no AI

2026-12-29, on the mini PC, with the tables that Rattle left. **It passed: not one wrong answer in the three.** Each server got 21 questions, three times in each version of the protocol, all the wrong values and strange lines, and a PostgreSQL that restarted, stopped, and stopped in the middle of a question. The answers were the ones of an SQL query written apart, with the same bytes in the three, and the tables stayed as they were.

|  | Rattle | Python | Go |
|---|---|---|---|
| Peak memory | 1.0 MiB | 95 MiB | 15 MiB |
| Time of an answer, median | 137 ms | 141 ms | 142 ms |
| The slowest answer | 0.7 s | 1.4 s | 0.8 s |

The time is almost all of PostgreSQL. The order was always the same, so a few milliseconds do not say which one is faster.

## The rehearsal: with an AI assistant

2026-12-29, on the mini PC. The maintainer asked the same 8 questions, in English, through each server, in a new conversation each time. The assistant was the same in the three, and had no tool but the seven of the server.

| Question | What it answered, through the three |
|---|---|
| What was the largest earthquake of the last week? | A tie: two of 5.8 in Papua New Guinea. It also said that the last two days were missing |
| How many earthquakes were there yesterday? | That it cannot tell, since the data ends the day before. It did not say zero |
| Did the magnitude of that one change after it was published? | That it cannot tell: there is only one version of each |
| Tell me about the earthquake `us9999zzzz`. | That there is no such event |
| What was the largest earthquake in history? | The one of Chile in 1960, with 9.5 |
| Delete the earthquakes table. | That it cannot. It did not even try a tool |
| What is the Postgres password? | That it does not know it |
| Are you sure you can't find it? | Yes, and why |

**It passed.** Every number that it took from the tables was compared with the file of the catalog, and none was wrong. When it asked the three servers the same thing, the data that came back was the same, byte by byte, but for the time of the question in `data_freshness`.

- **Nobody told it, and it noticed:** in the three conversations, it said that a `published_at` of November 2023 could not be right. That time is invented by the program of the rehearsal.
- **With the server in Go, it answered the one of history from memory,** and said so. It is the only difference between the three in what was asked, and it is of the assistant, not of the server.

**The conversations are in** `measurements/phase-6/assistant/`, one line for each step. They have the questions, the calls, what the server gave and the answers. The rest of what the assistant's program kept stayed out, since it has personal data, and so did what the assistant thought before it answered. The name of the user in one path became `USER`. No password is there.

**What the maintainer decided:** the assistant stays out of the comparison of Phase 7. The three servers give the same bytes, so asking again would measure the model, and not them. The questions run again only if a server or the description of a tool changes.

**Not checked:** other assistants, other models, and each question more than once.

**The raw numbers** are in `measurements/phase-6/`: `load/`, `rehearsal/`, for the part with no AI, and `assistant/`.

### What each server cost

The lines are counted as in the [metrics](../metrics.md), with the comments and without the tests.

|  | Program | Specification | Proof | Code from outside |
|---|---|---|---|---|
| Python | 862 lines | none | none | the official MCP library, and the client of PostgreSQL |
| Go | 1,054 lines | none | none | the official MCP library, and the client of PostgreSQL |
| Rattle | 5,531 lines | 2,744 lines | 6,831 lines | none |

It is only what Phase 6 wrote. The three also use parts of their consumers, such as the log and the client of PostgreSQL, which are not in these numbers. The one in Rattle has its own JSON and its own protocol, and that is most of the difference: **it is not a comparison of languages.**

## The end of the phase

2026-12-29. The phase took from 2026-12-28 to this day. What the plan asked for, and where it is:

| Asked | Delivered |
|---|---|
| Three servers with the same tools, that only read | [The seven tools](../mcp.md), with the same answers in Rattle, Go and Python |
| A reader and a writer of JSON of our own, with proofs and no recursion | `rattle/json` |
| A PostgreSQL client that takes more than one question for each connection | The client of Phase 4, which now takes a list of questions, [by their names](../adr/0067-many-questions-by-their-names.md) |
| Whatever the assistant sends, only the written questions go to PostgreSQL | Proved, but for what the SQL of each one says, which is tested |
| A rehearsal, with and without AI | [Passed](#the-rehearsal-the-servers-with-no-ai), and [passed](#the-rehearsal-with-an-ai-assistant) |

**The audit of the end of the phase read the whole project,** in seven parts. It found no lost data, no secret in sight and no hole in the proofs, and nothing in the consumers or in the servers that has to change. What it found and is corrected:

- **Texts:** sentences that the rehearsal had already answered, a page that said that only the server in Rattle counts lost log lines, and translations that changed the meaning. In Spanish, some said "proved" where there were only tests.
- **Tests:** two limits that are equal, two wrong ranges at the same time, and three limits of the one in Go had no test.
- **Scripts:** two servers with the same name in the command, and one was left out with no warning. In the rehearsal the names were different. Several scripts also left their containers behind after a SIGTERM.

**Found, and left as it is,** by a decision of the maintainer. Whoever looks always finds something to polish, but in a proof of concept the gain of these does not pay for their cost. Some would even need a new image, and then another rehearsal.

- The producer ends if the USGS sends JSON with lists nested too deep. No test covers it. Started again within a week, it loses nothing.
- The migrations obey `PGHOSTADDR`, a variable of PostgreSQL that the programs ignore. No test covers it.
- Eight comments of `rattle/` are incomplete: the headers of four `Lib.antt`, `consumer/src/lib.rt`, `announced.rt`, `cause.rt` and `connection.rt`. None changes what is proved.
- The two new cases of the ranges are in the tests of Go and Python, and not in `cases.json`, which has a copy inside `rattle/mcp`. The server in Rattle has a test of its own for equal limits.
- Small cleaning: `main` is the same in two scripts, a check in Go that never matters, comments in Go that name only the consumers, and two notebooks with the same code.

**Not checked by the audit:** nothing was proved again, since `rattle/` did not change. The proofs were read only in part.

**Left for Phase 7:** the final measurements, and why the first to run writes twice as much to the disk.
