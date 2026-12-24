# Journal of Phase 2: the Kafka codec

**English** · [Português (Brasil)](phase-2.pt-BR.md) · [Español (Latinoamérica)](phase-2.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work, on the maintainer's mini PC, where the compiler of Rattle was built in Phase 0. So the times are of that machine. The lines and times of each module are in the [metrics](../metrics.md).

## Before the first pull request

2026-12-23. The checks came first, without changing anything in the project.

- **The compiler is the one of Phase 0.** Its SHA-256 is still `f33002fb…5747e0`, and `~/rattle` is at the pinned commit, with no change.
- **Bazel was missing.** The mini PC built the compiler with Cargo, as the bootstrap does, and Phase 0 proved `here` in the container. So this machine never had Bazel. With the maintainer's approval, the official Bazel 9.3.1, the version of `rattle/.bazelversion`, went into `~/.local/bin`, checked by the SHA-256 of its release.
- **The first proof of `here` here took 5 min 41 s,** from an empty cache. Almost all of it was the library: the theorem of `core` alone took about 4 minutes. The proof of `here` itself takes seconds. Bazel downloaded the Rust that Rattle pins, about 800 MB, and compiled nothing with it: the rules use the compiler of `~/rattle` as it is.
- **The Python of the project was missing.** `.python-version` asks for 3.13.18, and the uv of this machine, 0.12.23, does not know that version. The CI uses uv 0.14.0. The local checks ran with Python 3.13.16, which `pyproject.toml` accepts, and the CI checks with 3.13.18.

## Pull request 1: one command for the proofs

2026-12-23.

**What was done.** `scripts/check_rattle.sh` proves everything in `rattle/` and prints the summary to paste in a pull request. Before Bazel, it checks that the compiler and the commit of Rattle are the pinned ones. `scripts/scan_rattle.py` looks for what a finished proof may not have: a hole, an axiom, `sorry`, or a proof that is skipped. It needs no compiler, so the CI runs it too. The two review skills now know what to look for in Rattle.

**What got stuck, and how it was solved.**

- **With the cache, the summary said nothing.** The first summary had no line about Bazel, and the script failed with no message. Bazel writes `1 process` when nothing ran, and the script looked for `processes`. Now the summary says how many actions ran, and that Bazel reuses the result of an action whose inputs did not change.
- **The kinds of the targets have other names.** A `rattle_binary` is a `_binary rule` to `bazel query`, and each crate also makes `.dev` and `.tests` targets. The list of targets in the summary leaves those two out.

**Broken on purpose.** `here` was changed to exit with 0 for any reply. The script failed in 2 seconds, with the error of the proof, and the file went back as it was.

## Pull request 2: the bytes on the wire

2026-12-23. Lab notes: every try, in order, with what it showed. From 23:54 to 00:14 UTC, from the first file to the commit, with the review of pull request 1 in between.

**Studied first.** Rattle's guide, and its zlib example. There a parser is an AnTT function from the bytes to a value and the bytes after it, or none. A reader takes `&mut &[u8]`, and its contract is `result leaving input.new ≡ spec input.old`. The library already proves `split_first_chunk`, `split_at_checked` and `from_be_bytes`, so a reader of two bytes is three lines.

**The tries.**

| # | What | Result |
|---|---|---|
| 1 | `read_u8` and `read_u16` only | `.dev` in 1.4 s, `build` in 2.9 s, with no answer by hand |
| 2 | `read_u16` with little-endian, on purpose | Refused: goal `returns` open |
| 3 | All the readers and writers of fixed size, and `read_bytes` | One error: a clause wrote the spec's `none` and not `None`. Then proved, again with no answer by hand |
| 4 to 6 | Varints, read and written by recursion that follows the spec | Three runs to find the names of the measures: `read_groups-size-type`, a function of the arguments |
| 7 | The goals that were left | Two: a bound on `128 ^ most`, and `++` in the writer. One lemma and two laws of lists in the default tactic |
| 8 | The same | Implicit arguments go by name, `{n = 128}`. Then proved in 3.1 s |
| 9 to 11 | Lemmas in `lemmas/` | A `mod` line goes at the top of its file. The lemmas would then import the file that lists them, so the definitions moved to `specs/Wire.antt` before that was tried |
| 12 to 14 | Round trips of fixed size, with and without sign | `grind` proves each one, once for each sign of a signed number: with a numeral as the size, the bytes compute away. Rattle's library proves `of_big_endian (big_endian 8 n) ≡ n` with `omega`, for the same reason |
| 15 to 17 | Round trip of the varints, by induction | `omega` did not see a hypothesis bound as `_`: it has to be named |
| 18 to 20 | Zigzag, and the varints as chains of the lemmas | Proved |

**Broken on purpose.** Each change alone, then put back. All eight were refused by the build:

- A false lemma: a round trip of two bytes, for values below 2 to the 17th.
- A writer that forgets the top bit of a group.
- A varint with the wrong sign.
- An unsigned varint that accepts 35 bits.
- A `read_u32` that does not move the input.
- A `read_bytes` that gives the whole input.
- A varint of up to 6 bytes.
- In the first try, little-endian.

**Errors that say why.** The main session asked for errors that the log of Phase 5 can use: one case for each failure, with the values that matter. The readers gave `None` for every failure, so they now give `Result<T, Error>`. The spec says which error comes, with which values: `Short` with the bytes needed and left, `VarintTooLong`, and `VarintTooLarge` with the bits. It took three runs, and no proof grew: the default tactic still answers everything. The bugs were planted again, with two more about the errors: the wrong case, and a wrong count of bytes left. All nine were refused.

**The format against Kafka's.** The proofs say that reading undoes writing. An error made the same way on both sides would pass that. So the tests use the varints of Kafka's own tests, `ByteUtilsTest` of Kafka 4.4.0: 14 unsigned varints, 21 varints and 43 varlongs, each written as those bytes and read back. One byte changed on purpose made the test fail.

**A difference from Kafka, on purpose.** Kafka's decoder keeps the low bits of the last byte of a varint and drops the rest, so `ff ff ff ff 1f` is a valid varint to it. No value that Kafka writes has those bits, and ours refuses them. A test shows it, and [decision 14](../adr/0014-a-reader-that-says-why.md) says why.

**The review of pull request 1.** The main session found three gaps in the checks. Each one was shown failing before the fix:

- `proved = 0`, `proved = P` and `proves_on_build = None` passed the scan: three new tests failed before the fix. Now anything but `True` fails, also a quoted value, which the scan turns into spaces. That last one was missed by the first fix.
- In a `.rt` file, a character such as `b'"'` opened a false text and hid the code up to the next quote. Two new tests failed before the fix.
- A target tagged `manual` was listed as proved, although `bazel build //...` skips it. A target made for that passed the check, and now fails it. On the way: the rules of Rattle tag the tests of each crate as `manual` too, so they were never built. The script now builds them by name.

### The review of pull request 2

The main session approved the code, and asked for texts before the merge: plain English on each public function, the rule in `CLAUDE.md` and in the review skill, and a reading of the whole pull request as if it were someone else's. Only comments and docs changed. No code, contract, spec or proof.

**What each public function now says.** What it takes, what it gives, when it fails and with which error, and what happens to `input` or `out`. Someone who does not read AnTT can check the function from that text. Rattle has no format of its own for this: its library writes plain sentences. So each function has four short lines: `Takes`, `Gives`, `Errors`, and `input` or `out`.

**Two things that the contracts do not say, now written down.**

- After an error, a reader's contract says nothing about `input`. Today a reader of fixed size leaves it where it was, and a varint leaves it after the bytes that it read, but neither is proved. The texts say only that nothing is promised, and that the caller drops it, as decision 14 already says.
- In `here`, the contract proves what exit code 0 means. What 1 to 5 mean is only the code, which `check_here.py` tests for 0, 2, 4 and 5. The text says so.

**My own mistakes, found in the reading.**

- The metrics of `wire` were counted before the last comments went in: 101 lines of spec, 140 of proof and 189 of tests, where `wc -l` gave 106, 153 and 192. The main session found it first.
- The journal said "about 25 minutes" for the work. The notes give 23:54 to 00:14 UTC, with the review of pull request 1 in between.
- The journal said that the lemmas cannot import the file that lists them. That was never tried: the definitions moved before.
- It said that each round trip of fixed size is one call of `grind`. The signed ones take two, one for each sign.
- It gave the five tests that failed before the fix of the scan to the characters alone. Three were about `proved`, and two about characters.
- Four comments were not quite true or were missing: the format of a varint stood above the wrong definition, the zigzag did not say which way, `varint_bytes` did not say that a value too large is cut short, and `zigzag_fits_64` had none.

**The layout of `rattle/`.** The main session asked for 100 columns, as in the Python, laid out by Rattle's own formatters. Only the layout could change, never what the code says.

- `rattle_format`, from Rattle's `tools/format`, builds from our module with nothing changed in `~/rattle`. It was already in Bazel's cache. It laid out the three `.rt` files in 3 ms and refused none. Its width is 100, but it breaks some calls earlier, as `rustfmt` does: the long test vectors became four lines each, and each `if` of one line opened.
- `antt fmt` read only 4 of the 8 `.antt` files. It breaks lines by the fixities of operators, which it reads in every imported module. Our proofs import `RattleGenerated.Prelude` and `Rattle.CRATE.crate.needs`, and the spec of `wire` imports `Rattle.wire.types`, and the compiler makes those modules: no file has them. In the 4 that it read, it took out three blank lines and sorted one list of imports.
- When the work started there were 88 lines over 100 characters, not the 42 of the review: 46 more came from my own comments, which I had broken at 110. After the two formatters, 20 lines of code were broken by hand.
- With spaces and comments taken out, every file is the same as before, apart from the order of the names in that one import list. Then the proofs and the tests passed again.
- `scan_rattle.py` now fails on a line over 100 characters. It counts characters, not bytes, and a test has a line of 100 characters, most of them `ℕ`, which takes three bytes. `check_rattle.sh` also checks the layout, in under a second. A `.rt` and a `.antt` laid out wrong on purpose each failed it.
- My mistake: I first broke the comments line by line, which left pieces such as "end too" alone on a line. I did them again by paragraph. Then a search for lines with an odd number of backticks found two code spans cut in half, and two ranges cut so that "- 1" looked like an item of a list.

The review of all this found two things in my own script. Without the `antt` of Rattle's build, the check of the layout read 0 of 8 files and passed: shown by running its function with a folder that does not exist. Now it stops with a clear message. And when the layout was wrong, the script stopped before it removed its copy of the files, which stayed in `/tmp`: the one from the earlier test was still there. Now the copy goes away whenever the script ends.

The lines were counted again at the very end, after the texts and the layout: `wire` has 459 lines of program and 238 of tests, 120 of spec and 159 of proof, and `here` has 57, 53 and 70. The comments and the shorter lines account for the growth.

## Pull request 3: CRC32C

2026-12-23. Lab notes, in order.

**The definition first, checked before any code.** RFC 3720, section 12.1, defines CRC32C as a division of polynomials over GF(2) by 0x1_1EDC_6F41, and appendix B.4 has 5 examples. The text says that bit 7 of each byte comes first. A short program in Python read the definition both ways: bit 7 first gives none of the 5 examples, and bit 0 first gives all 5, and E3069283 for "123456789". So the spec follows the examples, as Kafka does, and its comment says so. The spec is that division, one coefficient at a time, as a register of 32 bits.

- `lemmas/Vectors.antt` has the checker compute the 6 examples from the definition alone, with no code. The first run refused `bit_xor` from `native.Bits`, where it is private: it comes from `Prim.Native.Nat`. Two examples needed `unfolding replicate`.
- Broken on purpose: with the generator of the plain CRC32, `0xEDB88320`, all 6 examples failed. With E3069284 expected, the build refused.
- The maintainer approved the spec. The main session had compared it with an independent division of polynomials and with Google's library, on 5,000 random messages. From then on only its first comment changed, to cite section 12.1 and appendix B.4. With the comments taken out, its text is the same as the approved one.

**The table and the proof that ties it to the definition.**

| # | What | Result |
|---|---|---|
| 1 | The code: a table of 256 numbers, and a loop of one byte at a time | The default tactic proved the loop and the result, with its invariant. One goal was left: that the table does what 8 steps of the division do |
| 2 | The plan, with holes: a step is linear for xor, and 8 steps on a multiple of 256 only divide by 256 | The holes showed what each piece needed |
| 3 | The four lemmas | All passed at the first run: `grind` proved the linearity of a step, with the laws of xor |
| 4 to 8 | Naming the table in a proof | It is `TABLE-value`, in `Rattle.crc32c.crate.contracts`. Four other modules were tried first. The file needs the header of the target, and the name takes a level |
| 9 | All 256 entries against the definition | `table_is`, by `refl`: the checker computes the 256 entries |
| 10 to 14 | Reading an entry, and the answer to the last goal | One error: the level of `table_is` had to be written. Then proved in 2.6 s |

**Broken on purpose**, each one alone, all refused: one wrong entry (the first nonzero one, and the last one), two entries swapped, a shift by 7, an index modulo 255, a register that starts at 0, no complement at the end, and a loop that skips the zero bytes.

**Tested on the compiled code**, 5 tests: the 5 examples of RFC 3720, "123456789", no bytes, which give 0, and the example of Kafka 4.4.0's own `Crc32CTest`, "Some String", which gives 608512271. One wrong value, on purpose, failed the test.

**Kafka.** Kafka 4.4.0 computes the CRC32C with Java's `java.util.zip.CRC32C`, over the bytes of a batch from its `attributes` field to the end. Pull request 6 needs that.

## Pull request 4: headers and ApiVersions v3

2026-12-23. Lab notes, in order.

**The sources first.** The site of Kafka now builds its pages with JavaScript, so every rule came from the repository at tag 4.4.0: the JSON schemas of the messages, `Type.java` for compact strings and arrays, `TaggedFields.java` and the generator of the readers, `MessageDataGenerator.java`, for tagged fields, and `ApiVersionsResponse.parse` for a broker that does not take version 3.

**Real bytes.** `scripts/capture_kafka.py` builds the request by hand from the schemas and sends it to the Kafka of our Compose, under a project of its own, which is brought down after. Compose asks for the passwords of PostgreSQL even to start Kafka alone, so values that are thrown away went in the environment of that one command. The response has 734 bytes: 77 APIs, Fetch 4 to 18, Metadata 0 to 13, ListOffsets 1 to 11 and ApiVersions 0 to 5, as in the plan, and tagged fields 0, 1 and 2, which this client does not know.

**The spec, shown before the proof.** The maintainer approved it with two changes, both checked in the sources: error code 35 stops the reader with `UnsupportedVersion`, and the comment on rising tags says that the reader that Kafka generates for this message does not check them.

**The proofs.**

| # | What | Result |
|---|---|---|
| 1 to 3 | Compact lengths and tagged fields, with the tags in rising order | The default tactic proved them alone. Three bugs planted: all refused |
| 4 to 6 | The request | Two laws of lists in the default tactic, then proved alone |
| 7 to 9 | The response | Every reader needed "length of the input at most the total". Computing the position as the total minus the length, or 0, as the spec's subtraction does, took that away. Then one goal was left: the recursion that collects the APIs |
| 10 to 13 | That goal | A lemma, `after_one`, and an answer of eight steps |
| 14 to 25 | The round trip of the response | `grind` failed six times. The cause: `++` groups to the left in AnTT, `a ++ b ++ c` is `(a ++ b) ++ c`. With pieces that compute, such as `big_endian`, it does not matter. With pieces that do not, such as the bytes of a count, it did. Every statement grouped to the right, and a lemma that regroups, fixed it. About 45 minutes |
| 26 | The round trip of the request | Grouped to the right from the start: it passed at the first run |

**The blind spot of 24 GiB.** The maintainer asked that a huge count of APIs reserve no memory, and that a test show it. The decoder used `Vec::new()` and one `push` for each API, and a test with a count of 2^32 minus 2 passed. Then the code was changed on purpose to `Vec::with_capacity(count)`, which asks for about 24 GiB. The proof passed, since the contract says nothing about memory. The test passed too, since Linux reserves memory that is not used yet without complaint, so the test only showed that the reader stops fast. Kafka's generated readers refuse a count above the bytes that are left, before they allocate, and the maintainer chose that rule: `TooMany`, for the count of APIs and of tagged fields, after the check for null. Now it is proved that a count above the bytes left is refused. That nothing else is reserved is only the reading of the code: a `Vec::with_capacity(count)` before that check would still pass the proof. The same rule holds for the next messages of the phase.

**Broken on purpose**, each alone. With the proofs on, 17 changes, all refused: 3 in the compact pieces; version 2 in the request, the client id as compact, no tags after the header, a wrong size; error 35 not checked, trailing bytes accepted, the tags of an API not skipped, the lowest and highest versions swapped, the wrong field in an error, a null array read as empty; and four in `TooMany`, with the check gone or with a count equal to the bytes left refused. With the proofs off, the header read as version 1: the test with the real response failed, with 6 others.

**Tested**, 12 tests: the request is byte for byte the one that the broker answered; the real response; every one of its 734 prefixes is an error; the bytes of error 35 that the main session gave; an unknown tag; tags repeated or lower; the data of a tag too long; a null array; a huge count; both sides of the limit, for APIs and for tags; and a byte after the end.

**The hole of the stack.** The main session found a second blind spot, and this one was a real hole in the decoder. The APIs and the tagged fields were read by recursion, one call for each, and each call takes stack. A valid response with 60,000 APIs, 7 bytes each, ran out of stack in the test, "ran out of room"; with 40,000 it passed. The proof did not see it, and could not: Rattle's `THREAT_MODEL.md` says that a proved program may still run out of stack. The tags passed with 3 million, but only because the compiler turned the last call into a jump, which nothing promises. So both are now loops with an invariant: what was read, then what is left from here, gives what reading everything from the start did. The spec did not change. The tactic proved almost all of it alone. Answered by hand: the turn of the loop over the APIs, with `after_one` again, and the error in the data of a tag, through three small lemmas, since `grind` stopped at its own limit with every fact of the loop in reach. Tests with a million APIs and with a million tagged fields pass in 0.2 s. Run on the old recursive code, the million APIs failed with "ran out of room", and the million tags passed. Four bugs planted in the loops, all refused. Now it is proved that the decoder never panics. That it does not run out of stack is the tests and the reading of the code. The rule is in `CLAUDE.md` and in the review skill: no recursion whose depth comes from the input. The recursion of a varint, at most 10 calls, stays.

**For Phase 5.** Rattle's `tools/stack-depth` checks, without running anything, that the stack of a program is bounded whatever its input. It needs a proved program built with `baseline = True`, and a list of each cycle of recursion with its bound. The consumer of Phase 5 is such a program, so it can use it. It was not used here: the codec is a library, and the tool reads a whole program.

## Pull request 5: Metadata v4 and ListOffsets v1

2026-12-24. Lab notes, in order.

**The sources first.** The JSON schemas of both messages at tag 4.4.0, and `MessageDataGenerator.java` for the versions that are not flexible: a request header v1, a response header v0, strings with an `int16` length, arrays with an `int32` count, and no tagged fields. Any negative length is `null`, and in a field that may not be `null` it is an error. A `BOOLEAN` is true for any byte other than 0.

**Real bytes.** `scripts/capture_kafka.py` now also sends Metadata v4 for `earthquakes` and for a topic that does not exist, which the broker must not create, and ListOffsets v1 for the earliest and the latest offset of partition 0. The Kafka of our Compose ran under a project of its own, with the topic and 3 messages sent by Kafka's console producer, and was brought down after, with its volumes. Only the 4 new files were kept: the new ApiVersions response differed from the kept one, as expected. An independent reader in Python read all 4 with nothing left over: broker 1 at localhost:19092, the topic with partition 0 led by broker 1, error code 3 for the missing topic, offset 0 for the earliest and 3 for the latest.

**The spec, shown before the proof.** The maintainer approved it with no change. The main session had checked each field, the special values and the rules of `null`, `BOOLEAN` and `TooMany` in the code of Kafka 4.4.0.

**The proofs.**

| # | What | Result |
|---|---|---|
| 1 to 2 | The specs: the pieces of the versions that are not flexible, then both messages | One error: an `import` missing |
| 3 to 6 | The specs on the 4 real responses, computed by the checker with no code | They give what the Python reader read. Two changes on purpose, refused: a port of 19093, and a spec without the field `is_internal`, which then found bytes left over |
| 7 to 10 | The code: strings, arrays, `BOOLEAN`, both messages | The tactic proved everything but the turn of the 5 loops that collect a `struct` each. One generic lemma, `turn`, answers all 5, each at the first run |
| 11 to 18 | The round trips: the pieces, both responses, both requests | All at the first run but one: in the request of ListOffsets I counted 8 pieces where there are 7 |
| 19 | The tests, with an index into a list | Each index needs a proof that the item exists. A helper that gives `None` instead took them away |

**The copies of the bytes.** Rattle has no `include_bytes!`, so the bytes of `testdata/kafka-4.4.0/` had a copy in `src/captured.rt`, for the tests, and one more, written once by hand, in `lemmas/Captured.antt`, for the lemmas on the specs. The maintainer asked that the second copy be checked too. Now `scripts/rattle_testdata.py` writes both: `lemmas/CapturedBytes.antt` holds the bytes, laid out as `antt fmt` does, and `Captured.antt` uses them by name. A test in Python fails if either copy differs from what the script writes.

**What the special values mean.** The docs of the functions say it, and say that it comes from Kafka and is not proved: a `leader_id` of -1 is a partition with no leader; an offset and a `timestamp` mean something only with error code 0, and come as -1 with an error; and the latest offset is the one of the next message, not of the last one. With 3 messages, the capture gave 3.

**Broken on purpose**, each alone, with the proofs on. 13 changes, all refused: `AllowAutoTopicCreation` true, version 5, a `replica_id` of 0; a negative length read as an empty string; no `TooMany`, and a count equal to the bytes left refused; only the byte 1 read as true; the `rack` read as a string that may not be `null`; replicas and in-sync replicas swapped; `timestamp` and offset swapped; each partition kept twice, which the borrow checker refused before the proof; one partition fewer; a trailing byte accepted. And the 2 on the real bytes above.

**Tested**, 19 tests: both requests of each message are byte for byte the ones that the broker answered; the 4 real responses; every prefix of each of them is an error; a byte after the end; negative lengths where `null` is not allowed; both sides of the limit of `TooMany` for each of the 7 arrays: brokers, topics, partitions, replicas and replicas in sync in Metadata, topics and partitions in ListOffsets; and a million items four ways: a million brokers, a million replicas in one partition, and 250,000 topics of 4 partitions each, in Metadata and in ListOffsets, so that lists inside a list are tested too. All of them pass in 0.6 s. The review asked for the byte after the end, the limit of the 5 arrays that had no test of it, and the fourth response cut at each length.

## Pull request 6: record batch v2

2026-12-24. Lab notes, in order. The maintainer allowed splitting Fetch in two: this pull request reads the record batches, and the next one reads Fetch v4 around them.

**The sources first.** At tag 4.4.0 the record classes moved to `common/record/internal`. `ByteBufferLogInputStream.nextBatch` splits the bytes into batches and stops without an error at a cut one. `DefaultRecordBatch` gives the offsets of each field, the bits of the attributes and the CRC32C, which covers the bytes from the attributes to the end. `DefaultRecord.readFrom` reads a record, and `CompletedFetch` is the consumer that skips records and control batches. `Utils.readBytes` gives null for any negative length.

**Real bytes.** A topic `batches` with 2 batches, sent by Kafka's console producer: 5 records (a null key, an empty key, a null value, an empty value, a header with a null value and one with an empty value), then 3. The console producer needs a header on every line once it parses headers, so the first try sent one record, and the topic was made again. Five Fetch v4 responses were captured: from offset 0, from offset 2, from the end of the log, with at most 184 bytes, and for a topic that does not exist. The first limit, 240, cut nothing, since the two batches take 234 bytes. In the missing topic, `aborted_transactions` is empty and not null. The Metadata and ListOffsets captures came out identical to the kept ones, so the script is reproducible. Its docstring now says what has to exist first: the topics and their messages.

**The spec, shown before the proof.** The maintainer approved it with both proposals: a cut batch is checked for a declared length of at least 49, and the client of Phase 3 skips the old records and hides the control batches. [ADR 16](../adr/0016-the-codec-reads-all-the-client-chooses.md) records both.

**The proofs.**

| # | What | Result |
|---|---|---|
| 1 to 5 | The spec | `data` and `record` are reserved words in AnTT; a definition has to come before its use; a parameter named `records` hid the name of the module of the spec |
| 6 | The code | The tactic proved alone the readers, the batch with its CRC, the record, the header, and the look at what follows |
| 7 to 8 | The loops over the records and the headers | Answered with `turn`, as in pull request 5 |
| 9 to 13 | The loop over the batches | Its invariant keeps some fuel at least as large as the bytes left, so no lemma about the fuel is needed. Six small lemmas passed at the first run; the four answers took three runs |
| 14 to 20 | The round trips: header, record, batch with its CRC, and the set | All at the first run but two. The step of the induction over the batches went past the depth of `grind`, and a lemma of its own fixed it. The CRC32C of bytes fits in 32 bits, which `bit_xor-lt-two-pow` proves |
| 21 to 23 | A batch with a wrong CRC is always refused | `crc_checked`: whatever bytes the reader of a batch accepts, the 4 bytes after the magic are the CRC32C of the bytes after them |
| 24 | The specs on the real records | The checker computes the CRC32C of both real batches and reads them. A cut of 51 instead of 50, and an empty value instead of a null one, were refused |

**Without a `break`.** No example of a `break` in a loop with an invariant came up, so the loop over the batches uses `ahead`, which looks at what follows without reading it: the size of a whole batch, or 0. The loop runs while it is not 0.

**Broken on purpose**, each alone, with the proofs on. 16 changes, all refused: no CRC check; the CRC over the wrong bytes; magic 1 accepted; the compression read from 2 bits; the control flag read from bit 16; a negative key read as empty; a null header key accepted; a record size equal to the bytes left refused; the record length not checked; bytes after the records accepted; no `TooMany` on headers; a cut length of 48; the magic of a cut batch not checked; a whole batch at the very end read as cut; a negative record count read as 0; the timestamp delta read as a varint. And the 2 on the real records above.

**Tested**, 16 tests: both real batches, with every case of null and empty; the records before the offset asked for; no record; a cut batch; one bit changed at a time at each of the 113 positions under the CRC of a real batch, 904 changes, all `BadCrc`; a good batch then a bad one, which gives an error and no record; the shortest batch; another magic, whole and cut; the attributes; the counts of records and headers at the limit; the size of a record; bytes after the records; a million records in one batch, a million headers in one record, and a million batches with no record. All of them pass in 1.4 s.

## Pull request 7: Fetch v4

2026-12-24. Lab notes, in order. The spec was approved with pull request 6, and nothing in it changed, so it was not shown again.

**The pieces.** The request: a header v1, the replica id -1, the most time to wait, the fewest and the most bytes, the isolation level 0, and one partition of one topic with its offset and most bytes. The response: a header v0, the throttle time, and for each partition the error code, the high watermark, the last stable offset, the aborted transactions, an ARRAY that may be `null`, and the records, NULLABLE_BYTES that `records.rt` reads. One new reader in `classic.rt`: the count of an ARRAY that may be `null`, with `TooMany` too. The records are read with positions counted from the start of the response: their reader takes as `total` the position where they end.

**The proofs.**

| # | What | Result |
|---|---|---|
| 1 to 2 | The spec | One import missing, and a definition that came after its use |
| 3 | The code | The tactic proved alone the request, the readers, the records and the partition |
| 4 | The three loops: aborted transactions, partitions, topics | Answered with `turn`, as before: all at the first run |
| 5 to 6 | The round trips of the response | Two general lemmas, for arrays whose items read back as a view of what was written, since whole batches read back with a cut of 0. One fix: a subtraction where `at` was meant |
| 7 | The round trip of the request | At the first run, with one `grind` over twelve pieces |
| 8 | The specs on the 5 real responses | The checker reads them whole, records and CRC included. An empty list of aborted transactions changed to `null` was refused |

**Broken on purpose**, each alone, with the proofs on. 12 changes, all refused: version 5, isolation level 1 and replica id 0 in the request; the two limits of bytes swapped; `null` aborted transactions read as empty; no `TooMany` on them; a length of -1 for the records not read as `null`; the positions of the records counted from the wrong end; the high watermark and the last stable offset swapped; the two fields of an aborted transaction swapped; a trailing byte accepted; one partition fewer. And the one on the real responses above.

**Tested**, 12 tests: the five requests are byte for byte the ones that the broker answered; the five real responses; every prefix of each of them is an error; records with a length of -1 are `null`, and with more bytes than are left an error; one bit changed in a real batch gives `BadCrc` at its place in the response; the counts of aborted transactions, partitions and topics at the limit; a byte after the end; 250,000 topics of 4 partitions each, a million partitions in lists inside a list; and a million aborted transactions. All 61 tests of the codec pass in 1.6 s.

## Pull request 8: the end of the phase

2026-12-24. Lab notes, in order.

**Can the proofs run in the CI?** Everything that `scripts/check_rattle.sh` proves and tests ran with 4 jobs, `--jobs=4`, from empty caches: a new `--output_base` and a new `--disk_cache`, in a temporary folder on the disk, since `/tmp` here lives in memory. The caches that exist were left as they were. A script summed, every quarter of a second, the memory of the Bazel server, of every process under it and of the client.

| | On `main`, before the fixes | After the fixes |
|---|---|---|
| Total time | 5 min 52 s | 5 min 56 s |
| The build, which proves | 5 min 42 s, of which 5 min 35 s on the longest chain | 5 min 46 s, of which 5 min 17 s on the longest chain |
| The tests | 2 s | 2 s |
| Peak of memory, all processes | 16.0 GiB (7 processes) | 15.1 GiB (7 processes) |
| Disk | 15 GiB: 7.7 GiB of output, 7.3 GiB of cache | 15 GiB: 7.7 GiB of output, 7.3 GiB of cache |

Almost all the time is the standard library of Rattle: the theorem of `core` alone takes minutes, and the proofs of this project take seconds. A standard runner of GitHub for a public repository has 4 CPUs, 16 GB of memory and 14 GB of disk. The two runs differ by almost 1 GiB at the peak, by which actions happen to run together. Both peaks are at or just under 16 GiB, with nothing left for the system, and the disk is above 14 GB, so the proofs, as they are, do not fit there. The maintainer kept [ADR 8](../adr/0008-proofs-run-outside-github.md): the proofs stay outside GitHub, and the CI did not change. A runner of our own, on the mini PC, would fit, but the repository is public, and a pull request from outside could run its code on that machine.

**The audit.** `/ponytail-audit` of the whole project found 5 things, all fixed here:

1. The READMEs and the home page said that Phase 2 had not started. They now say what is proved and what is only tested.
2. The architecture placed the Kafka and PostgreSQL clients in Phases 2 to 4. It is 3 to 4.
3. The capture, run as its docstring said, wrote over `api_versions_v3.json` with other bytes, since that response changes with each new cluster. It now takes `--out`, and the docstring says to copy only the new files.
4. Three helpers of the tests of the codec were repeated in four files. They are now in `tests_common.rt`, 25 lines fewer in all. One test broken on purpose still failed.
5. Fourteen lemmas that regroup `++` were spread over five files, some with the same name for different shapes. They are now in `lemmas/Regroup.antt`, one for each shape, where `regroupN` always means N pieces and what follows them. That is 12 lines more, with a comment for each: what it gains is one place, not fewer lines.

## The whole phase

From the merge before each pull request to its last commit. The time includes the wait for the maintainer to approve each spec, and Phase 2 stopped for the night after pull request 4.

| # | What | Start, UTC | Last commit | Time |
|---|---|---|---|---|
| 1 | One command for the proofs | 23/12 23:21 | 23:38 | 17 min |
| 2 | The bytes on the wire | 23/12 23:49 | 24/12 00:42 | 53 min |
| 3 | CRC32C | 00:46 | 01:03 | 17 min |
| 4 | Headers and ApiVersions v3 | 01:11 | 02:10 | 58 min |
| 5 | Metadata v4 and ListOffsets v1 | 12:48 | 13:45 | 58 min |
| 6 | Record batch v2 | 13:55 | 14:37 | 42 min |
| 7 | Fetch v4 | 14:50 | 15:14 | 24 min |
| 8 | The end of the phase | 15:22 | | |

In all, about 4 h 30 min of work for pull requests 1 to 7.

| | `wire` | `crc32c` | `codec` | Phase 2 |
|---|---|---|---|---|
| Program | 459 | 69 | 1,878 | 2,406 |
| Tests | 238 | 55 | 1,748 | 2,041 |
| Specification | 120 | 48 | 1,349 | 1,517 |
| Proof | 159 | 197 | 2,453 | 2,809 |
| Broken on purpose, all refused | 17 | 11 | 67 | 95 |

**What the proofs did not catch.** Two blind spots, both found by review while the decoder of ApiVersions was written, and neither by a proof. Only the second was in the real decoder:

- **24 GiB of memory.** The real decoder used `Vec::new()` and reserved nothing. Then a count of 2^32 minus 2 APIs, and the decoder changed on purpose to `Vec::with_capacity(count)`, which asks for about 24 GiB. The proof passed, since the contract says nothing about memory, and so did the test, since Linux reserves memory that is not used yet without complaint. Now every count above the bytes left is refused, and that is proved. That nothing is reserved before that check is only the reading of the code.
- **The stack.** A valid response with 60,000 APIs ran out of stack, read by recursion. Rattle's `THREAT_MODEL.md` says that a proved program may still run out of stack. Every count from the network is now read by a loop with an invariant, and the rule is in `CLAUDE.md`. That the stack stays the same is tests with a million items, and the reading of the code.

The proofs say what the specs say. What the values of Kafka mean, such as an offset of -1 with an error, comes from Kafka, and the docs of each function say so.
