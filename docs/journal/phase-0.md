# Journal of Phase 0: the recon

**English** · [Português (Brasil)](phase-0.pt-BR.md) · [Español (Latinoamérica)](phase-0.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work, so the times are its own, except the ones of the mini PC.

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
| Stage 0, the build of AnTT with Cargo | 18 min 11 s | 13 min 08 s |
| Stage 0, all of it | about 19 minutes | 13 min 44 s |
| Stage 1, syntax and names | about 52 minutes | 43 min 00 s |
| Stage 1, 2,679 batches of MIR | about 2 hours | less than an hour |
| Stage 1, all of it | about 4 h 29 min | 2 h 17 min 32 s |
| Stage 2, the whole compiler for the first time | about 40 minutes | 54 min 13 s |
| Stage 3, that compiler builds a faster one | about 7 min 30 s | 12 min 16 s |
| Stage 4, the faster one builds itself, optimized | about 5 minutes | 3 min 06 s |
| Stage 5, once more, to compare with stage 4 | about 2 min 30 s | 1 min 57 s |
| **All of it** | **5 h 42 min 33 s** | **3 h 42 min 48 s** |
| Most memory in use, one reading each 30 seconds | 6.8 GiB, in stage 0 | not measured |

Both ended with the same compiler, byte for byte. It has 107 MiB, and its SHA-256 is:

```text
f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
```

So anyone can build the pinned commit and check that they have the compiler used here.

The logs are here as they came out, with only the personal folder replaced by `~`: the build on the [mini PC](logs/bootstrap-mini-pc.txt) and its [times](logs/times-mini-pc.txt), the build in the [container](logs/bootstrap-container.txt) and its [memory](logs/memory-container.txt). In the times of the mini PC, stages 0 and 1 carry the hour in which the clock was turned on, and not their own.

The same build is measured twice: on a medium machine, and on one with few resources, below what the README asks for. It is not a clean comparison, since the processor, the memory and the number of jobs all change at once. It does show what a developer can expect from each.

**On paper, the container is not enough.** The README asks for 12 cores and 32 GiB of memory. The container has 4 cores and 15 GiB, and runs only 2 processes at a time for most of the build. It still finishes in 5 h 42 min, inside the 4 to 6 hours that the README gives for the bigger machine. The most memory seen in use was 6.8 GiB. This is one build on one machine, so it shows that it can be done, and not that it always works.

The gap depends on the step. The names go one module at a time, so more cores help little: 43 minutes against 52. The pieces of the first executable run side by side: about 22 a minute against 8, in short readings. In stage 2 the smaller machine was the faster one: 40 minutes against 54. Cargo took longer in it, 17 min 50 s against 12 min 54 s, so it won in the modules, about 22 minutes against 41. The reason was not measured. Two looks at the mini PC in stage 3, five minutes apart, leave it open. The processor was about 30% in use, at 4.14 and then 3.90 GHz, which points to work that runs mostly one piece at a time. But the temperature stayed flat at 84 to 85 °C while the load went up and down, as it would if the machine held itself at a limit. So heat may count too.

The container is temporary and only serves the recon. The mini PC keeps the compiler for Phases 2 to 5.

![The mini PC standing on a black plastic box, with a metal mesh on its side and a small desk fan behind it, its display at 100](img/mini-pc.jpg)

The medium machine, with its cooling system: a portable desk fan. It ran at level 1 until early in stage 3, and at 100 from then on, so the times after that are not under the same conditions. The temperature went from 85 to 84 °C. With the build finished and the fan still at 100, it fell to 63 °C, at 4.34 GHz and with 7% of the processor in use.

## What got stuck, and how it was solved

- **Less memory than the README asks for.** The container has half of it. The build was started again with 2 jobs, 16 GiB of swap and no other containers beside it. It never used the swap.
- **Blocked sites.** The network of the container refuses `releases.bazel.build` and `bcr.bazel.build`. Bazelisk accepts the official copies on GitHub instead. The feed of the USGS and the site of LanguageTool had to be allowed by the maintainer.
- **Silence is normal, but it does not feel so.** The MIR step took almost 2 hours in the container and wrote nothing in the log while it moved. The progress bar was made by hand: `ls build/stage1/bootstrap.work | grep -cE '^Mir[0-9]+$'` counts the finished batches, out of 2,679.
- **A wrong estimate.** With 348 batches left, the assistant said 20 minutes, from the pace so far. It took a little over 30, since the last batches are the heaviest.
- **Scary lines that are normal.** Stage 1 prints 146 `skipped` lines and 10 `not compiled` ones. The first compiler is provisional and does not know the whole language. Rattle keeps the lists of what it expects, `bootstrap/skipped` and `bootstrap/uncompiled`, and the build stops if anything else shows up.

## The first proofs

In the container, with 3 jobs, from the finished compiler.

**Rattle's own programs.** `tests/programs/cat`, which copies what it reads, took 8 min 20 s. Almost all of that was the logic and the standard library, which only have to be checked once. The program then ran and copied a line. Three of its larger examples, `chunks`, `rounding` and `zlib`, were proved together in 2 min 36 s after that. They were not run.

**Ours.** [`rattle/here`](../../rattle/here/src/main.rt) opens a TCP connection, says `I'm here, World!` and exits with 0 only if the same bytes come back. No `hello, world`: this one had to prove that it was here. The proof says two things:

- The program makes those four system calls, on that socket, in that order, and nothing else. It never panics.
- If the exit code is 0, the reply was the greeting.

It took about eight rounds and ten minutes, a few seconds each once the library was checked:

1. The first round stopped at the specification, by a mistake in its syntax.
2. The second one proved everything by itself, except the meaning of exit code 0.
3. The rest went into that. It needed two short lemmas about lists, and one of Rattle's own, `only_own`: the calls that `main` knows of are all the calls of the program.

The message was `ping` at first. Changing it to the greeting changed a few numbers in the proof, and no step of it.

| Part | Lines |
|---|---|
| Program | 44 |
| Specification | 51 |
| Proof | 63 |

Then the program met a real network, with [`check_here.py`](../../scripts/check_here.py): a server that repeats, one that lies, one that stops halfway, and none. The exit codes were 0, 5, 4 and 2, as they should be.

The program was also broken on purpose, in three ways: exit code 0 for any reply, another message, and one extra `write`. With the same specification and proof, none of them passed.

What the proof does not say: that a server answers, or that a short read is tried again. A client that does this is the work of Phase 3.

So [decision 1](../adr/0001-raw-system-calls-and-pure-codecs.md) stands: TCP with raw system calls can be proved.

**What was learned for the next phases:**

- Each Bazel module that uses Rattle checks the whole library again, since it sees it under another name. The project has a single one, `rattle/`. With Bazel's disk cache, the next build of it took 16 seconds.
- `bazel run //here:here.dev` says what is left to prove, in seconds. Only `bazel build //here` gives a verdict.

## What this build does not give

The script ends with `no theorem covers it`: the compiler built this way comes with no proof about itself. What our proofs say about our code rests on trusting this build.

## What stays open

Whether to publish the finished compiler, so that nobody has to wait for hours. It has 107 MiB, so it fits in a release or in a container image. It has to carry the license of Rattle, and whoever downloads it can compare the SHA-256 with their own build. If a runner of GitHub can prove our code with it, [decision 8](../adr/0008-proofs-run-outside-github.md) changes. This was not tried.
