# Final report

**English** · [Português (Brasil)](poc-report.pt-BR.md) · [Español (Latinoamérica)](poc-report.es-419.md)

Can we trust the code that an AI writes? This project tried to find out with a real task: earthquakes that come from Kafka and go to PostgreSQL, with none lost or repeated. An AI assistant wrote the same consumer three times, in Rattle, Go and Python. The one in Rattle carries a proof. This page has what was measured, what each check caught, and what is still not known.

The AI assistant wrote this report, from the raw numbers and the [journals](journal/phase-7.md). The conclusions of the maintainer are in the [article](poc-article.md), in their own words.

## The short answer

- **The three did the same work.** In nine runs, with 4,937,093 real records each, they left the same tables, row by row. Nothing was lost or is there twice.
- **Go was the fastest, Python the second and Rattle the third:** 18 min 10 s, 18 min 34 s and 19 min 36 s on average. PostgreSQL is the limit for the three, so the times are close.
- **Rattle used the least memory and the least network,** and has the smallest image. Go used the least processor.
- **The proof is not enough alone, and neither are the tests.** Each layer let through something that another one caught.
- **It is a laboratory.** Nobody should take it to production as it is.

## The nine runs

2026-12-29, on the mini PC, from 16:27 to 19:18. Three cycles, with the order changed in each one: Go, Python, Rattle; Python, Rattle, Go; Rattle, Go, Python. All of them in one PostgreSQL and one Kafka, with a schema for each run.

| Total time | Cycle 1 | Cycle 2 | Cycle 3 | Average | Between the fastest and the slowest |
|---|---|---|---|---|---|
| Go | 18 min 11 s | 17 min 57 s | 18 min 20 s | 18 min 10 s | 2.1% |
| Python | 18 min 27 s | 18 min 43 s | 18 min 33 s | 18 min 34 s | 1.4% |
| Rattle | 19 min 37 s | 19 min 29 s | 19 min 41 s | 19 min 36 s | 1.0% |

**In each cycle, the order was the same:** Go, Python, Rattle. Also, the slowest run of Go was 7 seconds faster than the fastest of Python, and the slowest of Python was 47 seconds faster than the fastest of Rattle. With three runs of each, the 2% between Go and Python is small, and near what the same program changes from one run to another. The 8% between Go and Rattle is not. In the [rehearsal of Phase 6](journal/phase-6.md#the-rehearsal-the-load), on the same day and with the same images, Go took 18 min 46 s, more than any run of Go or Python here. So the small spread is of these nine runs, one after another, and not of any day.

**The place in the line did not matter.** Rattle was the third, the second and the first in its cycles, and its times are within 1%. The schemas of the runs before, already in the database, did not matter either.

|  | Go | Python | Rattle |
|---|---|---|---|
| Records per second | 4,525; 4,582; 4,487 | 4,460; 4,398; 4,437 | 4,195; 4,222; 4,180 |
| Processor time of the consumer | 43; 43; 43 s | 705; 706; 721 s | 131; 133; 131 s |
| The same, for each million records | 8.7; 8.6; 8.7 s | 142.8; 143.1; 146.0 s | 26.6; 27.0; 26.6 s |
| Processor time of PostgreSQL | 1,068; 1,055; 1,073 s | 1,041; 1,057; 1,050 s | 1,143; 1,135; 1,148 s |
| Peak memory of the consumer | 65; 62; 61 MiB | 128; 128; 127 MiB | 28; 28; 28 MiB |
| Time of a batch, median | 222; 219; 223 ms | 213; 217; 215 ms | 239; 238; 241 ms |
| 99 batches in 100 take up to | 239; 237; 244 ms | 234; 235; 241 ms | 258; 256; 260 ms |
| The slowest batch | 0.4; 0.3; 1.0 s | 0.8; 0.8; 0.7 s | 1.2; 1.2; 1.1 s |
| Batches | 5,011 | 4,938 | 5,011 |
| Space of the tables, with the indexes | 1.77 GB | 1.77 GB | 1.77 GB |

Each cell with three numbers has the ones of cycles 1, 2 and 3. The peak memory of Rattle was exactly the same in the three: 28,288 KiB.

### The tables are equal

Each run read 4,937,093 records, saved 4,762,990 and refused 174,103: 171,360 with no magnitude, 1,948 with no depth and 795 with a magnitude out of range. PostgreSQL looked for each record of the topic in the tables of each run, and each one is there once. Then it compared all the rows of `go_1` with the ones of the other eight, and not one is different. Only the times of the saving were left out, since they change in each run. The log of each run also has the same counts as PostgreSQL, so no line was lost.

### Where the time goes

The log says how long each batch took to save. The rest is the time in which nothing was being saved: waiting for Kafka, decoding and checking. A part of the reading may also happen during the saving, so this is not the speed of the decoding.

|  | Saving | The rest |
|---|---|---|
| Go | 1,083; 1,070; 1,092 s | 8; 8; 8 s |
| Python | 1,045; 1,061; 1,051 s | 62; 62; 62 s |
| Rattle | 1,172; 1,164; 1,177 s | 5; 5; 5 s |

- **PostgreSQL is the limit.** It used almost a whole core during all the runs. For this work, the three programs are at most 8% apart, on average.
- **Rattle loses its time in the saving, and only there.** In the rest, it takes the least. So nothing says that its small memory holds it back.
- **It is time of the clock, and not of the processor.** In the processor, Go is the one that spends the least, by far.

**Why does the saving take longer with Rattle?** PostgreSQL uses about 76 seconds more of processor with it than with Go, and the whole difference is 86. The consumer itself also uses about 89 seconds more than the one in Go, and almost all of that is during the saving, since outside it there are only 5 seconds. So there are two candidates of about the same size, the work of PostgreSQL and the work of the consumer itself. The two may overlap, and nobody measured how much each one weighs. For the side of PostgreSQL there is a suspicion, and no measurement: the consumer in Rattle sends integers, as they come in the message, and the SQL turns them into decimals ([decision 56](adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.md)). In the words of the maintainer: "I underestimated the conversion to decimals. Maybe it would use more memory and processor, but it would be faster." To know, somebody has to write new code and a new proof, and the code is frozen ([decision 73](adr/0073-nothing-that-runs-changes.md)). It stays as an open question.

**How much is that difference in real use?** It is 86 seconds in 4,937,093 records: 17 millionths of a second for each one. The catalog has about 385 events for each day of 2026. So Rattle would be about 7 thousandths of a second behind Go, **per day**. It would take about 35 years to add up to those 86 seconds. And each consumer waits up to 5 seconds to gather records before it saves them, so nobody would see it.

### The start is faster, and has most of the refused records

The three go faster in the first minutes. In `go_1`, the first 3 minutes had 4,864 records per second, and the last ones 4,423. Of the refused records, 67% are in the first fifth of the catalog, and less than 1% in the last four tenths. A refused record goes to one small table, and an earthquake goes to two large ones. The two things go together, but nobody tested them apart. The speed falls until about two thirds of the catalog, where the refused records almost end, and then stays almost the same.

### The network

|  | Go | Python | Rattle |
|---|---|---|---|
| Bytes on the network of the machine, for each record | 784; 784 | 738; 737 | 562; 561 |

It is all that goes inside the machine, almost all of it between Kafka, the consumer and PostgreSQL. A separate command, not the program below, read the counter of Linux every 30 seconds, with the temperature of the processor. It started in the middle of `rattle_1`, so only cycles 2 and 3 are here. Rattle uses 28% less than Go. The reason was not looked into. The temperature was 69 °C on average with Go and with Rattle, and 81 °C with Python.

### The bytes written to the disk

| GB | Go | Python | Rattle |
|---|---|---|---|
| By PostgreSQL, as Docker counts | 8.0; 3.7; 3.8 | 3.8; 3.8; 3.8 | 3.8; 3.8; 3.8 |
| By the whole machine | 8.4; 7.4; 7.4 | 7.4; 7.4; 7.4 | 7.5; 7.3; 7.4 |

**Only `go_1` ran in a new PostgreSQL,** so no other program had the chance to be the first one. Its three times are close to each other all the same.

**Most of the double of `go_1` is a mistake of counting.** In both rehearsals, the first consumer to run seemed to write twice as much as the others. It was probably the same mistake, but nobody read the counter of the disk there. Here, Docker says the same of `go_1`. But the disk itself says that every run wrote between 7.3 and 8.4 GB. After the first run, Docker sees only about half of it. Why it does not see the rest is not known, and `go_1` still wrote about 1 GB more than the others.

**The rehearsals had another mistake.** `rehearse.py` counted each write three times, once in each layer of this disk, so 8 GB became 24 ([journal](journal/phase-7.md#what-the-reviews-found)).

### Slow batches at the start

In six of the nine runs, a few batches took up to 1.2 seconds, about every 30 seconds, from 31 to 128 seconds after the start: in the three of Rattle, two of Python and one of Go. They cost about 2 seconds in each run. `python_3` had none there, and three near its end. The first idea was the automatic cleaning of PostgreSQL, but it ran 14 or 15 times in every run, also in the ones that did not have them. PostgreSQL said so at the end, and the raw numbers do not have it. **The cause is not known.**

### How it was measured

- **The machine:** a mini PC with a Ryzen 5 7430U, of 6 cores and 12 threads, 61 GiB of memory and Linux 7.0. The consumer had 2 processors and up to 16 GiB, and Kafka and PostgreSQL shared 8 others.
- **The same for all:** the records, the rules, the limit of the batches, the commands of the SQL, and empty tables. The three use [one text](adr/0058-one-command-for-the-rule-of-the-ids.md) for the most delicate command, and only Rattle turns integers into decimals inside the SQL. PostgreSQL started again before each run. It uses general plans for the three, by a [setting of the project](adr/0062-general-plans-for-the-consumers.md). Without it, about a third of the speed goes to making plans.
- **The total time:** from the start of the container to the last `COMMIT`. In Python, it has 1 second of waiting for the last records, and almost nothing in the other two.
- **The batches:** at most 1,000 records. Python fills almost all of them. Go and Rattle also end one where an answer of Kafka ends, so they made 73 more.
- **The libraries:** Go uses `franz-go` 1.22.5 and `pgx` 5.14.0. Python uses `confluent-kafka` 2.16.2, which is written in C underneath, and `psycopg` 3.3.11. Rattle uses the clients that this project wrote.
- **What was open:** the desktop, the app of the AI assistant and `btop`, which the maintainer used to follow the runs. The assistant read the numbers now and then.
- **What happened meanwhile:** Ubuntu looked for updates for 23 seconds, at the end of `rattle_1` and the start of `python_2`. A breaker tripped and the air conditioning, set to 23 °C, was off for about a minute during `go_2`. The computer did not stop, and `go_2` was the fastest of all.
- **Only the whole path was measured.** Nobody measured the reading and the decoding by themselves, which would need new code.

The raw numbers and the nine whole logs are in [`measurements/phase-7/`](../measurements/phase-7).

### The guesses

They were written on 2026-12-25, before any run. **Both were wrong.**

- **The maintainer:** Rattle beats Go. It was the third.
- **The AI assistant:** Go and Rattle close, and Python behind, but not far. Python was the second. It was right about one thing: PostgreSQL is the limit.

## The size of the images

|  | To download | On the disk |
|---|---|---|
| Rattle | 0.18 MB | 1.31 MB |
| Go | 10.1 MB | 30.4 MB |
| Python | 68.1 MB | 283 MB |

The image of Rattle has only the program: no system, and no library but the standard one of Rattle. So it downloads in an instant, has less inside that can go wrong, and is easier to audit and to maintain. The other side: almost all that code is ours, clients included, in a language that few people read. That it is easier is an opinion, and nobody measured it. The images of Go and Python also have what their base images bring.

## The MCP servers

They were not measured again in Phase 7. These numbers are of the [rehearsal of Phase 6](journal/phase-6.md#the-rehearsal-the-servers-with-no-ai), always in the same order. The servers and their images did not change after it.

|  | Rattle | Python | Go |
|---|---|---|---|
| Peak memory | 1.0 MiB | 95 MiB | 15 MiB |
| Time of an answer, median | 137 ms | 141 ms | 142 ms |
| The slowest answer | 0.7 s | 1.4 s | 0.8 s |

The three gave the same bytes, and not one wrong answer. The time is almost all of PostgreSQL, so a few milliseconds do not say which one is faster. An AI assistant also answered [8 questions through each one](journal/phase-6.md#the-rehearsal-with-an-ai-assistant). Every number that it took from the tables was right, and it said so when it could not know. Other assistants and models were not tried.

## What each layer caught

"Broken on purpose" means that somebody put a mistake in the code to see if a check would notice it. The [metrics](metrics.md) count about 1,070 of them in `rattle/`, from Phase 2 to Phase 6. The proof refused most of them, and some were only seen by the tests. Nobody counted them by layer for the whole project.

| Layer | What it caught | What it let through |
|---|---|---|
| The proofs | Mistakes put there on purpose, in what the specification covers. A program that forgets a connection [does not even compile](journal/phase-4.md) | A specification that was wrong. The Kafka client [stopped for good](journal/phase-5.md#the-case-that-nobody-had-foreseen) when no broker was listed: "The proof was right, and the rule was not" |
| Breaking on purpose | A [test of kills](journal/phase-3.md) that never killed where it said. A limit of 60 bytes in place of 64, which [the proof and the official examples accepted](journal/phase-4.md#pull-request-3-hmac-and-pbkdf2) | 42 mistakes were refused, and the contract still accepted [an answer of Kafka that never existed](journal/phase-3.md) |
| The tests, with real servers | A defect of [our producer](journal/phase-3.md#after-pull-request-6-the-producer-that-went-mute), which could go silent after Kafka stopped. A stop signal that the consumer in Rattle [saw too late](journal/phase-5.md#the-program-of-the-consumer-in-rattle), with the proof passing | The consumer in Go [got slower with each part](journal/phase-5.md#the-consumer-in-go-saving-in-postgresql), and only a measurement saw it |
| The review by another session | A request [sent forever](journal/phase-3.md), which the proof accepted. Three broken programs that [passed the proof and all the tests](journal/phase-5.md#the-program-of-the-consumer-in-rattle) | Two decisions that [could stop the service](journal/phase-5.md) after a restart, and a line that could print a password of the tests |
| The maintainer | That three equal tables [could hide the same loss](journal/phase-5.md#the-program-of-the-rehearsal). A way around an error that [was going to hide it](journal/phase-5.md#it-was-going-to-be-hidden) | They approved the specifications that turned out to be wrong, as the reviews did |
| The CI | A script with no tests, and an [image](journal/phase-5.md) that was built with success only where it was written | The silent producer: it passed four times in a row with the defect there |
| The rehearsals | That the first to run, and not Go, seemed to write twice as much | That each write to the disk was counted three times |

**The proof says that the code does what is written. Somebody still has to notice what was not written.** In this project, that came from tests with real servers, from a review that tried to fool the proof, and from a person who asked questions.

**Found and left as it is,** since the code is frozen: the list is in the [journal of Phase 6](journal/phase-6.md#the-end-of-the-phase).

## The price of the proofs

|  | Program | Specification | Proof | Code from outside |
|---|---|---|---|---|
| Consumer in Python | 1,580 lines | none | none | the clients of Kafka and PostgreSQL |
| Consumer in Go | 2,663 lines | none | none | the clients of Kafka and PostgreSQL |
| Consumer in Rattle | 16,179 lines | 7,289 lines | 16,999 lines | only the standard library of Rattle |

The lines were counted at the [end of Phase 5](journal/phase-5.md#what-each-one-cost), with the comments and without the tests, and changed little since then. The one in Python also uses two files of the producer, with 383 lines then and 431 now, which Go has in its own code. It is not a comparison of languages. The one in Rattle has its own clients, written from zero, and a good part of the difference is that.

**The time that the AI assistant took,** as the journals have it:

| Part | Time |
|---|---|
| The messages of Kafka, in Rattle | about 4 h 30 min |
| The Kafka client, in Rattle | about 7 h 15 min, of which 48 min for a defect of the producer in Python |
| The PostgreSQL client, in Rattle, with no password and then with one | about 2 h 20 min for each half |
| The consumer in Rattle | only three parts were timed: 20, 20 and 50 min |
| The consumer in Python | parts of 22, 3, 20 and 35 min |
| The consumer in Go | parts of 15, 40 and 90 min |
| The MCP servers | not timed |

**Do not add them up to compare.** Some count the wait for the maintainer, and others do not. The specifications of the consumer in Rattle were not timed, and nor were most of its parts. The later corrections are not here. The same assistant wrote the three consumers, from the same decisions, when the clients in Rattle were already done.

**To check all the proofs again** takes 8 min 52 s on the mini PC, from an empty cache of the project. A module alone takes from 3 to 17 seconds.

## The language, seen from this project

Rattle is a research preview, and had only one commit when the project started. This is what one project saw, and not a verdict.

| | What helped | What got in the way |
|---|---|---|
| Learning it | The first proof passed after about eight rounds, in ten minutes | Some names are only found by trial: "The name that a borrowed slice has in a specification is not in the documents that I read" |
| Writing proofs | In the MCP server, "the default tactic proved almost everything" | One order of parentheses cost 45 minutes, and a lemma with too many cases had to be cut in three |
| Time to compile | One command says in seconds what is left to prove | Each new folder proves the whole standard library again, in almost 6 minutes |
| Errors of the compiler | Once, a definition that was wrong on purpose made it say a name that no document had | A missing name is refused whatever the code does, so 7 of the mistakes put there on purpose said little, and were done again |
| Libraries | The standard one already writes a number in decimal, with its proof | No Kafka, PostgreSQL, JSON, SHA-256 or Base64: this project wrote them |
| The program | 28 MiB of memory, 0.18 MB of image, and the smallest time out of the saving | Three times the processor of Go |

**What it still lacks, for a project like this one:** a version with a number and a program ready to download, more libraries, and a way to prove how much memory and stack a program uses. A proved program may still run out of stack.

## What it takes to repeat this

**The compiler.** The README of Rattle asks for 4 to 6 hours on 12 cores with 32 GiB of memory. In Phase 0, two machines built it:

|  | Container in the cloud | Mini PC |
|---|---|---|
| Processor | 4 cores | 6 cores, 12 threads |
| Memory | 15 GiB, and 16 of swap | 61 GiB |
| Time | 5 h 42 min | 3 h 42 min |

The one in the cloud had a third of the cores and less than half of the memory that the README asks for. Both made the same compiler, byte for byte. To check the proofs without building it, there is a public [image with the compiler](adr/0063-an-image-with-the-compiler.md).

**The nine runs.** Anyone can do them again with the public images and the program below. But the images are for x86-64, another machine gives other numbers, and the catalog has to be downloaded again, with `scripts/capture_catalog.py`. The USGS corrects it all the time, so the load will not be identical. The program needs Linux with systemd and GNOME, to keep the computer awake, and `--sums` with a file that has the SHA-256 of the new catalog. The images, in `ghcr.io/nielsencampos/`, with the tag `phase6-pre-rehearsal`:

```text
tremor-consumer-go      sha256:eb12331037733e068db5ea0ca5610000454717b14289168420db59c4590d322f
tremor-consumer-python  sha256:86fe11f38db9a7f3a53629a4a6d6166ba31c46c509e65673ef3e20c8c3be5b71
tremor-consumer-rattle  sha256:f0e08f6b77cdddf08e027063e455e74f5b39456366ae363fc5e93afeb08c00c7
```

**With one run of each, how much could be seen?** That Rattle is the third, and little more. In the two rehearsals, with one run of each, the order was the same as here: Go, Python, Rattle. But the 2% between Go and Python is what Go alone changes, so one run of each is not enough to trust that part. The size also changed: Rattle took 9% more than Go in the first rehearsal, with earlier images, 5% more in the second, and 8% more here. This holds for this machine and this load.

## What this is not

- **It is not for production.** It is a laboratory, with no promise of stability or security. No specialist in infrastructure, DevOps or security has reviewed it, so nobody should use it in production without that.
- **It is not proved as a whole.** The proofs cover what the contracts say, in `rattle/`. The [README](../README.md) has the list. What PostgreSQL does with the SQL, and what goes to the log, is only tested.
- **It is not a comparison of languages.** It is three programs, for one task, by the same author. Go and Python are what the maintainer would use to deliver a service like this. Rust and Java also serve, and stayed out so that it fits one person and one mini PC.

**What was never tried:** a consumer that works for days, a power cut, more than one broker of Kafka, a network between machines, and the time from Kafka to the table with the producer live. Nobody compared the tables with the API of the USGS either: "nothing was lost" is about what was in Kafka.

## The program of the nine runs

It stayed out of the repository, since [nothing that runs changes](adr/0073-nothing-that-runs-changes.md). It uses `scripts/rehearse.py` as it is. This is the whole text:

```python
"""The nine runs of Phase 7: three cycles of the three public images, in one Kafka and one
PostgreSQL, each run with a schema of its own. The parts come from `scripts/rehearse.py`, unchanged.

What is different from it: the order changes in each cycle, a write counts once, and not once in
each layer of the disk, and the computer cannot go to sleep. In `python/` of the repository:

    PYTHONPATH=../scripts uv run --env-file ../.env python nine_runs.py CATALOG --out FOLDER

The folder has to be empty. PostgreSQL stays there at the end, with the nine schemas. It leaves with
1 if something is wrong in any run, or if the tables of two runs are not equal.
"""

import argparse
import contextlib
import json
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

import rehearse
from compare_consumers import Failed
from real_kafka import COMPOSE, broker, docker, image

ORDER = ("go", "python", "rattle"), ("python", "rattle", "go"), ("rattle", "go", "python")
NAME = "tremor-nine-runs"
SECTOR = 512


def written_once(container: str) -> tuple[int, int]:
    """
    Asks Docker what a container has used, as `used` of the rehearsal, but takes only the layer of
    the disk with the most writes: the layers have the same bytes.

    Args:
        container (str): Its name.

    Returns:
        tuple[int, int]: The time of processor, in ns, and the bytes written to disk.

    Raises:
        OSError: If Docker does not answer.
        KeyError: If the container is not running.
    """
    with contextlib.closing(rehearse.DockerSocket("localhost", timeout=30)) as line:
        line.request("GET", f"/containers/{container}/stats?stream=false&one-shot=true")
        found = json.loads(line.getresponse().read())
    layers = Counter[tuple[int, int]]()
    for one in found["blkio_stats"]["io_service_bytes_recursive"] or []:
        if one["op"].lower() == "write":
            layers[one["major"], one["minor"]] += one["value"]
    return found["cpu_stats"]["cpu_usage"]["total_usage"], max(layers.values(), default=0)


def disk() -> Path:
    """
    Finds the disk where Docker keeps its files, under all the layers.

    Returns:
        Path: The file where Linux counts what is written in it.

    Raises:
        RuntimeError: As in `docker`.
        CalledProcessError: If Linux does not know the folder.
        Failed: If there is not exactly one disk.
    """
    root = docker("info", "--format", "{{.DockerRootDir}}").strip()
    place = subprocess.check_output(["findmnt", "-no", "SOURCE", "--target", root], text=True)
    layers = subprocess.check_output(["lsblk", "-nslo", "NAME,TYPE", place.strip()], text=True)
    disks = [line.split()[0] for line in layers.splitlines() if line.split()[1] == "disk"]
    if len(disks) != 1:
        raise Failed(f"the files of Docker are in {disks}, and not in one disk")
    return Path("/sys/block") / disks[0] / "stat"


@dataclass
class OneOfNine(rehearse.Run):
    """One run, which knows its cycle and the disk of the machine."""

    cycle: int
    counter: Path

    @property
    def schema(self) -> str:
        """
        Names its schema, which also names its files.

        Returns:
            str: The name.
        """
        return f"{self.consumer}_{self.cycle}"

    def on_disk(self) -> int:
        """
        Reads what the whole machine has written to the disk.

        Returns:
            int: The bytes, since the machine started.
        """
        return int(self.counter.read_text().split()[6]) * SECTOR

    def watch(self, admin: psycopg.Connection) -> dict[str, int]:
        """
        Measures as the rehearsal does, and also what the whole machine wrote meanwhile.

        Args:
            admin (psycopg.Connection): The connection of the administrator.

        Returns:
            dict[str, int]: The last measure.

        Raises:
            Failed: As in `Run.watch`.
            OSError: As in `Run.watch`.
        """
        before = self.on_disk()
        last = super().watch(admin)
        return last | {"machine_written_bytes": self.on_disk() - before}


@contextlib.contextmanager
def awake() -> Iterator[subprocess.Popen[bytes]]:
    """
    Keeps the computer from going to sleep, for `systemd` and for GNOME. It ends with this program,
    also if it is killed, since `cat` ends when nobody holds its input.

    Yields:
        subprocess.Popen[bytes]: What keeps it awake.

    Raises:
        Failed: If one of them does not have it in its list after 10 seconds.
    """
    system = ["systemd-inhibit", "--what=sleep:idle", f"--who={NAME}", "--why=it measures"]
    desktop = ["gnome-session-inhibit", "--inhibit=suspend", f"--app-id={NAME}"]
    command = [*system, "--mode=block", *desktop, "--reason=it measures", "cat"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as holder:
        lists = (["systemd-inhibit", "--list", "--no-pager"], ["gnome-session-inhibit", "--list"])
        end = time.monotonic() + 10
        while not all(NAME in subprocess.check_output(one, text=True) for one in lists):
            if time.monotonic() > end or holder.poll() is not None:
                raise Failed("nothing keeps the computer awake")
            time.sleep(0.2)
        yield holder


def one_run(run: OneOfNine, holder: subprocess.Popen[bytes]) -> dict[str, Any]:
    """
    Does one run. A problem in it does not stop the next ones.

    Args:
        run (OneOfNine): The run.
        holder (subprocess.Popen[bytes]): What keeps the computer awake.

    Returns:
        dict[str, Any]: Its numbers, and under `wrong` what is wrong with them.
    """
    print(f"{run.schema} starts. Its log: docker logs -f {run.container}", flush=True)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        found = run.go()
    except Exception as error:  # whatever it is, it goes to the results
        found = {"wrong": [f"{type(error).__name__}: {error}"]}
    if holder.poll() is not None:
        found["wrong"].append("the computer was free to go to sleep")
    return {"cycle": run.cycle, "started": started} | found


def compare(place: rehearse.Database, schemas: list[str]) -> dict[str, list[str]]:
    """
    Compares the tables of the first run with the ones of each other.

    Args:
        place (rehearse.Database): PostgreSQL.
        schemas (list[str]): The runs, in their order.

    Returns:
        dict[str, list[str]]: The rows that only one of the two has, for each pair.

    Raises:
        psycopg.Error: If a schema is not whole.
    """
    first, *others = schemas
    with place.admin() as admin:
        admin.execute("SET work_mem = '1GB'")
        return {f"{first} and {one}": rehearse.differences(admin, first, one) for one in others}


def nine(options: argparse.Namespace, holder: subprocess.Popen[bytes]) -> dict[str, Any]:
    """
    Downloads the images, fills the topic, does the nine runs and compares them. The results are
    written after each run.

    Args:
        options (argparse.Namespace): The options of the command line.
        holder (subprocess.Popen[bytes]): What keeps the computer awake.

    Returns:
        dict[str, Any]: The results.

    Raises:
        Failed: As in `check_sum` and `disk`, and if Docker does not count the bytes written.
        Exception: As in `rehearse`, before the first run.
    """
    consumer, servers = rehearse.split_processors()
    found: dict[str, Any] = {
        "catalog": {
            "file": options.catalog.name,
            "sha256": rehearse.check_sum(options.catalog, options.sums),
        },
        "machine": rehearse.machine()
        | {"consumer_processors": consumer, "server_processors": servers},
        "order": ORDER,
        "runs": {},
    }
    counter = disk()
    postgres = re.findall(r"image: (postgres:\S+)", COMPOSE.read_text(encoding="utf-8"))
    for one in (*rehearse.IMAGES.values(), image(), *postgres):
        docker("pull", "--quiet", one)
    with broker("nine", host=True) as kafka, rehearse.database(servers) as place:
        docker("update", f"--cpuset-cpus={servers}", kafka.name)
        with place.admin():
            if not rehearse.used(place.name)[1]:
                raise Failed("Docker does not count the bytes written here")
        records, malformed = rehearse.fill(kafka, options.catalog)
        found["catalog"] |= {"records": records, "malformed": malformed}
        place.stays = True
        for cycle, names in enumerate(ORDER, 1):
            for name in names:
                run = OneOfNine(name, kafka, place, records, consumer, options.out, cycle, counter)
                found["runs"][run.schema] = done = one_run(run, holder)
                keep(found, options.out)
                print(f"{run.schema}: {json.dumps(done, indent=1)}", flush=True)
        found["differences"] = compare(place, list(found["runs"]))
        keep(found, options.out)
    return found


def keep(found: dict[str, Any], out: Path) -> None:
    """
    Writes the results as they are now.

    Args:
        found (dict[str, Any]): The results.
        out (Path): The folder.
    """
    (out / "results.json").write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    """
    Does it all, and says if something is wrong.

    Returns:
        int: The exit code: 0, or 1 if something is wrong.

    Raises:
        Failed: As in `nine` and `awake`, and if the folder of the results is not empty.
        Exception: As in `nine`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sums", type=Path, default=rehearse.SUMS)
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    if any(options.out.iterdir()):
        raise Failed(f"{options.out} has results already, and nobody writes over them")
    with awake() as holder:
        found = nine(options, holder)
    wrong = [f"{name}: {one}" for name, run in found["runs"].items() for one in run["wrong"]]
    wrong += [f"{pair}: {one}" for pair, rows in found["differences"].items() for one in rows]
    print("\n".join(f"WRONG: {one}" for one in wrong) or "ok: the nine left the same tables")
    return 1 if wrong else 0


if __name__ == "__main__":
    # The parts of the rehearsal ask this module for it, so they count each write once too.
    rehearse.used = written_once
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
```
