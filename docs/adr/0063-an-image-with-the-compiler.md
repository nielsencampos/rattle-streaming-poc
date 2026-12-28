# 63. An image with the compiler, to repeat the proofs

**English** · [Português (Brasil)](0063-an-image-with-the-compiler.pt-BR.md) · [Español (Latinoamérica)](0063-an-image-with-the-compiler.es-419.md)

**Accepted**, on 2026-12-28 · [All decisions](README.md)

## Context

Rattle has no ready binary. To build its compiler took 3 h 42 min on the mini PC, so almost nobody repeats our proofs. The [journal of Phase 0](../journal/phase-0.md#what-stays-open) left open the question of publishing the compiler.

## Options

- **Publish nothing.** Whoever wants to check the proofs builds the compiler first.
- **A file in a release.** It is only the compiler: the rest of Rattle, Bazel and the tools still have to be put together, at the right versions.
- **An image with only the compiler.** The same problem, in another package.
- **An image with everything that the proofs need.** One command runs `scripts/check_rattle.sh`.

## Decision

**An image with everything that the proofs need.** It has the finished compiler, Rattle at the pinned commit, Bazel, the tools, and the licenses of what is inside. Our code is not in it: it comes in when it runs.

The maintainer publishes it in the registry of GitHub, after the merge of the pull request that brings it, with a fixed tag. The images of the three consumers were for Phase 7, but the maintainer published them on the same day. Phase 7 publishes new ones, if something changes.

**There are two `antt`, and they are not the same.** `antt` is the program that checks the logic of Rattle.

| Which one | Where it comes from | What it does |
|---|---|---|
| The ready one, in the image | Made again inside Docker, from the pinned commit | Only checks the layout of our `.antt` files |
| The one of the proofs | Bazel builds it from the code of Rattle, on the machine of whoever runs it | Takes part in the proofs: 53 actions use it to check the libraries of logic |

The ready one of the mini PC does not go in, since Cargo wrote in it the personal folder of whoever built it. The one of the image was made in a folder that is nobody's. The compiler has no such path: it is the same file, with the same SHA-256.

## What it does not prove

**That the compiler is honest.** Whoever runs the image trusts a binary that we made. Whoever does not trust us builds their own, from the same commit, and compares the SHA-256. The compiler also comes with no proof about itself, as the [journal of Phase 0](../journal/phase-0.md#what-this-build-does-not-give) says.

## Consequences

- [Decision 8](0008-proofs-run-outside-github.md) still holds: the official proofs are the ones of the mini PC, and the CI does not use this image.
- An image that was public cannot be made private again: whoever downloaded it keeps it.
- It asks for about 17 GiB of memory with 4 jobs, or 19 GiB with 12, 15 GB of disk and an x86-64 processor with AVX2.
- Each new container needs the internet, since Bazel downloads Rust, about 800 MB, and its own rules.
- Another commit of Rattle, or another compiler, needs another image, with another tag.
