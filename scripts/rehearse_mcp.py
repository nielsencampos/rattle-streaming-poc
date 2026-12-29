"""The rehearsal of the MCP servers with no AI: asks each one the same questions about the whole
catalog of the USGS, and compares the answers with SQL that was written apart.

It needs the PostgreSQL that `rehearse.py` leaves with `--keep`, and only that one, or another that
nobody uses: it says there which schema `tremor_mcp` reads, and stops and starts it. Each server
answers alone, in the two versions of the protocol, first good questions and then wrong ones. Then
all of them live through the stops of PostgreSQL together. In the end, the tables have to be as they
were.

The questions, the answers and the numbers go to `measurements/phase-6/rehearsal/`, which has to be
empty, and nobody edits them. The command of a server runs with no shell, in this folder, and has to
start the program itself, or be a `docker run`, whose memory is then the one of what runs in the
container. Nothing else may run on the machine. Needs Docker, on Linux. In `python/`:

    uv run python ../scripts/rehearse_mcp.py CONTAINER --server python='uv run mcp-server'

`--server` may come many times. It leaves with 1 if an answer is wrong or is not the same in all, if
a log has something else, or if a table changed. No time makes it fail.
"""

import argparse
import contextlib
import csv
import json
import math
import os
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.sql import SQL, Identifier

from compare_consumers import SHOWN, connect
from compare_mcp import (
    AGAIN,
    ANSWERED,
    CASES,
    ENDED,
    FELL,
    LONGEST_LINE,
    NEW,
    NO_ANSWER,
    NO_EVENT,
    OLD,
    PASSWORD,
    PORT,
    QUESTION,
    STARTED,
    STRANGE_LINES,
    Failed,
    Server,
    arguments_of,
    end_of,
    log_of,
    named,
    started,
    strange_line,
)
from doc_files import ROOT
from real_kafka import docker
from rehearse import machine, peak_memory, tables

OUT = ROOT / "measurements" / "phase-6" / "rehearsal"
# How many times each good question is asked in each version of the protocol.
ROUNDS = 3
MOST = 100  # the largest limit of the contract
WAIT_S = 4.0  # PostgreSQL ends a question after 5 seconds


# ---- The answers, written apart: simple SQL, and the rest done here

SEARCH = """
SELECT event_id, event_type, occurred_at, updated_at, magnitude, magnitude_type, latitude,
    longitude, depth_km, place, status, network
FROM earthquakes
WHERE superseded_by IS NULL
    AND (%(start)s::timestamptz IS NULL OR occurred_at >= %(start)s::timestamptz)
    AND (%(end)s::timestamptz IS NULL OR occurred_at < %(end)s::timestamptz)
    AND (%(min_latitude)s::numeric IS NULL OR latitude >= %(min_latitude)s::numeric)
    AND (%(max_latitude)s::numeric IS NULL OR latitude <= %(max_latitude)s::numeric)
    AND (%(min_longitude)s::numeric IS NULL OR longitude >= %(min_longitude)s::numeric)
    AND (%(max_longitude)s::numeric IS NULL OR longitude <= %(max_longitude)s::numeric)
    AND (%(min_magnitude)s::numeric IS NULL OR magnitude >= %(min_magnitude)s::numeric)
    AND (%(max_magnitude)s::numeric IS NULL OR magnitude <= %(max_magnitude)s::numeric)
ORDER BY occurred_at DESC, event_id COLLATE "C"
LIMIT 101
"""
LARGEST = """
SELECT event_id, event_type, occurred_at, updated_at, magnitude, magnitude_type, latitude,
    longitude, depth_km, place, status, network
FROM earthquakes
WHERE superseded_by IS NULL AND event_type = 'earthquake'
    AND occurred_at >= now() - make_interval(hours => 24 * %(days)s)
ORDER BY magnitude DESC, occurred_at DESC, event_id COLLATE "C"
LIMIT 101
"""
ONE = """
SELECT event_id, event_type, occurred_at, updated_at, magnitude, magnitude_type, latitude,
    longitude, depth_km, place, status, network, superseded_by
FROM earthquakes WHERE event_id = %(event_id)s
"""
REVISIONS = """
SELECT updated_at, magnitude, status, published_at, ingested_at
FROM earthquake_revisions WHERE event_id = %(event_id)s ORDER BY updated_at DESC
"""
COUNTS = """
SELECT date_trunc('hour', occurred_at) AS hour, magnitude, count(*) AS count
FROM earthquakes
WHERE superseded_by IS NULL AND event_type = 'earthquake'
    AND (%(start)s::timestamptz IS NULL OR occurred_at >= %(start)s::timestamptz)
    AND (%(end)s::timestamptz IS NULL OR occurred_at < %(end)s::timestamptz)
GROUP BY 1, 2
"""
REJECTED = """
SELECT topic, partition_id, record_offset, reason, payload, rejected_at
FROM rejected_events ORDER BY rejected_at DESC, topic COLLATE "C", partition_id, record_offset DESC
LIMIT 101
"""
FRESHNESS = """
SELECT (SELECT max(occurred_at) FROM earthquakes) AS last_occurred_at,
    (SELECT max(updated_at) FROM earthquakes) AS last_updated_at,
    (SELECT max(ingested_at) FROM earthquake_revisions) AS last_ingested_at
"""

type Row = dict[str, Any]
type Admin = psycopg.Connection[Any]


def shown(value: object) -> object:
    """
    Writes a value of PostgreSQL as the contract does.

    Args:
        value (object): The value.

    Returns:
        object: A time in UTC, with its milliseconds cut, a number with all its digits, or the same.
    """
    if isinstance(value, datetime):
        value = value.astimezone(UTC)
        return f"{value:%Y-%m-%dT%H:%M:%S}.{value.microsecond // 1000:03}Z"
    return format(value, "f") if isinstance(value, Decimal) else value


def listed(name: str, rows: list[Row], limit: int) -> Row:
    """
    Makes an answer with a list.

    Args:
        name (str): The name of the list.
        rows (list[Row]): More rows than the limit, if there are.
        limit (int): How many go.

    Returns:
        Row: The answer.
    """
    items = [{key: shown(value) for key, value in row.items()} for row in rows[:limit]]
    return {name: items, "more": len(rows) > limit}


def counted(by: str, rows: list[Row]) -> Row:
    """
    Adds the counts of `COUNTS`.

    Args:
        by (str): `day` or `magnitude`.
        rows (list[Row]): How many there were for each hour and magnitude.

    Returns:
        Row: The answer.
    """
    parts = Counter[Any]()
    for row in rows:
        day = f"{row['hour']:%Y-%m-%d}"
        parts[day if by == "day" else math.floor(row["magnitude"])] += row["count"]
    counts = [
        ({"day": part} if by == "day" else {"magnitude_from": part, "magnitude_below": part + 1})
        | {"count": parts[part]}
        for part in sorted(parts)
    ]
    return {"counts": counts, "total": parts.total()}


def right_answer(admin: Admin, tool: str, given: Row) -> object:
    """
    Works out the answer of a good question, without the SQL of the servers.

    Args:
        admin (Admin): The administrator, in the schema of the question.
        tool (str): The name of the tool.
        given (Row): Its arguments.

    Returns:
        object: The object that has to come, or the sentence of an event that does not exist.

    Raises:
        psycopg.Error: If PostgreSQL does not answer.
    """
    names = ("start", "end", *(f"{end}_{what}" for what in BOX for end in ("min", "max")))
    values: Row = dict.fromkeys(names) | {"days": 7, "limit": 20} | given

    def rows(ask: str) -> list[Row]:
        """
        Asks PostgreSQL.

        Args:
            ask (str): The SQL.

        Returns:
            list[Row]: The rows.
        """
        return admin.cursor(row_factory=dict_row).execute(ask.encode(), values).fetchall()

    match tool:
        case "search_earthquakes":
            return listed("earthquakes", rows(SEARCH), values["limit"])
        case "largest_earthquakes":
            return listed("earthquakes", rows(LARGEST), values["limit"])
        case "earthquake_counts":
            return counted(values["by"], rows(COUNTS))
        case "list_rejected_events":
            refused = [
                {
                    "topic": row["topic"],
                    "partition": row["partition_id"],
                    "offset": row["record_offset"],
                    "reason": row["reason"],
                    "payload_bytes": len(row["payload"]),
                    "rejected_at": row["rejected_at"],
                }
                for row in rows(REJECTED)
            ]
            return listed("rejected_events", refused, values["limit"])
        case "data_freshness":
            return {"now": "NOW"} | {key: shown(one) for key, one in rows(FRESHNESS)[0].items()}
        case "earthquake_revisions":
            versions = rows(REVISIONS)
            return listed("revisions", versions, values["limit"]) if versions else NO_EVENT
    found = rows(ONE)
    return {key: shown(value) for key, value in found[0].items()} if found else NO_EVENT


# ---- The questions

BOX = ("latitude", "longitude", "magnitude")


@dataclass
class Question:
    """A good question, and what has to come."""

    name: str
    tool: str
    arguments: Row
    right: object = None
    text: str = ""  # what the first server said


def questions(admin: Admin) -> list[Question]:
    """
    Chooses the questions from what the tables have.

    Args:
        admin (Admin): The administrator, in the schema of the questions.

    Returns:
        list[Question]: The questions, with their answers.

    Raises:
        Failed: If there is no earthquake.
        psycopg.Error: If PostgreSQL does not answer.
    """
    newest = admin.execute("SELECT max(occurred_at) FROM earthquakes").fetchone()
    if not newest or newest[0] is None:
        raise Failed("the schema has no earthquake")
    end = newest[0].date() + timedelta(days=1)
    month, year = (
        {"start": str(end - timedelta(days=days)), "end": str(end)} for days in (30, 366)
    )
    box = {"min_latitude": "30", "max_latitude": "45", "min_longitude": "-125"}
    found = [
        Question("a month", "search_earthquakes", month),
        Question("a year", "search_earthquakes", year | {"limit": MOST}),
        Question("all, the newest", "search_earthquakes", {"limit": MOST}),
        Question(
            "a box, and magnitude 5 or more",
            "search_earthquakes",
            box | {"max_longitude": "-114", "min_magnitude": "5", "limit": MOST},
        ),
        Question("magnitude 8 or more", "search_earthquakes", {"min_magnitude": "8.0"}),
        Question(
            "nothing in the period",
            "search_earthquakes",
            {"start": "0001-01-01", "end": "0002-01-01"},
        ),
        Question("the largest of the week", "largest_earthquakes", {}),
        Question("the largest of a year", "largest_earthquakes", {"days": 365, "limit": 10}),
        Question("the largest of all", "largest_earthquakes", {"days": 150_000, "limit": MOST}),
        Question(
            "yesterday",
            "earthquake_counts",
            {
                "by": "day",
                "start": str(end - timedelta(days=2)),
                "end": str(end - timedelta(days=1)),
            },
        ),
        Question("each day of a year", "earthquake_counts", {"by": "day"} | year),
        Question("magnitudes of a month", "earthquake_counts", {"by": "magnitude"} | month),
        Question("magnitudes of all", "earthquake_counts", {"by": "magnitude"}),
        Question("what was refused", "list_rejected_events", {"limit": MOST}),
        Question("how recent it is", "data_freshness", {}),
    ]
    chosen = {
        "the newest": "SELECT event_id FROM earthquakes"
        " ORDER BY occurred_at DESC, event_id LIMIT 1",
        "one with many versions": "SELECT event_id FROM earthquake_revisions GROUP BY event_id"
        " ORDER BY count(*) DESC, event_id LIMIT 1",
        "a replaced one": "SELECT event_id FROM earthquakes WHERE superseded_by IS NOT NULL"
        " ORDER BY event_id LIMIT 1",
    }
    for name, ask in chosen.items():
        # The catalog may have no replaced one.
        for (event,) in admin.execute(ask.encode()):
            found += [
                Question(f"{name}, itself", "get_earthquake", {"event_id": event}),
                Question(f"{name}, its versions", "earthquake_revisions", {"event_id": event}),
            ]
    for one in found:
        one.right = right_answer(admin, one.tool, one.arguments)
    return found


def read(back: object) -> object:
    """
    Reads what a server answered.

    Args:
        back (object): What `Server.call` gave.

    Returns:
        object: The object, with `NOW` in the place of a `now` of this minute, the sentence of an
            error, or the same if it is something else.
    """
    text = str(back)
    if text.startswith("error: "):
        return text.removeprefix("error: ")
    try:
        found = json.loads(text)
        if "now" in found:
            now = datetime.fromisoformat(found["now"])
            if abs(datetime.now(UTC) - now) < timedelta(minutes=1):
                found["now"] = "NOW"
    except TypeError, ValueError:
        return back
    return found


# ---- PostgreSQL


@dataclass
class Place:
    """The PostgreSQL of the rehearsal."""

    container: str
    schema: str
    port: str = ""
    passwords: dict[str, str] = field(default_factory=dict)

    def find(self) -> None:
        """
        Asks Docker for the port and the passwords, and gives the schema to `tremor_mcp`.

        Raises:
            RuntimeError: If the container is not there.
            psycopg.Error: If PostgreSQL does not answer, or does not have the schema.
        """
        about = json.loads(docker("inspect", self.container))[0]["Config"]
        self.passwords = dict(one.split("=", 1) for one in about["Env"])
        given = re.search(r"port=(\d+)", " ".join(about["Cmd"]))
        mapped = "" if given else docker("port", self.container, "5432/tcp")
        self.port = given[1] if given else mapped.split()[0].rpartition(":")[2]
        name = Identifier(self.schema)
        with self.admin() as admin:
            admin.execute(SQL("GRANT USAGE ON SCHEMA {} TO tremor_mcp").format(name))
            admin.execute(SQL("ALTER ROLE tremor_mcp SET search_path = {}").format(name))

    def admin(self) -> Admin:
        """
        Connects as the administrator, as soon as PostgreSQL is ready.

        Returns:
            Admin: The connection, in the schema.

        Raises:
            psycopg.OperationalError: As in `connect`.
        """
        admin = connect(self.port, self.passwords["POSTGRES_PASSWORD"], "postgres")
        admin.execute(SQL("SET search_path = {}").format(Identifier(self.schema)))
        return admin

    def variables(self) -> dict[str, str]:
        """
        Gives the settings of a server.

        Returns:
            dict[str, str]: The variables of `docs/mcp.md`.
        """
        return {PORT: self.port, PASSWORD: self.passwords[PASSWORD]}

    def sums(self) -> dict[str, list[str]]:
        """
        Adds up every row of every table. PostgreSQL does it, one table in each connection.

        Returns:
            dict[str, list[str]]: How many rows each table has, and the sum of their hashes.

        Raises:
            psycopg.Error: If PostgreSQL does not answer.
        """

        def one(table: str) -> list[str]:
            """
            Adds up a table.

            Args:
                table (str): Its name.

            Returns:
                list[str]: The two numbers.
            """
            ask = SQL("SELECT count(*), sum(hashtextextended(t::text, 0)) FROM {} AS t")
            with self.admin() as admin:
                row = admin.execute(ask.format(Identifier(self.schema, table))).fetchone()
            return [str(value) for value in row or ()]

        with self.admin() as admin:
            names = list(tables(admin, self.schema))
        with ThreadPoolExecutor() as pool:
            return dict(zip(names, pool.map(one, names), strict=True))


# ---- One server


def memory(session: int, label: str) -> int:
    """
    Reads the most memory that a server had. It may be the child of another program, such as uv, or
    run in a container, where the session only has the program that talks to Docker.

    Args:
        session (int): The number of the session, which is the one of its first process.
        label (str): The label that its container has, if there is one.

    Returns:
        int: The memory of the largest program, in KiB.

    Raises:
        RuntimeError: As in `docker`.
        OSError: As in `peak_memory`, for the first program of a container.
        IndexError: The same.
    """
    boxes = docker("ps", "--quiet", "--filter", f"label={label}").split()
    if boxes:
        first = docker("inspect", "--format={{.State.Pid}}", *boxes).split()
        return max(peak_memory(int(one)) for one in first)
    found = [0]
    for one in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(OSError, IndexError):  # it may end meanwhile
            after = (one / "stat").read_text().rpartition(")")[2].split()
            if int(after[3]) == session:
                found.append(peak_memory(int(one.name)))
    return max(found)


@dataclass
class Turn:
    """One server, and what it did."""

    name: str
    command: str
    place: Place
    times: list[list[object]] = field(default_factory=list)
    memory_kib: dict[str, int] = field(default_factory=dict)
    wrong: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        """
        Says how to find its containers.

        Returns:
            str: The label, which no other server has.
        """
        return f"tremor.rehearsal={os.getpid()}-{self.name}"

    @property
    def labeled(self) -> str:
        """
        Puts the label in the command, if it is a `docker run`.

        Returns:
            str: The command to run.
        """
        return re.sub(r"^docker run ", f"docker run --label={self.label} ", self.command)

    def compare(self, step: str, came: object, wanted: object) -> None:
        """
        Writes down what is not as it had to be.

        Args:
            step (str): What was done.
            came (object): What came.
            wanted (object): What had to come.
        """
        if came != wanted:
            self.wrong.append(f"{self.name}: {step}: {came!r}, and not {wanted!r}")

    def compare_log(self, step: str, server: Server, wanted: list[str]) -> None:
        """
        Compares a log, line by line.

        Args:
            step (str): What was done.
            server (Server): A server that ended.
            wanted (list[str]): The lines that had to be there.
        """
        lines = zip_longest(log_of(server, self.place.passwords[PASSWORD]), wanted)
        for number, (came, line) in enumerate(lines, 1):
            # A PostgreSQL that is stopping or starting may still say so, with a code of its own.
            came = came and re.sub(r"PostgreSQL 57P0[13]: WHY$", "PostgreSQL connection: WHY", came)
            self.compare(f"{step}: line {number} of the log", came, line)

    def ask(self, server: Server, version: str, one: Question, admin: Admin) -> None:
        """
        Asks a good question a few times.

        Args:
            server (Server): The server.
            version (str): The version of the protocol.
            one (Question): The question. It keeps the text of the first server.
            admin (Admin): The administrator, to work out the answer again, since the clock moves.

        Raises:
            Failed: If the server does not answer.
        """
        for number in range(1, ROUNDS + 1):
            begin = time.perf_counter()
            back = server.call(version, one.tool, json.dumps(one.arguments))
            spent = round((time.perf_counter() - begin) * 1000, 2)
            self.times.append([self.name, version, one.name, number, spent])
            found = read(back)
            if found != one.right:
                right = right_answer(admin, one.tool, one.arguments)
                if right != one.right:
                    one.right, one.text = right, ""
            self.compare(f"{version}: {one.name}", found, one.right)
            text = re.sub(r'"now":"[^"]+"', '"now":"NOW"', str(back))
            one.text = one.text or text
            self.compare(f"{version}: {one.name}: the bytes of the first server", text, one.text)

    def talk(self, version: str, asked: list[Question], admin: Admin) -> None:
        """
        Asks everything in one version of the protocol: the good questions and the wrong ones.

        Args:
            version (str): The version of the protocol.
            asked (list[Question]): The good questions.
            admin (Admin): The administrator.

        Raises:
            Failed: If the server does not answer.
        """
        log = [STARTED]
        with started(self.labeled, self.place.variables()) as server:
            if version == OLD:
                server.greet()
            for one in asked:
                self.ask(server, version, one, admin)
                log += [f"INFO answered: {one.tool}, MS ms"] * ROUNDS
            for case in (case for case in CASES if "error" in case):
                wanted, line = end_of(case)
                back = server.call(version, case["tool"], arguments_of(case, version))
                self.compare(f"{version}: {case['name']}", back, wanted)
                log.append(line)
            back = server.call(version, "delete_earthquakes")
            self.compare(f"{version}: no such tool", back, -32602)
            self.memory_kib[version] = memory(server.process.pid, self.label)
            self.compare(f"{version}: the code", server.leave("input"), 0)
        self.compare_log(version, server, [*log, ENDED])

    def go(self, asked: list[Question], admin: Admin) -> None:
        """
        Does everything that needs no stop of PostgreSQL.

        Args:
            asked (list[Question]): The good questions.
            admin (Admin): The administrator.
        """
        try:
            for version in (NEW, OLD):
                self.talk(version, asked, admin)
            lines = {name: (line, False) for name, line in STRANGE_LINES.items()}
            lines["a question before the start"] = QUESTION, True
            for name, (line, is_first) in lines.items():
                back = strange_line(self.command, self.place.variables(), line, is_first)
                self.compare(name, back, "good")
        except Failed as error:
            self.wrong.append(f"{self.name}: {error}")


# ---- The stops of PostgreSQL


@dataclass
class Stops:
    """All the servers at the same time, and one question about one event."""

    place: Place
    turns: list[Turn]
    servers: list[Server]
    one: Question

    def ask(self, step: str, wanted: object, meanwhile: Callable[[], None] | None = None) -> None:
        """
        Asks all the servers at once.

        Args:
            step (str): What happened to PostgreSQL.
            wanted (object): What has to come.
            meanwhile (Callable[[], None] | None): What to do before the answers come.

        Raises:
            Failed: If a server does not answer, and as in `meanwhile`.
        """
        given = json.dumps(self.one.arguments)
        with ThreadPoolExecutor() as pool:
            calls = [pool.submit(one.call, NEW, self.one.tool, given) for one in self.servers]
            if meanwhile:
                meanwhile()
            for turn, call in zip(self.turns, calls, strict=True):
                turn.compare(step, read(call.result()), wanted)

    def back(self) -> None:
        """
        Starts PostgreSQL, if it is not there, and waits for it.

        Raises:
            RuntimeError: As in `docker`.
            psycopg.OperationalError: If it does not come back.
        """
        docker("start", self.place.container)
        self.place.admin().close()

    def stop_in_the_middle(self) -> None:
        """
        Stops PostgreSQL when all the questions are there, waiting for the table.

        Raises:
            Failed: If they do not get there.
            RuntimeError: As in `docker`.
        """
        waiting = (
            "SELECT count(*) FROM pg_stat_activity"
            " WHERE usename = 'tremor_mcp' AND wait_event_type = 'Lock'"
        )
        late = time.monotonic() + WAIT_S
        with self.place.admin() as admin:
            while admin.execute(waiting.encode()).fetchone() != (len(self.servers),):
                if time.monotonic() > late:
                    raise Failed("the questions did not get to PostgreSQL")
                time.sleep(0.02)
        docker("stop", self.place.container)

    def go(self) -> None:
        """
        Stops and starts PostgreSQL between two questions, and in the middle of one.

        Raises:
            Failed: As in `ask`.
            RuntimeError: As in `docker`.
            psycopg.Error: If PostgreSQL does not come back.
        """
        self.ask("before the stops", self.one.right)
        docker("restart", self.place.container)
        self.back()
        self.ask("it started again between two questions", self.one.right)
        docker("stop", self.place.container)
        self.ask("it is stopped", NO_ANSWER)
        self.back()
        self.ask("it is there again", self.one.right)
        with contextlib.closing(self.place.admin()) as holder:
            holder.execute("BEGIN")
            holder.execute("LOCK TABLE earthquakes")
            self.ask("it stopped in a question", NO_ANSWER, self.stop_in_the_middle)
        self.back()
        self.ask("it is there again after the question", self.one.right)


def stops(turns: list[Turn], one: Question) -> None:
    """
    Takes all the servers through the stops, and looks at how they end.

    Args:
        turns (list[Turn]): The servers.
        one (Question): A question about one event.

    Raises:
        Failed: If a server does not start, and as in `Stops.go`.
        RuntimeError: As in `Stops.go`.
        psycopg.Error: As in `Stops.go`.
    """
    place = turns[0].place
    fell = [AGAIN, FELL, ANSWERED]
    lines = [STARTED, ANSWERED, AGAIN, ANSWERED, *fell, *fell, ENDED]
    with contextlib.ExitStack() as stack:
        servers = [stack.enter_context(started(turn.command, place.variables())) for turn in turns]
        Stops(place, turns, servers, one).go()
        for turn, server in zip(turns, servers, strict=True):
            turn.compare("the code after the stops", server.leave("input"), 0)
    for turn, server in zip(turns, servers, strict=True):
        turn.compare_log("the stops", server, lines)


# ---- The rehearsal


def rehearse(place: Place, servers: dict[str, str], out: Path) -> list[str]:
    """
    Takes the servers through everything, and writes the files.

    Args:
        place (Place): Where PostgreSQL is.
        servers (dict[str, str]): The command of each server, by its name.
        out (Path): The folder of the files.

    Returns:
        list[str]: What was wrong.

    Raises:
        Failed: As in `questions`.
        RuntimeError: As in `docker`.
        psycopg.Error: If PostgreSQL does not answer.
    """
    about = machine()
    place.find()
    before = place.sums()
    turns = [Turn(name, command, place) for name, command in servers.items()]
    with place.admin() as admin:
        asked = questions(admin)
        version = (admin.execute("SHOW server_version").fetchone() or ("",))[0]
        for turn in turns:
            turn.go(asked, admin)
            print(f"{turn.name}: {len(turn.wrong)} wrong, {turn.memory_kib}", flush=True)
    wrong = []
    try:
        stops(turns, next(one for one in asked if one.tool == "get_earthquake"))
    except Failed as error:
        docker("start", place.container)
        wrong.append(f"the stops: {error}")
    after = place.sums()
    wrong = [*(one for turn in turns for one in turn.wrong), *wrong]
    wrong += [
        f"the table {name} changed: {before.get(name)}, and then {after.get(name)}"
        for name in before | after
        if before.get(name) != after.get(name)
    ]
    keep(out, asked, turns)
    results = {
        "machine": about,
        "postgres": version,
        "schema": place.schema,
        "rows": {name: int(count) for name, (count, _) in before.items()},
        "commands": servers,
        "memory_kib": {turn.name: turn.memory_kib for turn in turns},
        "wrong": wrong,
    }
    (out / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    return wrong


def keep(out: Path, asked: list[Question], turns: list[Turn]) -> None:
    """
    Writes the questions, the answers and the times.

    Args:
        out (Path): The folder.
        asked (list[Question]): The good questions.
        turns (list[Turn]): The servers.
    """
    with (out / "answers.jsonl").open("w", encoding="utf-8") as file:
        for one in asked:
            what = {"question": one.name, "tool": one.tool, "arguments": one.arguments}
            file.write(json.dumps(what | {"answer": one.right}, ensure_ascii=False) + "\n")
    with (out / "times.csv").open("w", encoding="utf-8", newline="") as file:
        rows = csv.writer(file, lineterminator="\n")
        rows.writerow(["server", "version", "question", "round", "ms"])
        rows.writerows(row for turn in turns for row in turn.times)


def main(arguments: list[str] | None = None) -> int:
    """
    Runs the rehearsal, and says if it passed.

    Args:
        arguments (list[str] | None): The options; None reads the command line.

    Returns:
        int: The exit code: 0, or 1 if something is wrong.

    Raises:
        Failed: As in `rehearse`, and if the folder of the results is not empty.
        RuntimeError: As in `rehearse`.
        psycopg.Error: As in `rehearse`.
    """
    parser = argparse.ArgumentParser(description=__doc__.partition("\n\n")[0])
    parser.add_argument("container", help="the PostgreSQL that rehearse.py left")
    parser.add_argument("--schema", default="rattle_1")
    parser.add_argument("--server", action="append", required=True, type=named, metavar="NAME=CMD")
    parser.add_argument("--out", type=Path, default=OUT)
    options = parser.parse_args(arguments)
    servers = dict(options.server)
    if len(servers) < len(options.server):
        parser.error("two servers have the same name")
    options.out.mkdir(parents=True, exist_ok=True)
    if any(options.out.iterdir()):
        raise Failed(f"{options.out} has results already, and nobody writes over them")
    wrong = rehearse(Place(options.container, options.schema), servers, options.out)
    for one in wrong[:SHOWN]:
        print(f"WRONG: {one[:LONGEST_LINE]}")
    print(f"{len(wrong)} wrong, and all of it is in {options.out}" if wrong else "ok: all is right")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
