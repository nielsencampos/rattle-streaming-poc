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

2026-12-23. Lab notes: every try, in order, with what it showed. About 25 minutes from the first file to the last proof.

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
| 9 to 11 | Lemmas in `lemmas/` | A `mod` line goes at the top of its file, and the lemmas cannot import the file that lists them. So the definitions moved to `specs/Wire.antt` |
| 12 to 14 | Round trips of fixed size, with and without sign | Each one is a call of `grind`: with a numeral as the size, the bytes compute away. Rattle's library proves `of_big_endian (big_endian 8 n) ≡ n` the same way |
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

- `proved = 0` and `proved = P` passed the scan. Now anything but `True` fails, also a quoted value, which the scan turns into spaces. That last one was missed by the first fix.
- In a `.rt` file, a character such as `b'"'` opened a false text and hid the code up to the next quote. Five new tests failed before the fix.
- A target tagged `manual` was listed as proved, although `bazel build //...` skips it. A target made for that passed the check, and now fails it. On the way: the rules of Rattle tag the tests of each crate as `manual` too, so they were never built. The script now builds them by name.
