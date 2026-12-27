"""Runs the client's proved `run` against a real Kafka 4.4.0, and checks what it read.

The contract of the loop does not say that the responses came from Kafka: this is where that is
seen. Each value has a number made up in this run, and what the client saved is compared, record by
record, with what `librdkafka` reads from the same log: offset, time, key, value and headers. The
brokers are only for this. It needs Docker and `kafka-dump-log.sh`, which comes in the image. It
takes about 80 seconds, since the quotas and the 60 seconds are real. It shows nothing of a power
cut, of many brokers, of another version of Kafka, or of days of running.
"""

import itertools
import json
import os
import random
import re
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from confluent_kafka import Producer

from capture_kafka import exchange, metadata_v4
from check_run import Story, batch, listen_to
from real_kafka import Broker, Truth, broker, cut_at_end, relay

VECTORS = Path(__file__).resolve().parent.parent / "testdata" / "message-v1.json"
SEED = time.time_ns() % 1_000_000
# How long each case goes on.
KILLS_S, WORKERS, ENOUGH_KILLS = 40.0, 4, 100
HELD_S, LATE_TOPIC_S = 60.0, 20.0
# Longer than the 9 seconds after which Kafka may mark a broker as unavailable, and than the 15
# that the client waits for a Fetch.
FROZEN_S = 20.0
PARKED = 20
LEAVES_IN_S = 0.1
# How long a client that has to stop by itself may take.
ENDS_IN_S = 20.0
LIMIT_S = 60.0
# How long a producer may take to send what is left, once Kafka is back.
FLUSH_S = 30
# The faults of an outage that decisions 21 and 52 say to try again.
PASSES = re.compile(
    r"(connect|request \d+) (closed|timed out|lost \d+|code (-1|3|5|6|9|56|74|75|78))|0 brokers"
)
RATE = 10_000
# The end of a client that got SIGTERM while the broker held its Fetch.
PARKED_END = "signal in request 1 signal"


def offset_in(kept: str) -> int:
    """
    Reads where a file stopped.

    Args:
        kept (str): The text of the file.

    Returns:
        int: The offset in its first line, or -1 if there is none.
    """
    first = kept.split("\n", 1)[0]
    return int(first) if first.isdigit() else -1


def difference(kept: str, wanted: str) -> str:
    """
    Looks for the first line that is not what it has to be.

    Args:
        kept (str): The text of the file.
        wanted (str): What it has to be.

    Returns:
        str: That line and the right one, or nothing if all are equal.
    """
    lines = itertools.zip_longest(kept.split("\n"), wanted.split("\n"), fillvalue="nothing")
    wrong = ((mine, right) for mine, right in lines if mine != right)
    return next((f"{mine[:60]!r} and not {right[:60]!r}" for mine, right in wrong), "")


@dataclass
class Client:
    """One run of the program that is checked."""

    process: subprocess.Popen[str]
    listener: threading.Thread
    file: Path
    story: Story = field(default_factory=Story)

    def lines(self) -> list[str]:
        """
        Lists what it said so far.

        Returns:
            list[str]: The lines, without their times.
        """
        return [line for _, line in self.story.lines]

    def saved(self) -> int:
        """
        Reads how far it saved.

        Returns:
            int: The offset in its file, or -1 if there is no file.
        """
        return offset_in(self.file.read_text()) if self.file.exists() else -1

    def reach(self, offset: int, limit_s: float = LIMIT_S) -> bool:
        """
        Waits until the file has this offset.

        Args:
            offset (int): The offset.
            limit_s (float): How long to wait, in seconds.

        Returns:
            bool: True if the file has exactly this one. It stops waiting if the client ended.
        """
        late = time.monotonic() + limit_s
        while self.saved() < offset and not self.story.over.is_set() and time.monotonic() < late:
            time.sleep(0.02)
        return self.saved() == offset

    def leave(self, limit_s: float = 10.0, tell: bool = True) -> float:
        """
        Sends SIGTERM, unless it has to end by itself, and waits for the end.

        Args:
            limit_s (float): After how long it is killed, in seconds.
            tell (bool): Whether to send the signal.

        Returns:
            float: How long it took to end, in seconds.
        """
        killer = threading.Timer(limit_s, self.process.kill)
        killer.start()
        start = time.monotonic()
        if tell:
            self.process.terminate()
        self.process.wait()
        took = time.monotonic() - start
        killer.cancel()
        self.listener.join()
        return took


@dataclass
class Case:
    """One case: where it runs, what went wrong and what is worth telling."""

    name: str
    program: str
    kafka: Broker
    folder: Path
    chance: random.Random
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    clients: list[Client] = field(default_factory=list)

    def value(self, about: object = "") -> bytes:
        """
        Makes a value that only this run can know.

        Args:
            about (object): How the value starts.

        Returns:
            bytes: The value, with 16 random digits at the end.
        """
        return f"{about}-{self.chance.getrandbits(64):016x}".encode()

    def expect(self, right: bool, problem: str) -> None:
        """
        Takes note of what is wrong.

        Args:
            right (bool): Whether it is right.
            problem (str): What to say if it is not.
        """
        if not right:
            self.problems.append(problem)

    def command(
        self,
        topic: str,
        file: Path,
        start: object,
        plan: str,
        wait_ms: int,
        slow_ms: int,
        port: int,
    ) -> list[str]:
        """
        Writes the command of the program.

        Args:
            topic (str): What it reads.
            file (Path): Where it saves.
            start (object): The offset, or `earliest`.
            plan (str): What the function does with each part, one letter for each.
            wait_ms (int): How long the broker may hold a Fetch.
            slow_ms (int): How long the function takes.
            port (int): Where Kafka is, or 0 for the one of this case.

        Returns:
            list[str]: The words of the command.
        """
        middle = [start, 0, wait_ms, plan, slow_ms]
        return [self.program, str(port or self.kafka.port), str(file), *map(str, middle), topic]

    def client(
        self,
        topic: str,
        start: object = "earliest",
        plan: str = "s",
        wait_ms: int = 500,
        slow_ms: int = 0,
        port: int = 0,
        file: str = "",
    ) -> Client:
        """
        Starts the program. With the name of a file that exists, it goes on from there.

        Args:
            topic (str): What it reads.
            start (object): The offset, or `earliest`.
            plan (str): What the function does with each part, one letter for each.
            wait_ms (int): How long the broker may hold a Fetch.
            slow_ms (int): How long the function takes.
            port (int): Where Kafka is, or 0 for the one of this case.
            file (str): The name of its file, or nothing for a new one.

        Returns:
            Client: The client, which runs.
        """
        path = self.folder / (file or f"{topic}-{len(self.clients)}")
        process = subprocess.Popen(
            self.command(topic, path, start, plan, wait_ms, slow_ms, port),
            stderr=subprocess.PIPE,
            text=True,
        )
        story = Story()
        listener = threading.Thread(target=listen_to, args=(process, story))
        listener.start()
        self.clients.append(Client(process, listener, path, story))
        return self.clients[-1]

    def same(self, client: Client, truth: Truth, start: int = 0) -> None:
        """
        Checks that the file has exactly the records before its offset.

        Args:
            client (Client): The client, which ended.
            truth (Truth): What the topic has.
            start (int): From which offset it read.
        """
        kept = client.file.read_text() if client.file.exists() else ""
        wrong = difference(kept, truth.kept(offset_in(kept), start))
        self.expect(not wrong, f"{client.file.name} has {wrong}")

    def ended(self, client: Client, wanted: str) -> None:
        """
        Checks the last line of a client.

        Args:
            client (Client): The client, which ended.
            wanted (str): What the line has to be, as a regular expression.
        """
        last = client.lines()[-1] if client.lines() else "nothing"
        self.expect(re.fullmatch(wanted, last) is not None, f"it said {last!r}, not {wanted!r}")

    def whole(self, topic: str, truth: Truth, end: int | None = None, **settings: object) -> Client:
        """
        Reads a whole topic, compares it, and leaves with the Fetch at the broker.

        Args:
            topic (str): What it reads.
            truth (Truth): What the topic has.
            end (int | None): Up to which offset it saves, or None for the end of the topic.
            **settings (object): The other arguments of `client`.

        Returns:
            Client: The client, which ended.
        """
        end = truth.high if end is None else end
        client = self.client(topic, **settings)  # type: ignore[arg-type]
        self.expect(client.reach(end), f"it did not get to {end}")
        time.sleep(0.2)
        client.leave()
        self.same(client, truth)
        self.ended(client, f"end saved {end} asked {truth.high}: {PARKED_END}")
        return client

    def stops(self, topic: str, wanted: str, **settings: object) -> Client:
        """
        Runs a client that has to stop by itself, with this last line.

        Args:
            topic (str): What it reads.
            wanted (str): What the last line has to be, as a regular expression.
            **settings (object): The other arguments of `client`.

        Returns:
            Client: The client, which ended.
        """
        client = self.client(topic, **settings)  # type: ignore[arg-type]
        client.leave(ENDS_IN_S, tell=False)
        self.ended(client, wanted)
        return client

    def stops_twice(self, topic: str, wanted: str, plan: str = "s") -> Client:
        """
        Runs it, and once more from where it stopped: it has to stop at the same place.

        Args:
            topic (str): What it reads.
            wanted (str): What the last line has to be, as a regular expression.
            plan (str): What the function does with each part, one letter for each.

        Returns:
            Client: The first client, which ended.
        """
        first = self.stops(topic, wanted, plan=plan, file=f"{topic}-{plan}")
        kept = first.file.read_text() if first.file.exists() else ""
        self.stops(topic, wanted, plan=plan, file=f"{topic}-{plan}")
        after = first.file.read_text() if first.file.exists() else ""
        self.expect(kept == after, "the second run changed the file")
        return first


def sent(
    producer: Producer, topic: str, values: Sequence[bytes | None], key: bytes | None = None
) -> None:
    """
    Sends records, and waits until the broker has them.

    Args:
        producer (Producer): Who sends them.
        topic (str): Where they go.
        values (Sequence[bytes | None]): The value of each one, or None for a null one.
        key (bytes | None): The key of all of them.

    Raises:
        RuntimeError: If the broker did not take all of them in 30 seconds.
    """
    for value in values:
        producer.produce(topic, value, key)
    if producer.flush(30):
        raise RuntimeError(f"{topic}: the broker did not take the records")


def now_ms() -> int:
    """
    Gives the time for a record.

    Returns:
        int: Now, in milliseconds since 1970.
    """
    return time.time_ns() // 1_000_000


# ---- 1. From end to end


def mixed(case: Case, topic: str, count: int) -> None:
    """
    Fills a topic with batches of many sizes, null and empty fields, headers and a big batch.

    Args:
        case (Case): Has the broker, and chooses what goes in each record.
        topic (str): Where they go.
        count (int): How many records.
    """
    chance, producer = case.chance, case.kafka.producer(linger_ms=1000, batch_num_messages=500)
    for number in range(count):
        value = case.value(number) * chance.randint(1, 8)
        key = chance.choice([None, b"", case.value("key")])
        headers: list[tuple[str, str | bytes | None]] = [("a", None), ("b", b"")]
        headers = [*headers, ("ç", case.value())][: chance.randint(0, 3)]
        what = chance.choices([value, None, b""], [18, 1, 1])[0]
        when = int(time.time() * 1000) - chance.randint(0, 10**9)
        if number == count // 2:
            producer.flush()
            what = value + bytes(100_000)
        producer.produce(topic, what, key, headers=headers, timestamp=when)
        if chance.random() < 0.05 or number == count // 2:
            producer.flush()
    producer.flush()


def end_to_end(case: Case) -> None:
    """
    A whole topic is the same as `librdkafka` reads it, with either kind of time.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.truth`.
    """
    for topic, count, config in (
        ("whole", 3000, {}),
        ("append", 600, {"message_timestamp_type": "LogAppendTime"}),
    ):
        case.kafka.topic(topic, **config)
        mixed(case, topic, count)
        truth = case.kafka.truth(topic)
        case.expect(len(truth.lines) == count, f"the log has {len(truth.lines)} records")
        with relay(case.kafka.port) as wire:
            case.whole(topic, truth, port=wire.port)
        answers = [answer for _, answer in wire.asked(1) if answer]
        cut = sum(cut_at_end(answer) for answer in answers)
        big = sum(len(answer) > 100_000 for answer in answers)
        case.expect(cut > 0, f"{topic}: no response ended in the middle of a batch")
        case.expect(big == 1, f"{topic}: the batch above partition_max_bytes came {big} times")
        case.notes.append(f"{topic}: {count} records, {cut} of {len(answers)} responses cut")


# ---- 2. Kafka goes away and comes back


def write_after(case: Case, topic: str, producer: Producer, errors: Sequence[str]) -> bytes:
    """
    Ends what a producer was writing, and writes a few more records.

    After an outage, `librdkafka` may never connect again (decision 11). That is not a fault of the
    client that is checked, so another producer takes its place, and the case says so.

    Args:
        case (Case): Has the broker, and gets a note.
        topic (str): Where they go.
        producer (Producer): Who was writing.
        errors (Sequence[str]): What the producer said of its errors.

    Returns:
        bytes: The value of the last record.

    Raises:
        RuntimeError: If the broker did not take the last ones, or as in `sent`.
    """
    if left := producer.flush(FLUSH_S):
        producer.purge()
        case.notes.append(
            f"{topic}: the producer stopped with {left} records left, after {list(errors[-3:])}, "
            "and a new one took its place"
        )
        producer = case.kafka.producer()
    values = [case.value("after") for _ in range(5)]
    sent(producer, topic, values)
    return values[-1]


def outage(case: Case, how: str, reading: bool, port: int = 0) -> None:
    """
    The broker goes away and comes back, with a producer that never stops.

    Args:
        case (Case): Has the broker, and gets what is wrong.
        how (str): The way to go away: `stop`, `kill` or `pause`.
        reading (bool): Whether the client is in the middle of the records, and not with its Fetch
            at the broker.
        port (int): Where the client connects, or 0 for the broker itself.

    Raises:
        RuntimeError: As in `Broker.down`, `Broker.truth`, `Broker.up`, `sent` and `write_after`.
        KafkaException: As in `Broker.wait_ready`.
    """
    kafka, topic = case.kafka, f"{how}-{'reading' if reading else 'parked'}"
    kafka.topic(topic)
    errors: list[str] = []
    # A request that gets lost in the outage is sent again after 10 seconds, and not after the 60
    # that `librdkafka` waits, which is longer than this case does.
    producer = kafka.producer(
        message_timeout_ms=120_000,
        socket_timeout_ms=10_000,
        error_cb=lambda error: errors.append(str(error)),
    )
    over = threading.Event()
    backlog = 300 if reading else 10
    # In batches of 5, since a big one would come whole, and there would be nothing left to read.
    first = kafka.producer(batch_num_messages=5)
    sent(first, topic, [case.value(number) * 150 for number in range(backlog)])

    def write() -> None:
        """Writes a record every 50 ms."""
        while not over.wait(0.05):
            producer.produce(topic, case.value("meanwhile"))
            producer.poll(0)

    writer = threading.Thread(target=write)
    client = case.client(topic, wait_ms=5000, slow_ms=100 if reading else 0, port=port)
    client.story.wait_for("save", 3 if reading else 1, LIMIT_S)
    time.sleep(0 if reading else 1)
    if reading:
        writer.start()
    before = client.saved()
    case.expect((0 < before < backlog) == reading, f"{topic}: it was at {before} of {backlog}")
    kafka.down(how)
    if not reading:
        writer.start()
    time.sleep(FROZEN_S if how == "pause" else 1)
    kafka.up(how)
    start = time.monotonic()
    client.story.wait_for("connected", 2, LIMIT_S)
    back = time.monotonic() - start
    kafka.wait_ready()
    over.set()
    writer.join()
    last = write_after(case, topic, producer, errors)
    truth = kafka.truth(topic)
    case.expect(client.reach(truth.high), f"{topic}: it did not get to {truth.high}")
    time.sleep(0.2)
    client.leave()
    case.same(client, truth)
    case.ended(client, f"end saved {truth.high} asked {truth.high}: {PARKED_END}")
    after = bool(truth.lines) and last.hex() in truth.lines[-1][1]
    case.expect(after, f"{topic}: the log does not end with what was written after the outage")
    faults = [line.split(": ", 1)[1] for line in client.lines() if line.startswith("retry")]
    case.expect(bool(faults), f"{topic}: it never noticed")
    for fault in faults:
        case.expect(PASSES.fullmatch(fault) is not None, f"{topic}: {fault!r} is in no table")
    counted = ", ".join(f"{fault} ({times})" for fault, times in Counter(faults).items())
    case.notes.append(
        f"{topic}: down at {before}, {truth.high} records, {counted}, back in {back:.1f} s"
    )


def outages(case: Case) -> None:
    """
    Each way to go away, with the client reading and with its Fetch at the broker.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        KafkaException: As in `outage`.
        RuntimeError: As in `outage`.
    """
    for how in ("stop", "kill"):
        for reading in (True, False):
            outage(case, how, reading)


def frozen(case: Case) -> None:
    """
    The broker stands still for longer than Kafka accepts, as when a computer sleeps.

    When it goes on, Kafka may mark it as unavailable for a moment, but not always: how many times
    it did is only told, since the client does not decide that. It also says how many brokers each
    answer to Metadata had. No broker is possible, by the code of Kafka, but it was never seen here
    (decision 52): the fake broker of `check_run.py` tests that.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        KafkaException: As in `outage`.
        RuntimeError: As in `Broker.times_fenced` and `outage`.
    """
    with relay(case.kafka.port) as between:
        outage(case, "pause", False, between.port)
        answers = [answer for _, answer in between.asked(3) if answer]
    counts = [struct.unpack_from(">i", answer, 8)[0] for answer in answers]
    case.notes.append(
        f"marked as unavailable {case.kafka.times_fenced()} times, and how many brokers each "
        f"answer to Metadata had: {counts}"
    )


# ---- 3. The client is killed at random


def killed(case: Case, topic: str) -> tuple[int, int, int]:
    """
    Kills the client again and again while the log grows.

    Args:
        case (Case): Has the broker, and gets what is wrong.
        topic (str): The log, which is new.

    Returns:
        tuple[int, int, int]: How many times it was killed, at how many offsets, and how many
            records there were.

    Raises:
        RuntimeError: As in `Broker.truth`.
    """
    kafka, chance = case.kafka, random.Random(case.chance.random())
    kafka.topic(topic)
    producer, over = kafka.producer(linger_ms=5), threading.Event()

    def write() -> None:
        """Writes a few records at a time, with pauses of up to 0.1 s."""
        mine = random.Random(chance.random())
        while not over.wait(mine.random() / 10):
            for _ in range(mine.randint(1, 12)):
                producer.produce(topic, f"{topic}-{mine.getrandbits(64):016x}")
            producer.poll(0)

    writer = threading.Thread(target=write)
    writer.start()
    file, left, until = case.folder / topic, [], time.monotonic() + KILLS_S
    try:
        while time.monotonic() < until:
            plan = "".join(chance.choices("sssstza", k=9))
            process = subprocess.Popen(
                case.command(topic, file, "earliest", plan, 50, 0, 0), stderr=subprocess.DEVNULL
            )
            time.sleep(chance.choice([0.02, 0.05, 0.2, 1.5]) * chance.random())
            process.kill()
            process.wait()
            left.append(file.read_text() if file.exists() else "0\n")
    finally:
        over.set()
        writer.join()
        producer.flush(30)
    truth = kafka.truth(topic)
    offsets = [offset_in(kept) for kept in left]
    case.expect(offsets == sorted(offsets), f"{topic}: the offset went back")
    differ = (difference(kept, truth.kept(offset_in(kept))) for kept in left)
    if wrong := next(filter(None, differ), ""):
        case.problems.append(f"{topic}: after a kill, the file has {wrong}")
    case.whole(topic, truth, file=topic)
    return len(left), len(set(offsets) - {0}), truth.high


def kills(case: Case) -> None:
    """
    Nothing is lost or repeated by a client killed at random, on many logs at once.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `killed`.
    """
    with ThreadPoolExecutor(WORKERS) as pool:
        each = list(pool.map(lambda number: killed(case, f"kills-{number}"), range(WORKERS)))
    count, places, records = (sum(some) for some in zip(*each, strict=True))
    # A client that is killed before it saves anything new shows nothing.
    case.expect(places >= ENOUGH_KILLS, f"{count} kills, but only at {places} offsets")
    case.notes.append(f"{count} kills, at {places} offsets, over {records} records")


# ---- 4. Quotas


def fits(case: Case) -> None:
    """
    With a quota that is always exceeded, batches that fit in its window all come.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.quota`, `Broker.truth` and `sent`.
    """
    kafka, topic = case.kafka, case.kafka.topic("fits")
    for number in range(60):
        sent(kafka.producer(), topic, [case.value(number) + bytes(5000)])
    truth = kafka.truth(topic)
    kafka.quota(RATE)
    start = time.monotonic()
    client = case.whole(topic, truth)
    took = time.monotonic() - start
    waits = 0.0
    lines = client.story.lines
    for (at, line), (after, _) in zip(lines, lines[1:], strict=False):
        found = re.fullmatch(r"retry \d+ in (\d+): quota (\d+)", line)
        if not found:
            case.expect(not line.startswith("retry"), f"it said {line!r}")
            continue
        wait, asked = int(found[1]), int(found[2])
        case.expect(min(asked, 30_000) <= wait <= 30_000, f"{line!r}: not the wait of a quota")
        case.expect(after - at >= wait / 1000 - 0.05, f"{line!r} took {after - at:.3f} s")
        waits += wait / 1000
    case.expect(waits > 0, "there was no quota")
    case.notes.append(f"300 kB at 10 kB/s in {took:.0f} s, {waits:.0f} of them in quotas")


def above(case: Case) -> None:
    """
    A batch above the window of the quota never comes, until somebody raises the quota.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.quota`, `Broker.truth` and `sent`.
    """
    kafka, topic = case.kafka, case.kafka.topic("above")
    producer = kafka.producer()
    for number in range(3):
        sent(producer, topic, [case.value(number) + bytes(200_000)])
    truth = kafka.truth(topic)
    kafka.quota(RATE)
    client, other = case.client(topic), kafka.consumer(topic, auto_offset_reset="earliest")
    message = other.poll(HELD_S)
    other.close()
    held = client.lines()
    case.expect(message is None, "librdkafka got a record")
    case.expect(client.saved() == -1, "it saved something with the quota")
    quotas = sum(bool(re.fullmatch(r"retry \d+ in \d+: quota \d+", line)) for line in held)
    case.expect(quotas > 1, f"it said {held}")
    case.expect(quotas + held.count(held[0]) == len(held), f"it said more than quotas: {held}")
    kafka.quota(100 * RATE)
    case.expect(client.reach(truth.high), "it did not go on after the quota was raised")
    time.sleep(0.2)
    client.leave()
    case.same(client, truth)
    case.notes.append(
        f"batches of 200 kB at 10 kB/s: nothing in {HELD_S:.0f} s and {quotas} quotas, and nothing"
        " for librdkafka either; all of it after the quota was raised"
    )


# ---- 5 and 6. Messages and batches that should not be there


def unknown_version(case: Case) -> None:
    """
    The client gives the bytes of a version that nobody knows, and the function stops there.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.dump`, `Broker.together` and `Broker.truth`.
        ConnectionError: As in `Broker.together`.
    """
    known = bytes.fromhex(json.loads(VECTORS.read_text())["valid"][0]["hex"])
    values: list[bytes | None] = [known, b"\2" + known[1:], known]
    for topic, batches in (("versions-apart", 3), ("versions-together", 1)):
        case.kafka.topic(topic)
        for some in [[one] for one in values] if batches == 3 else [values]:
            case.kafka.together(topic, [(now_ms(), None, one) for one in some])
        found = len(case.kafka.dump(topic).batches)
        case.expect(found == batches, f"{topic}: {found} batches")
        truth = case.kafka.truth(topic)
        client = case.stops_twice(topic, "end saved 1 asked 1: told 118", plan="v")
        case.same(client, truth)
        case.whole(topic, truth)
        calls = [line for line in client.lines() if line.startswith("save")]
        case.expect(len(calls) == 1, f"{topic}: the function was called again: {calls}")
        case.notes.append(f"{topic}: the function got {calls[0]}, and stopped at 1")


def zero_deltas(case: Case) -> None:
    """
    A batch whose records all say offset 0: Kafka takes it, and the client stops.

    `librdkafka` and the consumer in Java do not agree on what is in it, so here the one that
    decides is `kafka-dump-log.sh`, which reads the file of the broker.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.dump`, `Broker.truth` and `sent`.
    """
    kafka, topic = case.kafka, case.kafka.topic("zeros")
    values = [case.value(letter) for letter in "abc"]
    same = [(0, value) for value in values]
    refused = kafka.write(topic, batch(0, 0, same))
    case.expect(refused == 87, f"with a wrong last offset, Kafka said {refused}")
    taken = kafka.write(topic, batch(0, 2, same))
    case.expect(taken == 0, f"Kafka said {taken}")
    later = case.value("later")
    sent(kafka.producer(), topic, [later])
    texts = [value.decode() for value in values]
    on_disk = kafka.dump(topic).records
    case.expect(
        on_disk == [*((0, text) for text in texts), (3, later.decode())],
        f"kafka-dump-log.sh says {on_disk}",
    )
    case.stops_twice(topic, "end saved none asked 0: fault record 0 not in 1 to 2")
    client = case.client(topic, start="3")
    case.expect(client.reach(4), "it does not go on from offset 3")
    client.leave()
    truth = kafka.truth(topic)
    case.same(client, truth, start=3)
    java = kafka.run(
        "kafka-console-consumer.sh",
        *("--topic", topic, "--from-beginning", "--max-messages=2", "--timeout-ms=15000"),
    ).split()
    case.expect(java == [texts[0], later.decode()], f"the consumer in Java got {java}")
    offsets = [offset for offset, _ in truth.lines]
    case.expect(offsets == [0, 0, 0, 3], f"librdkafka got {offsets}")
    case.notes.append(
        "on disk, three records at offset 0; ours stops and gives none, Java gives the first and"
        " skips two, librdkafka gives the three"
    )


# ---- 7 and 8. Offsets and topics that are not there


def out_of_range(case: Case) -> None:
    """
    An offset that left the log, or that is after its end, is error 1, with the right numbers.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.truth` and `sent`.
    """
    kafka, producer = case.kafka, case.kafka.producer()
    deleted, retained = kafka.topic("deleted"), kafka.topic("retained", segment_ms="500")
    for topic in (deleted, retained):
        for number in range(10):
            sent(producer, topic, [case.value(number)])
    kafka.delete_before(deleted, 4)
    kafka.set_config(retained, retention_ms="1000")
    late = time.monotonic() + LIMIT_S
    while kafka.truth(retained).low < 10 and time.monotonic() < late:
        time.sleep(0.5)
    kafka.set_config(retained, retention_ms="-1")
    sent(producer, retained, [case.value(number) for number in range(3)])
    for topic, low, high in ((deleted, 4, 10), (retained, 10, 13)):
        truth = kafka.truth(topic)
        case.expect((truth.low, truth.high) == (low, high), f"{topic}: {truth.low}, {truth.high}")
        numbers = f"out of range {low} to {high}"
        case.stops(topic, f"end saved 2 asked 2: {numbers}, {low - 2} gone", start="2")
        case.stops(topic, f"end saved 50 asked 50: {numbers}", start="50")
        client = case.client(topic, start=str(high))
        client.story.wait_for("connected", 1, LIMIT_S)
        time.sleep(1)
        client.leave()
        case.ended(client, f"end saved {high} asked {high}: {PARKED_END}")
        case.notes.append(f"{topic}: {numbers}; the end itself, {high}, is no error")


def missing(case: Case) -> None:
    """
    A topic that is born in time is read; the client gives up on the other, and creates none.

    The broker creates a topic for whoever asks for it, unless the request says not to.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.truth` and `sent`.
        ConnectionError: As in `exchange`.
    """
    kafka = case.kafka
    never = case.client("never")
    late = case.client("late")
    time.sleep(LATE_TOPIC_S)
    kafka.topic("late")
    sent(kafka.producer(), "late", [case.value(number) for number in range(20)])
    truth = kafka.truth("late")
    case.expect(late.reach(20), "it did not read the topic that was born late")
    time.sleep(0.2)
    late.leave()
    case.same(late, truth)
    case.expect("retry 1 in 100: request 3 code 3" in late.lines(), "it did not have to wait")
    never.leave(LIMIT_S + 20, tell=False)
    case.ended(never, r"end saved none asked none: missing for 6\d{4} request 3 code 3")
    case.expect("never" not in kafka.topics(), "the client created the topic")
    # The same request with its last byte on creates the topic: so the broker would have done it.
    exchange(kafka.port, metadata_v4("asked-for", 1)[:-1] + b"\1")
    late_s = time.monotonic() + 10
    while "asked-for" not in kafka.topics() and time.monotonic() < late_s:
        time.sleep(0.2)
    case.expect("asked-for" in kafka.topics(), "this broker creates no topic for anybody")
    case.notes.append(never.lines()[-1])


# ---- 9. Transactions and compaction


def transactions(case: Case) -> None:
    """
    The records of aborted and open transactions come too, and the control batches never.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.dump`, `Broker.truth` and `sent`.
    """
    kafka, topic = case.kafka, case.kafka.topic("transactions")
    producer = kafka.producer(transactional_id="check")
    producer.init_transactions(30)
    for name in ("good", "aborted", "open"):
        producer.begin_transaction()
        sent(producer, topic, [case.value(name) for _ in range(3)])
        if name == "good":
            producer.commit_transaction(30)
        elif name == "aborted":
            producer.abort_transaction(30)
    truth = kafka.truth(topic)
    client = case.whole(topic, truth)
    names = Counter(
        bytes.fromhex(line.split()[3][1:]).decode().split("-")[0] for _, line in truth.lines
    )
    case.expect(names == {"good": 3, "aborted": 3, "open": 3}, f"the log has {names}")
    committed = [offset for offset, _ in kafka.truth(topic, isolation_level="read_committed").lines]
    case.expect(committed == [0, 1, 2], f"committed are {committed}")
    producer.abort_transaction(30)
    controls = [
        one["baseOffset"] for one in kafka.dump(topic).batches if one["isControl"] == "true"
    ]
    case.expect(controls == ["3", "7", "11"], f"control batches at {controls}")
    # What it already gave is now aborted, and nothing tells it.
    again = case.client(topic, file=client.file.name)
    again.story.wait_for("connected", 1, LIMIT_S)
    time.sleep(1)
    again.leave()
    case.ended(again, f"end saved 11 asked 12: {PARKED_END}")
    case.same(again, truth)
    case.notes.append("it gave 3 good, 3 aborted and 3 open records, and no control batch")


def compacted(case: Case) -> None:
    """
    A compacted topic has holes, and a batch that lost all of its records.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.dump`, `Broker.together`, `Broker.truth` and `sent`.
        ConnectionError: As in `Broker.together`.
    """
    kafka = case.kafka
    topic = kafka.topic(
        "compacted",
        cleanup_policy="compact",
        segment_ms="100",
        min_cleanable_dirty_ratio="0.01",
        max_compaction_lag_ms="100",
    )
    # The last batch of a producer that numbers its batches stays, also with nothing in it.
    sent(kafka.producer(enable_idempotence="true"), topic, [case.value("gone")], b"a")
    for number in range(8):
        time.sleep(0.2)
        keys = (b"a", b"b", str(number).encode())
        kafka.together(topic, [(now_ms(), key, case.value(number)) for key in keys])
    late = time.monotonic() + LIMIT_S
    while True:
        found = kafka.dump(topic).batches
        empty = [one for one in found if one["count"] == "0"]
        holes = [
            one
            for one in found
            if 0 < int(one["count"]) <= int(one["lastOffset"]) - int(one["baseOffset"])
        ]
        if (empty and len(holes) >= 5) or time.monotonic() > late:
            break
        time.sleep(1)
    case.expect(bool(empty), "no batch was left empty")
    case.expect(bool(holes), "no batch has holes")
    # The cleaner may still pass over it: only what does not change can be compared.
    for _ in range(5):
        truth = kafka.truth(topic)
        client = case.client(topic)
        client.reach(truth.high)
        time.sleep(0.2)
        client.leave()
        if kafka.truth(topic) == truth:
            break
    case.same(client, truth)
    case.ended(client, f"end saved {truth.high} asked {truth.high}: {PARKED_END}")
    count = f"{len(truth.lines)} records before offset {truth.high}"
    case.notes.append(f"{count}, {len(holes)} batches with holes and {len(empty)} empty")


# ---- 10 and 11. SIGTERM, and compression


def parked(case: Case) -> None:
    """
    SIGTERM while the broker holds the Fetch, for up to 20 seconds, ends the client at once.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.truth` and `sent`.
    """
    kafka, topic = case.kafka, case.kafka.topic("parked")
    sent(kafka.producer(), topic, [case.value(number) for number in range(5)])
    truth = kafka.truth(topic)

    def one(later: float) -> float:
        """
        Sends SIGTERM some time after the last record came.

        Args:
            later (float): How long after, in seconds.

        Returns:
            float: How long the client took to leave, in seconds.
        """
        with relay(kafka.port) as wire:
            client = case.client(topic, wait_ms=20_000, port=wire.port, file=f"parked-{later}")
            case.expect(client.reach(5), "it did not get to the end")
            time.sleep(later)
            took = client.leave()
            fetches = wire.asked(1)
        case.expect(len(fetches) == 2 and fetches[-1][1] is None, "no Fetch was at the broker")
        case.expect(took < LEAVES_IN_S, f"it took {took:.3f} s to leave")
        case.same(client, truth)
        case.ended(client, f"end saved 5 asked 5: {PARKED_END}")
        return took

    moments = [case.chance.uniform(0.1, 5) for _ in range(PARKED)]
    with ThreadPoolExecutor(PARKED) as pool:
        took = list(pool.map(one, moments))
    case.notes.append(f"{PARKED} times, at most {max(took) * 1000:.0f} ms to leave")


def compression(case: Case) -> None:
    """
    The client stops at a compressed batch, unless the topic makes the broker decompress it.

    Args:
        case (Case): Has the broker, and gets what is wrong.

    Raises:
        RuntimeError: As in `Broker.dump`, `Broker.truth` and `sent`.
    """
    kafka = case.kafka
    for number, name in enumerate(("gzip", "snappy", "lz4", "zstd"), 1):
        why = f"fault request 1 compressed by {number}"
        plain, never = kafka.topic(f"plain-{name}"), f"uncompressed-{name}"
        kafka.topic(never, compression_type="uncompressed")
        values = [case.value("same") * 20 for _ in range(5)]
        for topic in (plain, never):
            sent(kafka.producer(), topic, [case.value("before") for _ in range(3)])
        # The good batch is saved before the compressed one is there, and the client stops after it.
        client = case.client(plain, file=f"{plain}-s")
        case.expect(client.reach(3), f"{plain}: it did not get to 3")
        for topic in (plain, never):
            sent(kafka.producer(compression_type=name, linger_ms=500), topic, values)
        client.leave(ENDS_IN_S, tell=False)
        case.ended(client, f"end saved 3 asked 3: {why}")
        case.stops_twice(plain, f"end saved 3 asked 3: {why}")
        case.same(client, kafka.truth(plain))
        # With both in one response, nothing of it is given, and the offset is the one asked for.
        case.stops(plain, f"end saved none asked 0: {why}")
        kept = {one["compresscodec"] for one in kafka.dump(plain).batches}
        case.expect(kept == {"none", name}, f"{plain}: the broker kept {kept}")
        case.whole(never, kafka.truth(never))
        if case.problems:
            return
    case.notes.append("gzip, snappy, lz4 and zstd: it stops at 3, or at 0 if all came together")


CASES: dict[str, tuple[str, Callable[[Case], None]]] = {
    "1 end to end": ("main", end_to_end),
    "2 outages, through Docker's proxy": ("proxy", outages),
    "2 outages, straight on the host": ("host", outages),
    "2 frozen, and let go": ("frozen", frozen),
    "3 kill -9 at random": ("main", kills),
    "4a a quota that the batches fit in": ("quota", fits),
    "4b a batch above the quota": ("held", above),
    "5 an unknown version": ("main", unknown_version),
    "6 every offset_delta 0": ("main", zero_deltas),
    "7 out of range": ("main", out_of_range),
    "8 a topic that is not there": ("main", missing),
    "9 transactions": ("main", transactions),
    "9 a compacted topic": ("main", compacted),
    "10 SIGTERM with the Fetch at the broker": ("main", parked),
    "11 compression": ("main", compression),
}


def play(program: str, name: str, kafka: Broker) -> Case:
    """
    Runs one case, and leaves no client behind.

    Args:
        program (str): The path of the program.
        name (str): The name of the case.
        kafka (Broker): The broker, which other cases may use at the same time.

    Returns:
        Case: The case, with what is wrong. An error of Python is there too.
    """
    with tempfile.TemporaryDirectory() as folder:
        case = Case(name, program, kafka, Path(folder), random.Random(f"{SEED} {name}"))
        start = time.monotonic()
        try:
            CASES[name][1](case)
        except Exception as error:  # a wrong program must not stop the other cases
            case.problems.append(repr(error))
        finally:
            for client in case.clients:
                if client.process.poll() is None:
                    client.process.send_signal(signal.SIGKILL)
                    client.leave(tell=False)
        case.name += f", {time.monotonic() - start:.0f} s"
    return case


def on_one(program: str, place: str) -> list[Case]:
    """
    Starts a broker and runs all of its cases at once.

    Args:
        program (str): The path of the program.
        place (str): Which broker, as `CASES` says.

    Returns:
        list[Case]: The cases, with what is wrong in each one.

    Raises:
        KafkaException: As in `broker`.
        RuntimeError: As in `broker`.
    """
    names = [name for name, (where, _) in CASES.items() if where == place]
    with broker(place, host=place == "host") as kafka, ThreadPoolExecutor(len(names)) as pool:
        return list(pool.map(lambda name: play(program, name, kafka), names))


def main() -> int:
    """
    Runs every case.

    Returns:
        int: 1 if any went wrong, or 0.

    Raises:
        RuntimeError: As in `on_one`.
        KafkaException: As in `on_one`.
    """
    program = os.path.abspath(sys.argv[1])
    places = list(dict.fromkeys(where for where, _ in CASES.values()))
    with ThreadPoolExecutor(len(places)) as pool:
        each = pool.map(lambda place: on_one(program, place), places)
        cases = [case for some in each for case in some]
    cases.sort(key=lambda case: int(re.match(r"\d+", case.name)[0]))  # type: ignore[index]
    for case in cases:
        print(f"{'WRONG' if case.problems else 'ok'}: {case.name}")
        for line in case.problems + case.notes:
            print(f"    {line}")
    failures = sum(bool(case.problems) for case in cases)
    print(f"{len(cases) - failures} of {len(cases)} cases, seed {SEED}")
    return 1 if failures else 0


if __name__ == "__main__":
    # As Ctrl-C, so that the brokers go away too.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    sys.exit(main())
