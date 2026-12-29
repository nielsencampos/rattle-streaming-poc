# Proof metrics

**English** · [Português (Brasil)](metrics.pt-BR.md) · [Español (Latinoamérica)](metrics.es-419.md)

How much each module of `rattle/` took to write and to prove. Each pull request that changes a module updates its line, and the [journal](journal/phase-2.md) tells the story behind the numbers.

## How it is counted

- **Program:** the lines of `src/`, with the contracts, which are part of the code.
- **Specification:** the lines of `specs/`, the definitions that the contracts use.
- **Proof:** the lines of `proofs/` and `lemmas/`.
- **Lines** as `wc -l` counts them, so comments and blank lines count too.
- **Helper programs,** which only the tests use, count as lines of tests of the module they are for, and their proofs as its proofs. `consumer/program` and `mcp/program` are the consumer and the MCP server themselves, so they count as program.
- **Totals:** the lines "in all" are of the end of each phase, and do not change after it. The line of a module is of now, so the modules do not add up to the totals.
- **Build:** the time of `bazel build` of the module on the mini PC, with the standard library already in Bazel's cache. With an empty cache, the library adds about 5 min 40 s to the first build.
- **Tries:** the runs of `bazel run //PACKAGE:NAME.dev` and `bazel build` until the build passed.

## By module

| Module | Phase | Program | Specification | Proof | Build | Tries |
|---|---|---|---|---|---|---|
| `here` | 0 | 64 | 53 | 70 | 3 s | about 8 |
| `wire` | 2 | 632, and 253 of tests | 120 | 159 | 4 s | about 23, and 17 broken on purpose |
| `crc32c` | 2 | 87, and 55 of tests | 48 | 196 | 3 s | about 20, and 11 broken on purpose |
| `codec` | 2 | 2,494, and 1,957 of tests | 1,389 | 2,500 | 17 s | about 165, and 73 broken on purpose |
| Phase 2, in all | 2 | 2,406, and 2,041 of tests | 1,517 | 2,809 | 5 min 56 s from empty caches, with 4 jobs | about 200, and 95 broken on purpose |
| `client` | 3 | 2,693, and 1,210 of tests | 1,190 | 2,896 | 13 s | about 168, and 195 broken on purpose |
| Phase 3, in all | 3 | 2,538, and 968 of tests | 1,670 | 4,979 | 6 min 21 s from empty caches, with 4 jobs, and with Phase 2 | about 160, and 182 broken on purpose |
| `line` | 4 | 848, and 30 of tests | 533 | 2,163 | 4 s | 3, and 6 broken on purpose |
| `pg_codec` | 4 | 1,104, and 721 of tests | 653 | 513 | 7 s | about 27, and 24 broken on purpose |
| `session` | 4 | 1,154, and 1,094 of tests | 500 | 1,500 | 9 s | about 34, and 40 broken on purpose |
| `pg_client` | 4 | 1,194, and 529 of tests | 650 | 1,606 | 5 s | about 50, and 61 broken on purpose |
| Phase 4a, in all | 4 | 2,813, and 1,695 of tests | 2,110 | 4,972 | 7 min 24 s from empty caches, with 4 jobs, and with Phases 2 and 3 | about 70, and 72 broken on purpose |
| `scram` | 4 | 1,035, and 479 of tests | 430 | 1,115 | 12 s | about 37, and 66 broken on purpose |
| Phase 4, in all | 4 | 3,827, and 2,431 of tests | 2,732 | 6,739 | 7 min 33 s from empty caches, with 4 jobs, and with Phases 2 and 3 | about 140, and 173 broken on purpose |
| `log` | 5 | 394, and 799 of tests | 245 | 745 | 4 s | about 18, and 31 broken on purpose |
| `event` | 5 | 780, and 3,708 of tests | 507 | 1,277 | 4 s | about 34, and 105 broken on purpose |
| `consumer` | 5 | 3,771, and 2,503 of tests | 997 | 2,482 | 11 s | about 116, and 177 broken on purpose |
| Phase 5, in all | 5 | 4,938, and 7,010 of tests | 1,744 | 4,445 | 7 min 42 s from empty caches, with 12 jobs, and with Phases 2 to 4 | about 157, and 311 broken on purpose |
| `json` | 6 | 1,316, and 1,708 of tests | 792 | 4,295 | 9 s | about 100, and 103 broken on purpose |
| `tremor_mcp` | 6 | 934, and 2,854 of tests | 584 | 391 | 6 s | about 20, and 96 broken on purpose |
| `mcp` | 6 | 3,281, and 491 of tests | 1,368 | 2,145 | 10 s | about 111, and 110 broken on purpose |
| Phase 6, in all | 6 | 5,531, and 5,053 of tests | 2,744 | 6,831 | 8 min 52 s after a `bazel clean`, with 12 jobs, and with Phases 2 to 5 | about 231, and 309 broken on purpose |

Until Phase 4, `line` was a part of `client`, so the line of Phase 3 counts both, as they were at the end of it. The tries that `line` took back then are in the ones of `client`. The line of Phase 4a counts `line` too, and 4 programs broken on purpose that are in the ones of `client`. The line of Phase 4 counts everything of both parts, and each program broken on purpose once, also when it is in the lines of two modules. The lines of Phases 5 and 6 are the sum of their three modules each: what a phase changed in the older ones is in their own lines.
