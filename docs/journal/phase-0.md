# Journal of Phase 0: the recon

Draft. What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work, so the times are its own, except the ones of the mini PC.

## Building Rattle

2026-12-23. Rattle has no release, no tag and no ready binary: its packages are all `v0.0.0`, and there is one commit. So the first step is to build the compiler from source, which its README puts at 4 to 6 hours on 12 cores with 32 GiB of memory.

Two machines build the same commit, `3237c1496bb7566637d2bacf51c67d8c984d4e56`:

| | Cloud container | Maintainer's mini PC |
|---|---|---|
| Processor | 4 cores | Ryzen 5 7430U, 6 cores and 12 threads |
| Memory | 15 GiB, and 16 GiB of swap | 61 GiB |
| Free disk | 36 GB | more than 300 GB |
| Jobs at once | 2, and 3 from 18:18 UTC on | 10 |
| Start | 16:21:29 UTC | 18:20:54 UTC |
| Stage 0, the build of AnTT with Cargo | 18m 11s | 13m 08s |
| Stage 0, all of it | about 19 minutes | 13m 44s |
| Stage 1, syntax and names | about 52 minutes | 43m 00s |
| Stage 1, 2,679 batches of MIR | about 2 hours | less than an hour |
| Stage 1, all of it | about 4h 29m | 2h 17m 32s |
| Stage 2, the whole compiler for the first time | about 40 minutes | 54m 13s |
| Stage 3, that compiler builds a faster one | about 7m 30s | 12m 16s |
| Stage 4, the faster one builds itself, optimized | about 5 minutes | 3m 06s |
| Stage 5, once more, to compare with stage 4 | about 2m 30s | 1m 57s |
| **All of it** | **5h 42m 33s** | **3h 42m 48s** |
| Most memory in use, one reading each 30 seconds | 6.8 GiB, in stage 0 | not measured |

Both ended with the same compiler, byte for byte. It has 107 MiB, and its SHA-256 is:

```text
f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
```

So anyone can build the pinned commit and check that they have the compiler used here.

The logs are here as they came out, with only the personal folder replaced by `~`: the build on the [mini PC](logs/bootstrap-mini-pc.txt) and its [times](logs/times-mini-pc.txt), the build in the [container](logs/bootstrap-container.txt) and its [memory](logs/memory-container.txt). In the times of the mini PC, stages 0 and 1 carry the hour in which the clock was turned on, and not their own.

The same build is measured twice: on a medium machine, and on one with few resources, below what the README asks for. It is not a clean comparison, since the processor, the memory and the number of jobs all change at once. It does show what a developer can expect from each.

The gap depends on the step. The names go one module at a time, so more cores help little: 43 minutes against 52. The pieces of the first executable run side by side: about 22 a minute against 8, in short readings. In stage 2 the smaller machine was the faster one: 40 minutes against 54. Cargo took longer in it, 17m 50s against 12m 54s, so it won in the modules, about 22 minutes against 41. The reason was not measured. Two looks at the mini PC in stage 3, five minutes apart, leave it open. The processor was about 30% in use, at 4.14 and then 3.90 GHz, which points to work that runs mostly one piece at a time. But the temperature stayed flat at 84 to 85 °C while the load went up and down, as it would if the machine held itself at a limit. So heat may count too.

The container is temporary and only serves the recon. The mini PC keeps the compiler for Phases 2 to 5.

![The mini PC standing on a black plastic box, with a metal mesh on its side and a small desk fan behind it, its display at 100](img/mini-pc.jpg)

The medium machine, with its cooling system: a portable desk fan. It ran at level 1 until early in stage 3, and at 100 from then on, so the times after that are not under the same conditions. The temperature went from 85 to 84 °C. With the build finished and the fan still at 100, it fell to 63 °C, at 4.34 GHz and with 7% of the processor in use.

## What got stuck, and how it was solved

- **Less memory than the README asks for.** The container has half of it. The build was started again with 2 jobs, 16 GiB of swap and no other containers beside it. It never used the swap.
- **Blocked sites.** The network of the container refuses `releases.bazel.build` and `bcr.bazel.build`. Bazelisk accepts the official copies on GitHub instead. The feed of the USGS and the site of LanguageTool had to be allowed by the maintainer.
- **Silence is normal, but it does not feel so.** The MIR step took almost 2 hours in the container and wrote nothing in the log while it moved. The progress bar was made by hand: `ls build/stage1/bootstrap.work | grep -cE '^Mir[0-9]+$'` counts the finished batches, out of 2,679.
- **A wrong estimate.** With 348 batches left, the assistant said 20 minutes, from the pace so far. It took a little over 30, since the last batches are the heaviest.

- **Scary lines that are normal.** Stage 1 prints 146 `skipped` lines and 10 `not compiled` ones. The first compiler is provisional and does not know the whole language. Rattle keeps the lists of what it expects, `bootstrap/skipped` and `bootstrap/uncompiled`, and the build stops if anything else shows up.

## The first proof

In the container, with 3 jobs, from the finished compiler:

- **`tests/programs/cat`**, a program that copies what it reads. The proof took 8m 20s, and almost all of it was the logic and the standard library, which only have to be checked once. The program then ran and copied a line.
- **From our own module, the library is checked again.** Bazel sees it under another name, so what it had kept did not serve. The project should have a single Bazel module, to pay for this only once.

## What this build does not give

The script ends with "no theorem covers it": the compiler built this way comes with no proof about itself. What our proofs say about our code rests on trusting this build.

## To write when the build ends

- The examples of Rattle: which ones ran, and how long the first proof took.
- The TCP example: whether it was proved, and what it cost.
- Whether the finished compiler can be kept as a container image, on GitHub Packages and not in Git: its size, the licences it has to carry, and whether a runner of GitHub can prove our code with it. If it can, decision 8 changes.
