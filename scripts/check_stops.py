"""Sees the consumer in Rattle stop for each reason that needs a real Kafka or a real PostgreSQL 19,
and what `check_consumer.py` and `check_outages.py` leave out: an outage longer than the waits, two
consumers at once, a log that nobody reads, a cancelled transaction and SIGINT.

A program that stops has to leave with code 0, say why in the words of `docs/consumer.md`, and save
nothing more. No log may have a password nor a text of a message: `started` looks at each one.

Each group has a Kafka and a PostgreSQL of its own, with the real migrations, and all run at the
same time: they wait for events. The waits of the program are real, so it takes a bit more than a
minute. Needs Docker. In `python/`:

    uv run python ../scripts/check_stops.py ../rattle/bazel-bin/consumer/program/consume

The words that it asks for are the ones of the consumer in Rattle. `test_check_stops.py` puts the
ones of the consumers in Python and in Go in their place, and the CI runs it.

With names of groups after the program, such as `together full_log`, only those run.
"""

import contextlib
import os
import re
import shlex
import signal
import sys
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from pathlib import Path

from confluent_kafka import KafkaException

import check_outages
from check_consumer import (
    END,
    FETCH,
    KAFKA_PORT,
    START,
    TOPIC,
    ends,
    leave,
    rows,
    texts,
    until,
)
from check_outages import Group, Place, good
from check_postgres import logs
from check_sql import Case, Record
from check_try import PORT
from compare_consumers import MARK, Program
from real_kafka import relay

STOPPED = "ERROR stopped: "
AGAIN = re.compile(r"WARNING trying again in (\d+) s: ")
# How long the client waits for a topic that is not there, and how much later it may give up.
MISSING_S, LATE_S = 60, 15
# The waits for PostgreSQL when the program starts: each is the double, up to the longest.
WAITS = [1, 2, 4, 8, 16, 30, 30]
# How far a wait that happens may be from the one of the log.
FAR_S = 0.5
# After how long the same warning of Kafka goes out again, and the longest wait between two tries.
QUIET_S, NEXT_TRY_S = 30, 8
# More lines than a pipe takes, which is 64 KiB.
MANY = 5_000
# How long to look for a second try that must not come.
CALM_S = 3
REFUSED_ENTRY = 'password authentication failed for user "tremor_consumer"'


# ---- What each consumer says in its own way


@dataclass(frozen=True)
class Words:
    """
    What docs/consumer.md leaves to each consumer. The rest is the same in the three.
    """

    discarded: str  # why an offset from before the start of the log is not in it
    shorter: str  # why one from after its end is not
    password: str  # what PostgreSQL says of a wrong password, with its port as `{port}`
    permission: str
    table: str
    passing: tuple[str, ...] = ()  # the warnings that may come before it stops
    tail: str = "\n"  # where the part of a warning of Kafka that changes each time starts
    leads: bool = False  # whether its client goes on to the address that Kafka gives
    # Whether its client asks for more by itself, before the program did anything with what came.
    asks_ahead: bool = False


# Of the one in Rattle, to the letter.
WORDS = Words(
    "which goes from 5 to 5: 1 offsets were discarded",
    "which goes from 0 to 2",
    "PostgreSQL 28P01: the password is wrong",
    "PostgreSQL 42501: the user may not do this",
    "PostgreSQL 42P01: a table is missing",
)


# ---- Helpers of the groups


def marked(offset: int) -> Record:
    """
    Makes a record that is refused, two in three times, with a text that no log may have: in its
    key, or in a message that ends too early.

    Args:
        offset (int): The offset of the record.

    Returns:
        Record: The record.
    """
    one = good(offset)
    assert one.value is not None
    if offset % 3 == 1:
        return Record(offset, one.time, MARK.encode(), one.value)
    return one if offset % 3 else Record(offset, one.time, one.key, one.value[:-1])


def stops(place: Place, program: Program, why: str, start: str) -> tuple[object, object]:
    """
    Wait until the program stops.

    Args:
        place (Place): Where it works.
        program (Program): The program.
        why (str): Why it has to stop.
        start (str): Where it has to start.

    Returns:
        tuple[object, object]: How it ended and what it said, but for the parts, the refused records
            and the warnings that may come before, and what it had to be.
    """
    code = ends(program)
    lines = [line for line in texts(program) if " batch saved: " not in line]
    lines = [line for line in lines if " refused: " not in line]
    lines = [line for line in lines if not line.startswith(WORDS.passing)]
    return (code, lines), (0, [START.format(place.topic, start), STOPPED + why])


def times(program: Program, text: str) -> list[float]:
    """
    Read when the lines that start in some way were written.

    Args:
        program (Program): The program.
        text (str): How they start.

    Returns:
        list[float]: The time of each one, in seconds.
    """
    found = [line.split(" ", 1) for line in program.lines]
    return [datetime.fromisoformat(at).timestamp() for at, line in found if line.startswith(text)]


def make_again(place: Place, count: int) -> None:
    """
    Make the topic again, with the same name and other records.

    Args:
        place (Place): Where the topic is.
        count (int): How many records it gets.

    Raises:
        RuntimeError: As in `Broker.fill`.
        ConnectionError: As in `Broker.fill`.
    """
    place.kafka.admin.delete_topics([place.topic])[place.topic].result(20)

    def is_made() -> bool:
        """
        Try to make it: Kafka may still be deleting the old one.

        Returns:
            bool: True if it is there.
        """
        with contextlib.suppress(KafkaException):
            place.kafka.topic(place.topic, **{"message.timestamp.after.max.ms": str(2**63 - 1)})
            return True
        return False

    assert until(is_made)
    place.kafka.fill(place.topic, [(1_900_000_000_000, b"other", b"") for _ in range(count)])


# ---- The log is not the one that was saved


def another_log(place: Place) -> Iterator[Case]:
    """
    Find a log that lost its start, one that is shorter, and one that is another.

    Args:
        place (Place): Where it works.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.fill` and `make_again`.
        ConnectionError: As in `Place.fill` and `make_again`.
    """
    place.fill(5)
    with place.running() as program:
        yield "five records", place.finishes(), True
        yield "    how it left", leave(program), (0, True)
    before = rows(place.admin)

    place.kafka.delete_before(place.topic, 5)
    with place.running() as program:
        why = f"offset 4 is not in the log, {WORDS.discarded}"
        yield "the start of the log is gone", *stops(place, program, why, "offset 5")

    make_again(place, 2)
    with place.running() as program:
        why = f"offset 4 is not in the log, {WORDS.shorter}"
        yield "the log is shorter", *stops(place, program, why, "offset 5")

    # Its end is the offset that is asked, which is no error for Kafka: nothing says it yet.
    place.kafka.fill(place.topic, [(1_900_000_000_000, b"other", b"")] * 2)
    with (
        relay(place.kafka.port, WORDS.leads) as between,
        place.running(**{KAFKA_PORT: str(between.port)}) as program,
    ):
        asked = until(lambda: len(between.asked(FETCH)) > 1)
        yield (
            "the log is shorter by one record: it waits",
            (asked, program.process.poll()),
            (True, None),
        )
        place.kafka.fill(place.topic, [(1_900_000_000_000, b"other", b"")])
        why = "the record at offset 4 is not the one that was saved: "
        why += "the topic was made again, or lost its end"
        yield "    and stops when another one comes", *stops(place, program, why, "offset 5")
    yield "    no row was written", rows(place.admin) == before, True

    # Somebody takes the offset away, and the refused records of the old log stay.
    place.admin.execute("DELETE FROM consumer_offsets")
    before = rows(place.admin)
    make_again(place, 3)
    with place.running() as program:
        why = "a refused record from 0 to 2 is already there, and the offset is not: "
        why += "is it another log with the same name?"
        yield "a refused record of another log", *stops(place, program, why, "the start")
    yield "    no row was written", rows(place.admin) == before, True


def no_topic(place: Place) -> Iterator[Case]:
    """
    Ask for a topic that nobody makes. It warns at once and again after 30 seconds, stops after a
    minute, and does not make it.

    Args:
        place (Place): Where it works.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
    """
    place.topic = "never"
    start = time.monotonic()
    with place.running(**{TOPIC: place.topic}) as program:
        gone = until(lambda: program.process.poll() is not None, MISSING_S + LATE_S)
        took = time.monotonic() - start
        yield "a topic that is not there: it leaves", gone, True
        yield "    after a minute", MISSING_S <= took <= MISSING_S + LATE_S or took, True
        first = START.format("never", "the start")
        # Each consumer has its own words after this. The last warning may come as it stops.
        warned = times(program, "WARNING Kafka: ")
        late = [one - at for at in times(program, first) for one in warned[:1]]
        yield "    it warns at once", [one <= NEXT_TRY_S or one for one in late], [True]
        gaps = [later - one for one, later in pairwise(warned)]
        right = [QUIET_S <= gap <= QUIET_S + NEXT_TRY_S or gap for gap in gaps]
        yield "    and again, only after 30 seconds", right, [True] * max(1, len(gaps))
        said = [line for line in texts(program) if not line.startswith("WARNING Kafka: ")]
        why = "there is no partition 0 of a topic never"
        wanted = [first, STOPPED + why]
        yield "    what it said", (program.process.returncode, said), (0, wanted)
    yield "    nobody made the topic", "never" in place.kafka.topics(), False


# ---- Somebody else


def together(place: Place) -> Iterator[Case]:
    """
    Run two programs at once. One stands still with a record that it got, while the other saves it
    and one more. Then somebody deletes the row of the offset.

    Args:
        place (Place): Where they work.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.fill`.
        ConnectionError: As in `Place.fill`.
    """
    place.fill(3, good)
    with (
        relay(place.kafka.port, WORDS.leads) as between,
        place.running(**{KAFKA_PORT: str(between.port)}) as slow,
        place.running() as other,
    ):
        yield "two programs, and all is saved", place.finishes(), True
        if WORDS.asks_ahead:
            past = ("next offset 3", "from offset 3")
            done = until(lambda: any(line.endswith(past) for line in texts(slow)))
            yield "    the slow one is past the first ones", done, True
        # Kafka holds each question for 5 seconds, so a new one leaves time for what comes now.
        asked = len(between.asked(FETCH))
        yield "    one asks for more", until(lambda: len(between.asked(FETCH)) > asked), True
        os.killpg(slow.process.pid, signal.SIGSTOP)
        place.fill(1, good)
        got = until(lambda: any(b"id3" in (came or b"") for _, came in between.asked(FETCH)))
        yield "    it stands still, and the next record is there for it", got, True
        yield "    the other one saves it", place.finishes(), True
        place.fill(1, good)
        yield "    and one more", place.finishes(), True
        before = rows(place.admin)
        os.killpg(slow.process.pid, signal.SIGCONT)
        code = ends(slow)
        why = "the offset is 5, and not from 3 to 4: somebody else moves it"
        yield "    the one that stood still stops", (code, texts(slow)[-1]), (0, STOPPED + why)
        yield "    and wrote no row", rows(place.admin) == before, True
        place.fill(1, good)
        yield "    the other one goes on", place.finishes(), True
        yield "    the tables", place.wrong_rows(), []

        place.admin.execute("DELETE FROM consumer_offsets")
        before = rows(place.admin)
        place.fill(1, good)
        code = ends(other)
        why = "the offset is missing, and not from 6 to 7: somebody else moves it"
        yield "the row of the offset is gone", (code, texts(other)[-1]), (0, STOPPED + why)
        yield "    and wrote no row", rows(place.admin) == before, True


def refused_by_postgres(place: Place) -> Iterator[Case]:
    """
    Enter with a wrong password, which it tries only once. Then it may not write in a table, and a
    table is not there. When all is right again, it saves the rest.

    Args:
        place (Place): Where it works.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.fill`.
        ConnectionError: As in `Place.fill`.
    """
    wrong = {"POSTGRES_CONSUMER_PASSWORD": "a-wrong-password"}
    with place.running(**wrong) as program:
        yield "a wrong password: how it ended", ends(program), 0
        why = WORDS.password.format(port=place.variables[PORT])
        yield "    what it said", texts(program), [STOPPED + why]

    def tries() -> int:
        """
        Count the entries that PostgreSQL refused.

        Returns:
            int: How many there were.
        """
        return logs(place.postgres).count(REFUSED_ENTRY)

    yield "    PostgreSQL refused it", until(lambda: tries() > 0), True
    time.sleep(CALM_S)
    yield "    once, also after a while", tries(), 1

    place.fill(3)
    for about, why, breaks, mends in (
        (
            "the user may not do this", WORDS.permission,
            "REVOKE INSERT ON earthquake_revisions FROM tremor_consumer",
            "GRANT INSERT ON earthquake_revisions TO tremor_consumer",
        ),
        (
            "a table is missing", WORDS.table,
            "ALTER TABLE earthquake_revisions RENAME TO gone",
            "ALTER TABLE gone RENAME TO earthquake_revisions",
        ),
    ):  # fmt: skip
        place.admin.execute(breaks)
        with place.running() as program:
            yield f"{about}: how it ended", ends(program), 0
            yield "    what it said", texts(program)[-1:], [STOPPED + why]
        place.admin.execute(mends)
        yield "    nothing was saved", rows(place.admin), []
    with place.running() as program:
        yield "all is right again", place.finishes(), True
        yield "    how it left", leave(program), (0, True)
    yield "    the tables", place.wrong_rows(), []


# ---- The log of the program


def full_log(place: Place) -> Iterator[Case]:
    """
    Leave the log with no reader while it saves, twice. The lines that went out and the ones that it
    says that were lost are all of them, and no record is lost.

    Args:
        place (Place): Where it works.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.fill`.
        ConnectionError: As in `Place.fill`.
    """
    with tempfile.TemporaryDirectory() as folder:
        fifo = Path(folder) / "log"
        os.mkfifo(fifo)
        reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        place.path = shlex.join(["sh", "-c", f"exec {place.path} 2>{fifo}"])
        kept = b""
        with os.fdopen(reader, "rb", buffering=0) as log, place.running() as program:
            for about in ("nobody reads the log", "    and again"):
                place.fill(MANY, marked)
                yield about, place.finishes(), True
                while more := log.read(1 << 16):
                    kept += more
            yield "    how it left", leave(program), (0, True)
            kept += log.readall()
            program.lines += kept.decode().splitlines(keepends=True)
    said = texts(program)
    lost = [int(one.split()[1]) for one in said if one.endswith(" log lines lost")]
    yield "    it said twice that lines were lost", len(lost), 2
    written = "SELECT xmin FROM rejected_events UNION SELECT xmin FROM earthquake_revisions"
    parts = len(place.admin.execute(written).fetchall())
    refused = sum(one.offset % 3 != 2 for one in place.records)
    # The first line and the last one, one for each part, and one for each refused record.
    yield (
        "    the lines that went out, and the lost ones",
        len(said) - len(lost) + sum(lost),
        2 + parts + refused,
    )
    yield "    the last one", said[-1], END
    yield "    the tables", place.wrong_rows(), []


def cancelled(place: Place) -> Iterator[Case]:
    """
    Read a transaction that was cancelled, which is saved as any other (ADR 27), and leave by
    SIGINT. The next program goes on after the mark of Kafka, which is no record.

    Args:
        place (Place): Where it works.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.fill`.
        ConnectionError: As in `Place.fill`.
    """
    producer = place.kafka.producer(transactional_id="stops")
    producer.init_transactions(30)
    for first, is_good in ((0, True), (4, False)):
        producer.begin_transaction()
        for one in [good(offset) for offset in range(first, first + 3)]:
            assert one.time is not None
            producer.produce(place.topic, one.value, one.key, timestamp=one.time)
            place.records.append(one)
        producer.flush(30)
        (producer.commit_transaction if is_good else producer.abort_transaction)(30)
    with place.running() as program:
        yield "a transaction that was cancelled is saved", until(lambda: place.offset() == 7), True
        program.process.send_signal(signal.SIGINT)
        yield "    SIGINT: how it left", ends(program), 0
        yield "    its last line", texts(program)[-1], END
    yield "    the tables", place.wrong_rows(), []
    place.records.append(good(8))
    place.kafka.fill(place.topic, [(one.time, one.key, one.value) for one in place.records[-1:]])
    with place.running() as program:
        yield "the next program saves what came after", until(lambda: place.offset() == 9), True
        yield "    how it left", leave(program), (0, True)
    yield "    the tables", place.wrong_rows(), []
    yield "    the log", place.wrong_log(), []


# ---- Long outages


def postgres_late(place: Place) -> Iterator[Case]:
    """
    Start with no PostgreSQL, for longer than the longest wait.

    Args:
        place (Place): Where it works.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.fill`, `Place.down` and `Place.up`.
        ConnectionError: As in `Place.fill`.
        psycopg.OperationalError: As in `Place.up`.
    """
    place.fill(3)
    place.down("PostgreSQL", "kill")
    with place.running() as program:

        def waits() -> list[int]:
            """
            Read the waits of the log.

            Returns:
                list[int]: The seconds of each one.
            """
            return [int(one[1]) for line in texts(program) if (one := AGAIN.match(line))]

        enough = until(lambda: len(waits()) == len(WAITS), sum(WAITS) + LATE_S)
        yield "the wait gets to the longest one, twice", enough, True
        yield "    the waits of the log", waits(), WAITS
        at = times(program, "WARNING trying again")
        real = [later - one for one, later in pairwise(at)]
        near = [abs(one - wait) < FAR_S or one for one, wait in zip(real, WAITS, strict=False)]
        yield "    and the ones that happened", near, [True] * (len(WAITS) - 1)
        yield "    SIGTERM in a long wait", leave(program), (0, True)
    place.up("PostgreSQL", "kill")
    with place.running() as program:
        yield "PostgreSQL is there: another one saves", place.finishes(), True
        yield "    how it left", leave(program), (0, True)
    yield "    the tables", place.wrong_rows(), []


def kafka_long(place: Place) -> Iterator[Case]:
    """
    Kafka is away for longer than a warning is quiet. The same one goes out again.

    Args:
        place (Place): Where it works.

    Yields:
        Case: Each case.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.fill`, `Place.down` and `Place.up`.
        ConnectionError: As in `Place.fill`.
        KafkaException: As in `Place.up`.
    """
    place.fill(3)
    with place.running() as program:
        yield "three records", place.finishes(), True
        place.down("Kafka", "kill")

        def repeated() -> list[str]:
            """
            Look for what the log repeats.

            Returns:
                list[str]: The warnings that went out more than once.
            """
            said = [one.partition(WORDS.tail)[0] for one in place.warnings()]
            return sorted({one for one in said if said.count(one) > 1})

        # While Docker closes the port, the first try may be cut and not refused, which is another
        # warning. Then the one that repeats is the second one, 30 seconds later.
        yield "the same warning goes out again", until(repeated, 2 * QUIET_S + LATE_S), True
        gaps = [b - a for one in repeated() for a, b in pairwise(times(program, one))]
        right = [QUIET_S <= gap <= QUIET_S + NEXT_TRY_S or gap for gap in gaps]
        yield "    after 30 seconds", right, [True] * len(gaps)
        place.up("Kafka", "kill")
        place.fill(3)
        yield "    Kafka is there: it saves", place.finishes(), True
        yield "    how it left", leave(program), (0, True)
    yield "    the tables", place.wrong_rows(), []


GROUPS: list[Group] = [
    another_log, no_topic, together, refused_by_postgres, full_log, cancelled, postgres_late,
    kafka_long,
]  # fmt: skip


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(check_outages.main(GROUPS))
