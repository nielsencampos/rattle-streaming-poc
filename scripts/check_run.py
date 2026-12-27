"""Runs the client's proved `run` against a fake broker that fails on purpose, and checks it.

The proof says what the client does with each answer. This looks from outside: whether the waits
grow, and go back to 100 ms only after a good Fetch; the 60 seconds; a SIGTERM at each point; one
event for each connection; and, above all, that the offset never goes on before the data is saved.
For that, the program keeps the records and the offset in one file, and is killed over and over: at
random moments, and before each one of its system calls. A `kill -9` is not a power cut: whether the
file survives that is not tested. Needs `strace` and `gdb`. It takes a little more than a minute,
since the 60 seconds are real.
"""

import contextlib
import itertools
import os
import random
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import check_connect
from check_connect import Broker, read_exactly, text

FIRST, BATCHES = 7, 24
FULL_WAIT_MS = 5000
# How long after its time a run is stopped.
HUNG_AFTER_S = 8.0
# How long the kills at random may go on with nothing new in the file. A right client may lose many
# times in a row, so it is much more than it needs.
STUCK_AFTER_S = 30.0
# How much later than it said the client may come back.
LATE_S = 1.0
LINES = re.compile(r"(connected|retry|again|stopping|save|end) ?.*")
# The calls that `strace` writes: enough to pair each connection with its event.
CALLS = "socket,close,write,poll,recvfrom"
# Those that the program makes in its loop, to be killed before each one.
KILL_AT = "socket,connect,poll,sendto,recvfrom,close,openat,write,rename,renameat,renameat2"
WORKERS, ROUNDS_S = 6, 40.0
FAULT = re.compile(r"(\+*)(accept|18|3|2|1)(?:([=q~?<hb])(-?\d*))?")


def crc_table() -> list[int]:
    """
    Makes the table of CRC32C, for one byte at a time.

    Returns:
        list[int]: What each byte does to the sum.
    """
    table = []
    for value in range(256):
        for _ in range(8):
            value = value >> 1 ^ (0x82F63B78 if value & 1 else 0)
        table.append(value)
    return table


CRC_TABLE = crc_table()


def crc32c(data: bytes) -> int:
    """
    Sums some bytes as Kafka does to guard each batch.

    Args:
        data (bytes): The bytes.

    Returns:
        int: Their CRC32C.
    """
    crc = 0xFFFFFFFF
    for byte in data:
        crc = crc >> 8 ^ CRC_TABLE[(crc ^ byte) & 0xFF]
    return crc ^ 0xFFFFFFFF


def varint(value: int) -> bytes:
    """
    Writes a number as the records of Kafka do: zigzag, 7 bits in each byte.

    Args:
        value (int): The number, which may be negative.

    Returns:
        bytes: Its bytes.
    """
    left = value << 1 if value >= 0 else (-value << 1) - 1
    data = b""
    while left > 0x7F:
        data += bytes([left & 0x7F | 0x80])
        left >>= 7
    return data + bytes([left])


def batch(base: int, last: int, entries: list[tuple[int, bytes]], control: bool = False) -> bytes:
    """
    Writes a batch. An offset with no record is as after a compaction.

    Args:
        base (int): The first offset.
        last (int): The last offset.
        entries (list[tuple[int, bytes]]): The offset and the value of each record.
        control (bool): Whether it is a batch of Kafka itself, as at the end of a transaction.

    Returns:
        bytes: The bytes, as Kafka keeps them.
    """
    records = b""
    for offset, value in entries:
        body = b"\0" + varint(0) + varint(offset - base) + varint(-1) + varint(len(value)) + value
        records += varint(len(body) + 1) + body + b"\0"
    rest = struct.pack(">hiqqqhii", 0x20 * control, last - base, 0, 0, -1, -1, -1, len(entries))
    rest += records
    return struct.pack(">qiibI", base, len(rest) + 9, 0, 2, crc32c(rest)) + rest


@dataclass
class Log:
    """What the broker has: the batches, and the lines that a reader of all of it keeps."""

    batches: list[tuple[int, int, bytes]] = field(default_factory=list)
    lines: dict[int, str] = field(default_factory=dict)
    end: int = FIRST
    # The offset after the last batch with records. The function gets nothing of a control batch
    # that comes alone at the end, so the file may stay here.
    whole: int = FIRST

    def add(self, count: int, gap: int = 0, control: bool = False) -> None:
        """
        Adds a batch, whose last offsets may have no record.

        Args:
            count (int): How many records.
            gap (int): How many offsets after them have no record.
            control (bool): Whether it is a batch of Kafka itself, whose records nobody gets.
        """
        base, last = self.end, self.end + count + gap - 1
        entries = [(offset, f"value-{offset}".encode()) for offset in range(base, base + count)]
        self.batches.append((base, last, batch(base, last, entries, control)))
        if not control:
            self.lines |= {at: f"{at} 0 - x{value.hex()}\n" for at, value in entries}
            self.whole = last + 1
        self.end = last + 1

    def after(self, offset: int, most: int) -> bytes:
        """
        Reads batches from the start of the one that has an offset, as Kafka does.

        Args:
            offset (int): The offset.
            most (int): How many batches, at most.

        Returns:
            bytes: Their bytes.
        """
        return b"".join([data for _, last, data in self.batches if last >= offset][:most])

    def kept(self, offset: int) -> str:
        """
        Writes the whole file of a reader that has saved everything before an offset.

        Args:
            offset (int): The offset.

        Returns:
            str: The text of the file: the offset, and a line for each record.
        """
        return f"{offset}\n" + "".join(line for at, line in self.lines.items() if at < offset)


def small_log() -> Log:
    """
    Makes a log of two batches of 4 records, from 7 to 14, with a control batch at 15.

    Returns:
        Log: The log.
    """
    log = Log()
    log.add(4)
    log.add(4)
    log.add(1, control=True)
    return log


def random_log(chance: random.Random) -> Log:
    """
    Makes a log of many batches: sizes, gaps and control batches by chance.

    Args:
        chance (random.Random): Chooses. The same one makes the same log.

    Returns:
        Log: The log.
    """
    log = Log()
    for _ in range(BATCHES):
        control = chance.random() < 0.2
        log.add(1 if control else chance.randint(1, 5), chance.choice([0, 0, 1]), control)
    return log


@dataclass
class Case:
    """One run of the program, what the broker does to it, and the lines that it must write.

    `faults` has one item for each connection: when it goes wrong, and how. `accept` drops it at
    once. A number is an API: it drops the connection when that is asked, or, with `=` and a code,
    answers an error; with `q`, a quota; with `~`, the number of another request; with `?`, bytes
    that were changed; with `<`, batches out of order; with `h`, half of the answer; with `b` and a
    leader, no broker at all and no error. Each `+` in front is a good Fetch before that. After the
    last item nothing goes wrong.
    """

    name: str
    lines: list[str]
    faults: list[str] = field(default_factory=list)
    start: str = "7"
    plan: str = "s"
    partition: int = 0
    max_wait_ms: int = 200
    slow_ms: int = 0
    listens: str = "yes"
    most: int = 1
    # SIGTERM, this long after a line of the program or of the broker, `>`, came for the nth time.
    stop_at: tuple[str, int, float] | None = None
    inject: str = ""
    clock_fails: int = 0
    seconds: tuple[float, float] = (0, 12)
    asked: list[int] | None = None
    starts_asked: int | None = None
    known: Broker = field(default_factory=Broker)
    problems: list[str] = field(default_factory=list)


def waits(*each: str, first: int = 1, wait_ms: int = 100) -> list[str]:
    """
    Writes the lines of faults in a row, with the waits that double up to 5 seconds.

    Args:
        *each (str): The faults, in order.
        first (int): The number of the first one.
        wait_ms (int): The wait after the first one.

    Returns:
        list[str]: The lines.
    """
    lines = []
    for number, why in enumerate(each, first):
        lines.append(f"retry {number} in {wait_ms}: {why}")
        wait_ms = min(wait_ms * 2, 5000)
    return lines


C = "connected 9092"
LOST = "(closed|lost 104)"
FIRST_SAVE, SECOND_SAVE = "save 7 11: 4 records", "save 11 15: 4 records"
ALL = [C, FIRST_SAVE, SECOND_SAVE]
PARKED = ("> parked", 1, 0.05)
REFUSED = "request 1 code 6"
# Error 3 until it has been 60 seconds: 17 waits, the last 11 of 5 seconds.
GONE = "request 3 code 3"
MINUTE = (61, 70)


def end(saved: object, why: str, asked: object = None) -> str:
    """
    Writes the last line.

    Args:
        saved (object): The offset that is saved.
        why (str): Why it ended.
        asked (object): The offset that is asked for next, or None for the same one.

    Returns:
        str: The line.
    """
    return f"end saved {saved} asked {saved if asked is None else asked}: {why}"


def stopped(saved: object, why: str, asked: object = None) -> list[str]:
    """
    Writes the last two lines, of a client that stopped by itself.

    Args:
        saved (object): The offset that is saved.
        why (str): Why it stopped.
        asked (object): The offset that is asked for next, or None for the same one.

    Returns:
        list[str]: The two lines.
    """
    return [f"stopping: {why}", end(saved, why, asked)]


CASES = [
    # The waits grow through each step that works, and only a good Fetch starts them again.
    Case(
        "the waits grow, whatever step works",
        [
            *waits(f"request 18 {LOST}", f"request 18 {LOST}", f"request 3 {LOST}"),
            C,
            *waits(f"request 2 {LOST}", first=4, wait_ms=800),
            C,
            *waits(f"request 1 {LOST}", first=5, wait_ms=1600),
            C,
            *waits("quota 50", first=6, wait_ms=3200),
            C,
            *waits(f"request 1 {LOST}", first=7, wait_ms=5000),
            *ALL,
            *stopped(15, "signal in request 1 signal", 16),
        ],
        ["accept", "18", "3", "2", "1", "1q50", "1"],
        "earliest",
        stop_at=PARKED,
        starts_asked=2,
        seconds=(11.3, 16),
    ),
    Case(
        "a good Fetch starts the waits again, also with nothing in it",
        [
            C,
            *waits(f"request 1 {LOST}"),
            C,
            *waits(f"request 1 {LOST}", first=2, wait_ms=200),
            C,
            *waits(f"request 1 {LOST}"),
            C,
            *stopped(16, "signal in request 1 signal"),
        ],
        ["1", "1", "+1"],
        "16",
        stop_at=("> parked", 2, 0.05),
        asked=[16] * 5,
    ),
    Case(
        "the same offset again after a lost connection",
        [
            C,
            FIRST_SAVE,
            *waits(f"request 1 {LOST}"),
            C,
            SECOND_SAVE,
            *waits(f"request 1 {LOST}"),
            C,
            *stopped(15, "signal in request 1 signal", 16),
        ],
        ["+1", "+1h"],
        stop_at=PARKED,
        asked=[7, 11, 11, 15, 15, 16],
    ),
    Case(
        "nobody listens",
        [*waits(*["connect lost 111"] * 4), *stopped(7, "signal in a wait")],
        listens="no",
        stop_at=("retry 4", 1, 0.1),
    ),
    # Quotas: the event says that it was one, what Kafka asked for, and the wait.
    Case(
        "a quota of 1.5 seconds",
        [C, "retry 1 in 1500: quota 1500", *ALL, *stopped(15, "signal in request 1 signal", 16)],
        ["1q1500"],
        stop_at=PARKED,
        seconds=(1.5, 5),
    ),
    Case(
        "a quota of 90 seconds waits 30",
        [C, "retry 1 in 30000: quota 90000", *stopped(7, "signal in a wait")],
        ["1q90000"],
        stop_at=("retry 1", 1, 0.2),
        seconds=(0, 4),
    ),
    # No broker and no error, whoever leads: it passes, and it is not the end (decision 52).
    *(
        Case(
            f"no broker and no error, with the leader {leader}",
            [C, FIRST_SAVE, *waits(REFUSED, "0 brokers"), C, SECOND_SAVE]
            + stopped(15, "signal in request 1 signal", 16),
            ["+1=6", f"3b{leader}"],
            stop_at=PARKED,
            asked=[7, 11, 11, 15, 16],
        )
        for leader in (-1, 1)
    ),
    Case(
        "no broker many times: the waits grow to 5 seconds, and SIGTERM ends one of them",
        [*waits(*["0 brokers"] * 8), *stopped(7, "signal in a wait")],
        ["3b-1"] * 8,
        stop_at=("retry 8", 1, 0.1),
        seconds=(11.3, 16),
    ),
    Case("two brokers", stopped(7, "fault 2 brokers"), known=Broker(brokers=check_connect.TWO)),
    Case("another leader", stopped(7, "fault leader 2, broker 1"), known=Broker(leader=2)),
    # The 60 seconds of what does not exist, which are real.
    *(
        Case(
            f"60 seconds: {name}",
            [
                line
                for retry in waits(*[why] * 17)
                for line in ([C, retry] if fault[0] == "1" else [retry])
            ]
            + ([C] if fault[0] == "1" else [])
            + stopped(7, rf"missing for 6[0-9]\d\d\d {why}"),
            [fault] * 18,
            seconds=MINUTE,
        )
        for name, fault, why in (
            ("no topic", "3=3", GONE),
            ("no partition", "3=0", "no partition of 0"),
            ("a Fetch that says that there is none", "1=3", "request 1 code 3"),
        )
    ),
    Case(
        "a lost connection starts the 60 seconds again",
        [
            *waits(*[GONE] * 12, f"request 18 {LOST}", *[GONE] * 6),
            *stopped(7, "signal in a wait"),
        ],
        ["3=3"] * 12 + ["18"] + ["3=3"] * 6,
        stop_at=("retry 19 ", 1, 0.1),
        seconds=MINUTE,
    ),
    Case(
        "a good Fetch starts the 60 seconds again",
        [
            *waits(*[GONE] * 12),
            C,
            *waits(f"request 1 {LOST}"),
            *waits(*[GONE] * 10, first=2, wait_ms=200),
            *stopped(16, "signal in a wait"),
        ],
        ["3=3"] * 12 + ["+1"] + ["3=3"] * 10,
        "16",
        stop_at=("retry 11 ", 2, 0.1),
        seconds=MINUTE,
    ),
    # SIGTERM at each point.
    Case(
        # In the fifth wait, of 1.6 seconds: the first is over if its line is read late.
        "SIGTERM in the wait of a new try",
        [*waits(*[f"request 18 {LOST}"] * 5), *stopped(7, "signal in a wait")],
        ["18"] * 5,
        stop_at=("retry 5", 1, 0),
        seconds=(1.5, 6),
    ),
    Case(
        "SIGTERM in the connect",
        stopped(7, "signal in connect signal"),
        listens="full",
        stop_at=("> full", 1, 0.4),
    ),
    Case(
        "SIGTERM in a parked Fetch",
        [*ALL, *stopped(15, "signal in request 1 signal", 16)],
        max_wait_ms=FULL_WAIT_MS,
        stop_at=PARKED,
        seconds=(0, 2),
    ),
    Case(
        "SIGTERM with half of a response",
        [C, *stopped(7, "signal in request 1 signal")],
        ["1h"],
        max_wait_ms=FULL_WAIT_MS,
        stop_at=("> half", 1, 0.1),
        seconds=(0, 2),
    ),
    Case(
        "SIGTERM as the last bytes come: the records are handed over once",
        [C, FIRST_SAVE, *stopped(11, "signal in request 1 signal")],
        inject="recvfrom:signal=SIGTERM:when=6",
        asked=[7],
    ),
    *(
        Case(
            f"SIGTERM in the function, which {name}",
            [C, FIRST_SAVE, *lines],
            plan=plan,
            slow_ms=500,
            stop_at=("save", 1, 0.1),
            asked=[7],
            seconds=(0.5, 2.5),
        )
        for name, plan, lines in (
            ("saved all", "s", stopped(11, "signal in request 1 signal")),
            (
                "asks to try again",
                "t",
                ["again 1 in 1000: saved 9", *stopped(9, "signal in a wait")],
            ),
            ("stops", "x", ["stopping: told", end(9, "told 120")]),
        )
    ),
    Case(
        "SIGTERM in the wait of the function, with records in memory",
        [C, FIRST_SAVE, "again 1 in 1000: saved 9", *stopped(9, "signal in a wait")],
        plan="t",
        stop_at=("again", 1, 0.1),
        asked=[7],
        seconds=(0, 0.9),
    ),
    # The function asks to try again: on the same connection, and only for what it did not save.
    Case(
        "the function tries again",
        [
            C,
            FIRST_SAVE,
            "again 1 in 1000: saved 7",
            FIRST_SAVE,
            "again 2 in 2000: saved 7",
            FIRST_SAVE,
            "again 1 in 1000: saved 9",
            "save 9 11: 2 records",
            SECOND_SAVE,
            "again 1 in 1000: saved 15",
            *stopped(15, "signal in request 1 signal", 16),
        ],
        plan="zztsa",
        stop_at=PARKED,
        asked=[7, 11, 15, 16],
        seconds=(5, 9),
    ),
    # What Linux may say in a pause.
    Case(
        "EINTR in the pause: only the time that is left",
        [C, "retry 1 in 1500: quota 1500", *ALL, *stopped(15, "signal in request 1 signal", 16)],
        ["1q1500"],
        stop_at=PARKED,
        inject="poll:error=EINTR:delay_enter=100000:when=11..16",
        seconds=(1.5, 2.0),
    ),
    Case(
        "no memory for the pause",
        ["retry 1 in 100: connect lost 111", *stopped(7, "wait lost 12")],
        listens="no",
        inject="poll:error=ENOMEM:when=2",
    ),
    *(
        Case(
            f"the clock fails in the pause, {name}",
            ["retry 1 in 100: connect lost 111", *stopped(7, "wait defect 22")],
            listens="no",
            clock_fails=reading,
        )
        for name, reading in (("for its deadline", 3), ("before its wait", 4))
    ),
    # What stops the client, with the offset where it was.
    Case(
        "the number of another request",
        [C, FIRST_SAVE, *stopped(11, "fault request 1 4 not 11")],
        ["+1~"],
    ),
    Case(
        "a batch that was changed",
        [C, FIRST_SAVE, *stopped(11, "fault request 1 unreadable")],
        ["+1?"],
    ),
    Case("batches out of order", [C, *stopped(7, "fault batch 7 below 15")], ["1<"]),
    Case(
        "an offset that is gone",
        [C, *stopped(3, "out of range 7 to 42, 4 gone")],
        ["1=1"],
        "3",
        starts_asked=2,
    ),
    Case("the function stops", [C, FIRST_SAVE, "stopping: told", end(9, "told 120")], plan="x"),
    # Settings that are refused: no connection, and no event.
    Case("a negative partition", [end(7, "refused partition -1")], partition=-1, asked=[]),
    Case("a negative offset", [end(-5, "refused offset -5")], start="-5", asked=[]),
    Case("no wait at all", [end(7, "refused max wait 0")], max_wait_ms=0, asked=[]),
]


@dataclass
class Story:
    """What happened in one run, and when: the lines of the program, and with `>` the broker's."""

    lines: list[tuple[float, str]] = field(default_factory=list)
    changed: threading.Condition = field(default_factory=threading.Condition)
    over: threading.Event = field(default_factory=threading.Event)

    def tell(self, line: str) -> None:
        """
        Adds a line.

        Args:
            line (str): The line. The ones of the broker start with `>`.
        """
        with self.changed:
            self.lines.append((time.monotonic(), line))
            self.changed.notify_all()

    def wait_for(self, start: str, count: int, limit_s: float) -> None:
        """
        Waits until a line that starts like this came so many times, or the run is over.

        Args:
            start (str): How the line starts.
            count (int): How many times.
            limit_s (float): How long to wait, in seconds.
        """

        def came() -> bool:
            """
            Says whether there is nothing more to wait for.

            Returns:
                bool: True if there were enough lines, or if the run is over.
            """
            seen = sum(line.startswith(start) for _, line in self.lines)
            return seen >= count or self.over.is_set()

        with self.changed:
            self.changed.wait_for(came, limit_s)

    def end(self) -> None:
        """Says that the run is over, so nobody waits any more."""
        self.over.set()
        with self.changed:
            self.changed.notify_all()

    def of_program(self) -> list[tuple[float, str]]:
        """
        Lists the lines of the program.

        Returns:
            list[tuple[float, str]]: The lines, each one with the time when it was read.
        """
        return [(at, line) for at, line in self.lines if line[0] != ">"]

    def of_broker(self, start: str) -> list[tuple[float, str]]:
        """
        Lists the lines of the broker that start in some way.

        Args:
            start (str): How they start, with the `>`.

        Returns:
            list[tuple[float, str]]: The lines, each one with its time.
        """
        return [(at, line) for at, line in self.lines if line.startswith(start)]


def no_broker(leader: int) -> bytes:
    """
    Writes the body of Metadata version 4 with no broker, no controller and no error.

    Args:
        leader (int): The leader of the partition.

    Returns:
        bytes: The body, without the header of the response.
    """
    topic = struct.pack(">h", 0) + text(check_connect.TOPIC) + struct.pack(">bi", 0, 1)
    # The partition: no error, its number, the leader, one replica and one in sync.
    part = struct.pack(">h6i", 0, 0, leader, 1, 1, 1, 1)
    return struct.pack(">ii", 0, 0) + text("fake") + struct.pack(">ii", -1, 1) + topic + part


@dataclass
class Fake:
    """The fake broker of one run."""

    log: Log
    story: Story
    known: Broker
    faults: Iterator[str]
    most: int = 1

    def fetched(self, request: bytes, kind: str, value: str) -> bytes:
        """
        Writes the body of Fetch version 4, right or wrong. At the end of the log it waits.

        Args:
            request (bytes): The request.
            kind (str): The sign of the fault, or nothing for a right answer.
            value (str): The number of the fault, if it has one.

        Returns:
            bytes: The body, without the header of the response.
        """
        (offset,) = struct.unpack(">q", request[-12:-4])
        (max_wait_ms,) = struct.unpack(">i", request[20:24])
        self.story.tell(f"> asked 1 from {offset}")
        data = self.log.after(offset, self.most)
        if not data and not kind:
            self.story.tell("> parked")
            self.story.over.wait(max_wait_ms / 1000)
        if kind == "<":
            data = self.log.batches[1][2] + self.log.batches[0][2]
        if kind == "?":
            data = data[:-3] + b"\xff" + data[-2:]
        code = int(value) if kind == "=" else 0
        if kind == "=":
            data = b""
        if kind == "q":
            # As Kafka does: a time to wait, and no topic at all.
            return struct.pack(">ii", int(value), 0)
        head = struct.pack(">ii", 0, 1) + text(check_connect.TOPIC)
        part = struct.pack(">iihqqi", 1, 0, code, self.log.end, self.log.end, 0)
        return head + part + struct.pack(">i", len(data)) + data

    def body(self, api: int, request: bytes, kind: str, value: str) -> bytes:
        """
        Writes the body of an answer.

        Args:
            api (int): The number of the request.
            request (bytes): The request.
            kind (str): The sign of the fault, or nothing for a right answer.
            value (str): The number of the fault, if it has one.

        Returns:
            bytes: The body, without the header of the response.
        """
        if api == 1:
            return self.fetched(request, kind, value)
        self.story.tell(f"> asked {api}")
        if api == 3 and kind == "=" and value == "0":
            # The same bytes, with no partition: 18 fewer at the end, and a count of 0.
            whole = check_connect.answer(self.known, api, request)
            return whole[:-22] + struct.pack(">i", 0)
        if api == 3 and kind == "b":
            return no_broker(int(value))
        broker = Broker(topic_code=int(value)) if kind == "=" else self.known
        return check_connect.answer(broker, api, request)

    def talk(self, client: socket.socket, fault: str) -> None:
        """
        Answers one connection until the client leaves, or until it has to go wrong.

        Args:
            client (socket.socket): The connection.
            fault (str): What goes wrong and when, as `FAULT` reads it, or nothing.
        """
        found = FAULT.fullmatch(fault)
        good, wrong_at, kind, value = found.groups("") if found else ("", "", "", "")
        fetches = len(good)
        while header := read_exactly(client, 4):
            request = read_exactly(client, struct.unpack(">i", header)[0])
            api, _, number = struct.unpack(">hhi", request[:8])
            wrong = str(api) == wrong_at and not (api == 1 and fetches)
            fetches -= api == 1
            if wrong and not kind:
                self.story.tell(f"> asked {api}" + self.offset_of(api, request))
                return
            body = self.body(api, request, kind if wrong else "", value)
            shown = number + 7 if wrong and kind == "~" else number
            message = struct.pack(">ii", len(body) + 4, shown) + body
            if wrong and kind == "h":
                client.sendall(message[: len(message) // 2])
                self.story.tell("> half")
                # Closed at once if another fault comes after it, and held if it is the last one.
                if not self.is_last:
                    return
                self.story.over.wait()
                return
            client.sendall(message)

    is_last = False

    @staticmethod
    def offset_of(api: int, request: bytes) -> str:
        """
        Says from which offset a Fetch is, for the line of the story.

        Args:
            api (int): The number of the request.
            request (bytes): The request.

        Returns:
            str: The end of the line, or nothing for any other request.
        """
        return f" from {struct.unpack('>q', request[-12:-4])[0]}" if api == 1 else ""

    def serve(self, listener: socket.socket) -> None:
        """
        Takes one client after the other, until the listener closes.

        Args:
            listener (socket.socket): Where the clients come in.
        """
        while True:
            try:
                client, _ = listener.accept()
            except OSError:
                return
            self.story.tell("> accept")
            fault = next(self.faults, "")
            with client, contextlib.suppress(OSError, struct.error):
                if fault != "accept":
                    self.talk(client, fault)


@contextlib.contextmanager
def serving(fake: Fake, listens: str = "yes") -> Iterator[int]:
    """
    Starts the fake broker, where it may also not answer.

    Args:
        fake (Fake): What it does with each client.
        listens (str): `yes`, `no` if nobody is at the port, or `full` if nobody gets in.

    Yields:
        int: The port.
    """
    if listens == "no":
        with check_connect.place_to_connect(check_connect.Case("", "", listens="no")) as port:
            yield port
        return
    with contextlib.ExitStack() as stack:
        listener = stack.enter_context(socket.create_server(("127.0.0.1", 0), backlog=0))
        port = listener.getsockname()[1]
        if listens == "full":
            stack.enter_context(check_connect.full(port, lambda: fake.story.tell("> full")))
        else:
            listener.listen(8)
            server = threading.Thread(target=fake.serve, args=(listener,))
            server.start()
            stack.callback(server.join)
            stack.callback(listener.shutdown, socket.SHUT_RDWR)
            stack.callback(fake.story.end)
        yield port


# Hides the vDSO, so that the clock is a system call, and changes the answer of one of its calls.
HIDE_VDSO = """set debuginfod enabled off
starti
set $at = (long *) $sp + *(long *) $sp + 2
while *$at != 0
set $at = $at + 1
end
set $at = $at + 1
while *$at != 33
set $at = $at + 2
end
set *$at = 1
catch syscall clock_gettime
"""


def command(program: list[str], case: Case, folder: Path) -> list[str]:
    """
    Writes the command: the program, below `strace` or, to break the clock, `gdb`.

    Args:
        program (list[str]): The words of the command of the program.
        case (Case): Says what is broken.
        folder (Path): Where `strace` writes the calls, or where the commands of `gdb` go.

    Returns:
        list[str]: The words of the command.
    """
    if case.clock_fails:
        script = folder / "gdb"
        steps = "continue\n" * 2 * case.clock_fails + "set $rax = -22\ndelete\ncontinue\n"
        script.write_text(HIDE_VDSO + steps)
        return ["gdb", "-q", "-batch", "-nx", "-x", str(script), "--args", *program]
    inject = [f"--inject={case.inject}"] if case.inject else []
    log = ["-qq", "-o", str(folder / "calls"), "-e", "signal=none", "-e", f"trace={CALLS}"]
    return ["strace", *log, *inject, *program]


def listen_to(process: subprocess.Popen[str], story: Story) -> None:
    """
    Adds each line of the program to the story, when it comes.

    Args:
        process (subprocess.Popen[str]): The program.
        story (Story): Gets the lines, and is told when there are no more.
    """
    assert process.stderr is not None
    for line in process.stderr:
        if LINES.fullmatch(line.strip()):
            story.tell(line.strip())
    process.stderr.close()
    story.end()


def stop(process: subprocess.Popen[str], below: bool, sent: signal.Signals) -> None:
    """
    Sends a signal to the program, which may be below `strace`.

    Args:
        process (subprocess.Popen[str]): The program, or the `strace` above it.
        below (bool): Whether it is below `strace`.
        sent (signal.Signals): The signal.
    """
    pid = process.pid
    with contextlib.suppress(OSError, IndexError):
        if below:
            pid = int(Path(f"/proc/{pid}/task/{pid}/children").read_text().split()[0])
        os.kill(pid, sent)


def play(program: str, case: Case) -> tuple[Story, list[str], float]:
    """
    Runs one case. What is wrong with its end goes in the case.

    Args:
        program (str): The path of the program.
        case (Case): The case.

    Returns:
        tuple[Story, list[str], float]: Its story, its system calls and how long it took, in
            seconds.
    """
    story, limit_s = Story(), case.seconds[1] + HUNG_AFTER_S
    fake = Fake(small_log(), story, case.known, iter(case.faults), case.most)
    fake.is_last = len(case.faults) == 1
    fake.most = 2 if "1<" in case.faults else case.most
    with serving(fake, case.listens) as port, tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        settings = [case.start, case.partition, case.max_wait_ms, case.plan, case.slow_ms]
        plain = [program, str(port), str(folder / "kept"), *map(str, settings), "quakes"]
        start = time.monotonic()
        process = subprocess.Popen(
            command(plain, case, folder),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        reader = threading.Thread(target=listen_to, args=(process, story))
        reader.start()
        if case.stop_at:
            line, count, later = case.stop_at
            story.wait_for(line, count, limit_s)
            time.sleep(later)
            stop(process, True, signal.SIGTERM)
        try:
            process.wait(limit_s)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            case.problems.append("it did not end")
        seconds = time.monotonic() - start
        reader.join()
        log = folder / "calls"
        calls = log.read_text().splitlines() if log.exists() else []
    if process.returncode != 0:
        case.problems.append(f"exit code {process.returncode}")
    return story, calls, seconds


def wait_of(line: str) -> float:
    """
    Reads the least that a wait may take. The clock of the client has only whole milliseconds, so a
    right wait may be almost 1 shorter than what the line says. A line with no number is refused by
    its text, and not here.

    Args:
        line (str): The line that says the wait.

    Returns:
        float: The wait, in seconds, or 0 if the line has none.
    """
    found = re.match(r"\w+ \d+ in (\d+)", line)
    return (int(found[1]) - 1) / 1000 if found else 0.0


def judge(case: Case, line: str, least: float, start: float, read: float, back: float) -> None:
    """
    Refuses a client that came back too soon or too late.

    The line may be read when its wait is already going on. So the least time counts from `start`,
    something that the broker did before the wait: a late line only makes that time longer. The most
    time counts from when the line was read.

    Args:
        case (Case): Gets what is wrong.
        line (str): The line that says the wait.
        least (float): The shortest right time, in seconds.
        start (float): When the broker did the last thing before the wait.
        read (float): When the line was read.
        back (float): When the client came back.
    """
    if back - start < least:
        case.problems.append(f"{line!r} came back {back - start:.3f} s after the broker")
    if back - read > wait_of(line) + LATE_S:
        case.problems.append(f"{line!r} took {back - read:.3f} s")


def check_retries(case: Case, story: Story) -> None:
    """
    Checks the wait before each new connection. It counts from the last thing that the broker did
    before that connection, which is in the one that was lost.

    Args:
        case (Case): Gets what is wrong.
        story (Story): What the program and the broker said.
    """
    broker = story.of_broker(">")
    # By the order, and not by the time: a connection may come before the line of its wait is read.
    again = [
        (broker[place - 1][0], at)
        for place, (at, line) in enumerate(broker)
        if line == "> accept" and place
    ]
    retries = [(at, line) for at, line in story.of_program() if line.startswith("retry")]
    # The last one has no connection if a signal ended its wait.
    for (read, line), (start, back) in zip(retries, again, strict=False):
        judge(case, line, wait_of(line), start, read, back)


def check_agains(case: Case, story: Story) -> None:
    """
    Checks the waits that the function asked for. They count from the Fetch that brought the
    records, and add up, since the function may ask many times before the next Fetch.

    Args:
        case (Case): Gets what is wrong.
        story (Story): What the program and the broker said.
    """
    fetches = [(at, line.rsplit(" ", 1)[1]) for at, line in story.of_broker("> asked 1 ")]
    first = {offset: at for at, offset in reversed(fetches)}
    start = least = 0.0
    for (read, line), (after, following) in itertools.pairwise(story.of_program()):
        if line.startswith("save"):
            fetched = first.get(line.removeprefix("save ").split(" ")[0], start)
            start, least = fetched, least if fetched == start else 0.0
        if line.startswith("again") and not following.startswith("stopping"):
            least += wait_of(line)
            back = min([after, *(at for at, _ in fetches if at > read)])
            judge(case, line, least, start, read, back)


def check_calls(case: Case, calls: list[str]) -> None:
    """
    Checks that each connection closes once, and has one event, which comes right after it.

    Args:
        case (Case): Says what was asked, and gets what is wrong.
        calls (list[str]): The lines of `strace`.
    """
    steps = ""
    for call in calls:
        if call.startswith("socket(AF_INET"):
            number, steps = call.rsplit("= ", 1)[1], steps + "o"
        elif steps and call.startswith(f"close({number})"):
            steps += "x"
        elif re.match(r'write\(2, "(retry|stopping)', call):
            steps += "e"
        if re.match(r"poll\(.*, 0\) +=", call):
            case.problems.append("it waited for 0 ms, which is a turn for nothing")
    # The last pause may end by itself: then it stops with no connection.
    if case.asked != [] and not re.fullmatch("(oxe)+e?", steps):
        case.problems.append(f"connections, closes and events are {steps}")


def check(program: str, case: Case) -> str:
    """
    Runs one case. What is wrong goes in the case.

    Args:
        program (str): The path of the program.
        case (Case): The case.

    Returns:
        str: A line about it.
    """
    story, calls, seconds = play(program, case)
    came = [line for _, line in story.of_program()]
    for wanted, line in itertools.zip_longest(case.lines, came, fillvalue="nothing"):
        if not re.fullmatch(wanted, line):
            case.problems.append(f"it said {line!r} in place of {wanted!r}")
            break
    if not case.seconds[0] <= seconds <= case.seconds[1]:
        case.problems.append(f"it took {seconds:.3f} s")
    asked = [int(line.rsplit(" ", 1)[1]) for _, line in story.of_broker("> asked 1 ")]
    if case.asked is not None and asked != case.asked:
        case.problems.append(f"it asked from {asked}")
    starts = len(story.of_broker("> asked 2"))
    if case.starts_asked is not None and starts != case.starts_asked:
        case.problems.append(f"it asked {starts} times where the log starts")
    check_retries(case, story)
    check_agains(case, story)
    if calls:
        check_calls(case, calls)
    return f"{came[-1] if came else 'nothing'}, {seconds:.1f} s"


# ---- Nothing lost, nothing repeated


def is_whole(log: Log, file: Path) -> tuple[int, str]:
    """
    Compares the file of a program with the log.

    Args:
        log (Log): What the broker has.
        file (Path): The file, which may not be there yet.

    Returns:
        tuple[int, str]: The offset in the file, and what is wrong with the records that are before
            it, or nothing.
    """
    if not file.exists():
        return FIRST, ""
    kept = file.read_text()
    first = kept.split("\n", 1)[0]
    if not first.isdigit():
        return FIRST, f"the file has {kept!r}"
    offset = int(first)
    return offset, "" if kept == log.kept(offset) else f"at {offset} the file has {kept!r}"


def random_faults(chance: random.Random) -> Iterator[str]:
    """
    Chooses a fault for each connection. Two of three connections go wrong.

    Args:
        chance (random.Random): Chooses.

    Yields:
        str: The fault, or nothing. They never end.
    """
    while True:
        good = "+" * chance.randint(0, 6)
        step = chance.choice(["accept", "18", "3", "2", good + "1", good + "1h", good + "1q1"])
        yield chance.choice(["", step, step])


def killed_at_random(program: str, seed: int, until: float) -> tuple[str, list[str]]:
    """
    Reads a whole log again and again, killed at random moments, with a broker that drops it.

    After each kill, the file must have exactly the records before its offset. The next program
    starts from that offset.

    Args:
        program (str): The path of the program.
        seed (int): Chooses the logs, the faults and the moments. The time of the machine counts
            too.
        until (float): When to stop, by the clock of `time.monotonic`.

    Returns:
        tuple[str, list[str]]: A line about it, and what went wrong.
    """
    chance = random.Random(seed)
    kills = drops = logs = 0
    problems: list[str] = []
    while time.monotonic() < until and not problems:
        log, story = random_log(chance), Story()
        faults = random_faults(chance)
        fake = Fake(log, story, Broker(offsets=((0, FIRST),)), faults, most=3)
        with serving(fake) as port, tempfile.TemporaryDirectory() as name:
            file, offset, moved = Path(name) / "kept", FIRST, time.monotonic()
            while offset < log.whole and not problems:
                plan = "".join(chance.choices("sssstza", k=9))
                process = subprocess.Popen(
                    [program, str(port), str(file), "earliest", "0", "50", plan, "0", "quakes"],
                    stderr=subprocess.DEVNULL,
                )
                # Most die young, in the middle of the records, and a few go far.
                time.sleep(chance.choice([0.02, 0.05, 0.2, 1.5]) * chance.random())
                process.kill()
                process.wait()
                kills += 1
                before, (offset, wrong) = offset, is_whole(log, file)
                problems += [wrong] if wrong else []
                if offset < before:
                    problems.append(f"the offset went back from {before} to {offset}")
                if offset != before:
                    moved = time.monotonic()
                elif time.monotonic() > moved + STUCK_AFTER_S:
                    problems.append(f"it stayed at {offset}")
        drops += len(story.of_broker("> accept"))
        logs += 1
    said = f"seed {seed}: {logs} logs whole, {kills} kills, {drops} connections"
    return said, problems


def calls_made(program: str) -> list[tuple[str, int]]:
    """
    Runs the program to the end of the small log, and lists the calls that it made.

    Args:
        program (str): The path of the program.

    Returns:
        list[tuple[str, int]]: The name of each call, and which one of that name it was.

    Raises:
        AssertionError: If the program goes wrong when nobody kills it.
    """
    log, story = small_log(), Story()
    with serving(small_fake(log, story)) as port, tempfile.TemporaryDirectory() as name:
        file, out = Path(name) / "kept", Path(name) / "calls"
        watch = ["strace", "-qq", "-o", str(out), "-e", f"trace={KILL_AT}", "-e", "signal=none"]
        wrong = finish([*watch, *small_reader(program, port, file)], log, file)
        if wrong:
            raise AssertionError(f"not killed, {wrong}")
        names = Counter(line.split("(", 1)[0] for line in out.read_text().splitlines())
    return [(name, number) for name in names for number in range(1, names[name] + 1)]


def small_fake(log: Log, story: Story) -> Fake:
    """
    Makes the broker that drops the second connection after one answer.

    Args:
        log (Log): What it has.
        story (Story): Gets what it does.

    Returns:
        Fake: The broker.
    """
    return Fake(log, story, Broker(offsets=((0, FIRST),)), iter(["", "+1"]), most=1)


def small_reader(program: str, port: int, file: Path) -> list[str]:
    """
    Writes the command that reads the small log, with a try again in the middle.

    Args:
        program (str): The path of the program.
        port (int): Where the broker is.
        file (Path): Where the program saves.

    Returns:
        list[str]: The words of the command.
    """
    return [program, str(port), str(file), "earliest", "0", "50", "sts", "0", "quakes"]


def finish(command: list[str], log: Log, file: Path) -> str:
    """
    Runs until the file has the whole log or the program ends.

    The signals go to the whole group, since `strace` ignores its own SIGTERM.

    Args:
        command (list[str]): The words of the command.
        log (Log): What the broker has.
        file (Path): Where the program saves.

    Returns:
        str: What it did wrong if it did neither, or if it did not leave, or nothing.
    """
    process = subprocess.Popen(command, stderr=subprocess.DEVNULL, start_new_session=True)
    late = time.monotonic() + HUNG_AFTER_S
    while process.poll() is None and is_whole(log, file)[0] < log.whole:
        if time.monotonic() > late:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            return "it never finished"
        time.sleep(0.01)
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(HUNG_AFTER_S)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        return "it did not leave after SIGTERM"
    return ""


def killed_before_call(program: str, call: tuple[str, int]) -> tuple[bool, str]:
    """
    Kills the program before a system call, and lets another one finish.

    `strace` counts the calls of each name apart, so a call is a name and a number: with many names
    at once, only the first to get there counts.

    Args:
        program (str): The path of the program.
        call (tuple[str, int]): The name of the call, and which one of that name.

    Returns:
        tuple[bool, str]: Whether the program was killed before the whole log was saved, and what
            went wrong, or nothing.
    """
    log, story = small_log(), Story()
    named, number = call
    with serving(small_fake(log, story)) as port, tempfile.TemporaryDirectory() as name:
        file = Path(name) / "kept"
        plain = small_reader(program, port, file)
        inject = f"--inject={named}:signal=SIGKILL:when={number}"
        quiet = ["-qq", "-o", "/dev/null", "-e", f"trace={named}", "-e", "signal=none"]
        wrong = finish(["strace", *quiet, inject, *plain], log, file)
        offset, bad = is_whole(log, file)
        killed = offset < log.whole
        if killed and not (wrong or bad):
            wrong = finish(plain, log, file)
            offset, bad = is_whole(log, file)
        if not (wrong or bad) and offset < log.whole:
            wrong = f"it ended at {offset}"
    said = wrong or bad
    return killed, f"{named} {number}: {said}" if said else ""


def check_kills(program: str, pool: ThreadPoolExecutor) -> tuple[str, list[str]]:
    """
    Kills the program before each system call that it makes in a whole run.

    Args:
        program (str): The path of the program.
        pool (ThreadPoolExecutor): Runs many at the same time.

    Returns:
        tuple[str, list[str]]: A line about it, and what went wrong.

    Raises:
        AssertionError: As in `calls_made`.
    """
    calls = calls_made(program)
    results = list(pool.map(lambda call: killed_before_call(program, call), calls))
    killed = [name for (name, _), (was, _) in zip(calls, results, strict=True) if was]
    each = ", ".join(f"{name} {number}" for name, number in Counter(killed).items())
    problems = [wrong for _, wrong in results if wrong]
    if not any(name.startswith("rename") for name in killed):
        problems.append("it was never killed before the file changes")
    return f"killed before each of {len(killed)} system calls: {each}", problems


def main() -> int:
    """
    Runs every case.

    Returns:
        int: 1 if any went wrong, or 0.

    Raises:
        AssertionError: As in `check_kills`.
    """
    program = os.path.abspath(sys.argv[1])
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else time.time_ns() % 1_000_000
    results: list[tuple[str, list[str], str]] = []
    # Almost all of the time is waiting, so many run at once.
    with ThreadPoolExecutor(len(CASES)) as cases, ThreadPoolExecutor(2 * WORKERS) as killers:
        until = time.monotonic() + ROUNDS_S
        lines = [cases.submit(check, program, case) for case in CASES]
        rounds = [
            killers.submit(killed_at_random, program, seed + place, until)
            for place in range(WORKERS)
        ]
        with ThreadPoolExecutor(2 * WORKERS) as few:
            said, problems = check_kills(program, few)
        results.append(("nothing lost or repeated, at each call", problems, said))
        for each in rounds:
            said, problems = each.result()
            results.append(("nothing lost or repeated, at random", problems, said))
        results += [
            (case.name, case.problems, line.result())
            for case, line in zip(CASES, lines, strict=True)
        ]
    failures = sum(bool(problems) for _, problems, _ in results)
    for name, problems, about in results:
        print(f"{'WRONG' if problems else 'ok'}: {name}: {about}")
        for problem in problems:
            print(f"    {problem}")
    print(f"{len(results) - failures} of {len(results)} cases")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
