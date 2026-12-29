"""Kills the consumer in Rattle, a real Kafka and a real PostgreSQL 19 in the middle of the work,
and checks that no record is lost or repeated.

`check_consumer.py` has a bad network. Here the servers themselves stop, die or freeze, and the
program dies with `kill -9`. After an outage the same process has to go on, with no help and with a
short log, and SIGTERM in an outage has to end it before the 10 seconds of `docker stop`. At the end
of each group, every column of every table is what a model says, also the refused records and the
offset, and the logs of the outages count each record once.

Each group has a Kafka and a PostgreSQL of its own, with the real migrations, and all run at the
same time: they wait for events, and not for fixed times. Needs Docker, and takes about a
minute and a half.
In `python/`:

    uv run python ../scripts/check_outages.py ../rattle/bazel-bin/consumer/program/consume

With names of groups after the program, such as `kills late_commit`, only those run. With `--logs`
at the end, it also writes the log of the outages, without the lines of the refused records.
"""

import contextlib
import itertools
import os
import signal
import sys
import time
from collections import Counter, deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from check_consumer import END, KAFKA_PORT, START, TOPIC, leave, texts, until
from check_postgres import waits
from check_sql import Admin, Case, Record, named, raw, verdict
from check_try import BOTH_WAIT, COMMIT, LOCKED, PORT, WAITS, Plan, held, proxy
from compare_consumers import (
    MARK,
    Program,
    Row,
    Tables,
    connect,
    differences,
    postgres,
    read_tables,
    saved,
    started,
)
from real_kafka import Broker, broker, docker
from tremor_producer.message import Event, decode, encode

# How many times the program dies in each of the two moments, and the records that there are for it:
# more than all those lives can save.
DEATHS, LOAD = 10, 40_000
# The records of an outage: of Kafka, more than four deliveries of 4 MiB, since each has about 9,500
# and the program saves all that it has before it sees the outage, and of PostgreSQL.
LONG, SHORT = 40_000, 3_000
# After how long the same warning may go to the log again (docs/consumer.md).
QUIET_S = 30
# One more place where PostgreSQL waits: in the middle of a part, with rows already written.
MIDDLE = 4
IN_THE_MIDDLE = f"""{WAITS}
CREATE TRIGGER middle BEFORE INSERT ON earthquakes FOR EACH ROW
WHEN (NEW.event_id ~ '^id[0-9]*501$') EXECUTE FUNCTION wait_first({MIDDLE});
"""
# The transactions of the consumer that already wrote a row, but for those of these connections.
WRITING = """
SELECT transactionid::text FROM pg_locks JOIN pg_stat_activity USING (pid)
WHERE locktype = 'transactionid' AND granted AND mode = 'ExclusiveLock'
    AND usename = 'tremor_consumer' AND NOT pid = ANY (%s)
    AND pg_xact_status(transactionid::text::xid8) = 'in progress'
"""
CONNECTED = "SELECT pid FROM pg_stat_activity WHERE usename = 'tremor_consumer'"
REFUSED = "WARNING refused: "


# ---- The records, and what they have to leave


def good(offset: int) -> Record:
    """
    Makes a record that is saved. It is long, since Kafka waits for 1 MiB or 5 seconds.

    Args:
        offset (int): The offset of the record.

    Returns:
        Record: The record.
    """
    name = f"id{offset}"
    event = Event(
        1_700_000_000_000 + offset, 1_700_000_000_123, 1_500_001, -2_500_002, 10_003, 404, name, (),
        f"1 km N of {MARK} " * 30, "ml", "a type", "a status", "a network",
    )  # fmt: skip
    return Record(offset, 1_800_000_000_456 + offset, name.encode(), encode(event))


def mixed(offset: int) -> Record:
    """
    Makes a record of a topic where one in three is refused. So is the last one of half of the
    parts, which comes with no time: then the saved offset has none either.

    Args:
        offset (int): The offset of the record.

    Returns:
        Record: The record.
    """
    one = good(offset)
    if offset % 2000 in (499, 999):
        return Record(offset, None, one.key, one.value)
    return one if offset % 3 else Record(offset, one.time, one.key, b"")


def reason(record: Record) -> str | None:
    """
    Finds why one of these records is refused.

    Args:
        record (Record): The record.

    Returns:
        str | None: The words of the log, or None if it is saved.
    """
    if not record.value:
        return "empty message"
    try:
        event = decode(record.value)
    except ValueError:
        return "malformed message"
    if record.key != event.event_id.encode():
        return "key is not the event id"
    return "no record time" if record.time is None else None


def refusals(records: Iterable[Record]) -> list[str]:
    """
    Writes the lines of the log for the records that are refused.

    Args:
        records (Iterable[Record]): The records.

    Returns:
        list[str]: The lines, in the order of the records.
    """
    return [f"{REFUSED}offset {one.offset}, {why}" for one in records if (why := reason(one))]


def model(topic: str, records: list[Record]) -> Tables:
    """
    Works out the four tables that some records leave. Each event has only one version and one ID,
    so each one goes alone through the model of the events, which is slow with many together.

    Args:
        topic (str): The name of the topic.
        records (list[Record]): The records, at least one.

    Returns:
        Tables: The tables.
    """
    tables: Tables = {"earthquakes": {}, "earthquake_revisions": {}, "rejected_events": {}}
    place: Row = {"topic": topic, "partition_id": 0}
    for one in records:
        if why := reason(one):
            row = {"record_offset": one.offset, "reason": why, "payload": (one.value or b"").hex()}
            tables["rejected_events"][topic, 0, one.offset] = {**place, **row}
            continue
        for name, rows in saved(raw([one])).items():
            tables[name].update(rows)
    last = records[-1]
    tables["consumer_offsets"] = {
        (topic, 0): {
            **place,
            "next_offset": last.offset + 1,
            "last_record_offset": last.offset,
            "last_record_time_ms": last.time,
            "last_record_key": (last.key or b"").hex(),
        }
    }
    return tables


# ---- A program and its servers


@dataclass
class Place:
    """Where a group works: the program, its servers, its topic, and the logs so far."""

    path: str
    variables: dict[str, str]
    admin: Admin
    kafka: Broker
    topic: str
    records: list[Record] = field(default_factory=list)
    programs: list[Program] = field(default_factory=list)

    def __post_init__(self) -> None:
        """
        Makes the topic, which takes any time, and finds the container of PostgreSQL.

        Raises:
            RuntimeError: As in `docker`.
        """
        self.kafka.topic(self.topic, **{"message.timestamp.after.max.ms": str(2**63 - 1)})
        self.variables = self.variables | {TOPIC: self.topic, KAFKA_PORT: str(self.kafka.port)}
        self.password = self.admin.info.password
        published = f"publish={self.variables[PORT]}"
        self.postgres = docker("ps", "--quiet", "--filter", published).strip()

    def fill(self, count: int, make: Callable[[int], Record] = mixed) -> None:
        """
        Writes the next records in the topic.

        Args:
            count (int): How many records to write.
            make (Callable[[int], Record]): What makes the record of an offset.

        Raises:
            RuntimeError: As in `Broker.fill`.
            ConnectionError: As in `Broker.fill`.
        """
        first = len(self.records)
        more = [make(offset) for offset in range(first, first + count)]
        self.kafka.fill(self.topic, [(one.time, one.key, one.value) for one in more])
        self.records += more

    @contextlib.contextmanager
    def running(self, **more: str) -> Iterator[Program]:
        """
        Starts the program, and keeps its log. It is killed at the end, if it is still there.

        Args:
            **more (str): The variables to change.

        Yields:
            Program: The program.

        Raises:
            Failed: As in `started`.
        """
        with started(self.path, self.variables | more) as program:
            self.programs.append(program)
            yield program

    def offset(self) -> int:
        """
        Reads the saved offset.

        Returns:
            int: The offset, or 0 if nothing was ever saved.
        """
        row = self.admin.execute("SELECT max(next_offset) FROM consumer_offsets").fetchone()
        return int(row[0] or 0) if row else 0

    def lines(self, text: str) -> list[str]:
        """
        Looks for lines in the log of the last program.

        Args:
            text (str): How they start.

        Returns:
            list[str]: The lines, without the time.
        """
        return [line for line in texts(self.programs[-1]) if line.startswith(text)]

    def warnings(self) -> list[str]:
        """
        Looks for the warnings of the last program, but for the refused records.

        Returns:
            list[str]: The lines, without the time.
        """
        return [line for line in self.lines("WARNING ") if not line.startswith(REFUSED)]

    def said(self) -> int:
        """
        Reads how far the last program says that it saved.

        Returns:
            int: The offset after its last part, or 0 if there is none.
        """
        parts = self.lines("INFO batch saved: ")
        return int(parts[-1].rpartition(" ")[2]) if parts else 0

    def is_saved(self) -> bool:
        """
        Checks whether the whole topic is saved.

        Returns:
            bool: True if the saved offset is the end of the topic.
        """
        return self.offset() == len(self.records)

    def finishes(self) -> bool:
        """
        Waits until the whole topic is saved.

        Returns:
            bool: True if it was in time.
        """
        return until(self.is_saved)

    def down(self, server: str, how: str) -> None:
        """
        Takes a server away.

        Args:
            server (str): Which one: `Kafka` or `PostgreSQL`.
            how (str): The way: `stop`, `kill` or `pause`.

        Raises:
            RuntimeError: As in `Broker.down` and `docker`.
        """
        if server == "Kafka":
            self.kafka.down(how)
        else:
            docker(how, self.postgres)

    def up(self, server: str, how: str) -> None:
        """
        Brings a server back, with the same files, and waits until it answers.

        Args:
            server (str): Which one: `Kafka` or `PostgreSQL`.
            how (str): The way in which it went away.

        Raises:
            RuntimeError: As in `Broker.up` and `docker`.
            KafkaException: As in `Broker.wait_ready`.
            psycopg.OperationalError: As in `connect`.
        """
        if server == "Kafka":
            self.kafka.up(how)
            self.kafka.wait_ready()
        else:
            docker("unpause" if how == "pause" else "start", self.postgres)
            self.admin.close()
            self.admin = connect(self.variables[PORT], self.password)

    def wrong_rows(self) -> list[str]:
        """
        Compares the tables with the model.

        Returns:
            list[str]: The first three differences.
        """
        wanted = model(self.topic, self.records)
        return differences("the consumer", read_tables(self.admin), "the model", wanted)[:3]

    def wrong_log(self) -> list[object]:
        """
        Checks the logs of all the programs together: each record counts once, and each refused one
        has its line once, in order.

        Returns:
            list[object]: What is wrong: the number of records, and the first three lines that are
                not right.
        """
        lines = [line for program in self.programs for line in texts(program)]
        sizes = sum(int(line.split()[3]) for line in lines if line.startswith("INFO batch saved: "))
        refused = [line for line in lines if line.startswith(REFUSED)]
        counted = [] if sizes == len(self.records) else [f"{sizes} of {len(self.records)} records"]
        return [*counted, *differing(refused, refusals(self.records))]


def differing(found: list[str], wanted: list[str]) -> list[tuple[str, str]]:
    """
    Compares two lists of lines.

    Args:
        found (list[str]): The lines.
        wanted (list[str]): What they have to be.

    Returns:
        list[tuple[str, str]]: The first three pairs that are not equal. Where one of the two has
            ended, there is `nothing`.
    """
    pairs = itertools.zip_longest(found, wanted, fillvalue="nothing")
    return [pair for pair in pairs if pair[0] != pair[1]][:3]


type Group = Callable[[Place], Iterator[Case]]


# ---- The program dies


def killed(place: Place, moves: bool, writes: bool) -> list[str]:
    """
    Starts the program and kills it as soon as the offset moves, as soon as it has a transaction
    with rows written, or when that comes after the offset moved, in its second part.

    Args:
        place (Place): The program, its servers and its topic.
        moves (bool): Whether to wait until the offset moves.
        writes (bool): Whether to wait for a transaction with rows written.

    Returns:
        list[str]: The transactions with rows written that it had then, or none if `writes` is
            false.

    Raises:
        Failed: As in `Place.running`.
    """
    old = [pid for (pid,) in place.admin.execute(CONNECTED)]
    before, found = place.offset(), list[str]()

    def is_time() -> bool:
        """
        Asks PostgreSQL whether to kill the program now.

        Returns:
            bool: True if all that is waited for is there.
        """
        if moves and place.offset() == before:
            return False
        found[:] = [name for (name,) in place.admin.execute(WRITING, [old])] if writes else []
        return bool(found) or not writes

    with place.running() as program:
        until(lambda: is_time() or program.process.poll() is not None)
        program.process.kill()
        program.process.wait()
    return found


def undone(admin: Admin, transaction: str) -> bool:
    """
    Waits until a transaction ends.

    Args:
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        transaction (str): Its number.

    Returns:
        bool: True if it was undone, and so left nothing.
    """

    def status() -> object:
        """
        Asks PostgreSQL how the transaction is.

        Returns:
            object: One row with its state.
        """
        return admin.execute("SELECT pg_xact_status(%s::xid8)", [transaction]).fetchone()

    until(lambda: status() != ("in progress",))
    return status() == ("aborted",)


def kills(place: Place) -> Iterator[Case]:
    """
    Dies again and again while it saves. The next one starts at once, also after a record with no
    time, which it has to recognize (ADR 41). On a busy computer a transaction may still end before
    its death, which then counts as neither.

    Args:
        place (Place): The program, its servers and its topic.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `Place.fill`.
        ConnectionError: As in `Place.fill`.
        Failed: As in `Place.running` and `killed`.
    """
    place.fill(LOAD)
    lost = moved = timeless = lives = 0
    while min(lost, moved) < DEATHS and lives < 3 * DEATHS:
        lives += 1
        before, writes = place.offset(), lost < moved
        found = killed(place, moves=not writes or lost % 2 == 1, writes=writes)
        if writes:
            lost += bool(found) and all([undone(place.admin, one) for one in found])
        else:
            moved += place.offset() > before
        asks = "SELECT FROM consumer_offsets WHERE last_record_time_ms IS NULL"
        timeless += place.admin.execute(asks).fetchone() is not None
    yield f"killed with rows written and no COMMIT: {lost} times", lost, DEATHS
    yield f"killed after the offset moved: {moved} times", moved, DEATHS
    yield f"    after a record with no time: {timeless} times", timeless > 0, True
    rest = len(place.records) - place.offset()
    yield f"    records left for the last one: {rest}", rest > 0, True
    with place.running() as program:
        yield "    the last one gets to the end", place.finishes(), True
        yield "    how it left", leave(program), (0, True)
    yield "    the tables", place.wrong_rows(), []


def late_commit(place: Place) -> Iterator[Case]:
    """
    Dies while its COMMIT waits. More records come, and the next program tries a longer part. Only
    then does the first COMMIT end, so that part is saved up to the middle (ADR 42).

    Args:
        place (Place): The program, its servers and its topic.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `Place.fill`.
        ConnectionError: As in `Place.fill`.
        Failed: As in `Place.running`.
    """
    place.admin.execute(WAITS)
    for about, make in (
        ("the first part of all", good),
        ("a part with no refused record", good),
        ("a part with refused records", mixed),
    ):
        first = len(place.records)
        plans = [Plan(), Plan(), Plan()]
        with held(place.admin, COMMIT) as release:
            place.fill(600, make)
            with place.running() as program:
                yield f"{about}: its COMMIT waits, and it dies", waits(place.admin, LOCKED), True
                program.process.kill()
                program.process.wait()
            place.fill(900, make)
            with (
                proxy(place.variables[PORT], deque(plans)) as counted,
                place.running(**counted) as program,
            ):
                yield (
                    "    the next one waits for the same rows",
                    waits(place.admin, BOTH_WAIT),
                    True,
                )
                yield "    nothing of the part is saved yet", place.offset(), first
                release()
                yield "    it gets to the end", place.finishes(), True
                yield "    how it left", leave(program), (0, True)
        records = place.records[first:]
        wanted = [
            START.format(place.topic, f"offset {first}" if first else "the start"),
            *refusals(records[:1000]),
            f"INFO batch saved: 1000 records, next offset {first + 1000}",
            *refusals(records[1000:]),
            f"INFO batch saved: 500 records, next offset {first + 1500}",
            END,
        ]
        yield "    its log", differing(texts(program), wanted), []
        # The command of the offset changed nothing, so it reads the offset on a new connection.
        met = [plan.met.is_set() for plan in plans]
        yield "    its connections: a second one, and no more", met, [True, True, False]
        yield "    the tables", place.wrong_rows(), []


# ---- A server goes away


def gone(place: Place, server: str, how: str) -> Iterator[Case]:
    """
    Takes a server away in the middle of the work, and waits until the log shows it.

    Args:
        place (Place): The program, its servers and its topic.
        server (str): Which one: `Kafka` or `PostgreSQL`.
        how (str): The way: `stop`, `kill` or `pause`.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `Place.down`.
    """
    line = "WARNING Kafka: " if server == "Kafka" else "WARNING trying again in "
    # With PostgreSQL, the second time is after a whole try that failed, which is up to 8 s.
    before, times = len(place.lines(line)), 1 if server == "Kafka" else 2
    place.down(server, how)
    came = until(lambda: len(place.lines(line)) >= before + times)
    yield f"{server}, {how}: the log says it", came, True
    yield "    there was more to save", place.said() < len(place.records), True


def is_connected(program: Program, port: int) -> bool:
    """
    Checks whether the program has a connection to a port, by what Linux knows of its sockets.

    Args:
        program (Program): The program.
        port (int): The port.

    Returns:
        bool: True if it has one. It is false too if the program ended.
    """
    folder, mine = f"/proc/{program.process.pid}/fd", set[str]()
    if program.process.poll() is not None:
        return False
    for name in os.listdir(folder):
        with contextlib.suppress(FileNotFoundError):
            mine.add(os.readlink(f"{folder}/{name}"))
    with open("/proc/net/tcp", encoding="ascii") as table:
        rows = [line.split() for line in table][1:]
    ports = [int(row[2].split(":")[1], 16) for row in rows if f"socket:[{row[9]}]" in mine]
    return port in ports


@contextlib.contextmanager
def working(place: Place, server: str) -> Iterator[bool]:
    """
    Gives the program more to do, and waits until it is in the middle of it. In PostgreSQL, a lock
    keeps it in a transaction that already has rows, until the end.

    Args:
        place (Place): The program, its servers and its topic.
        server (str): Which one is going away: `Kafka` or `PostgreSQL`.

    Yields:
        bool: True if it got there.

    Raises:
        RuntimeError: As in `Place.fill`.
        ConnectionError: As in `Place.fill`.
    """
    before = len(place.records)
    if server == "Kafka":
        place.fill(LONG)
        yield until(lambda: place.said() > before)
        return
    with held(place.admin, MIDDLE):
        place.fill(SHORT)
        there = waits(place.admin, LOCKED)
        yield there and bool(place.admin.execute(WRITING, [[]]).fetchall())


def leaving(place: Place, server: str, how: str, at_once: bool) -> Iterator[Case]:
    """
    Sends SIGTERM in an outage, before the server comes back, and another program saves the rest. In
    PostgreSQL, SIGTERM before the program knows of the outage is in the middle of a transaction,
    which may take its 8 seconds (ADR 35 and 59).

    Args:
        place (Place): The program, its servers and its topic.
        server (str): Which one goes away: `Kafka` or `PostgreSQL`.
        how (str): The way: `stop`, `kill` or `pause`.
        at_once (bool): Whether SIGTERM comes before the program knows of the outage.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `Place.running`.
        RuntimeError: As in `Place.down`, `Place.up`, `gone` and `working`.
        ConnectionError: As in `working`.
        KafkaException: As in `Place.up`.
        psycopg.OperationalError: As in `Place.up`.
    """
    with place.running() as program, working(place, server) as there:
        yield f"{server}: in the middle of the work", there, True
        if at_once:
            place.down(server, how)
        else:
            yield from gone(place, server, how)
        if how == "pause" and not at_once:
            # A frozen server still takes connections. SIGTERM comes while it is asked again.
            port = int(place.variables[KAFKA_PORT if server == "Kafka" else PORT])
            asked = until(lambda: is_connected(program, port))
            yield "    it is connected again, with no answer", asked, True
        start = time.monotonic()
        left = leave(program)
        about = "at once" if at_once else "after the log said it"
        yield f"    SIGTERM {about}: {time.monotonic() - start:.1f} s", left, (0, True)
        place.up(server, how)
    with place.running() as program:
        yield "    another one saves the rest", place.finishes(), True
        yield "    how it left", leave(program), (0, True)


def outages(place: Place, server: str, hows: tuple[str, ...]) -> Iterator[Case]:
    """
    Takes a server away in each of these ways, and the same process goes on. Then it goes away once
    more, and SIGTERM comes before it does.

    Args:
        place (Place): The program, its servers and its topic.
        server (str): Which one goes away: `Kafka` or `PostgreSQL`.
        hows (tuple[str, ...]): The ways, in order: `stop`, `kill` or `pause`. The last one happens
            again at the end.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `Place.running` and `leaving`.
        RuntimeError: As in `Place.fill`, `Place.up`, `gone`, `leaving` and `working`.
        ConnectionError: As in `Place.fill`, `leaving` and `working`.
        KafkaException: As in `Place.up` and `leaving`.
        psycopg.OperationalError: As in `Place.up` and `leaving`.
    """
    place.admin.execute(IN_THE_MIDDLE)
    with place.running() as program:
        for how in hows:
            before, start = len(place.warnings()), time.monotonic()
            with working(place, server) as there:
                yield f"{server}: in the middle of the work", there, True
                yield from gone(place, server, how)
                place.up(server, how)
            place.fill(100)
            yield "    it saves the rest, and what came after", place.finishes(), True
            told = Counter(place.warnings()[before:])
            most = 1 + (time.monotonic() - start) // QUIET_S
            yield (
                f"    lines of the outage: {told.total()}",
                max(told.values(), default=0) <= most,
                True,
            )
        yield "    how it left", leave(program), (0, True)
    yield from leaving(place, server, hows[-1], at_once=False)
    if hows[-1] == "pause":
        yield from leaving(place, server, "pause", at_once=True)
    yield "    the log", place.wrong_log(), []
    yield "    the tables", place.wrong_rows(), []


def postgres_away(place: Place) -> Iterator[Case]:
    """
    Stops and kills PostgreSQL.

    Args:
        place (Place): The program, its servers and its topic.

    Returns:
        Iterator[Case]: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `outages`.
        RuntimeError: As in `outages`.
        ConnectionError: As in `outages`.
        KafkaException: As in `outages`.
        psycopg.OperationalError: As in `outages`.
    """
    return outages(place, "PostgreSQL", ("stop", "kill"))


def postgres_frozen(place: Place) -> Iterator[Case]:
    """
    Freezes PostgreSQL, for longer than the 8 seconds of a try.

    Args:
        place (Place): The program, its servers and its topic.

    Returns:
        Iterator[Case]: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `outages`.
        RuntimeError: As in `outages`.
        ConnectionError: As in `outages`.
        KafkaException: As in `outages`.
        psycopg.OperationalError: As in `outages`.
    """
    return outages(place, "PostgreSQL", ("pause",))


def kafka_away(place: Place) -> Iterator[Case]:
    """
    Stops and kills Kafka.

    Args:
        place (Place): The program, its servers and its topic.

    Returns:
        Iterator[Case]: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `outages`.
        RuntimeError: As in `outages`.
        ConnectionError: As in `outages`.
        KafkaException: As in `outages`.
        psycopg.OperationalError: As in `outages`.
    """
    return outages(place, "Kafka", ("stop", "kill"))


def kafka_frozen(place: Place) -> Iterator[Case]:
    """
    Freezes Kafka.

    Args:
        place (Place): The program, its servers and its topic.

    Returns:
        Iterator[Case]: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `outages`.
        RuntimeError: As in `outages`.
        ConnectionError: As in `outages`.
        KafkaException: As in `outages`.
        psycopg.OperationalError: As in `outages`.
    """
    return outages(place, "Kafka", ("pause",))


# ---- All of them

GROUPS: list[Group] = [
    kills, late_commit, postgres_away, postgres_frozen, kafka_away, kafka_frozen,
]  # fmt: skip


def group(cases: Group, path: str) -> tuple[list[Case], list[str]]:
    """
    Runs some cases, with servers of their own.

    Args:
        cases (Group): What runs them.
        path (str): The path of the program.

    Returns:
        tuple[list[Case], list[str]]: The cases, and the lines of all the logs, without the refused
            records.

    Raises:
        KafkaException: As in the cases and `broker`.
        RuntimeError: As in the cases, `broker`, `postgres` and `docker`.
        psycopg.OperationalError: As in the cases and `postgres`.
        Failed: As in the cases.
        ConnectionError: As in the cases.
    """
    name = cases.__name__.replace("_", "-")
    with broker(f"outages-{name}") as kafka, postgres(f"outages-{name}") as (variables, admin):
        place = Place(path, variables, admin, kafka, name)
        found = list(cases(place))
        place.admin.close()
        lines = [line.rstrip() for program in place.programs for line in program.lines]
    return found, [line for line in lines if REFUSED not in line]


def main(groups: list[Group] = GROUPS) -> int:
    """
    Runs the groups with the names that the command has, or all of them, and shows each case. With
    `--logs`, it shows the logs too.

    Args:
        groups (list[Group]): The groups that there are.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.

    Raises:
        SystemExit: As in `named`.
        Failed: As in `group`.
        RuntimeError: As in `group`.
        ConnectionError: As in `group`.
        KafkaException: As in `group`.
        psycopg.OperationalError: As in `group`.
    """
    path, *names = [one for one in sys.argv[1:] if one != "--logs"]
    chosen = named(groups, names)
    with ThreadPoolExecutor(len(chosen)) as pool:
        done = list(pool.map(lambda one: group(one, path), chosen))
    if "--logs" in sys.argv:
        for one, (_, lines) in zip(chosen, done, strict=True):
            print("\n".join([f"---- {one.__name__}", *lines]))
    return verdict([case for cases, _ in done for case in cases])


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
