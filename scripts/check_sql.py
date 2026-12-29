"""Saves parts of the topic in a real PostgreSQL 19 with the proved commands, and checks the tables.

The proof says which commands a part has, and with which values. What PostgreSQL does with the SQL,
and which column each value goes to, is not proved, and this sees it: the tables of
`testdata/records-v1.json`, the rule of the ids (ADR 43) against a model with no SQL, what undoes a
part (ADR 47), and how many rows PostgreSQL reads for each event (ADR 48). The program keeps one
connection open, and a table may grow after PostgreSQL made its plans.

Each group of cases has a PostgreSQL of its own, with the real migrations, and they run at the same
time. The rows are counted after them, with nothing else running. Needs Docker, and takes about
20 seconds. In `python/`:

    uv run python ../scripts/check_sql.py ../rattle/bazel-bin/consumer/keeper/keeper
"""

import contextlib
import json
import os
import random
import signal
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, LiteralString

import psycopg

from compare_consumers import MARK, Tables, of_the_examples, postgres, read_tables, saved
from doc_files import ROOT
from real_kafka import Raw
from tremor_producer.message import Event, encode

type Admin = psycopg.Connection
type Case = tuple[str, object, object]
type Group = Callable[[str, dict[str, str], Admin], Iterator[Case]]
TOPIC = "earthquakes"
HISTORIES, MESSAGES = 150, 12
# What the tables may grow to, how many events are then counted, and the rows that each may read.
LARGE, COUNTED, MOST_ROWS = 20_000, 1_000, 10
# How to make a database where "a" is before "B". In the bytes, and in our database, it is after.
ENGLISH = "--locale-provider=icu --icu-locale=en-US"
# The same array as the test of `rattle/consumer`: what PostgreSQL writes, and so what it reads.
ARRAY = "0000000100000000000000190000000300000001000000037573310000000000000002c3a9"


@dataclass
class Record:
    """A record of the topic, with its offset."""

    offset: int
    time: int | None
    key: bytes | None
    value: bytes | None


# ---- The program


def flagged(number: int | None) -> bytes:
    """
    Writes a number that may be missing.

    Args:
        number (int | None): The number, or None.

    Returns:
        bytes: A byte that says if it is there, and the number, or 0.
    """
    return struct.pack(">Bq", number is not None, number or 0)


def sized(data: bytes | None) -> bytes:
    """
    Writes bytes that may be missing.

    Args:
        data (bytes | None): The bytes, or None.

    Returns:
        bytes: Their size, or -1, and then the bytes.
    """
    return struct.pack(">i", -1) if data is None else struct.pack(">i", len(data)) + data


class Keeper:
    """The program, which tries a part once each time that it is told to."""

    def __init__(self, path: str, variables: dict[str, str]) -> None:
        """
        Starts it. It connects with the first part.

        Args:
            path (str): The path of the program.
            variables (dict[str, str]): The settings of the consumer.
        """
        self.process = subprocess.Popen(
            [path, variables["TREMOR_POSTGRES_PORT"]],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=os.environ | variables | {"TREMOR_TOPIC": TOPIC},
        )

    def keep(self, before: int | None, records: Iterable[Record]) -> str:
        """
        Saves a part.

        Args:
            before (int | None): The offset that the database should have, or None if it should have
                none.
            records (Iterable[Record]): The records of the part.

        Returns:
            str: What the program said, or nothing if it is not there any more.
        """
        body = flagged(before) + b"".join(
            struct.pack(">q", one.offset) + flagged(one.time) + sized(one.key) + sized(one.value)
            for one in records
        )
        return self.tell(body)

    def begin(self) -> str:
        """
        Makes it open a new connection.

        Returns:
            str: What the program said, which is where the last part ended.
        """
        return self.tell(b"")

    def tell(self, body: bytes) -> str:
        """
        Sends one message, and waits for a line.

        Args:
            body (bytes): The message, without its size.

        Returns:
            str: What the program said, or nothing if it is not there any more.
        """
        assert self.process.stdin is not None
        assert self.process.stdout is not None
        with contextlib.suppress(BrokenPipeError):
            self.process.stdin.write(struct.pack(">I", len(body)) + body)
            self.process.stdin.flush()
        return self.process.stdout.readline().decode().strip()

    def leave(self) -> int:
        """
        Ends its input, so that it says goodbye, and waits for its end.

        Returns:
            int: Its exit code.
        """
        self.process.communicate(timeout=60)
        return self.process.returncode


@contextlib.contextmanager
def keeper(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Keeper]:
    """
    Empties the tables, and starts a program with a connection of its own. It is killed at the end.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Keeper: The program.
    """
    admin.execute("TRUNCATE earthquakes, earthquake_revisions, rejected_events, consumer_offsets")
    program = Keeper(path, variables)
    try:
        yield program
    finally:
        program.process.kill()
        with contextlib.suppress(BrokenPipeError):
            program.process.communicate()


# ---- What goes in


def examples() -> tuple[list[Record], Tables]:
    """
    Reads the records of the shared file.

    Returns:
        tuple[list[Record], Tables]: The records, and the tables that they leave.
    """
    text = (ROOT / "testdata" / "records-v1.json").read_text(encoding="utf-8")
    shared: dict[str, Any] = json.loads(text)

    def data(text: str | None) -> bytes | None:
        """
        Reads bytes in hexadecimal, or null.

        Args:
            text (str | None): The bytes in hexadecimal, or None.

        Returns:
            bytes | None: The bytes, or None.
        """
        return None if text is None else bytes.fromhex(text)

    records = [
        Record(one["offset"], one["time"], data(one["key"]), data(one["value"]))
        for one in shared["records"]
    ]
    return records, of_the_examples(TOPIC, shared)


def version(offset: int, event_id: str, updated: int, others: Iterable[str] = ()) -> Record:
    """
    Makes a good record, whose numbers and texts are all different, except the ones given.

    Args:
        offset (int): The offset of the record.
        event_id (str): The id of the event, which is also the key.
        updated (int): When the event changed, in milliseconds.
        others (Iterable[str]): The other ids of the event.

    Returns:
        Record: The record.

    Raises:
        MessageError: As in `encode`.
    """
    event = Event(
        updated, 1_700_000_000_123, 1_500_001, -2_500_002, 10_003, 404, event_id, tuple(others),
        MARK, "ml", "a type", "a status", "a network",
    )  # fmt: skip
    return Record(offset, 1_800_000_000_456 + offset, event_id.encode(), encode(event))


def raw(records: Iterable[Record]) -> list[Raw]:
    """
    Changes records to what the model of the tables takes.

    Args:
        records (Iterable[Record]): The records.

    Returns:
        list[Raw]: The time, the key and the value of each one. A time that is missing is 0.
    """
    return [(one.time or 0, one.key, one.value) for one in records]


# ---- The cases


def moved(admin: Admin) -> object:
    """
    Reads the row of the offset.

    Args:
        admin (Admin): The connection to PostgreSQL.

    Returns:
        object: The next offset, and the offset, the time and the key of the last record, or None if
            there is no row.
    """
    return admin.execute(
        "SELECT next_offset, last_record_offset, last_record_time_ms, last_record_key"
        " FROM consumer_offsets"
    ).fetchone()


def in_parts(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Saves the shared file in parts of three sizes, up to the version that stops it.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    records, wanted = examples()
    for size in (1, 7, 1000):
        with keeper(path, variables, admin) as program:
            before, said = None, "saved"
            offsets = []
            for start in range(0, len(records), size):
                part = records[start : start + size]
                said = program.keep(before, part)
                if said != "saved":
                    break
                last = part[-1]
                before = last.offset + 1
                offsets.append(moved(admin) == (before, last.offset, last.time, last.key))
            # With parts of 1, the one that has only the unknown version has nothing to save.
            wanted_last = "nothing; version 2" if size == 1 else "saved; version 2"
            yield f"parts of {size}: the last one", said, wanted_last
            yield "    the offset after each one of the others", all(offsets), True
            yield "    the tables", differences(read_tables(admin), wanted), []
            yield "    how it left", program.leave(), 0


def differences(found: Tables, wanted: Tables) -> list[str]:
    """
    Looks for the rows that are not the same.

    Args:
        found (Tables): The tables.
        wanted (Tables): What they have to be.

    Returns:
        list[str]: The table and the key of each one.
    """
    return [
        f"{name} {key}"
        for name in sorted(found.keys() | wanted.keys())
        for key in found.get(name, {}).keys() | wanted.get(name, {}).keys()
        if found.get(name, {}).get(key) != wanted.get(name, {}).get(key)
    ]


def history(seed: int) -> list[Record]:
    """
    Makes a random history of a few ids, with ties, old versions and ids that change.

    Args:
        seed (int): Where the random numbers start.

    Returns:
        list[Record]: The records, from the offset 0.
    """
    chance = random.Random(seed)
    ids = ["a", "B", "C", "c", "é", "z"]
    return [
        version(
            offset,
            chance.choice(ids),
            chance.randrange(6),
            chance.sample(ids, chance.choice([0, 0, 1, 2])),
        )
        for offset in range(MESSAGES)
    ]


def of_the_ids(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Compares the events of random histories with the model, after each message. The database has
    another order than the one of the bytes, so a tie needs the order that the SQL asks for.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    order = admin.execute("SELECT array_agg(id ORDER BY id) FROM unnest(ARRAY['B', 'a']) id")
    yield "this database orders as in English", order.fetchone(), (["a", "B"],)
    wrong = []
    for seed in range(HISTORIES):
        records = history(seed)
        with keeper(path, variables, admin) as program:
            for number, record in enumerate(records):
                said = program.keep(number or None, [record])
                found, wanted = read_tables(admin), saved(raw(records[: number + 1]))
                if said != "saved" or any(found[name] != wanted[name] for name in wanted):
                    wrong.append((seed, number))
    yield f"{HISTORIES} histories of the ids, which are wrong", wrong, []


def undone(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Tries the parts that have to be undone, each one with nothing of it left.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    good, bad = version(0, "one", 1), Record(1, None, None, None)
    first, late = [good, bad], Record(2, None, None, None)
    gone = "unsure: command {} changed 0 rows"
    found = admin.execute("SELECT encode(array_send(ARRAY['us1', '', 'é']), 'hex')").fetchone()
    yield "an array of ids, in the bytes of PostgreSQL", found, (ARRAY,)
    with keeper(path, variables, admin) as program:
        yield "a part that ends with a record with nothing", program.keep(None, first), "saved"
        yield "    its offset has NULL, and not a zero", moved(admin), (2, 1, None, None)
        payload = admin.execute("SELECT payload, reason FROM rejected_events").fetchone()
        yield "    its payload has no bytes, and is not NULL", payload, (b"", "no value")
        # As if somebody had put it there: with the right offset, no other part leaves one.
        admin.execute(
            "INSERT INTO rejected_events (topic, partition_id, record_offset, reason, payload)"
            " VALUES (%s, 0, 2, 'here before', '')",
            [TOPIC],
        )
        before = read_tables(admin)
        for about, offset, records, command in (
            ("the same part again: its refusal is there", None, first, 3),
            ("the first offset again", None, [version(2, "two", 2)], 3),
            ("another offset than the one that is there", 1, [version(2, "two", 2)], 3),
            ("a refusal that is there, from the right offset", 2, [late], 0),
        ):
            # With a new connection that it trusts, it does not ask for the offset before the part.
            program.begin()
            yield about, program.keep(offset, records), gone.format(command)
            yield "    what it left", differences(read_tables(admin), before), []
        after = [version(5, "two", 2), version(9, "three", 3)]
        program.begin()
        yield "a part with a gap in it", program.keep(2, after), "saved"
        time_ms, key = after[1].time, after[1].key
        yield "    the offset is after its last record", moved(admin), (10, 9, time_ms, key)


# ---- The rows that are read


def rows_read(admin: Admin) -> int:
    """
    Waits until the program has left, which is when all its counts are there, and counts the rows
    that were read, by an index or not. What this connection read before is counted late, unless it
    asks, and would look like rows of the program.

    Args:
        admin (Admin): The connection to PostgreSQL.

    Returns:
        int: How many rows were read since the database began.
    """
    admin.execute("SELECT pg_stat_force_next_flush()")
    asks: LiteralString = (
        "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'tremor_consumer'"
    )
    while admin.execute(asks).fetchone() != (0,):
        time.sleep(0.02)
    by_table: LiteralString = "SELECT coalesce(sum(seq_tup_read), 0) FROM pg_stat_user_tables"
    by_index: LiteralString = "SELECT coalesce(sum(idx_tup_read), 0) FROM pg_stat_user_indexes"
    return sum(int(row[0]) for ask in (by_table, by_index) for row in admin.execute(ask))


def grow(admin: Admin) -> None:
    """
    Adds many earthquakes, by another connection. Half of them point to another one.

    Args:
        admin (Admin): The connection to PostgreSQL.
    """
    admin.execute(
        "INSERT INTO earthquakes SELECT 'grown' || n, now(), now(), 0, 0, 0, 0, NULL, '', '', '',"
        " NULL, CASE WHEN mod(n, 2) = 1 THEN 'grown' || (n - 1) END FROM generate_series(1, %s) n",
        [LARGE],
    )


def linked(first: int, count: int) -> list[Record]:
    """
    Makes new events, where each odd one takes the place of the one before it.

    Args:
        first (int): The number of the first event, which is also its offset.
        count (int): How many events to make.

    Returns:
        list[Record]: Their records.
    """
    return [
        version(n, f"new{n}", n, [f"new{n - 1}"] if n % 2 else [])
        for n in range(first, first + count)
    ]


def counted(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Counts the rows that each event reads, in tables that are empty, small or large, and that grow
    after PostgreSQL made its plans. PostgreSQL does not look at the tables by itself meanwhile,
    since that would make new plans at some moment that nobody chose.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    admin.execute("ALTER TABLE earthquakes SET (autovacuum_enabled = off)")
    for about, analyzed, grows in (
        ("an empty table", False, False),
        ("a small table, analyzed", True, False),
        ("an empty table that grew after the plans", False, True),
        ("a small table, analyzed, that grew after the plans", True, True),
    ):
        old = rows_read(admin)
        with keeper(path, variables, admin) as program:
            before = None
            if analyzed:
                program.keep(None, linked(0, 20))
                admin.execute("ANALYZE earthquakes")
                before = 20
            start = before or 0
            # More than enough for PostgreSQL to stop making a plan for each command.
            said = [program.keep(before, linked(start, 20))]
            if grows:
                grow(admin)
            said.append(program.keep(start + 20, linked(start + 20, COUNTED)))
            program.leave()
            each = (rows_read(admin) - old) / COUNTED
        yield f"{about}: how the parts ended", said, ["saved", "saved"]
        yield (
            f"    rows read for each event: {each:.1f}, up to {MOST_ROWS}",
            each <= MOST_ROWS,
            True,
        )


def group(cases: Group, path: str, which: str = "") -> list[Case]:
    """
    Runs some cases, in a PostgreSQL of their own.

    Args:
        cases (Group): What runs them.
        path (str): The path of the program.
        which (str): The name of that PostgreSQL, or nothing for the name of the cases.

    Returns:
        list[Case]: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `postgres`.
        psycopg.OperationalError: As in `postgres`.
    """
    initdb = ENGLISH if cases is of_the_ids else ""
    with postgres(which or cases.__name__, initdb) as (variables, admin):
        return list(cases(path, variables, admin))


def named[G: Callable[..., object]](groups: list[G], names: list[str]) -> list[G]:
    """
    Chooses the groups with some names. A name that is of none ends the program.

    Args:
        groups (list[G]): All the groups.
        names (list[str]): The names, or none for all the groups.

    Returns:
        list[G]: The groups, in the order that they had.

    Raises:
        SystemExit: If a name is of no group, with the code 1.
    """
    known = [one.__name__ for one in groups]
    if unknown := [name for name in names if name not in known]:
        sys.exit(f"no such group: {', '.join(unknown)}. There are: {', '.join(known)}")
    return [one for one in groups if not names or one.__name__ in names]


def verdict(cases: list[Case]) -> int:
    """
    Shows each case, and how many are right.

    Args:
        cases (list[Case]): What each case is about, what it found and what it wanted.

    Returns:
        int: The exit code: 0, or 1 if any is wrong, and also if there is none, since nothing was
            checked.
    """
    for about, found, wanted in cases:
        print(f"{'ok' if found == wanted else 'WRONG'}: {about}: {found}")
    right = sum(found == wanted for _, found, wanted in cases)
    print(f"{right} of {len(cases)} cases")
    return 0 if 0 < right == len(cases) else 1


def main() -> int:
    """
    Runs every group of cases, and shows each case.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.

    Raises:
        RuntimeError: As in `group`.
        psycopg.OperationalError: As in `group`.
    """
    path = os.path.abspath(sys.argv[1])
    together: list[Group] = [in_parts, undone, of_the_ids]
    with ThreadPoolExecutor(len(together)) as pool:
        done = list(pool.map(lambda cases: group(cases, path), together))
    done.append(group(counted, path))
    return verdict([case for cases in done for case in cases])


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
