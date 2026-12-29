"""Runs the proved PostgreSQL client against a real PostgreSQL 19 of its own, and checks what stays.

What PostgreSQL does is not proved: that a connection that closes undoes a transaction with no
COMMIT, that "not known" may be saved later, that a SELECT may write, through a function, and what a
session gets when another one has the same key. This sees each of them happen, for the version that
the project pins, and compares the last one with psycopg. It also asks the
session whether `enable_seqscan` is off, when the client asked for it. The server asks for a
password with SCRAM, and the first part tries good and wrong ones, and servers that do not sign. The
passwords are made up. The container goes away at the end. Needs Docker, and takes a few seconds.
"""

import contextlib
import os
import re
import select
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import LiteralString

import psycopg
from psycopg.sql import SQL, Identifier, Literal

from capture_postgres import container, port_of
from capture_session import TABLES, message
from check_save import requests

type Admin = psycopg.Connection
type Program = Callable[..., str]
WAIT_S = 20
PASSWORD = "made-up-for-these-tests"
WRONG = "not-the-one-of-anybody"
PRINTABLE = "".join(map(chr, range(32, 127)))
# Who enters in another way: with no question, and with the password in clear text.
RULES = ("host all trusted all trust", "host all in_clear all password")
SALTS = 40


def environment(
    user: str = "postgres", password: str | None = PASSWORD, *, asks_index: bool = False
) -> dict[str, str]:
    """
    Lists the variables of the program: the password never goes in the arguments.

    Args:
        user (str): Who enters.
        password (str | None): The password, or None to give none.
        asks_index (bool): Whether the client asks PostgreSQL not to read whole tables.

    Returns:
        dict[str, str]: The variables of this program, without the old ones of the client, and with
            these.
    """
    mine = {"SAVER_USER": user} | ({} if password is None else {"SAVER_PASSWORD": password})
    mine |= {"SAVER_BY_INDEX": "1"} if asks_index else {}
    return {name: text for name, text in os.environ.items() if "SAVER_" not in name} | mine


def program(
    path: str,
    port: int,
    user: str = "postgres",
    password: str | None = PASSWORD,
    *,
    asks_index: bool = False,
) -> Program:
    """
    Makes a function that runs the program.

    Args:
        path (str): The path of the program.
        port (int): Where PostgreSQL is.
        user (str): Who enters.
        password (str | None): The password, or None to give none.
        asks_index (bool): Whether the client asks PostgreSQL not to read whole tables.

    Returns:
        Program: The function, which gives what the program said.
    """
    variables = environment(user, password, asks_index=asks_index)

    def run(first: int, count: int, *more: str, times: int = 1, save_ms: int = 5000) -> str:
        """
        Runs the program once.

        Args:
            first (int): The offset where the batch starts.
            count (int): How many events it has.
            *more (str): The SQL to use in place of the usual one: the event, the question and the
                offset, in this order. An empty text leaves the usual one. Then the names of the
                questions to ask, with a space between two, and the name of one more to prepare.
            times (int): How many times it connects, one after the other.
            save_ms (int): The time to save, in milliseconds.

        Returns:
            str: What it said, without its last words if it left no descriptor open. If it said the
                password, only that it did.
        """
        numbers = map(str, (port, 5000, save_ms, first, count, times))
        done = subprocess.run(
            [path, *numbers, *more], capture_output=True, text=True, timeout=60, env=variables
        )
        if password is not None and password in done.stdout + done.stderr:
            return "it said the password"
        said, same = done.stderr.rsplit("; ", 1)
        return said if same == "same descriptors: true" else done.stderr

    return run


def one(admin: Admin, question: LiteralString, *values: object) -> object:
    """
    Asks for one value.

    Args:
        admin (Admin): The connection to PostgreSQL.
        question (LiteralString): The SQL.
        *values (object): What goes in its places.

    Returns:
        object: The first value of the first row, or None if there is no row.
    """
    found = admin.execute(question, values).fetchone()
    return found[0] if found else None


def state(admin: Admin) -> tuple[object, object]:
    """
    Reads what is in the two tables.

    Args:
        admin (Admin): The connection to PostgreSQL.

    Returns:
        tuple[object, object]: How many events there are, and the offset.
    """
    return one(admin, "select count(*) from event"), one(admin, "select next from progress")


def waits(admin: Admin, question: LiteralString) -> bool:
    """
    Waits until the answer to a question is yes.

    Args:
        admin (Admin): The connection to PostgreSQL.
        question (LiteralString): The SQL, which gives one value.

    Returns:
        bool: True if it was yes in `WAIT_S`.
    """
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if one(admin, question):
            return True
        time.sleep(0.05)
    return False


def logs(name: str) -> str:
    """
    Reads all that PostgreSQL wrote until now.

    Args:
        name (str): The name of the container.

    Returns:
        str: Its log.
    """
    done = subprocess.run(["docker", "logs", name], check=True, capture_output=True, text=True)
    return done.stdout + done.stderr


@contextlib.contextmanager
def listening(port: int, heard: bytearray) -> Iterator[int]:
    """
    Opens a proxy that carries one connection, and keeps what the client sends.

    Args:
        port (int): Where PostgreSQL is.
        heard (bytearray): Where the bytes of the client go.

    Yields:
        int: The port of the proxy.
    """
    with socket.create_server(("127.0.0.1", 0)) as listener:

        def carry() -> None:
            """Carries the bytes between both, until one of them leaves."""
            try:
                client, _ = listener.accept()
            except OSError:
                return
            # A client that leaves with something still to read gives an error, and not an end.
            with (
                client,
                socket.create_connection(("127.0.0.1", port)) as server,
                contextlib.suppress(ConnectionError),
            ):
                while True:
                    for ready in select.select([client, server], [], [])[0]:
                        if not (data := ready.recv(65_536)):
                            return
                        if ready is client:
                            heard.extend(data)
                        (server if ready is client else client).sendall(data)

        thread = threading.Thread(target=carry)
        thread.start()
        try:
            yield listener.getsockname()[1]
        finally:
            # The program has ended. If it never connected, this ends the wait for it.
            listener.shutdown(socket.SHUT_RDWR)
            thread.join()


def create(admin: Admin, user: str, password: str, iterations: int = 4096) -> None:
    """
    Creates a user that may do what the program does.

    Args:
        admin (Admin): The connection to PostgreSQL.
        user (str): The name of the user.
        password (str): The password.
        iterations (int): How many iterations SCRAM uses with it.
    """
    admin.execute(SQL("set scram_iterations = {}").format(Literal(iterations)))
    made = SQL("create role {} login password {} in role savers")
    admin.execute(made.format(Identifier(user), Literal(password)))


def right_entries(admin: Admin, path: str, port: int) -> Iterator[tuple[str, object, object]]:
    """
    Enters with many salts, with every printable byte, and with the two limits of ADR 37.

    Args:
        admin (Admin): The connection to PostgreSQL.
        path (str): The path of the program.
        port (int): Where PostgreSQL is.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    admin.execute("create role savers")
    admin.execute("grant select, insert, update on event, progress to savers")
    users = [f"salt_{number}" for number in range(SALTS)]
    for user in users:
        create(admin, user, PASSWORD)
    said = {user: program(path, port, user)(0, 0) for user in users}
    yield f"{SALTS} users, each with its salt", set(said.values()), {"offset 0"}
    create(admin, "every_byte", PRINTABLE)
    enters = program(path, port, "every_byte", PRINTABLE)
    yield "a password with the 95 printable bytes", enters(0, 0), "offset 0"
    for iterations, wanted in (
        (4096, "offset 0"),
        (100_000, "offset 0"),
        (4095, "not open: exchange: 4095 iterations"),
        (100_001, "not open: exchange: 100001 iterations"),
    ):
        create(admin, f"with_{iterations}", PASSWORD, iterations)
        enters = program(path, port, f"with_{iterations}")
        yield f"{iterations} iterations", enters(0, 0), wanted


def refused_entries(
    admin: Admin, path: str, port: int, name: str
) -> Iterator[tuple[str, object, object]]:
    """
    Tries wrong ones, each only once by the log of PostgreSQL, and nothing changes.

    Args:
        admin (Admin): The connection to PostgreSQL.
        path (str): The path of the program.
        port (int): Where PostgreSQL is.
        name (str): The name of the container.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.

    Raises:
        TimeoutError: As in `waits_for_log`.
    """
    admin.execute("alter system set log_connections = 'on'")
    admin.execute("select pg_reload_conf()")
    enters = program(path, port)
    waits_for_log(name, "connection authorized: user=postgres", lambda: enters(0, 0))
    refusal = "not open: FATAL 28P01"
    for about, user, password, wanted in (
        ("a wrong password", "postgres", WRONG, refusal),
        ("a user that is not there", "nobody_here", PASSWORD, refusal),
        ("no password", "postgres", None, "not open: password 10"),
    ):
        before = logs(name).count("connection received")
        yield about, program(path, port, user, password)(0, 3), wanted
        # One more connection, which is ours. Each has a process of its own, so the line of a
        # second try could come a little after this one.
        waits_for_log(name, "connection received", lambda: enters(0, 0), before + 2)
        time.sleep(0.2)
        yield "    how many times it connected", logs(name).count("connection received"), before + 2
    failed = 'password authentication failed for user "postgres"'
    yield "    the tries that PostgreSQL counted", logs(name).count(f"FATAL:  {failed}"), 1
    yield "what stayed after them", state(admin), (0, 0)
    admin.execute("alter system reset log_connections")
    admin.execute("select pg_reload_conf()")


def waits_for_log(name: str, words: str, act: Callable[[], object], count: int = 1) -> None:
    """
    Does something once, and waits until PostgreSQL wrote some words so many times.

    Args:
        name (str): The name of the container.
        words (str): The words.
        act (Callable[[], object]): What to do.
        count (int): How many times they have to be in the log.

    Raises:
        TimeoutError: If they are not there in `WAIT_S`.
    """
    deadline = time.monotonic() + WAIT_S
    act()
    while logs(name).count(words) < count:
        if time.monotonic() > deadline:
            raise TimeoutError(f"no {words!r} in the log")
        time.sleep(0.05)


def unsigned(admin: Admin, path: str, port: int) -> Iterator[tuple[str, object, object]]:
    """
    Meets servers that do not sign: the client says nothing but who it is.

    Args:
        admin (Admin): The connection to PostgreSQL.
        path (str): The path of the program.
        port (int): Where PostgreSQL is.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    for user, about, wanted in (
        ("trusted", "a server that asks for nothing", "not open: unproven"),
        ("in_clear", "a server that asks for clear text", "not open: password 3"),
    ):
        create(admin, user, PASSWORD)
        heard = bytearray()
        with listening(port, heard) as proxy:
            yield about, program(path, proxy, user)(0, 3), wanted
        body = requests(0, 0)[0][4:].replace(b"user\0postgres", b"user\0" + user.encode())
        yield "    it only said who it is", bytes(heard) == message(b"", body), True
    yield "nothing, with no password", program(path, port, "trusted", None)(0, 0), "offset 0"
    heard = bytearray()
    with listening(port, heard) as proxy:
        yield "a server that signs", program(path, proxy)(0, 0), "offset 0"
    yield "    the proof was there", len(re.findall(rb",p=[A-Za-z0-9+/]{43}=", heard)), 1
    yield "    and the password was not", PASSWORD.encode() in heard, False


NOBODY = "select not exists(select from pg_stat_activity where application_name = 'saver')"


def plain(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """
    Saves batches, and refuses the ones that PostgreSQL or the offset refuses.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    yield "the offset", run(0, 0), "offset 0"
    yield "a batch", run(0, 3), "offset 0; saved; offset 3"
    yield "the same batch again", run(0, 3), "offset 3; not saved: ERROR 23505"
    yield (
        "a batch from an offset that is not there",
        run(9, 1),
        ("offset 3; not saved: command 1 changed 0 rows"),
    )
    yield "what stayed", state(admin), (3, 3)
    yield "2,500 events, in three groups", run(3, 2500), "offset 3; saved; offset 2503"
    yield "what stayed after them", state(admin), (2503, 2503)
    yield "300 connections, one after the other", run(0, 0, times=300), "offset 2503"
    yield "the connections that are left", waits(admin, NOBODY), True


def refused(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """
    Refuses a question that writes, before it opens anything, and one that PostgreSQL refuses.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    writes = "insert into event values ('q', $1::text::bigint) returning n"
    event = "INSERT INTO event VALUES ($1, $2)"
    yield "a question that writes", run(0, 0, event, writes), "not open: not a question"
    yield (
        "a table that is not there",
        run(0, 0, event, "select next from nowhere where t = $1"),
        ("not open: ERROR 42P01"),
    )
    yield "what stayed after the questions", state(admin), (2503, 2503)


def chosen(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """
    Chooses among two questions by their names, and gives names that must not work.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    usual = ("", "", "")
    here, more = "offset 2503", "offset 3503"
    yield (
        "two questions, in any order and again",
        run(0, 0, *usual, "second question question second second", "second"),
        "; ".join((more, here, here, more, more)),
    )
    yield (
        "a name that no question has",
        run(0, 0, *usual, "second nobody", "second"),
        f"{more}; no question",
    )
    for name in ("event", "offset"):
        yield (
            f"the name of a command: {name}",
            run(0, 0, *usual, f"question {name}", "second"),
            f"{here}; no question",
        )
        yield (
            f"a question with the name of a command: {name}",
            run(0, 0, *usual, "question", name),
            "not open: ERROR 42P05",
        )
    yield (
        "two questions with the same name",
        run(0, 0, *usual, "question", "question"),
        "not open: ERROR 42P05",
    )
    yield "a question with no name", run(0, 0, *usual, "question", ""), "not open: not prepared"
    yield "what stayed after the names", state(admin), (2503, 2503)
    yield "    and no connection was left", waits(admin, NOBODY), True
    yield (
        "a batch after both, and the offset again",
        run(2503, 1, *usual, "second question", "second"),
        f"{more}; {here}; saved; offset 2504",
    )
    admin.execute("delete from event where n = 2503")
    admin.execute("update progress set next = 2503")


def cut(admin: Admin, run: Program, address: str) -> Iterator[tuple[str, object, object]]:
    """
    Lets the time end with the transaction open: the client closes, and PostgreSQL undoes it.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.
        address (str): How to connect to PostgreSQL.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    with psycopg.connect(address) as other:
        other.execute("select from progress for update")
        # The event is in, and the offset waits for the lock of the other connection.
        yield (
            "the time ends before COMMIT",
            run(2503, 1, save_ms=400),
            ("offset 2503; not saved: timed out"),
        )
    yield "the connection of that batch", waits(admin, NOBODY), True
    yield "what stayed after it", state(admin), (2503, 2503)


def stall(admin: Admin, run: Program, first: int) -> tuple[int, str]:
    """
    Saves batches of one event until a COMMIT waits for a standby server that does not exist, and
    its time ends.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.
        first (int): The number of the first event.

    Returns:
        tuple[int, str]: The number of the event whose time ended, and what the program said.

    Raises:
        TimeoutError: If no COMMIT waited in 100 batches.
    """
    admin.execute("alter system set synchronous_standby_names = 'nobody'")
    admin.execute("select pg_reload_conf()")
    # The first ones may still be saved, until every process reads the new setting.
    for number in range(first, first + 100):
        if "timed out" in (said := run(number, 1, save_ms=400)):
            return number, said
    raise TimeoutError("no COMMIT waited for a standby")


def let_go(admin: Admin) -> None:
    """
    Lets the COMMIT that waits end.

    Args:
        admin (Admin): The connection to PostgreSQL.
    """
    admin.execute("alter system reset synchronous_standby_names")
    admin.execute("select pg_reload_conf()")


def unknown(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """
    Lets the time end while COMMIT waits: nobody knows, and then PostgreSQL saves it.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.

    Raises:
        TimeoutError: As in `stall`.
    """
    first, said = stall(admin, run, int(str(one(admin, "select next from progress"))))
    yield "the time ends after COMMIT", said, f"offset {first}; not known: timed out"
    yield "the offset, while PostgreSQL still waits", state(admin), (first, first)
    let_go(admin)
    yield "the connection of that COMMIT", waits(admin, NOBODY), True
    yield "what stayed: it was saved after all", state(admin), (first + 1, first + 1)
    yield (
        "the same batch, after not known",
        run(first, 1),
        (f"offset {first + 1}; not saved: ERROR 23505"),
    )


def gap(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """
    Asks with a SELECT that calls a function that writes: it is saved, with no COMMIT. The client
    does not see this, and ADR 35 says so.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    admin.execute(
        "create function writes(text) returns bigint language sql"
        " as $$ insert into event values ('by a SELECT', 7) returning n $$"
    )
    event = "INSERT INTO event VALUES ($1, $2)"
    yield "a SELECT that writes", run(0, 0, event, "select writes($1)"), "offset 7"
    left = one(admin, "select n from event where id = 'by a SELECT'")
    yield "what it left: the gap that ADR 35 tells", left, 7


TAKE = "insert into event values ($1, $2)"
OVER = TAKE + " on conflict (id) do update set n = excluded.n"
MOVE = "update progress set next = $1 where topic = $2 and next = $3"
LOCKED = "select exists(select from pg_stat_activity where wait_event_type = 'Lock')"


def in_python(address: str, event: LiteralString) -> str:
    """
    Saves the event 0 and moves the offset as our client does, with psycopg.

    Args:
        address (str): How to connect to PostgreSQL.
        event (LiteralString): The SQL that inserts an event.

    Returns:
        str: What happened, in the same words as our client.
    """
    with psycopg.connect(address, cursor_factory=psycopg.RawCursor) as ours:
        try:
            ours.execute(event, ("0", 0))
            moved = ours.execute(MOVE, (1, "quakes", 0)).rowcount
        except psycopg.Error as error:
            ours.rollback()
            return f"not saved: ERROR {error.sqlstate}"
        if moved != 1:
            ours.rollback()
            return f"not saved: command 1 changed {moved} rows"
    return "saved"


def same_key(admin: Admin, run: Program, address: str) -> Iterator[tuple[str, object, object]]:
    """
    Two sessions insert the same key. The first one holds it, and the second, which is our client or
    psycopg, waits until the first one ends.

    Args:
        admin (Admin): The connection to PostgreSQL.
        run (Program): What runs the program.
        address (str): How to connect to PostgreSQL.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    empty: LiteralString = "delete from event where true"
    gone: LiteralString = "delete from event where id = '0'"
    moves: LiteralString = "update progress set next = 1"
    endings: tuple[tuple[str, tuple[LiteralString, ...], LiteralString, str], ...] = (
        ("saves it", ("commit",), TAKE, "not saved: ERROR 23505"),
        ("deletes it, and saves", (gone, "commit"), TAKE, "saved"),
        ("undoes it", ("rollback",), TAKE, "saved"),
        ("saves it and the offset, and ours writes over it", (moves, "commit"), OVER,
         "not saved: command 1 changed 0 rows"),
    )  # fmt: skip
    for name, end, event, wanted in endings:
        for who in ("Rattle", "Python"):
            admin.execute(empty)
            admin.execute("update progress set next = 0")
            with psycopg.connect(address, autocommit=True) as first, ThreadPoolExecutor(1) as pool:
                first.execute("begin")
                first.execute("insert into event values ('0', -1)")
                if who == "Rattle":
                    second = pool.submit(run, 0, 1, event)
                else:
                    second = pool.submit(in_python, address, event)
                yield f"the first one {name}: {who} waits", waits(admin, LOCKED), True
                for command in end:
                    first.execute(command)
                said = second.result()
            said = said.removeprefix("offset 0; ").removesuffix("; offset 1")
            yield f"    {who} says", said, wanted
            n = one(admin, "select n from event where id = '0'")
            yield f"    whose event stayed, after {who}", n, 0 if wanted == "saved" else -1


# 1 if the session was asked not to read whole tables, and 0 if it may.
SCANS = (
    "select case current_setting('enable_seqscan') when 'off' then 1 when 'on' then 0 end::bigint"
    " where $1 <> ''"
)


def by_index(admin: Admin, path: str, port: int) -> Iterator[tuple[str, object, object]]:
    """
    Asks the session itself whether it may read whole tables, as a user that owns nothing.

    Args:
        admin (Admin): The connection to PostgreSQL.
        path (str): The path of the program.
        port (int): Where PostgreSQL is.

    Yields:
        tuple[str, object, object]: What each case is about, what it found and what it wanted.
    """
    admin.execute("delete from event")
    admin.execute("update progress set next = 1")
    create(admin, "plans", PASSWORD)
    asks, usual = (program(path, port, "plans", asks_index=way) for way in (True, False))
    yield "enable_seqscan, if the client does not ask: on", usual(0, 0, TAKE, SCANS), "offset 0"
    yield "enable_seqscan, if the client asks: off", asks(0, 0, TAKE, SCANS), "offset 1"
    after = "offset 1; saved; offset 1"
    yield "    and after a transaction too", asks(1, 1, TAKE, SCANS), after
    yield "    and only in that session", usual(0, 0, TAKE, SCANS), "offset 0"


def main() -> int:
    """
    Runs every case, and shows each one.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.

    Raises:
        ValueError: As in `container`.
        RuntimeError: As in `container` and `port_of`.
        TimeoutError: As in `container`, `refused_entries` and `unknown`.
    """
    path = os.path.abspath(sys.argv[1])
    cases = failures = 0
    with container(PASSWORD, *RULES) as name:
        port = port_of(name)
        address = f"host=127.0.0.1 port={port} user=postgres dbname=postgres password={PASSWORD}"
        with psycopg.connect(address, autocommit=True) as admin:
            for table in TABLES:
                admin.execute(table.encode())
            run = program(path, port)
            parts = (right_entries(admin, path, port), refused_entries(admin, path, port, name),
                     unsigned(admin, path, port),
                     plain(admin, run), refused(admin, run), chosen(admin, run),
                     cut(admin, run, address),
                     unknown(admin, run), gap(admin, run),
                     same_key(admin, run, address), by_index(admin, path, port))  # fmt: skip
            for part in parts:
                for about, found, wanted in part:
                    cases += 1
                    failures += found != wanted
                    print(f"{'ok' if found == wanted else 'WRONG'}: {about}: {found}", flush=True)
            told = logs(name)
            shown = sum(one in told for one in (PASSWORD, WRONG, PRINTABLE))
            cases += 1
            failures += shown > 0
            print(f"{'WRONG' if shown else 'ok'}: how many passwords PostgreSQL wrote: {shown}")
    print(f"{cases - failures} of {cases} cases")
    return 1 if failures else 0


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
