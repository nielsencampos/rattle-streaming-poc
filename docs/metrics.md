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
| `here` | 0 | 44 | 51 | 63 | 3 s | about 8 |
| `wire` | 2 | 296, and 189 of tests | 101 | 140 | 4 s | about 23, and 17 broken on purpose |
