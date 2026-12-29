"""Runs the consumer in Rattle with a real Kafka and a real PostgreSQL 19, and a bad network, and
checks its log, its code and what it leaves.

`compare_consumers.py` says that it saves what the others save, on a good day. This is about what
the proof leaves out: that a delivery with only the record that was already saved changes nothing,
which lines go to the log, that the wait of `trying again` is the one that really happens, and that
SIGTERM never takes the 10 seconds of `docker stop` (ADR 61).

Each group of cases has a PostgreSQL of its own, with the real migrations, and a topic of its own in
one Kafka. They all run at the same time, since they mostly wait for an event. Needs Docker, and
takes less than a minute. In `python/`:

    uv run python ../scripts/check_consumer.py ../rattle/bazel-bin/consumer/program/consume

With names of groups after the program, such as `known no_answer`, only those run.
"""

import contextlib
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from check_postgres import waits
from check_sql import Admin, Case, Record, named, raw, verdict, version
from check_try import EVENT, LOCKED, PORT, QUESTION, WAITS, Plan, held, proxy
from compare_consumers import Program, postgres, read_tables, saved, started
from real_kafka import Broker, broker, relay

type Group = Callable[[str, dict[str, str], Admin, Broker], Iterator[Case]]
TOPIC, KAFKA_PORT, FETCH = "TREMOR_TOPIC", "TREMOR_KAFKA_PORT", 1
# How long something may take to happen, and how long the program may take to leave: less than the
# 10 seconds of `docker stop`, also after a COMMIT with no answer, which has 8.
LIMIT_S, LEAVES_IN_S = 30.0, 10.0
# How far the wait that happens may be from the one of the log, which has whole seconds.
LATE_S = 0.5
START, END = "INFO started: topic {}, from {}", "INFO stopped: a signal asked for it"
AGAIN = r"WARNING trying again in (\d+) s: PostgreSQL connection: .+"
# Every row, with the transaction that wrote it: a row that is written again has another one.
ROWS = """
SELECT 'offset', xmin::text, consumer_offsets::text FROM consumer_offsets
UNION ALL SELECT 'event', xmin::text, event_id FROM earthquakes
UNION ALL SELECT 'version', xmin::text, event_id FROM earthquake_revisions
UNION ALL SELECT 'refused', xmin::text, record_offset::text FROM rejected_events ORDER BY 1, 2, 3
"""


# ---- Helpers of the cases


def until(is_there: Callable[[], object], limit_s: float | None = None) -> bool:
    """
    Waits until something happens.

    Args:
        is_there (Callable[[], object]): What says if it happened.
        limit_s (float | None): How long to wait, in seconds, or None for `LIMIT_S`.

    Returns:
        bool: True if it happened in time.
    """
    late = time.monotonic() + (LIMIT_S if limit_s is None else limit_s)
    while not is_there():
        if time.monotonic() > late:
            return False
        time.sleep(0.02)
    return True


def texts(program: Program) -> list[str]:
    """
    Lists the lines of the log so far.

    Args:
        program (Program): The program.

    Returns:
        list[str]: The lines, without the time, and without how long a part took.
    """
    return [re.sub(r", \d+ ms$", "", line.partition("Z ")[2].strip()) for line in program.lines]


def says(program: Program, text: str) -> bool:
    """
    Waits until the log has a line that starts like this.

    Args:
        program (Program): The program.
        text (str): How the line starts.

    Returns:
        bool: True if it came in time.
    """
    return until(lambda: any(line.startswith(text) for line in texts(program)))


def ends(program: Program) -> int | None:
    """
    Waits until the program leaves. Its log is whole then: the last line may come here after the
    program ended.

    Args:
        program (Program): The program.

    Returns:
        int | None: Its exit code, or None if it is still there.
    """
    with contextlib.suppress(subprocess.TimeoutExpired):
        code = program.process.wait(LIMIT_S)
        program.is_whole.wait(LIMIT_S)
        return code
    return None


def leave(program: Program) -> tuple[int | None, object]:
    """
    Sends SIGTERM, and waits for the end.

    Args:
        program (Program): The program.

    Returns:
        tuple[int | None, object]: The exit code, or None if it is still there. Then True if it left
            in time, or how long it took, in seconds.
    """
    start = time.monotonic()
    program.process.send_signal(signal.SIGTERM)
    code = ends(program)
    seconds = time.monotonic() - start
    return code, seconds < LEAVES_IN_S or seconds


def rows(admin: Admin) -> list[tuple[object, ...]]:
    """
    Reads every row that there is, and which transaction wrote it.

    Args:
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Returns:
        list[tuple[object, ...]]: The table, the transaction and what tells the row apart, of each
            one.
    """
    return admin.execute(ROWS).fetchall()


def wrong_rows(admin: Admin, records: Iterable[Record]) -> list[str]:
    """
    Compares the tables of the events with what some records leave, by the model.

    Args:
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        records (Iterable[Record]): The records.

    Returns:
        list[str]: The tables that are not the same.
    """
    wanted, found = saved(raw(records)), read_tables(admin)
    return [name for name in wanted if found[name] != wanted[name]]


def make(kafka: Broker, topic: str, records: Iterable[Record]) -> dict[str, str]:
    """
    Makes a topic with some records.

    Args:
        kafka (Broker): The broker.
        topic (str): The name of the topic.
        records (Iterable[Record]): The records.

    Returns:
        dict[str, str]: The variables for the topic and for the port of the broker.

    Raises:
        RuntimeError: As in `Broker.fill`.
        ConnectionError: As in `Broker.fill`.
    """
    kafka.topic(topic, **{"message.timestamp.after.max.ms": str(2**63 - 1)})
    kafka.fill(topic, raw(records))
    return {TOPIC: topic, KAFKA_PORT: str(kafka.port)}


# ---- The cases


def known(path: str, variables: dict[str, str], admin: Admin, kafka: Broker) -> Iterator[Case]:
    """
    Starts again after all is saved: the only record that comes is the one that is known. Then
    another one comes. The next program gets the known one and a new one together. The last program
    finds another record in the place of the last one.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        kafka (Broker): The broker.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `Broker.fill` and `make`.
        ConnectionError: As in `Broker.fill` and `make`.
        Failed: As in `started`.
    """
    records = [
        version(offset, name, 1) for offset, name in enumerate(("a", "b", "c", "d", "e", "f"))
    ]
    where = make(kafka, "known", records[:3])
    with started(path, variables | where) as program:
        yield "three records", says(program, "INFO batch saved: 3 records, next offset 3"), True
        yield "    how it left", leave(program), (0, True)
    before = rows(admin)
    connections = [Plan(), Plan()]
    with (
        relay(kafka.port) as between,
        proxy(variables[PORT], deque(connections)) as counted,
        started(path, variables | where | {KAFKA_PORT: str(between.port)} | counted) as program,
    ):
        # The second question comes only after the answer to the first one was handed over.
        again = until(lambda: len(between.asked(FETCH)) > 1)
        yield "only the record that is known: it goes on", again, True
        yield "    no row was written", rows(admin) == before, True
        kafka.fill("known", raw(records[3:4]))
        yield "    the next one", says(program, "INFO batch saved: "), True
        kafka.fill("known", raw(records[4:5]))
        yield "    and another", says(program, "INFO batch saved: 1 records, next offset 5"), True
        yield "    how it left", leave(program), (0, True)
    # A program that forgets the offset between two deliveries saves all the same: 0 rows change,
    # and it reads the offset again, but on another connection.
    met = [plan.met.is_set() for plan in connections]
    yield "    with no failure, one connection for all", met, [True, False]
    wanted = [
        START.format("known", "offset 3"),
        "INFO batch saved: 1 records, next offset 4",
        "INFO batch saved: 1 records, next offset 5",
        END,
    ]  # fmt: skip
    yield "    its log", texts(program), wanted
    yield "    the tables", wrong_rows(admin, records[:5]), []
    kafka.fill("known", raw(records[5:]))
    with started(path, variables | where) as program:
        saved = says(program, "INFO batch saved: 1 records, next offset 6")
        yield "the known one and a new one together", saved, True
        yield "    how it left", leave(program), (0, True)
    yield "    the tables", wrong_rows(admin, records), []
    admin.execute("UPDATE consumer_offsets SET last_record_key = 'other'")
    before = rows(admin)
    with started(path, variables | where) as program:
        code = ends(program)
    why = "is not the one that was saved: the topic was made again, or lost its end"
    wanted = [
        START.format("known", "offset 6"), f"ERROR stopped: the record at offset 5 {why}",
    ]  # fmt: skip
    yield "another record in its place", (code, texts(program)), (0, wanted)
    yield "    no row was written", rows(admin) == before, True


def unknown(path: str, variables: dict[str, str], admin: Admin, kafka: Broker) -> Iterator[Case]:
    """
    Meets a version that nobody knows in the first record of all, and then after a good one and a
    refused one.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        kafka (Broker): The broker.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `make`.
        ConnectionError: As in `make`.
        Failed: As in `started`.
    """
    good, other = version(0, "a", 1), version(1, "b", 1)
    assert good.value is not None
    strange = Record(0, good.time, good.key, b"\x09" + good.value[1:])
    refused = Record(1, other.time, None, other.value)
    for topic, records, lines in (
        ("first", [strange, good], []),
        (
            "third",
            [good, refused, strange],
            ["WARNING refused: offset 1, no key", "INFO batch saved: 2 records, next offset 2"],
        ),
    ):
        where = make(kafka, topic, records)
        with started(path, variables | where) as program:
            code = ends(program)
        place = len(records) - 1 if lines else 0
        end = f"ERROR stopped: offset {place}: version 9 is unknown"
        wanted = [START.format(topic, "the start"), *lines, end]
        yield f"an unknown version in the {topic} record", (code, texts(program)), (0, wanted)
        written = [name for name, *_ in rows(admin)]
        yield "    the rows", written, ["event", "offset", "refused", "version"] if lines else []


def no_answer(path: str, variables: dict[str, str], admin: Admin, kafka: Broker) -> Iterator[Case]:
    """
    Sends SIGTERM after a COMMIT with no answer: while the offset is read, and before that.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        kafka (Broker): The broker.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `make`.
        ConnectionError: As in `make`.
        Failed: As in `started`.
    """
    admin.execute(WAITS)
    for topic, reading in (("while-reading", True), ("before-reading", False)):
        where = make(kafka, topic, [version(0, "a", 1)])
        plan = Plan(commit="silent")
        with (
            proxy(variables[PORT], deque([plan])) as bad,
            held(admin, QUESTION),
            started(path, variables | where | bad) as program,
        ):
            about = "while the offset is read" if reading else "before that"
            arrived = plan.asked.wait(LIMIT_S)
            yield f"COMMIT with no answer, and SIGTERM {about}", arrived, True
            if reading:
                yield "    the question waits", waits(admin, LOCKED), True
            yield "    how it left", leave(program), (0, True)
        yield "    its log", texts(program), [START.format(topic, "the start"), END]


def between(path: str, variables: dict[str, str], admin: Admin, kafka: Broker) -> Iterator[Case]:
    """
    Sends SIGTERM while the first part of a large delivery is saved. That part ends, and there is no
    other one: it leaves with the rest for the next time.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        kafka (Broker): The broker.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `make`.
        ConnectionError: As in `make`.
        Failed: As in `started`.
    """
    admin.execute(WAITS)
    records = [version(offset, f"id{offset}", 1) for offset in range(1_500)]
    where = make(kafka, "between", records)
    with (
        ThreadPoolExecutor(1) as pool,
        held(admin, EVENT) as release,
        started(path, variables | where) as program,
    ):
        yield "SIGTERM in the first part, which waits", waits(admin, LOCKED), True
        leaving = pool.submit(leave, program)
        time.sleep(0.3)
        release()
        yield "    how it left", leaving.result(), (0, True)
    first = [
        START.format("between", "the start"),
        "INFO batch saved: 1000 records, next offset 1000",
    ]
    yield "    its log", texts(program), [*first, END]
    with started(path, variables | where) as program:
        yield "    the rest", says(program, "INFO batch saved: 500 records, next offset 1500"), True
        yield "    how it left", leave(program), (0, True)
    yield "    the tables", wrong_rows(admin, records), []


def waiting(path: str, variables: dict[str, str], admin: Admin, kafka: Broker) -> Iterator[Case]:
    """
    Loses the connection when the program starts, and then each COMMIT of a part. Each wait that the
    log says is the time until the next connection.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        kafka (Broker): The broker.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `make`.
        ConnectionError: As in `make`.
        Failed: As in `started`.
    """
    where = make(kafka, "waiting", [version(0, "a", 1)])
    at_start = [Plan(cut=0), Plan(cut=0)]
    # A COMMIT that is lost is tried again at once, on a new connection, and only then waits.
    parts = [Plan(commit="lost") for _ in range(5)]
    plans, met = [*at_start, *parts, Plan()], []

    def follow() -> None:
        """Keeps when each connection came."""
        for plan in plans:
            if plan.met.wait(LIMIT_S):
                met.append(time.time())

    follower = threading.Thread(target=follow)
    follower.start()
    with (
        proxy(variables[PORT], deque(plans)) as bad,
        started(path, variables | where | bad) as program,
    ):
        yield "a part that is lost, and then saved", says(program, "INFO batch saved: 1 "), True
        yield "    how it left", leave(program), (0, True)
    follower.join()
    waited = []
    for line in program.lines:
        moment, _, text = line.partition("Z ")
        if found := re.fullmatch(AGAIN, text.strip()):
            at = datetime.fromisoformat(f"{moment}+00:00").timestamp()
            later = min((one for one in met if one > at), default=0.0) - at
            waited.append((int(found[1]), abs(later - int(found[1])) < LATE_S or later))
    yield "    at the start, the waits grow", waited[:2], [(1, True), (2, True)]
    yield "    then they are of the client", waited[2:], [(1, True), (2, True)]
    kinds = [text.split(" ")[1] for text in texts(program)]
    wanted = ["trying", "trying", "started:", "trying", "trying", "batch", "stopped:"]
    yield "    its lines", kinds, wanted


def without_kafka(path: str, variables: dict[str, str], _: Admin, __: Broker) -> Iterator[Case]:
    """
    Meets a port where nobody is Kafka: it hangs up each time. The problem goes out only once.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `started`.
    """
    tries = 0
    with socket.create_server(("127.0.0.1", 0)) as listener:

        def hang_up() -> None:
            """Ends each connection when its first request came."""
            nonlocal tries
            with contextlib.suppress(OSError):
                while True:
                    with listener.accept()[0] as client:
                        client.recv(1 << 16)
                        tries += 1

        server = threading.Thread(target=hang_up)
        server.start()
        where = {TOPIC: "nothing", KAFKA_PORT: str(listener.getsockname()[1])}
        with started(path, variables | where) as program:
            yield "nobody is Kafka: it tries again", until(lambda: tries > 3), True
            yield "    how it left", leave(program), (0, True)
        listener.shutdown(socket.SHUT_RDWR)
        server.join()
    kinds = [" ".join(text.split(" ")[:2]) for text in texts(program)]
    yield "    its lines", kinds, ["INFO started:", "WARNING Kafka:", "INFO stopped:"]


def settings(path: str, variables: dict[str, str], _: Admin, __: Broker) -> Iterator[Case]:
    """
    Starts it with what stops it at once.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.

    Yields:
        Case: What each case is about, what it found and what it wanted.

    Raises:
        Failed: As in `started`.
    """
    for about, changed, why in (
        ("no password", {"POSTGRES_CONSUMER_PASSWORD": ""}, "POSTGRES_CONSUMER_PASSWORD is "),
        ("a wrong topic", {TOPIC: "a/b"}, "TREMOR_TOPIC is not a name of a topic"),
        ("a wrong password", {"POSTGRES_CONSUMER_PASSWORD": "no"}, "PostgreSQL 28P01: "),
    ):
        with started(path, variables | changed) as program:
            code = ends(program)
        lines = [text.startswith(f"ERROR stopped: {why}") for text in texts(program)]
        yield about, (code, lines), (0, [True])
    with started(shlex.join(["sh", "-c", f"exec {path} 2>&-"]), variables) as program:
        yield "nowhere to write the log", ends(program), 1


GROUPS: list[Group] = [known, unknown, no_answer, between, waiting, without_kafka, settings]


def group(cases: Group, path: str, kafka: Broker) -> list[Case]:
    """
    Runs some cases, in a PostgreSQL of their own.

    Args:
        cases (Group): What runs them.
        path (str): The path of the program.
        kafka (Broker): The broker.

    Returns:
        list[Case]: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in the cases and `postgres`.
        psycopg.OperationalError: As in `postgres`.
        Failed: As in the cases.
        ConnectionError: As in the cases.
    """
    with postgres(cases.__name__.replace("_", "-")) as (variables, admin):
        return list(cases(path, variables, admin, kafka))


def main() -> int:
    """
    Runs the groups with the names that the command has, or all of them, and shows each case.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.

    Raises:
        SystemExit: As in `named`.
        KafkaException: As in `broker`.
        RuntimeError: As in `broker` and `group`.
        Failed: As in `group`.
        ConnectionError: As in `group`.
        psycopg.OperationalError: As in `group`.
    """
    path, chosen = sys.argv[1], named(GROUPS, sys.argv[2:])
    with broker("consumer") as kafka, ThreadPoolExecutor(len(chosen)) as pool:
        done = list(pool.map(lambda one: group(one, path, kafka), chosen))
    return verdict([case for cases in done for case in cases])


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
