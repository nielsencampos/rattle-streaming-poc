"""Measures the consumer in Rattle alone: how fast it saves a full topic, whether a part takes
longer as the tables grow, how many rows PostgreSQL reads for each record, and its memory.

The load has the real messages of `testdata/feed-week.json`, again and again with other IDs, and two
kinds that a week does not have: events that change their ID, and new versions of saved events. What
is invented is counted apart. Each round starts with an empty PostgreSQL of its own, with the real
migrations, and the topic is full before. Nothing else may run. Needs Docker, and takes about
4 minutes. In `python/`:

    uv run python ../scripts/measure_consumer.py ../rattle/bazel-bin/consumer/program/consume

It leaves with 1 if what is in the tables, or what the log counts, is not what the load has. No
speed makes it fail.
"""

import json
import os
import re
import signal
import statistics
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime
from itertools import pairwise
from pathlib import Path

from check_consumer import KAFKA_PORT, TOPIC, leave
from check_sql import Admin, rows_read
from compare_consumers import Program, postgres, started
from doc_files import ROOT
from real_kafka import Broker, Raw, broker
from tremor_producer.message import Event, decode, encode

# The parts of each round. The last round is longer, for the memory.
ROUNDS = (64, 64, 64, 300)
PART = 1_000
# After how many parts a line says how it goes.
EACH = 50
# An event changes its ID, or gets a new version, this many events later: in another part.
LATER = 1_000
# One in this many events changes its ID, and one in this many gets a new version.
CHANGES, VERSIONS = 10, 20
# How long the program may take for a part before it is given up.
STILL_S = 60.0


# ---- The load


@dataclass
class Load:
    """What goes in the topic, and how much of each kind."""

    records: list[Raw] = field(default_factory=list)
    events: int = 0
    real_ids: int = 0
    invented_ids: int = 0
    changes: int = 0
    versions: int = 0

    def add(self, event: Event) -> None:
        """
        Puts one message at the end.

        Args:
            event (Event): The event of the message.

        Raises:
            MessageError: As in `encode`.
        """
        moment = 1_800_000_000_000 + len(self.records)
        self.records.append((moment, event.event_id.encode(), encode(event)))

    def about(self) -> str:
        """
        Describes the load.

        Returns:
            str: How many records there are, and of which kinds.
        """
        return (
            f"{len(self.records)} records: {self.events} events of the week with a new ID"
            f" ({self.real_ids} with a real other ID and {self.invented_ids} with an invented one),"
            f" {self.changes} events that change their ID, and {self.versions} new versions"
        )


def week() -> list[Event]:
    """
    Reads the real messages of the test file.

    Returns:
        list[Event]: Their events.

    Raises:
        MessageError: As in `decode`.
    """
    text = (ROOT / "testdata" / "feed-week.json").read_text(encoding="utf-8")
    return [decode(bytes.fromhex(one)) for one in json.loads(text)["messages"]]


def events() -> Iterator[Event]:
    """
    Repeats the week without end, each time with other IDs, so that every event is new. Every second
    one has another ID: the real ones, or an invented one, which is of no other event.

    Yields:
        Event: The next event.
    """
    real, turn = week(), 0
    while True:
        for number, one in enumerate(real):
            others = tuple(f"{name}r{turn}" for name in one.other_ids)
            if not others and number % 2:
                others = (f"{one.event_id}i{turn}",)
            yield replace(one, event_id=f"{one.event_id}r{turn}", other_ids=others)
        turn += 1


def load(count: int) -> Load:
    """
    Makes the records of a topic.

    Args:
        count (int): How many records it needs at least. One turn may add up to two more.

    Returns:
        Load: The records, and how many there are of each kind.

    Raises:
        AssertionError: Never: the events have no end.
    """
    made, before = Load(), list[Event]()
    for number, event in enumerate(events()):
        made.add(event)
        made.events += 1
        invented = any(re.search(r"i\d+$", name) for name in event.other_ids)
        made.invented_ids += invented
        made.real_ids += bool(event.other_ids) and not invented
        before.append(event)
        if number >= LATER:
            old = before[number - LATER]
            newer = replace(old, updated=old.updated + 1)
            if number % CHANGES == 0:
                name = f"{old.event_id}n"
                made.add(replace(newer, event_id=name, other_ids=(old.event_id, *old.other_ids)))
                made.changes += 1
            if number % VERSIONS == 1:
                made.add(newer)
                made.versions += 1
        if len(made.records) >= count:
            return made
    raise AssertionError("the events have no end")


# ---- One round


@dataclass
class Sample:
    """The memory of the program after some parts, in KiB."""

    parts: int
    now: int
    peak: int


def memory(program: Program) -> tuple[int, int] | None:
    """
    Reads the memory of the program.

    Args:
        program (Program): The program.

    Returns:
        tuple[int, int] | None: What it has now, and the most that it had, in KiB, or None if the
            program is not there.
    """
    try:
        status = Path(f"/proc/{program.process.pid}/status").read_text(encoding="utf-8")
        return int(re.findall(r"VmRSS:\s+(\d+)", status)[0]), int(
            re.findall(r"VmHWM:\s+(\d+)", status)[0]
        )
    except OSError, IndexError:
        return None


@dataclass
class Part:
    """What a line of the log says of a part."""

    records: int
    end: int
    ms: int
    at: float


def parts(lines: list[str]) -> list[Part]:
    """
    Reads the parts of a log.

    Args:
        lines (list[str]): The lines of the log.

    Returns:
        list[Part]: The parts, in order.
    """
    sentence = r"(\S+)Z INFO batch saved: (\d+) records, next offset (\d+), (\d+) ms\n"
    found = [match for line in lines if (match := re.fullmatch(sentence, line))]
    return [
        Part(
            int(one[2]), int(one[3]), int(one[4]), datetime.fromisoformat(f"{one[1]}Z").timestamp()
        )
        for one in found
    ]


def watch(program: Program, end: int) -> list[Sample]:
    """
    Waits until the log says that all is saved, and looks at the memory meanwhile.

    Args:
        program (Program): The program.
        end (int): The offset after the last record.

    Returns:
        list[Sample]: The memory each time that it was looked at.

    Raises:
        Failed: If the program ends before that, or saves nothing in `STILL_S`.
    """
    samples, late, seen = list[Sample](), time.monotonic() + STILL_S, 0
    while True:
        done = parts(list(program.lines))
        if used := memory(program):
            samples.append(Sample(len(done), *used))
        if done and done[-1].end >= end:
            return samples
        if len(done) > seen:
            seen, late = len(done), time.monotonic() + STILL_S
        if time.monotonic() > late or program.process.poll() is not None:
            raise program.failed(f"it stopped at {done[-1].end if done else 0} of {end}")
        time.sleep(0.05)


def wrong_counts(admin: Admin, made: Load, lines: list[str]) -> list[str]:
    """
    Compares the tables and the log with the load. This is not the check of each row, which
    `compare_consumers.py` and `check_outages.py` do.

    Args:
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        made (Load): What the topic has.
        lines (list[str]): The lines of the log.

    Returns:
        list[str]: Each number that is wrong, and what it had to be.
    """
    asks = """
    SELECT (SELECT count(*) FROM earthquakes), (SELECT count(*) FROM earthquake_revisions),
        (SELECT count(*) FROM earthquakes WHERE superseded_by IS NOT NULL),
        (SELECT count(*) FROM rejected_events), (SELECT max(next_offset) FROM consumer_offsets)
    """
    found = [*(admin.execute(asks).fetchone() or ()), sum(one.records for one in parts(lines))]
    size = len(made.records)
    wanted = [made.events + made.changes, size, made.changes, 0, size, size]
    names = ("events", "versions", "replaced IDs", "refused records", "offset", "records logged")
    return [
        f"{name}: {one}, and not {other}"
        for name, one, other in zip(names, found, wanted, strict=True)
        if one != other
    ]


def jumps(samples: list[Sample]) -> list[str]:
    """
    Looks for each time that the peak of the memory went up after the first part was saved.

    Args:
        samples (list[Sample]): The memory each time that it was looked at.

    Returns:
        list[str]: A line for each time.
    """
    return [
        f"{one.peak} to {other.peak} KiB, with {other.parts} parts saved"
        for one, other in pairwise(samples)
        if one.parts and other.peak > one.peak
    ]


def by_part(whole: list[Part], samples: list[Sample]) -> Iterator[str]:
    """
    Describes how it goes after each 50 parts: the time of a part, and the memory.

    Args:
        whole (list[Part]): The parts.
        samples (list[Sample]): The memory each time that it was looked at.

    Yields:
        str: The next line, two for each 50 parts.
    """
    for first in range(0, len(whole), EACH):
        some = whole[first : first + EACH]
        times = [one.ms for one in some]
        last = [one for one in samples if one.parts <= first + len(some)][-1]
        about = (
            f"parts {first + 1} to {first + len(some)}: median {statistics.median(times):.0f} ms"
        )
        yield f"    {about}, from {min(times)} to {max(times)}"
        yield f"        memory {last.now} KiB, and {last.peak} at the most so far"


def measure(path: str, kafka: Broker, topic: str, made: Load, number: int) -> list[str]:
    """
    Runs one round, and prints what it measured.

    Args:
        path (str): The path of the program.
        kafka (Broker): The broker.
        topic (str): The name of the topic.
        made (Load): What the topic has.
        number (int): The number of the round, which names its PostgreSQL.

    Returns:
        list[str]: What is wrong in the tables or in the log.

    Raises:
        RuntimeError: As in `postgres`.
        psycopg.OperationalError: As in `postgres`.
        Failed: As in `started` and `watch`.
    """
    with postgres(f"measure-{number}") as (variables, admin):
        where = {TOPIC: topic, KAFKA_PORT: str(kafka.port)}
        before, start = rows_read(admin), time.time()
        with started(path, variables | where) as program:
            samples = watch(program, len(made.records))
            leave(program)
        done = parts(program.lines)
        seconds = done[-1].at - start
        opened = done[0].at - done[0].ms / 1000 - start
        rows = (rows_read(admin) - before) / len(made.records)
        # A delivery of Kafka does not end at a whole part, so some are shorter.
        whole = [one for one in done if one.records == PART]
        print(f"round {number}: {len(made.records)} records in {seconds:.2f} s, from the start of")
        print(f"    the program to the last COMMIT: {len(made.records) / seconds:.0f} a second")
        print(f"    of it, before the first part (start, connections, first read): {opened:.2f} s")
        print(f"    {len(done)} parts, {len(whole)} of them whole; {rows:.2f} rows read a record")
        for name, some in (("first", whole[:10]), ("last", whole[-10:])):
            print(f"    the {name} 10 whole parts, in ms: {[one.ms for one in some]}")
        print("\n".join(by_part(done, samples)))
        went_up = jumps(samples)
        print(f"    the peak went up {len(went_up)} times after the first part")
        print("".join(f"        {one}\n" for one in went_up), end="", flush=True)
        return wrong_counts(admin, made, program.lines)


def main() -> int:
    """
    Runs the rounds one after the other, and shows what they measured.

    Returns:
        int: The exit code: 0, or 1 if any left something wrong.

    Raises:
        KafkaException: As in `broker`.
        RuntimeError: As in `Broker.fill`, `broker` and `measure`.
        ConnectionError: As in `Broker.fill`.
        Failed: As in `measure`.
        psycopg.OperationalError: As in `measure`.
    """
    path, wrong = sys.argv[1], list[str]()
    print(f"{os.cpu_count()} processors, and a load of {os.getloadavg()[0]:.2f} before the start")
    with broker("measure") as kafka:
        loads = {size: load(size * PART) for size in dict.fromkeys(ROUNDS)}
        for size, made in loads.items():
            print(f"{size} parts: {made.about()}")
            kafka.topic(f"load-{size}", **{"message.timestamp.after.max.ms": str(2**63 - 1)})
            kafka.fill(f"load-{size}", made.records)
        for number, size in enumerate(ROUNDS, 1):
            wrong += measure(path, kafka, f"load-{size}", loads[size], number)
    print("\n".join(f"WRONG: {one}" for one in wrong) or "ok: the tables have what the load has")
    return 1 if wrong else 0


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
