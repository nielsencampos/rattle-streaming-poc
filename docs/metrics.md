# Proof metrics

**English** · [Português (Brasil)](metrics.pt-BR.md) · [Español (Latinoamérica)](metrics.es-419.md)

How much each module of `rattle/` took to write and to prove. Each pull request that changes a module updates its line, and the [journal](journal/phase-2.md) tells the story behind the numbers.

## How it is counted

- **Program:** the lines of `src/`, with the contracts, which are part of the code.
- **Specification:** the lines of `specs/`, the definitions that the contracts use.
- **Proof:** the lines of `proofs/` and `lemmas/`.
- **Lines** as `wc -l` counts them, so comments and blank lines count too.
- **Build:** the time of `bazel build` of the module on the mini PC, with the standard library already in Bazel's cache. With an empty cache, the library adds about 5 min 40 s to the first build.
- **Tries:** the runs of `bazel run //PACKAGE:NAME.dev` and `bazel build` until the build passed.

## By module

| Module | Phase | Program | Specification | Proof | Build | Tries |
|---|---|---|---|---|---|---|
| `here` | 0 | 57 | 53 | 70 | 3 s | about 8 |
| `wire` | 2 | 459, and 238 of tests | 120 | 159 | 4 s | about 23, and 17 broken on purpose |
| `crc32c` | 2 | 69, and 55 of tests | 48 | 196 | 3 s | about 20, and 11 broken on purpose |
| `codec` | 2 | 1,936, and 1,815 of tests | 1,389 | 2,500 | 17 s | about 165, and 71 broken on purpose |
| Phase 2, in all | 2 | 2,406, and 2,041 of tests | 1,517 | 2,809 | 5 min 56 s from empty caches, with 4 jobs | about 200, and 95 broken on purpose |
| `client` | 3 | 2,076, and 968 of tests | 1,189 | 2,896 | 13 s | about 168, and 195 broken on purpose |
| Phase 3, in all | 3 | 2,538, and 968 of tests | 1,670 | 4,979 | 6 min 21 s from empty caches, with 4 jobs, and with Phase 2 | about 160, and 182 broken on purpose |
| `line` | 4 | 588 | 533 | 2,163 | 4 s | 3, and 6 broken on purpose |
| `pg_codec` | 4 | 807, and 688 of tests | 653 | 513 | 7 s | about 27, and 24 broken on purpose |
| `session` | 4 | 919, and 984 of tests | 500 | 1,506 | 9 s | about 34, and 40 broken on purpose |
| `pg_client` | 4 | 832, and 354 of tests | 629 | 1,442 | 5 s | about 41, and 50 broken on purpose |
| Phase 4a, in all | 4 | 2,813, and 1,695 of tests | 2,110 | 4,972 | 7 min 24 s from empty caches, with 4 jobs, and with Phases 2 and 3 | about 70, and 72 broken on purpose |
| `scram` | 4 | 712, and 461 of tests | 430 | 1,115 | 12 s | about 37, and 66 broken on purpose |
| Phase 4, in all | 4 | 3,827, and 2,431 of tests | 2,732 | 6,739 | 7 min 33 s from empty caches, with 4 jobs, and with Phases 2 and 3 | about 140, and 173 broken on purpose |
| `log` | 5 | 295, and 751 of tests | 245 | 740 | 4 s | about 18, and 31 broken on purpose |
| `event` | 5 | 610, and 3,616 of tests | 507 | 1,279 | 4 s | about 34, and 105 broken on purpose |
| `consumer` | 5 | 2,870, and 2,004 of tests | 992 | 2,402 | 11 s | about 105, and 160 broken on purpose |

Until Phase 4, `line` was a part of `client`, so the line of Phase 3 counts both, as they were at the end of it. The tries that `line` took back then are in the ones of `client`. The line of Phase 4a counts `line` too, and 4 programs broken on purpose that are in the ones of `client`. The line of Phase 4 counts everything of both parts, and each program broken on purpose once, also when it is in the lines of two modules.
