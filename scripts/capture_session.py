"""
Capture Session

Keep what a real PostgreSQL 19 answers to the messages that the Rattle session sends: the start, the
commands that are prepared, a question, and transactions that end in each way. The messages are
written here, from the documentation of the protocol, and not by the Rattle code: so a test of the
session compares two programs that share nothing. The bytes go to `testdata/postgres-19.0/session/`.

The PostgreSQL is the one of `capture_postgres.py`: a container of its own, which goes away at the
end. In `python/`:

    uv run python ../scripts/capture_session.py --out /tmp/capture
"""

import argparse
import json
import select
import signal
import socket
import struct
import sys
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Final, NamedTuple

import psycopg

from capture_postgres import OUT as POSTGRES
from capture_postgres import image, server

OUT: Final[Path] = POSTGRES / "session"
TEXT, BIGINT = 25, 20  # the numbers of the types
TABLES: Final[tuple[str, ...]] = (
    "create table event(id text primary key, n bigint)",
    "create table progress(topic text primary key, next bigint)",
    "create table late(id bigint unique deferrable initially deferred)",
    "insert into progress values ('quakes', 0)",
)
PREPARED: Final[tuple[tuple[bytes, bytes, tuple[int, ...]], ...]] = (
    (b"event", b"INSERT INTO event VALUES ($1, $2)", (TEXT, BIGINT)),
    (b"offset", b"update progress set next = $1 where topic = $2", (BIGINT, TEXT)),
    (b"late", b"insert into late values ($1)", (BIGINT,)),
    (b"where", b"select next from progress where topic = $1", (TEXT,)),
)


class Exchange(NamedTuple):
    """
    What went each way.
    """

    name: str
    what: str
    request: bytes
    response: bytes


def message(kind: bytes, body: bytes) -> bytes:
    """
    Write a message: its kind, its size and what it says.

    Args:
        kind (bytes): One letter, or nothing for the first message of a connection.
        body (bytes): What it says.

    Returns:
        bytes: The message.
    """
    return kind + struct.pack(">i", len(body) + 4) + body


SYNC: Final[bytes] = message(b"S", b"")
SCRAM_STEPS: Final[tuple[bytes, ...]] = (struct.pack(">i", 10), struct.pack(">i", 11))


def parse(name: bytes, sql: bytes, types: tuple[int, ...]) -> bytes:
    """
    Prepare a command.

    Args:
        name (bytes): Its name.
        sql (bytes): The command.
        types (tuple[int, ...]): The type of each value.

    Returns:
        bytes: The message.
    """
    count = struct.pack(f">h{len(types)}i", len(types), *types)
    return message(b"P", name + b"\0" + sql + b"\0" + count)


def run(name: bytes, *values: bytes | int) -> bytes:
    """
    Give a command its values, in binary, and run it.

    Args:
        name (bytes): The name of the command.
        *values (bytes | int): A text, or a number of 64 bits.

    Returns:
        bytes: A Bind and an Execute.
    """
    plain = [struct.pack(">q", one) if isinstance(one, int) else one for one in values]
    given = b"".join(struct.pack(">i", len(one)) + one for one in plain)
    count, binary = struct.pack(">h", len(plain)), struct.pack(">h", 1)
    formats = count + binary * len(plain)
    body = b"\0" + name + b"\0" + formats + count + given + binary + binary
    return message(b"B", body) + message(b"E", b"\0" + struct.pack(">i", 0))


BEGIN: Final[bytes] = parse(b"", b"BEGIN", ()) + run(b"") + SYNC
COMMIT: Final[bytes] = parse(b"", b"COMMIT", ()) + run(b"") + SYNC


class Client:
    """
    A connection that sends bytes made here, and reads what comes back.
    """

    def __init__(self, port: int) -> None:
        """
        Connect.

        Args:
            port (int): The port of PostgreSQL on 127.0.0.1.
        """
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=30)
        self.answers = self.socket.makefile("rb")

    def answer(self) -> bytes:
        """
        Read until PostgreSQL is ready again, waits for a step of SCRAM, or closes the connection.

        Returns:
            bytes: Every message, whole.
        """
        read = b""
        while head := self.answers.read(5):
            body = self.answers.read(int.from_bytes(head[1:]) - 4)
            read += head + body
            if head[:1] == b"Z" or (head[:1] == b"R" and body[:4] in SCRAM_STEPS):
                break
        return read

    def ask(self, request: bytes) -> bytes:
        """
        Send bytes, and read the answer.

        Args:
            request (bytes): What to send.

        Returns:
            bytes: The answer.
        """
        self.socket.sendall(request)
        return self.answer()

    def close(self) -> None:
        """
        Close the connection.
        """
        self.answers.close()
        self.socket.close()


def enter(port: int) -> tuple[Client, bytes, bytes]:
    """
    Start a connection.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.

    Returns:
        tuple[Client, bytes, bytes]: The connection, what was sent and the answer.
    """
    client = Client(port)
    words = b"user\0postgres\0database\0postgres\0client_encoding\0UTF8\0\0"
    request = message(b"", struct.pack(">i", 3 << 16) + words)
    return client, request, client.ask(request)


def ready(port: int) -> Client:
    """
    Start a connection and prepare the commands.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.

    Returns:
        Client: The connection.
    """
    client, _, _ = enter(port)
    client.ask(b"".join(parse(*one) for one in PREPARED) + SYNC)
    return client


def saved(port: int) -> Iterator[Exchange]:
    """
    Make the exchanges of a connection where all goes well.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.

    Yields:
        Exchange: Each one.
    """
    client, request, answer = enter(port)
    yield Exchange("enter", "The start of a connection.", request, answer)
    steps = {
        "prepare": ("Four commands, prepared.", b"".join(parse(*one) for one in PREPARED) + SYNC),
        "question": ("The offset that is saved: 0.", run(b"where", b"quakes") + SYNC),
        "begin": ("BEGIN.", BEGIN),
        "group": (
            "Two events and the offset, in one group.",
            run(b"event", b"a", 1) + run(b"event", b"b", 2) + run(b"offset", 2, b"quakes") + SYNC,
        ),
        "commit": ("COMMIT.", COMMIT),
    }
    for name, (what, request) in steps.items():
        yield Exchange(name, what, request, client.ask(request))
    client.close()


def failed(port: int) -> Iterator[Exchange]:
    """
    Make the exchanges that go wrong, each one in a transaction of its own.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.

    Yields:
        Exchange: Each one.
    """
    client = ready(port)
    client.ask(BEGIN)
    request = run(b"event", b"a", 1) + run(b"offset", 3, b"quakes") + SYNC
    what = "An event that is there already: an error, and the offset is not even tried."
    yield Exchange("repeated", what, request, client.ask(request))
    what = "COMMIT, in a transaction that failed: PostgreSQL answers ROLLBACK."
    yield Exchange("rolled_back", what, COMMIT, client.ask(COMMIT))
    client.ask(BEGIN)
    request = run(b"offset", 3, b"nowhere") + SYNC
    yield Exchange("no_offset", "An offset with no row.", request, client.ask(request))
    client.ask(COMMIT)
    client.ask(BEGIN)
    client.ask(run(b"late", 1) + run(b"late", 1) + SYNC)
    what = "COMMIT, with a rule that is only checked there: an error."
    yield Exchange("commit_refused", what, COMMIT, client.ask(COMMIT))
    client.close()


def leave_waiting(client: Client) -> str:
    """
    Send transactions of one event until PostgreSQL reads its new settings, and a COMMIT waits.

    Args:
        client (Client): The connection.

    Returns:
        str: The event whose COMMIT has no answer.

    Raises:
        TimeoutError: Every COMMIT was answered.
    """
    for number in range(100):
        row = f"z{number}"
        client.ask(BEGIN)
        client.ask(run(b"event", row.encode(), 26) + SYNC)
        client.socket.sendall(COMMIT)
        if not select.select([client.socket], [], [], 1)[0]:
            return row
        client.answer()
        time.sleep(0.05)
    raise TimeoutError("no COMMIT waited for a standby")


def stopped(port: int, admin: psycopg.Connection) -> Iterator[Exchange]:
    """
    Stop the process of a connection: with a transaction open, and while COMMIT waits for a standby
    that does not exist. In the second case the row is there, and PostgreSQL only gives a notice.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.
        admin (psycopg.Connection): Another connection, which stops them.

    Yields:
        Exchange: Each one.

    Raises:
        TimeoutError: As in `leave_waiting`.
        ValueError: If the row of the COMMIT that was stopped is not there.
    """
    stop = "select pg_terminate_backend(pid) from pg_stat_activity where state = %s"
    client = ready(port)
    client.ask(BEGIN)
    admin.execute(stop, ("idle in transaction",))
    what = "The process is stopped, with a transaction open."
    yield Exchange("stopped", what, b"", client.answer())
    client.close()

    client = ready(port)
    admin.execute("alter system set synchronous_standby_names = 'nobody'")
    admin.execute("select pg_reload_conf()")
    row = leave_waiting(client)
    waits = "select pid from pg_stat_activity where wait_event = 'SyncRep'"
    admin.execute("select pg_terminate_backend(%s)", admin.execute(waits).fetchone())
    what = "The process is stopped while COMMIT waits for a standby: the row is there."
    yield Exchange("commit_stopped", what, COMMIT, client.answer())
    client.close()
    if admin.execute("select n from event where id = %s", (row,)).fetchone() != (26,):
        raise ValueError("the row of the COMMIT that was stopped is not there")


def exchanges(port: int) -> Iterator[Exchange]:
    """
    Make the tables, and every exchange.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.

    Yields:
        Exchange: Each one.

    Raises:
        ValueError: As in `stopped`.
        TimeoutError: As in `stopped`.
    """
    address = f"host=127.0.0.1 port={port} user=postgres dbname=postgres"
    with psycopg.connect(address, autocommit=True) as admin:
        for table in TABLES:
            admin.execute(table.encode())
        yield from saved(port)
        yield from failed(port)
        yield from stopped(port, admin)


def keep(exchanges: Iterable[Exchange], out: Path) -> None:
    """
    Write each exchange to a file of its own.

    Args:
        exchanges (Iterable[Exchange]): What went each way.
        out (Path): The folder of the JSON files, made if it is not there.

    Raises:
        ValueError: As in `image`.
    """
    out.mkdir(parents=True, exist_ok=True)
    for one in exchanges:
        record = {
            "what": one.what,
            "postgres": image().split("@")[0],
            "request": one.request.hex(),
            "response": one.response.hex(),
        }
        path = out / f"{one.name}.json"
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(path)


def main(arguments: list[str] | None = None) -> int:
    """
    Capture every exchange with a new PostgreSQL, into the folder given.

    Args:
        arguments (list[str] | None): The command line, without the program.

    Returns:
        int: 0.

    Raises:
        ValueError: As in `exchanges`, `keep` and `server`.
        RuntimeError: As in `server`.
        TimeoutError: As in `exchanges` and `server`.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--out", type=Path, default=OUT, help="the folder of the JSON files")
    options = parser.parse_args(arguments)
    with server() as port:
        keep(exchanges(port), options.out)
    return 0


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
