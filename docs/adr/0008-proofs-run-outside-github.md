# 8. The proofs run outside GitHub

**English** · [Português (Brasil)](0008-proofs-run-outside-github.pt-BR.md) · [Español (Latinoamérica)](0008-proofs-run-outside-github.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

Rattle has no ready binary. Its README asks for 32 GiB of memory and gives 4 to 6 hours on 12 cores to build the compiler, and asks for 16 GiB to use it.

## Options

- **Build the compiler in the CI.** Too big for the free machines.
- **Publish our own binary of the compiler, and download it in the CI.** Possible, and then everybody has to trust a binary that we made.
- **Run the proofs on the machine that has the compiler**, and show the result in the pull request.

## Decision

The proofs run where the compiler was built. The pull request brings the command, its output, the commit of Rattle and the SHA-256 of the compiler. On GitHub, the CI checks the Python, the docs and the site.

## Consequences

- A green CI does not mean that the proofs passed. The README and each pull request say so.
- Whoever reviews has to trust the output that was pasted, or run it again.
- Anybody can repeat it from the pinned commit, with enough memory and time.
- If an official binary appears, this decision should be made again.
- An image with the finished compiler, for whoever wants to repeat the proofs, came in Phase 5: [decision 63](0063-an-image-with-the-compiler.md).
- Since Phase 5, the CI also checks the Go, and tests the public images in Rattle. The proofs stay outside.

## Measured again, on 2026-12-24

At the end of Phase 2, everything that `scripts/check_rattle.sh` proves and tests ran from empty caches, with 4 jobs, as a CI would run it. It took about 6 minutes, a peak of 16 GiB of memory, adding every process, and 15 GiB of disk. A standard runner of GitHub for a public repository has 16 GB of memory and 14 GB of disk, so the proofs do not fit there. The [journal of Phase 2](../journal/phase-2.md) has the numbers.

The maintainer kept this decision. A runner of our own, on the mini PC that has the compiler, would fit, but the repository is public: a pull request from outside could run its code on that machine.
