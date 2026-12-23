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
