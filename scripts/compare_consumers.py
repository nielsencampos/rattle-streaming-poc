"""Runs the consumers one after the other, on the same topics, and compares all that they leave.

Each one gets an empty PostgreSQL, with the real migrations. What it leaves there and the lines of
its log that have to be equal are compared with what the test files say, and then with those of the
first consumer. There are two topics: one with the examples and a week of real earthquakes, read to
its end, and one with a message of an unknown version, where the consumer has to stop. It does not
measure speed. Needs Docker, and Linux. In `python/`:

    uv run python ../scripts/compare_consumers.py --consumer python='uv run consume'

`--consumer` may come many times. The command runs with no shell, in this folder, and gets its
settings from the variables of `docs/consumer.md`. It leaves with 1 if anything is different.
"""

import argparse
import contextlib
import io
import json
import os
import re
import secrets
import shlex
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg.sql import SQL, Identifier

from doc_files import ROOT
from real_kafka import COMPOSE, Broker, Raw, broker, free_ports

# How long the offset may stand still, and how long a consumer may take to leave: that of Docker.
STILL_S, LEAVES_IN_S = 60.0, 10.0
START_LIMIT_S = 60.0
SHOWN = 20
# A word of the place of the events that the scripts make. No log may have it.
MARK = "Nowhere"
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
TIMES_OF_SAVING = ("ingested_at", "rejected_at")
# Every column of every table, and whether it is in the primary key. Only Alembic uses its table.
COLUMNS = """
SELECT relname, attname, coalesce(attnum = ANY (indkey), false)
FROM pg_class
JOIN pg_attribute ON attrelid = pg_class.oid AND attnum > 0 AND NOT attisdropped
LEFT JOIN pg_index ON indrelid = pg_class.oid AND indisprimary
WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')
    AND relname <> 'alembic_version'
ORDER BY relname, attnum
"""

# Each row by its primary key, and in it each column that is compared.
type Row = Mapping[str, object]
type Table = dict[tuple[object, ...], Row]
type Tables = dict[str, Table]


class Failed(Exception):
    """A consumer did not get to where it can be compared."""


# ---- What has to be there


def current_ids(versions: list[tuple[str, int, list[str]]]) -> dict[str, tuple[int, str | None]]:
    """
    Follows the rule of the IDs (ADR 43) as a simple model, with a set for each group. No consumer
    uses it, and it is not in SQL.

    Args:
        versions (list[tuple[str, int, list[str]]]): The ID, the time and the other IDs of each
            version, in order.

    Returns:
        dict[str, tuple[int, str | None]]: The time of each row, and which ID took its place, or
            None if none did, by its ID.
    """
    times: dict[str, int] = {}
    groups: list[set[str]] = []
    for event_id, updated, others in versions:
        times[event_id] = max(updated, times.get(event_id, updated))
        mentioned = {event_id, *others}
        joined = {event_id}.union(*(group for group in groups if group & mentioned))
        groups = [group for group in groups if not group & mentioned] + [joined]
    current = {
        one: min(group, key=lambda name: (-times[name], name)) for group in groups for one in group
    }
    return {one: (times[one], None if head == one else head) for one, head in current.items()}


def decoded(value: bytes) -> tuple[dict[str, Any], list[str]]:
    """
    Reads a good message into the columns of `earthquakes`. It is not the decoder of the consumer in
    Python, which would agree with itself.

    Args:
        value (bytes): The message.

    Returns:
        tuple[dict[str, Any], list[str]]: The columns, and apart from them the other IDs.
    """
    _, _, updated, occurred, *numbers = struct.unpack_from(">BBqqiiih", value)
    rest = io.BytesIO(value[32:])

    def text() -> str | None:
        """
        Reads the next string.

        Returns:
            str | None: The string, or None if it is null.
        """
        (size,) = struct.unpack(">h", rest.read(2))
        return None if size < 0 else rest.read(size).decode()

    event_id = text()
    others = [str(text()) for _ in range(*struct.unpack(">i", rest.read(4)))]
    row = {"event_id": event_id, "occurred_at": occurred, "updated_at": updated}
    places = {"latitude": 6, "longitude": 6, "depth_km": 3, "magnitude": 2}
    for (name, scale), number in zip(places.items(), numbers, strict=True):
        row[name] = f"{Decimal(number).scaleb(-scale):f}"
    for name in ("place", "magnitude_type", "event_type", "status", "network"):
        row[name] = text()
    return row, others


def saved(records: list[Raw]) -> Tables:
    """
    Works out the rows that good records leave in the two tables of the events.

    Args:
        records (list[Raw]): The records, each with a good message.

    Returns:
        Tables: The two tables.
    """
    events: dict[str, dict[str, Any]] = {}
    revisions: Table = {}
    versions = []
    for published, _, value in records:
        assert value is not None
        row, others = decoded(value)
        event_id, updated = row["event_id"], row["updated_at"]
        versions.append((event_id, updated, others))
        if event_id not in events or updated > events[event_id]["updated_at"]:
            events[event_id] = row
        names = ("event_id", "updated_at", "magnitude", "status")
        revision = {name: row[name] for name in names} | {"published_at": published}
        revisions.setdefault((event_id, updated), revision)
    current = current_ids(versions)
    rows: Table = {(one,): row | {"superseded_by": current[one][1]} for one, row in events.items()}
    return {"earthquakes": rows, "earthquake_revisions": revisions}


def said(refusals: list[str], records: int, last: str, code: int) -> Table:
    """
    Makes one more table, with what is compared of a program.

    Args:
        refusals (list[str]): The refusals in its log, in order.
        records (int): How many records it says that it saved.
        last (str): Its last line.
        code (int): Its exit code.

    Returns:
        Table: The table, with a row for each of them.
    """
    rows: dict[tuple[object, ...], object] = {
        ("refusal", number): line for number, line in enumerate(refusals, 1)
    }
    rows |= {("records saved",): records, ("last line",): last, ("exit code",): code}
    return {key: {"value": value} for key, value in rows.items()}


@dataclass
class Case:
    """A topic, where a consumer has to get to in it, and what it has to leave."""

    about: str
    topic: str
    records: list[Raw]
    end: int
    stops: bool
    expected: Tables


def of_the_examples(topic: str, examples: dict[str, Any]) -> Tables:
    """
    Reads the tables of `records-v1.json`, and adds the topic, which the file leaves out.

    Args:
        topic (str): The name of the topic.
        examples (dict[str, Any]): What the file has.

    Returns:
        Tables: The tables.
    """
    place = {"topic": topic, "partition_id": 0}
    keys = {
        "earthquakes": ("event_id",),
        "earthquake_revisions": ("event_id", "updated_at"),
        "rejected_events": ("topic", "partition_id", "record_offset"),
        "consumer_offsets": ("topic", "partition_id"),
    }
    tables: Tables = {}
    for name, key in keys.items():
        rows = [(place if "topic" in key else {}) | row for row in examples["tables"][name]]
        tables[name] = {tuple(row[column] for column in key): row for row in rows}
    return tables


def cases() -> list[Case]:
    """
    Makes the two topics from the test files.

    Returns:
        list[Case]: The two cases.
    """

    def data(text: str | None) -> bytes | None:
        """
        Reads bytes in hexadecimal, or null.

        Args:
            text (str | None): The bytes in hexadecimal, or None.

        Returns:
            bytes | None: The bytes, or None.
        """
        return None if text is None else bytes.fromhex(text)

    examples = json.loads((ROOT / "testdata" / "records-v1.json").read_text(encoding="utf-8"))
    feed = json.loads((ROOT / "testdata" / "feed-week.json").read_text(encoding="utf-8"))
    records = [(one["time"], data(one["key"]), data(one["value"])) for one in examples["records"]]
    results = [one["expected"] for one in examples["records"]]
    stop = results.index("stop")
    refusals = [
        f"WARNING refused: offset {offset}, {result}"
        for offset, result in enumerate(results[:stop])
        if result != "saved"
    ]
    real: list[Raw] = []
    for number, text in enumerate(feed["messages"]):
        value = bytes.fromhex(text)
        key = decoded(value)[0]["event_id"].encode()
        real.append((feed["first_time"] + number, key, value))
    end = stop + len(real)

    unknown = of_the_examples("unknown-version", examples)
    last = f"ERROR stopped: offset {stop}: version {(records[stop][2] or b'')[0]} is unknown"
    unknown["the program"] = said(refusals, stop, last, 0)

    everything = of_the_examples("everything", examples)
    # Together, since an event of the examples may be in the week too.
    good = [one for one, result in zip(records, results, strict=True) if result == "saved"]
    everything |= saved([*good, *real])
    time_ms, key_of_last, _ = real[-1]
    everything["consumer_offsets"]["everything", 0] = {
        "topic": "everything",
        "partition_id": 0,
        "next_offset": end,
        "last_record_offset": end - 1,
        "last_record_time_ms": time_ms,
        "last_record_key": (key_of_last or b"").hex(),
    }
    everything["the program"] = said(refusals, end, "INFO stopped: a signal asked for it", 0)

    whole = [*records[:stop], *real]
    return [
        Case("examples and real earthquakes", "everything", whole, end, False, everything),
        Case("an unknown version", "unknown-version", records, stop, True, unknown),
    ]


# ---- What is there


def shown(value: object) -> object:
    """
    Writes a value as the test files do. A part of a millisecond stays, since it is a mistake.

    Args:
        value (object): The value, as psycopg gives it.

    Returns:
        object: The milliseconds of a time, the digits of a decimal, the hexadecimal of bytes, or
            the value as it came.
    """
    if isinstance(value, datetime):
        whole, part = divmod((value - EPOCH) // timedelta(microseconds=1), 1000)
        return f"{whole} ms and {part} us" if part else whole
    if isinstance(value, Decimal):
        return f"{value:f}"
    return value.hex() if isinstance(value, bytes) else value


def read_tables(database: psycopg.Connection) -> Tables:
    """
    Reads all the tables, with all their columns but the times of the saving. A new one comes too,
    and nobody has to remember it here.

    Args:
        database (psycopg.Connection): The connection to PostgreSQL.

    Returns:
        Tables: The tables, each with its rows by their primary key.
    """
    columns: dict[str, dict[str, bool]] = {}
    for table, column, is_key in database.execute(COLUMNS):
        if column not in TIMES_OF_SAVING:
            columns.setdefault(table, {})[column] = is_key
    found: Tables = {}
    for table, names in columns.items():
        assert any(names.values()), f"{table} has no primary key"
        question = SQL("SELECT {} FROM {}").format(
            SQL(", ").join(map(Identifier, names)), Identifier(table)
        )
        rows = [
            dict(zip(names, map(shown, row), strict=True)) for row in database.execute(question)
        ]
        found[table] = {
            tuple(row[name] for name, is_key in names.items() if is_key): row for row in rows
        }
    return found


def read_log(lines: list[str], code: int) -> Table:
    """
    Takes from a log what is compared. A line that is not in the format of ADR 45, such as one of
    `uv`, is left out: the tests of each consumer check its format.

    Args:
        lines (list[str]): The lines of the log.
        code (int): The exit code of the program.

    Returns:
        Table: The table with what is compared.

    Raises:
        Failed: If the log says that it lost lines.
    """
    texts = [
        found[1]
        for line in lines
        if (found := re.fullmatch(r"[0-9T:.-]{23}Z ((?:INFO|WARNING|ERROR) .*)\n", line))
    ]
    lost, sizes = (
        sum(int(found[1]) for text in texts if (found := re.match(sentence, text)))
        for sentence in (r"WARNING (\d+) log lines lost$", r"INFO batch saved: (\d+) records, ")
    )
    if lost:
        raise Failed(f"the log lost {lost} lines, so it cannot be compared")
    refusals = [text for text in texts if text.startswith("WARNING refused: ")]
    return said(refusals, sizes, texts[-1] if texts else "", code)


# ---- Running a consumer


@dataclass
class Program:
    """A consumer that runs, with its log."""

    process: subprocess.Popen[str]
    lines: list[str] = field(default_factory=list)
    is_whole: threading.Event = field(default_factory=threading.Event)  # nobody writes any more

    def follow(self) -> None:
        """Keeps the log as it comes, so that no line waits for room."""
        assert self.process.stderr is not None
        with self.process.stderr as log:
            self.lines.extend(log)
        self.is_whole.set()

    def failed(self, why: str) -> Failed:
        """
        Makes an error, with the end of the log.

        Args:
            why (str): What went wrong.

        Returns:
            Failed: The error, for the caller to raise.
        """
        return Failed("".join([why, *(f"\n    {line.rstrip()}" for line in self.lines[-5:])]))

    def alive(self) -> list[int]:
        """
        Looks for the processes that the command started and that still run, itself included.

        Returns:
            list[int]: Their numbers.
        """
        found = []
        for file in Path("/proc").glob("[0-9]*/stat"):
            with contextlib.suppress(OSError):
                state, _, group = file.read_text().rpartition(")")[2].split()[:3]
                if int(group) == self.process.pid and state != "Z":
                    found.append(int(file.parent.name))
        return found


def private(lines: Iterable[str], variables: dict[str, str]) -> list[str]:
    """
    Looks in a log for what it may never have: a password, or a text of a message.

    Args:
        lines (Iterable[str]): The lines of the log.
        variables (dict[str, str]): The variables of the program, where the passwords are.

    Returns:
        list[str]: The names of what it has.
    """
    secrets = {name: value for name, value in variables.items() if "PASSWORD" in name and value}
    secrets["a text of a message"] = MARK
    return [name for name, value in secrets.items() if any(value in line for line in lines)]


@contextlib.contextmanager
def started(command: str, variables: dict[str, str]) -> Iterator[Program]:
    """
    Starts a command in a group of its own, and leaves nothing of the group behind. At the end, its
    log may not have a password nor a text of a message.

    Args:
        command (str): The command, as in a shell.
        variables (dict[str, str]): The variables to add to the ones of this program.

    Yields:
        Program: The program.

    Raises:
        Failed: If the command does not start, or if its log has what it may never have.
    """
    try:
        process = subprocess.Popen(
            shlex.split(command),
            env=os.environ | variables,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            start_new_session=True,
        )
    except OSError as error:
        raise Failed(f"it did not start: {error}") from error
    program = Program(process)
    follower = threading.Thread(target=program.follow)
    follower.start()
    try:
        yield program
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        follower.join()
    if found := private(program.lines, variables):
        raise Failed(f"the log has what it may never have: {', '.join(found)}")


def wait_for_end(program: Program, offset: Callable[[], int | None], case: Case) -> None:
    """
    Waits until the consumer saved the whole topic, or until it left, if it has to stop. The only
    limit is on how long the offset stands still.

    Args:
        program (Program): The program.
        offset (Callable[[], int | None]): What reads the saved offset.
        case (Case): The topic, and where the consumer has to get to in it.

    Raises:
        Failed: If the program left by itself with no reason to, or if the offset stands still for
            `STILL_S`.
    """
    before, late = offset(), time.monotonic() + STILL_S
    while True:
        gone = program.process.poll() is not None  # before the offset, which may still move
        now = offset()
        if gone if case.stops else now is not None and now >= case.end:
            return
        where = f"at offset {now}, and it had to get to {case.end}"
        if gone:
            raise program.failed(f"it left by itself, code {program.process.returncode}, {where}")
        if now != before:
            before, late = now, time.monotonic() + STILL_S
        if time.monotonic() > late:
            raise program.failed(f"it still runs, and nothing moved for {STILL_S:g} s: {where}")
        time.sleep(0.05)


def finish(program: Program, case: Case) -> int:
    """
    Sends one SIGTERM to the command, as Docker does, unless it stopped by itself. If the command
    does not hand the signal over, its consumer is still there.

    Args:
        program (Program): The program.
        case (Case): The topic, which says whether the consumer stops by itself.

    Returns:
        int: The exit code of the command.

    Raises:
        Failed: If it still runs after `LEAVES_IN_S`, or if it left a process running.
    """
    if not case.stops:
        program.process.send_signal(signal.SIGTERM)
        try:
            program.process.wait(LEAVES_IN_S)
        except subprocess.TimeoutExpired:
            raise program.failed(f"it still runs {LEAVES_IN_S:g} s after SIGTERM") from None
    if left := program.alive():
        raise program.failed(f"the command ended, and left {len(left)} process(es) running")
    return program.process.returncode


def outcome(
    command: str, case: Case, variables: dict[str, str], database: psycopg.Connection
) -> Tables:
    """
    Runs a consumer on a topic.

    Args:
        command (str): The command of the consumer.
        case (Case): The topic.
        variables (dict[str, str]): The settings of the consumer.
        database (psycopg.Connection): The connection to PostgreSQL.

    Returns:
        Tables: All that is compared: the tables, and one more for the program.

    Raises:
        Failed: As in `finish`, `read_log`, `started` and `wait_for_end`.
    """

    def offset() -> int | None:
        """
        Reads the saved offset.

        Returns:
            int | None: The offset, or None if there is none.
        """
        question = "SELECT next_offset FROM consumer_offsets WHERE topic = %s"
        row = database.execute(question, [case.topic]).fetchone()
        return None if row is None else int(row[0])

    with started(command, variables | {"TREMOR_TOPIC": case.topic}) as program:
        wait_for_end(program, offset, case)
        code = finish(program, case)
    # The log is whole only now.
    return read_tables(database) | {"the program": read_log(program.lines, code)}


# ---- The servers


def run(*command: str, **variables: str) -> None:
    """
    Runs a command in `python/`.

    Args:
        *command (str): The words of the command.
        **variables (str): The variables to add to the ones of this program.

    Raises:
        RuntimeError: If the command fails, with what it said.
    """
    done = subprocess.run(
        command, env=os.environ | variables, cwd=ROOT / "python", capture_output=True, text=True
    )
    if done.returncode:
        raise RuntimeError(f"{' '.join(command)}: {done.stderr or done.stdout}")


def connect(port: str, password: str, user: str = "tremor_owner") -> psycopg.Connection:
    """
    Connects as soon as PostgreSQL is ready. While its image prepares the users, it does not answer
    here.

    Args:
        port (str): Where PostgreSQL is.
        password (str): The password of the user.
        user (str): The user, which is the owner of the tables if nobody says another one.

    Returns:
        psycopg.Connection: The connection, where each command is saved by itself.

    Raises:
        psycopg.OperationalError: If PostgreSQL does not answer in `START_LIMIT_S`.
    """
    late = time.monotonic() + START_LIMIT_S
    address = f"host=127.0.0.1 port={port} dbname=tremor user={user} options='-c timezone=UTC'"
    while True:
        try:
            return psycopg.connect(address, password=password, autocommit=True)
        except psycopg.OperationalError:
            if time.monotonic() > late:
                raise
            time.sleep(0.1)


@contextlib.contextmanager
def postgres(
    which: str = "one", initdb: str = "", user: str = "CONSUMER"
) -> Iterator[tuple[dict[str, str], psycopg.Connection]]:
    """
    Starts the PostgreSQL of the project, empty and with its tables, and takes it away at the end.

    Args:
        which (str): A part of its name. Those that are there at the same time need different ones.
        initdb (str): How to make the database in another way than the one of the project, or
            nothing.
        user (str): Whose password the program needs, as in `.env`.

    Yields:
        tuple[dict[str, str], psycopg.Connection]: The variables that the program needs, and a
            connection of the owner of the tables.

    Raises:
        RuntimeError: As in `run`.
        psycopg.OperationalError: As in `connect`.
    """
    names = [f"POSTGRES_{user}_PASSWORD" for user in ("ADMIN", "OWNER", "CONSUMER", "MCP")]
    passwords = {name: secrets.token_urlsafe() for name in names}
    port = str(free_ports(1)[0])
    variables = passwords | {"TREMOR_POSTGRES_PORT": port}
    project = f"tremor-compare-{os.getpid()}-{which}"
    compose = ["docker", "compose", "-p", project, "-f", str(COMPOSE)]
    environment = {"POSTGRES_INITDB_ARGS": f"--auth=scram-sha-256 {initdb}"}
    try:
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder) / "other.json"
            other.write_text(json.dumps({"services": {"postgres": {"environment": environment}}}))
            files = ["-f", str(other)] if initdb else []
            run(*compose, *files, "up", "--detach", "postgres", **variables)
        with connect(port, passwords["POSTGRES_OWNER_PASSWORD"]) as database:
            run(sys.executable, "-m", "alembic", "upgrade", "head", **variables)
            needed = (f"POSTGRES_{user}_PASSWORD", "TREMOR_POSTGRES_PORT")
            yield {name: variables[name] for name in needed}, database
    finally:
        run(*compose, "down", "--volumes", "--timeout", "2", **variables)


def fill(kafka: Broker, case: Case) -> None:
    """
    Makes the topic of a case, and writes all its records once.

    Args:
        kafka (Broker): The broker.
        case (Case): The topic and its records.

    Raises:
        RuntimeError: As in `Broker.fill`.
        ConnectionError: As in `Broker.fill`.
    """
    # By default, Kafka refuses a time far in the future.
    kafka.topic(case.topic, **{"message.timestamp.after.max.ms": str(2**63 - 1)})
    kafka.fill(case.topic, case.records)


# ---- The comparison


def differences(one: str, first: Tables, other: str, second: Tables) -> list[str]:
    """
    Compares two groups of tables.

    Args:
        one (str): The name of the first.
        first (Tables): Its tables.
        other (str): The name of the second.
        second (Tables): Its tables.

    Returns:
        list[str]: Each difference: the table, the row, the column and the two values.
    """
    found = []
    for table in [*first, *(second.keys() - first.keys())]:
        mine, theirs = first.get(table, {}), second.get(table, {})
        for key in [*mine, *(key for key in theirs if key not in mine)]:
            where = f"{table}, row {', '.join(map(str, key))}"
            if key not in mine or key not in theirs:
                found.append(f"{where}: only in {one if key in mine else other}")
                continue
            left, right = mine[key], theirs[key]
            found += [
                f"{where}, column {name}: {one} has {left.get(name, 'no such column')!r},"
                f" {other} has {right.get(name, 'no such column')!r}"
                for name in [*left, *(right.keys() - left.keys())]
                if name not in left or name not in right or left[name] != right[name]
            ]
    return found


def tell(about: str, found: list[str]) -> bool:
    """
    Prints the result of a comparison.

    Args:
        about (str): What was compared.
        found (list[str]): The differences.

    Returns:
        bool: True if there is none.
    """
    print(f"{about}: {f'{len(found)} different' if found else 'equal'}", flush=True)
    for line in found[:SHOWN]:
        print(f"  {line}")
    if len(found) > SHOWN:
        print(f"  and {len(found) - SHOWN} more")
    return not found


def compare(kafka: Broker, case: Case, consumers: dict[str, str]) -> bool:
    """
    Runs all the consumers on a topic, one at a time, and prints how they compare.

    Args:
        kafka (Broker): The broker.
        case (Case): The topic, and what it has to leave.
        consumers (dict[str, str]): The command of each consumer, by its name.

    Returns:
        bool: True if all was equal.

    Raises:
        RuntimeError: As in `postgres`.
        psycopg.OperationalError: As in `postgres`.
    """
    good = True
    found: dict[str, Tables] = {}
    for name, command in consumers.items():
        try:
            with postgres() as (variables, database):
                settings = variables | {"TREMOR_KAFKA_PORT": str(kafka.port)}
                found[name] = outcome(command, case, settings, database)
        except Failed as error:
            print(f"{case.about}, {name}: {error}", flush=True)
            good = False
            continue
        wrong = differences("the expected", case.expected, name, found[name])
        good &= tell(f"{case.about}, {name} and what is expected", wrong)
    first, *others = found or [""]
    for name in others:
        wrong = differences(first, found[first], name, found[name])
        good &= tell(f"{case.about}, {name} and {first}", wrong)
    return good


def consumer(text: str) -> tuple[str, str]:
    """
    Reads NAME=COMMAND.

    Args:
        text (str): The text of the option.

    Returns:
        tuple[str, str]: The name and the command.

    Raises:
        ValueError: If one of the two is missing, or if the command has a quote that does not end.
    """
    name, _, command = text.partition("=")
    if not name or not shlex.split(command):
        raise ValueError
    return name, command


def main(arguments: list[str] | None = None) -> int:
    """
    Compares the consumers in the two topics.

    Args:
        arguments (list[str] | None): The words of the command, or None for the ones of this
            program.

    Returns:
        int: The exit code: 0 if all was equal, or 1.

    Raises:
        KafkaException: As in `broker`.
        RuntimeError: As in `broker`, `compare` and `fill`.
        ConnectionError: As in `fill`.
        psycopg.OperationalError: As in `compare`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--consumer", type=consumer, action="append", required=True, metavar="NAME=COMMAND"
    )
    pairs = parser.parse_args(arguments).consumer
    consumers = dict(pairs)
    if len(consumers) < len(pairs):
        parser.error("two consumers have the same name")
    with broker("compare") as kafka:
        topics = cases()
        for case in topics:
            fill(kafka, case)
        results = [compare(kafka, case, consumers) for case in topics]
    return 0 if all(results) else 1


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers and the consumer.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
