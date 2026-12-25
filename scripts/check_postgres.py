"""Runs the proved PostgreSQL client against a real PostgreSQL 19 of its own, and checks what stays.

What PostgreSQL does is not proved: that a connection that closes undoes a transaction with no
COMMIT, that "not known" may be saved later, and that a SELECT may write, through a function. This
sees each of them happen, for the version that the project pins. The container goes away at the end.
Needs Docker, and takes a few seconds.
"""

import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from typing import LiteralString

import psycopg

from capture_postgres import server
from capture_session import TABLES

type Admin = psycopg.Connection
type Program = Callable[..., str]
WAIT_S = 20


def program(path: str, port: int) -> Program:
    """Gives a function that runs the program, and says what it said."""

    def run(first: int, count: int, *more: str, times: int = 1, save_ms: int = 5000) -> str:
        """Runs the program with these arguments."""
        numbers = map(str, (port, 5000, save_ms, first, count, times))
        done = subprocess.run([path, *numbers, *more], capture_output=True, text=True, timeout=60)
        said, same = done.stderr.rsplit("; ", 1)
        return said if same == "same descriptors: true" else done.stderr

    return run


def one(admin: Admin, question: LiteralString, *values: object) -> object:
    """Gives the only value of the only row, or nothing."""
    found = admin.execute(question, values).fetchone()
    return found[0] if found else None


def state(admin: Admin) -> tuple[object, object]:
    """Gives how many events there are, and the offset."""
    return one(admin, "select count(*) from event"), one(admin, "select next from progress")


def waits(admin: Admin, question: LiteralString) -> bool:
    """Waits until the answer to a question is yes."""
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if one(admin, question):
            return True
        time.sleep(0.05)
    return False


NOBODY = "select not exists(select from pg_stat_activity where application_name = 'saver')"


def plain(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """Saves batches, and refuses the ones that PostgreSQL or the offset refuses."""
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
    """Refuses a question that writes, before it opens anything, and one that PostgreSQL refuses."""
    writes = "insert into event values ('q', $1::text::bigint) returning n"
    event = "INSERT INTO event VALUES ($1, $2)"
    yield "a question that writes", run(0, 0, event, writes), "not open: not a question"
    yield (
        "a table that is not there",
        run(0, 0, event, "select next from nowhere where t = $1"),
        ("not open: ERROR 42P01"),
    )
    yield "what stayed after the questions", state(admin), (2503, 2503)


def cut(admin: Admin, run: Program, address: str) -> Iterator[tuple[str, object, object]]:
    """Lets the time end with the transaction open: the client closes, and PostgreSQL undoes it."""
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


def unknown(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """Lets the time end while COMMIT waits: nobody knows, and then PostgreSQL saves it."""
    admin.execute("alter system set synchronous_standby_names = 'nobody'")
    admin.execute("select pg_reload_conf()")
    waits(admin, "select current_setting('synchronous_standby_names') = 'nobody'")
    said, first = "", 2503
    # The first ones may still be saved, until every process reads the new setting.
    while first < 2600 and "not known" not in (said := run(first, 1, save_ms=400)):
        first += 1
    yield "the time ends after COMMIT", said, f"offset {first}; not known: timed out"
    yield "the offset, while PostgreSQL still waits", state(admin), (first, first)
    admin.execute("alter system reset synchronous_standby_names")
    admin.execute("select pg_reload_conf()")
    yield "the connection of that COMMIT", waits(admin, NOBODY), True
    yield "what stayed: it was saved after all", state(admin), (first + 1, first + 1)
    yield (
        "the same batch, after not known",
        run(first, 1),
        (f"offset {first + 1}; not saved: ERROR 23505"),
    )


def gap(admin: Admin, run: Program) -> Iterator[tuple[str, object, object]]:
    """Asks with a SELECT that calls a function that writes: it is saved, with no COMMIT. The client
    does not see this, and ADR 35 says so.
    """
    admin.execute(
        "create function writes(text) returns bigint language sql"
        " as $$ insert into event values ('by a SELECT', 7) returning n $$"
    )
    event = "INSERT INTO event VALUES ($1, $2)"
    yield "a SELECT that writes", run(0, 0, event, "select writes($1)"), "offset 7"
    left = one(admin, "select n from event where id = 'by a SELECT'")
    yield "what it left: the gap that ADR 35 tells", left, 7


def main() -> int:
    """Runs every case, and returns 1 if any went wrong."""
    path = os.path.abspath(sys.argv[1])
    cases = failures = 0
    with server() as port:
        address = f"host=127.0.0.1 port={port} user=postgres dbname=postgres"
        with psycopg.connect(address, autocommit=True) as admin:
            for table in TABLES:
                admin.execute(table.encode())
            run = program(path, port)
            for part in (plain(admin, run), refused(admin, run), cut(admin, run, address),
                         unknown(admin, run), gap(admin, run)):  # fmt: skip
                for name, found, wanted in part:
                    cases += 1
                    failures += found != wanted
                    print(f"{'ok' if found == wanted else 'WRONG'}: {name}: {found}", flush=True)
    print(f"{cases - failures} of {cases} cases")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
