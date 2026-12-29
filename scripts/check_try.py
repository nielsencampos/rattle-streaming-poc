"""Tries to save parts of the topic in a real PostgreSQL 19, with the proved functions and a bad
network, and checks what they say and what stays in the tables.

The proof says which calls a try makes and what its end means. This says that PostgreSQL and Linux
answer as the specification supposes. A proxy stays between the program and PostgreSQL: it loses a
COMMIT, or its answer, cuts the answers after some bytes, or lets them come late. Locks make
PostgreSQL wait. What `settle` gets has to be the offset that is there (ADR 42 and 47), a whole try
has 8 seconds (ADR 59), and SIGTERM stops the reading of the offset, but not a transaction (ADR 35).

Each group of cases has a PostgreSQL of its own, with the real migrations. Those that measure time
run after the others, and only with each other, since they mostly wait. Needs Docker, and takes
about a minute. In `python/`:

    uv run python ../scripts/check_try.py ../rattle/bazel-bin/consumer/keeper/keeper

With names of groups after the program, such as `limits signals`, only those run.
"""

import contextlib
import itertools
import os
import re
import select
import signal
import socket
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import psycopg

from check_postgres import waits
from check_sql import (
    TOPIC,
    Admin,
    Case,
    Group,
    Keeper,
    Record,
    differences,
    group,
    keeper,
    moved,
    named,
    raw,
    verdict,
    version,
)
from compare_consumers import read_tables, saved
from real_kafka import free_ports

PORT = "TREMOR_POSTGRES_PORT"
# How long a whole try may take, in seconds, and how much later it may end: the login that nothing
# stops in the middle, and the program itself. After that comes only the second of the goodbye.
TRY_S, LATE_S = 8.0, 1.0
# How soon it has to leave what it was doing after SIGTERM.
SOON_S = 1.0
# One run for each cut, which is this many bytes after the one before.
STEP = 11
BROKE = r"unsure: (closed|lost 104|lost 32)"
GONE = "select not exists(select from pg_stat_activity where application_name = 'tremor_consumer')"

# The owner of the tables sees these of any user.
LOCKED = "select exists(select from pg_locks where not granted)"
BOTH_WAIT = "select count(*) = 2 from pg_locks where not granted"
# Where PostgreSQL waits, each for a lock with this number: the question of the offset, if there is
# a row, the command of an event, and COMMIT, since a deferred trigger runs in it. A lock of the
# whole table would already stop the opening, which prepares the commands.
QUESTION, EVENT, COMMIT = 1, 2, 3
WAITS = """
CREATE FUNCTION wait_for(place integer) RETURNS boolean LANGUAGE plpgsql AS $$ BEGIN
PERFORM pg_advisory_lock_shared(place); PERFORM pg_advisory_unlock_shared(place); RETURN true;
END $$;
CREATE FUNCTION wait_first() RETURNS trigger LANGUAGE plpgsql AS
$$ BEGIN PERFORM wait_for(TG_ARGV[0]::integer); RETURN NEW; END $$;
ALTER TABLE consumer_offsets ENABLE ROW LEVEL SECURITY;
CREATE POLICY question ON consumer_offsets USING (wait_for(1)) WITH CHECK (true);
CREATE TRIGGER event BEFORE INSERT ON earthquakes
FOR EACH ROW EXECUTE FUNCTION wait_first(2);
CREATE CONSTRAINT TRIGGER commits AFTER INSERT OR UPDATE ON consumer_offsets
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION wait_first(3);
"""


# ---- The bad network


@dataclass
class Plan:
    """What happens to one connection."""

    commit: str = ""  # lost: it does not arrive. cut: its answer does not. silent: no answer.
    cut: int = sys.maxsize  # after so many bytes of PostgreSQL, the connection ends
    late: float = 0  # seconds before the first answer
    sent: int = 0  # how many bytes of PostgreSQL went on
    asked: threading.Event = field(default_factory=threading.Event)  # COMMIT came
    met: threading.Event = field(default_factory=threading.Event)  # the program connected


def at_commit(client: socket.socket, server: socket.socket, data: bytes, how: str) -> bool:
    """
    Does with a COMMIT what the plan says.

    Args:
        client (socket.socket): The connection of the program.
        server (socket.socket): The connection to PostgreSQL.
        data (bytes): The bytes with the COMMIT.
        how (str): What happens to it: `lost`, `cut` or `silent`, as in `Plan`.

    Returns:
        bool: False in all of them: the connection does not go on.
    """
    if how == "lost":
        return False
    server.sendall(data)
    if how == "silent":
        # Nothing more comes, until the client leaves.
        client.recv(1)
        return False
    answer = b""
    while not answer.endswith(b"Z\0\0\0\5I") and (more := server.recv(65_536)):
        answer += more
    return False


def carry(client: socket.socket, server: socket.socket, plan: Plan, ended: threading.Event) -> None:
    """
    Carries the bytes between both, until the plan or one of them ends it.

    Args:
        client (socket.socket): The connection of the program.
        server (socket.socket): The connection to PostgreSQL.
        plan (Plan): What happens to the connection. It counts the bytes of PostgreSQL, and says
            when COMMIT came.
        ended (threading.Event): What ends the wait before the first answer.
    """
    ended.wait(plan.late)
    while True:
        for ready in select.select([client, server], [], [])[0]:
            data = ready.recv(65_536)
            if not data:
                return
            if ready is client:
                if plan.commit and b"COMMIT" in data:
                    plan.asked.set()
                    if not at_commit(client, server, data, plan.commit):
                        return
                    continue
                server.sendall(data)
                continue
            data = data[: plan.cut - plan.sent]
            client.sendall(data)
            plan.sent += len(data)
            if plan.sent == plan.cut:
                return


@contextlib.contextmanager
def proxy(port: str, plans: deque[Plan]) -> Iterator[dict[str, str]]:
    """
    Opens a proxy, where each connection takes the next plan. A connection that finds no plan goes
    well.

    Args:
        port (str): Where PostgreSQL is.
        plans (deque[Plan]): What happens to each connection, in order. More may come later.

    Yields:
        dict[str, str]: The variable with the port of the proxy.
    """
    ended, threads = threading.Event(), []
    with socket.create_server(("127.0.0.1", 0), backlog=16) as listener:

        def talk(client: socket.socket, plan: Plan) -> None:
            """
            Serves one connection.

            Args:
                client (socket.socket): The connection.
                plan (Plan): What happens to it.
            """
            plan.met.set()
            with (
                client,
                contextlib.suppress(OSError),
                socket.create_connection(("127.0.0.1", int(port))) as server,
            ):
                carry(client, server, plan, ended)

        def serve() -> None:
            """Takes one connection after the other. Those that have no plan go well."""
            while True:
                try:
                    client, _ = listener.accept()
                except OSError:
                    return
                plan = plans.popleft() if plans else Plan()
                threads.append(threading.Thread(target=talk, args=(client, plan)))
                threads[-1].start()

        threads.append(threading.Thread(target=serve))
        threads[0].start()
        try:
            yield {PORT: str(listener.getsockname()[1])}
        finally:
            ended.set()
            listener.shutdown(socket.SHUT_RDWR)
            for thread in threads:
                thread.join()


# ---- Helpers of the cases


def timed(program: Keeper, before: int | None, records: Iterable[Record]) -> tuple[str, float]:
    """
    Tries a part once.

    Args:
        program (Keeper): The program.
        before (int | None): The offset that the database should have, or None if it should have
            none.
        records (Iterable[Record]): The records of the part.

    Returns:
        tuple[str, float]: What the program said, and how long it took, in seconds.
    """
    start = time.monotonic()
    said = program.keep(before, records)
    return said, time.monotonic() - start


def whole(seconds: float) -> object:
    """
    Checks that a try took all of its time and no more.

    Args:
        seconds (float): How long it took.

    Returns:
        object: True, or how long it took if it is not so.
    """
    return True if TRY_S - 0.01 <= seconds <= TRY_S + LATE_S else seconds


def soon(seconds: float) -> object:
    """
    Checks that something took almost no time.

    Args:
        seconds (float): How long it took.

    Returns:
        object: True, or how long it took if it is not so.
    """
    return True if seconds < SOON_S else seconds


@contextlib.contextmanager
def held(admin: Admin, place: int) -> Iterator[Callable[[], object]]:
    """
    Makes PostgreSQL wait at a place, until the end or until it is let go.

    Args:
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        place (int): The number of the lock that is asked for there.

    Yields:
        Callable[[], object]: What lets it go on before the end.
    """
    with psycopg.connect(admin.info.dsn, password=admin.info.password, autocommit=True) as other:
        other.execute("SELECT pg_advisory_lock(%s)", [place])
        yield lambda: other.execute("SELECT pg_advisory_unlock_all()")


def events(admin: Admin, records: Iterable[Record]) -> list[str]:
    """
    Compares the events and the versions with what some records leave, by the model.

    Args:
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.
        records (Iterable[Record]): The records.

    Returns:
        list[str]: The table and the key of each row that is not the same.
    """
    wanted = saved(raw(one for one in records if one.value is not None))
    found = read_tables(admin)
    return differences({name: found[name] for name in wanted}, wanted)


def stop(program: Keeper) -> None:
    """
    Sends SIGTERM.

    Args:
        program (Keeper): The program.
    """
    program.process.send_signal(signal.SIGTERM)


def matches(pattern: str, said: str) -> object:
    """
    Checks what a program said.

    Args:
        pattern (str): What it has to be, as a regular expression.
        said (str): What the program said.

    Returns:
        object: True, or the words if they are others.
    """
    return True if re.fullmatch(pattern, said) else said


REFUSED = Record(1, None, None, None)


# ---- What the offset says


def places(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Starts from each row that the table may have.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    last = version(4, "two", 2)
    with keeper(path, variables, admin) as program:
        # Neither of these is the place of the consumer.
        admin.execute(
            "INSERT INTO consumer_offsets (topic, partition_id, next_offset, last_record_offset)"
            " VALUES ('another', 0, 70, 69), (%s, 1, 80, 79)",
            [TOPIC],
        )
        yield "no row of this topic and partition", program.begin(), "started: nothing"
        yield "the first part", program.keep(None, [version(0, "one", 1), REFUSED]), "saved"
        wanted = "started: next 2, last 1, time missing, key missing"
        yield "    a record with nothing", program.begin(), wanted
        yield "    the next part", program.keep(2, [last]), "saved"
        wanted = f"started: next 5, last 4, time {last.time}, key bytes 116 119 111"
        yield "    a record with a time and a key", program.begin(), wanted
        # The table refuses such a row (ADR 60). Without its rule, only here, the program has to.
        admin.execute("ALTER TABLE consumer_offsets DROP CONSTRAINT consumer_offsets_follow")
        admin.execute("UPDATE consumer_offsets SET next_offset = 9")
        yield "two offsets that do not follow", program.begin(), "not started: unexpected"
        said = program.keep(9, [version(9, "three", 3)])
        yield "    and a part after it", said, "stopped: unexpected"
        admin.execute("ALTER TABLE consumer_offsets ALTER next_offset TYPE integer")
        yield "a number of 4 bytes", program.begin(), "not started: unexpected"
        yield "the connections that are left", waits(admin, GONE), True


def offsets(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Goes to each line of the table of ADR 42, and to the one of ADR 47.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    first, second = [version(0, "one", 1), REFUSED], [version(2, "two", 2)]
    refused = [Record(2, None, None, None)]
    plans = deque([Plan(commit="cut"), Plan(commit="lost")])
    with proxy(variables[PORT], plans) as bad, keeper(path, variables | bad, admin) as program:
        said = program.keep(None, first)
        yield "the answer to COMMIT is lost", matches(BROKE, said), True
        before = read_tables(admin)
        yield "    the offset says that it is saved", program.keep(None, first), "saved"
        yield "    and nothing was done twice", differences(read_tables(admin), before), []
        said = program.keep(2, second)
        yield "COMMIT is lost", matches(BROKE, said), True
        yield "    the offset says that it is not", moved(admin), (2, 1, None, None)
        yield "    and it is saved now", program.keep(2, second), "saved"
        yield "    the tables", events(admin, first + second), []
    whole_part = [version(10, "one", 1), version(11, "two", 2)]
    with keeper(path, variables, admin) as program:
        admin.execute(
            "INSERT INTO consumer_offsets (topic, partition_id, next_offset, last_record_offset)"
            " VALUES (%s, 0, 10, 9)",
            [TOPIC],
        )
        before = read_tables(admin)
        said = program.keep(None, whole_part)
        yield "the offset is the one of the first record", said, "inside: 0 saved, next 10"
        yield "    and nothing is saved yet", differences(read_tables(admin), before), []
        yield "    all the part goes on from there", program.keep(10, whole_part), "saved"
        yield "    the tables", events(admin, whole_part), []
    for about, change, wanted in (
        ("somebody moves the offset", "UPDATE consumer_offsets SET next_offset = 50,"
         " last_record_offset = 49", "moved: 50"),
        ("somebody takes the row away", "DELETE FROM consumer_offsets", "moved: missing"),
    ):  # fmt: skip
        with keeper(path, variables, admin) as program:
            program.keep(None, first)
            admin.execute(change.encode())
            before = read_tables(admin)
            yield about, program.keep(2, second), "unsure: command 3 changed 0 rows"
            yield "    what the offset says", program.keep(2, second), wanted
            yield "    what it left", differences(read_tables(admin), before), []
            yield "    the connections that are left", waits(admin, GONE), True
    # The third connection ends before its first byte.
    plans = deque([Plan(), Plan(cut=0)])
    with proxy(variables[PORT], plans) as bad, keeper(path, variables | bad, admin) as program:
        program.keep(None, first)
        admin.execute(
            "INSERT INTO rejected_events (topic, partition_id, record_offset, reason, payload)"
            " VALUES (%s, 0, 2, 'another log', '')",
            [TOPIC],
        )
        before = read_tables(admin)
        yield (
            "a refusal of another log",
            program.keep(2, refused),
            ("unsure: command 0 changed 0 rows"),
        )
        said = program.keep(2, refused)
        yield (
            "    with no answer to the next question",
            matches("again: (closed|lost 104)", said),
            True,
        )
        yield "    what the offset says", program.keep(2, refused), "another log"
        yield "    what it left", differences(read_tables(admin), before), []
        yield "    the connections that are left", waits(admin, GONE), True


def errors(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Meets the errors that pass and those that do not, with and without a connection.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    part = [version(0, "one", 1)]
    nobody = {PORT: str(free_ports(1)[0])}
    with keeper(path, variables | nobody, admin) as program:
        yield "nobody listens", program.keep(None, part), "again: lost 111"
        yield "    at the start", program.begin(), "not started: lost 111"
    wrong = {"POSTGRES_CONSUMER_PASSWORD": "made up"}
    with keeper(path, variables | wrong, admin) as program:
        yield "a wrong password", program.keep(None, part), "stopped: FATAL 28P01"
    with keeper(path, variables, admin) as program:
        program.keep(None, part)
        admin.execute("REVOKE UPDATE ON consumer_offsets FROM tremor_consumer")
        said = program.keep(1, [version(1, "two", 2)])
        yield "something that the user may not do", said, "stopped: ERROR 42501"
        admin.execute("GRANT UPDATE ON consumer_offsets TO tremor_consumer")
    with keeper(path, variables, admin) as program:
        program.keep(None, part)
        # Only a superuser, or the same user, may end the connection of another one.
        ends = variables | {"user": "tremor_consumer"}
        with psycopg.connect(
            host="127.0.0.1",
            port=ends[PORT],
            dbname="tremor",
            user=ends["user"],
            password=ends["POSTGRES_CONSUMER_PASSWORD"],
            application_name="other",
        ) as other:
            other.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                " WHERE application_name = 'tremor_consumer'"
            )
        yield "the connection was ended", waits(admin, GONE), True
        said = program.keep(1, [version(1, "two", 2)])
        yield "    the next part", matches("again: (FATAL 57P01|closed|lost .*)", said), True
        yield "    and again", program.keep(1, [version(1, "two", 2)]), "saved"


# ---- The connection cut at each place


def cuts(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Loses a COMMIT or its answer, and then cuts the next connection after some bytes of its answers.
    Whatever the byte, a part is only called saved if it is, and is there once at the end.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    measured = Plan()
    with (
        proxy(variables[PORT], deque([measured])) as good,
        keeper(path, variables | good, admin) as program,
    ):
        program.keep(None, [version(0, "one", 1)])
        program.leave()
    places = range(0, measured.sent, STEP)
    ways = itertools.cycle(("lost", "cut"))
    plans: deque[Plan] = deque()
    records: list[Record] = []
    wrong: list[object] = []
    ends: set[str] = set()
    with proxy(variables[PORT], plans) as bad, keeper(path, variables | bad, admin) as program:
        for number, cut in enumerate(places):
            before = number or None
            records.append(version(number, f"event{number}", number))
            plans.extend((Plan(commit=next(ways)), Plan(cut=cut)))
            said = [program.begin()]
            while said[-1] != "saved" and len(said) < 9:
                said.append(program.keep(before, records[-1:]))
                found = moved(admin)
                offset = found[0] if isinstance(found, tuple) else None
                if offset not in (before, number + 1) or (said[-1] == "saved") > (
                    offset == number + 1
                ):
                    wrong.append((cut, said[-1], offset))
            ends.update(one.split(":")[0] for one in said[1:-1])
            if len(said) < 3 or said[-1] != "saved":
                wrong.append((cut, *said))
        yield f"{len(places)} cuts, which are wrong", wrong, []
        yield "    how the tries before that ended", ends, {"again", "unsure"}
        yield "    the tables", events(admin, records), []


# ---- The time


def waiting(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Makes the first COMMIT wait past its time. The next part has one record more, as after a
    restart, and that COMMIT ends in the meantime.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    admin.execute(WAITS)
    more = version(2, "two", 2)
    part = [version(0, "one", 1), REFUSED]
    with (
        keeper(path, variables, admin) as program,
        ThreadPoolExecutor(1) as pool,
        held(admin, COMMIT) as release,
    ):
        said, seconds = timed(program, None, part)
        yield "COMMIT waits", (said, whole(seconds)), ("unsure: timed out", True)
        yield "    the offset meanwhile", moved(admin), None
        again = pool.submit(program.keep, None, [*part, more])
        yield "    the next try waits for it", waits(admin, BOTH_WAIT), True
        release()
        said = again.result()
        # The refusal is there, but the offset moved with it: this is not another log.
        yield "    it ends in the middle of the part", said, "unsure: command 3 changed 0 rows"
        said = program.keep(None, [*part, more])
        yield "    what the offset says", said, "inside: 2 saved, next 2"
        yield "    the rest", program.keep(2, [more]), "saved"
        yield "    the tables", events(admin, [*part, more]), []


def limits(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Makes each step of a try slow: the login, the question and the commands have one limit.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    admin.execute(WAITS)
    first, part = [version(0, "one", 1)], [version(1, "two", 2)]
    late = TRY_S * 0.4
    plans = deque([Plan(), Plan(late=late)])
    with (
        proxy(variables[PORT], plans) as slow,
        keeper(path, variables | slow, admin) as program,
    ):
        yield "the first part", program.keep(None, first), "saved"
        with held(admin, EVENT):
            said, seconds = timed(program, 1, part)
            yield (
                "the connection that was there",
                (said, whole(seconds)),
                (
                    "again: timed out",
                    True,
                ),
            )
            with held(admin, QUESTION) as release:
                timer = threading.Timer(late * 2, release)
                timer.start()
                said, seconds = timed(program, 1, part)
                timer.join()
        yield (
            "login, question and commands, all slow",
            (said, whole(seconds)),
            (
                "again: timed out",
                True,
            ),
        )
        yield "    and with nothing slow", program.keep(1, part), "saved"
        yield "    the tables", events(admin, first + part), []


# ---- SIGTERM


def signals(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Sends SIGTERM in the login and in a transaction.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    admin.execute(WAITS)
    part = [version(0, "one", 1)]
    plan = Plan(late=3600)
    with (
        ThreadPoolExecutor(1) as pool,
        proxy(variables[PORT], deque([plan])) as bad,
        keeper(path, variables | bad, admin) as program,
    ):
        trying = pool.submit(program.keep, None, part)
        plan.met.wait()
        start = time.monotonic()
        stop(program)
        said = trying.result()
        yield (
            "SIGTERM in the login",
            (said, soon(time.monotonic() - start)),
            ("again: signal", True),
        )
    with (
        ThreadPoolExecutor(1) as pool,
        keeper(path, variables, admin) as program,
        held(admin, EVENT) as release,
    ):
        trying = pool.submit(program.keep, None, part)
        yield "SIGTERM in a transaction, which waits", waits(admin, LOCKED), True
        stop(program)
        time.sleep(0.3)
        yield "    it goes on", trying.done(), False
        release()
        yield "    and ends", trying.result(), "saved"
        yield "    the offset", moved(admin), (1, 0, part[0].time, part[0].key)
        yield "    how it left", program.leave(), 0


def no_answer(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Sends SIGTERM after a COMMIT with no answer: while the offset is read, and before that. In the
    worst case it has to leave in less than the 10 seconds of `docker stop`.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): The settings of the consumer.
        admin (Admin): The connection to PostgreSQL, as the owner of the tables.

    Yields:
        Case: What each case is about, what it found and what it wanted.
    """
    admin.execute(WAITS)
    first, part = [version(0, "one", 1)], [version(1, "two", 2)]
    for about, reading in (("while the offset is read", True), ("before that", False)):
        plan = Plan(commit="silent")
        with (
            ThreadPoolExecutor(1) as pool,
            proxy(variables[PORT], deque([Plan(), plan])) as bad,
            keeper(path, variables | bad, admin) as program,
        ):
            program.keep(None, first)
            program.begin()
            trying = pool.submit(timed, program, 1, part)
            plan.asked.wait()
            start = time.monotonic()
            if not reading:
                stop(program)
            said, seconds = trying.result()
            yield (
                f"COMMIT with no answer, and SIGTERM {about}",
                (said, whole(seconds)),
                (
                    "unsure: timed out",
                    True,
                ),
            )
            with held(admin, QUESTION):
                trying = pool.submit(timed, program, 1, part)
                if reading:
                    yield "    the question waits", waits(admin, LOCKED), True
                    start = time.monotonic()
                    stop(program)
                said, _ = trying.result()
                yield "    the reading of the offset", said, "again: signal"
                yield "    how it left", program.leave(), 0
                left = time.monotonic() - start
            limit = SOON_S if reading else TRY_S + LATE_S
            yield f"    in less than {limit} s after SIGTERM", left < limit or left, True


def main() -> int:
    """
    Runs the groups with the names that the command has, or all of them, and shows each case.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.

    Raises:
        SystemExit: As in `named`.
        RuntimeError: As in `group`.
        psycopg.OperationalError: As in `group`.
    """
    path = os.path.abspath(sys.argv[1])
    quick: list[Group] = [places, offsets, errors, cuts]
    slow: list[Group] = [waiting, limits, signals, no_answer]
    chosen, results = named(quick + slow, sys.argv[2:]), []
    for groups in (quick, slow):
        together = [one for one in groups if one in chosen]
        if not together:
            continue
        with ThreadPoolExecutor(len(together)) as pool:
            for cases in pool.map(lambda one: group(one, path), together):
                results += cases
    return verdict(results)


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
