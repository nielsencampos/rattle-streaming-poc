"""
Capture Postgres

Keep the bytes that libpq, PostgreSQL's own library, and a real PostgreSQL 19 send to each other, so
that the Rattle codec can be tested against both and not only against itself. libpq comes with
psycopg. A proxy between the two, in a process of its own since libpq stops this one while it waits,
writes down each side. The bytes go to `testdata/postgres-19.0/`, one JSON file for each exchange.

The PostgreSQL is a container of its own, with the image of `docker/docker-compose.yml`, on a free
port of 127.0.0.1. It asks for no password, except from the user `asks`, and goes away at the end.
In `python/`, capture into a folder of your own, and copy into `testdata/postgres-19.0/` only the
files that are new or that should change:

    uv run python ../scripts/capture_postgres.py --out /tmp/capture
"""

import argparse
import json
import multiprocessing
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any, Final

from psycopg import pq

from real_kafka import docker

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
OUT: Final[Path] = ROOT / "testdata" / "postgres-19.0"
COMPOSE: Final[Path] = ROOT / "docker" / "docker-compose.yml"
TYPES: Final[tuple[int, ...]] = (25, 20, 17, 23, 17)  # text, bigint, bytea, integer, bytea
TABLE: Final[bytes] = b"create table e(id text primary key, n bigint, b bytea, i integer, z bytea)"
INSERT: Final[bytes] = b"insert into e values($1,$2,$3,$4,$5)"
VALUES: Final[list[Any]] = [
    b"a';--",
    struct.pack(">q", -5),
    None,
    struct.pack(">i", 7),
    b"",
]


def image() -> str:
    """
    Find the image of PostgreSQL that the project uses.

    Returns:
        str: Its name, tag and digest.

    Raises:
        ValueError: The Compose file has no such image.
    """
    found = re.search(r"image: (postgres:\S+@sha256:\S+)", COMPOSE.read_text(encoding="utf-8"))
    if found is None:
        raise ValueError(f"no image of postgres with a digest in {COMPOSE}")
    return found[1]


@contextmanager
def container(password: str | None = None, *rules: str) -> Iterator[str]:
    """
    Run a PostgreSQL that goes away at the end, and that may be stopped and started before it.

    Args:
        password (str | None): The one of `postgres`. With it, every user needs one, with SCRAM.
            Without it, nobody does, but the user `asks`.
        *rules (str): Lines of `pg_hba.conf` that come first.

    Yields:
        str: The name of its container.

    Raises:
        RuntimeError: As in `docker`.
        ValueError: As in `image`.
        TimeoutError: As in `wait_for`.
    """
    method = "trust" if password is None else "scram-sha-256"
    settings = [f"POSTGRES_HOST_AUTH_METHOD={method}", f"POSTGRES_PASSWORD={password or ''}"]
    given = [part for setting in settings for part in ("--env", setting)]
    name = docker("run", "--detach", *given, "--publish", "127.0.0.1::5432", image()).strip()
    try:
        wait_for(name)
        first = "\\n".join(("host all asks all scram-sha-256", *rules))
        rule = f'sed -i "1i {first}" "$PGDATA/pg_hba.conf"'
        docker("exec", "--user", "postgres", name, "sh", "-c", f"{rule} && pg_ctl reload")
        yield name
    finally:
        docker("rm", "--force", "--volumes", name)


def wait_for(name: str) -> None:
    """
    Wait until a PostgreSQL accepts connections.

    Args:
        name (str): The name of its container.

    Raises:
        TimeoutError: It took more than 60 seconds.
    """
    ready = ["docker", "exec", name, "pg_isready", "--quiet", "--host", "127.0.0.1"]
    deadline = time.monotonic() + 60
    while subprocess.run(ready, capture_output=True).returncode != 0:
        if time.monotonic() > deadline:
            raise TimeoutError("PostgreSQL did not start in 60 seconds")
        time.sleep(0.2)


def port_of(name: str) -> int:
    """
    Find the port of a PostgreSQL, which changes each time that its container starts.

    Args:
        name (str): The name of its container.

    Returns:
        int: Its port on 127.0.0.1.

    Raises:
        RuntimeError: As in `docker`.
    """
    return int(docker("port", name, "5432/tcp").rsplit(":", 1)[1])


@contextmanager
def server() -> Iterator[int]:
    """
    Run a PostgreSQL that goes away at the end.

    Yields:
        int: Its port on 127.0.0.1.

    Raises:
        ValueError: As in `container`.
        RuntimeError: As in `container` and `port_of`.
        TimeoutError: As in `container`.
    """
    with container() as name:
        yield port_of(name)


def pump(source: socket.socket, target: socket.socket, log: Callable[[bytes], None]) -> None:
    """
    Pass on what one side sends, and write it down first, until that side closes.

    Args:
        source (socket.socket): Where the bytes come from.
        target (socket.socket): Where they go.
        log (Callable[[bytes], None]): Writes them down.
    """
    while data := source.recv(65536):
        log(data)
        target.sendall(data)
    target.shutdown(socket.SHUT_WR)


def proxy(port: int, listener: socket.socket, log: Connection) -> None:
    """
    Serve one connection: a thread for what the server sends, and this one for what libpq sends.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.
        listener (socket.socket): Where libpq connects.
        log (Connection): Where each piece goes, with the side that sent it.
    """
    client, _ = listener.accept()
    upstream = socket.create_connection(("127.0.0.1", port))
    lock = threading.Lock()

    def write(side: str) -> Callable[[bytes], None]:
        """
        Make the log of one side.

        Args:
            side (str): `request` or `response`.

        Returns:
            Callable[[bytes], None]: Writes a piece down.
        """

        def line(data: bytes) -> None:
            """
            Write one piece down, never at the same time as the other side.

            Args:
                data (bytes): The piece.
            """
            with lock:
                log.send((side, data))

        return line

    answers = threading.Thread(target=pump, args=(upstream, client, write("response")))
    answers.start()
    pump(client, upstream, write("request"))
    answers.join()


class Tap:
    """
    A connection of libpq to PostgreSQL that keeps what went each way.
    """

    def __init__(self, port: int, user: str, **more: str) -> None:
        """
        Connect as this user, to the database `postgres`.

        Args:
            port (int): The port of PostgreSQL on 127.0.0.1.
            user (str): The name to enter with.
            **more (str): Other settings of libpq.
        """
        context = multiprocessing.get_context("fork")
        self.log, theirs = context.Pipe(duplex=False)
        with socket.create_server(("127.0.0.1", 0)) as listener:
            self.process = context.Process(target=proxy, args=(port, listener, theirs), daemon=True)
            self.process.start()
            here = listener.getsockname()[1]
        options = {
            "host": "127.0.0.1",
            "port": here,
            "user": user,
            "dbname": "postgres",
            "sslmode": "disable",
            "gssencmode": "disable",
            "application_name": "tremor",
            "client_encoding": "UTF8",
            **more,
        }
        words = " ".join(f"{name}='{value}'" for name, value in options.items())
        self.libpq = pq.PGconn.connect(words.encode())

    def taken(self) -> tuple[bytes, bytes]:
        """
        Take what went each way since the last time.

        Returns:
            tuple[bytes, bytes]: What libpq sent, and what PostgreSQL sent.
        """
        sides = {"request": b"", "response": b""}
        with suppress(EOFError):  # both sides closed, and all that they sent was read
            while self.log.poll(0.2):
                side, data = self.log.recv()
                sides[side] += data
        return sides["request"], sides["response"]

    def run(self, sql: bytes) -> None:
        """
        Run one command with the extended protocol, and ask for its rows in binary.

        Args:
            sql (bytes): The command.
        """
        self.libpq.exec_params(sql, [], result_format=pq.Format.BINARY)


def steps(tap: Tap) -> Iterator[tuple[str, str]]:
    """
    Make each exchange on a connection that is open, one after the other.

    Args:
        tap (Tap): The connection.

    Yields:
        tuple[str, str]: The name of the exchange that just ended, and what it is.
    """
    yield "startup", "The start of a connection that needs no password."
    tap.run(TABLE)
    tap.taken()
    tap.libpq.prepare(b"s1", INSERT, TYPES)
    yield "parse", "Parse and Sync: an INSERT of 5 values, under the name s1."
    binary = pq.Format.BINARY
    tap.libpq.exec_prepared(b"s1", VALUES, [binary] * len(VALUES), binary)
    yield "insert", "Bind, Describe, Execute and Sync of s1: a quote, -5, NULL, 7 and no bytes."
    tap.run(b"select id, n, b, i, z from e")
    yield "select", "A SELECT with no values, which gives back the row that was inserted."
    tap.run(b"update e set n = 1 where false")
    yield "update_none", "An UPDATE that finds no row."
    tap.run(b"begin")
    yield "begin", "A BEGIN: a transaction is open."
    tap.run(b"begin")
    yield "begin_again", "A BEGIN inside a transaction: a notice."
    tap.run(b"commit")
    yield "commit", "A COMMIT."
    tap.run(b"begin")
    tap.taken()
    tap.libpq.exec_prepared(b"s1", VALUES, [binary] * len(VALUES), binary)
    yield "repeated", "The same INSERT in a transaction: an error, and the transaction failed."
    tap.run(b"commit")
    yield "commit_failed", "A COMMIT of a transaction that failed: PostgreSQL answers ROLLBACK."
    tap.libpq.finish()
    yield "terminate", "Terminate: the client leaves, and nothing is answered."


def capture(port: int, out: Path = OUT) -> list[Path]:
    """
    Make each exchange and write what went each way.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.
        out (Path): The folder of the JSON files.

    Returns:
        list[Path]: The files written.

    Raises:
        ValueError: As in `capture.keep`.
    """
    out.mkdir(parents=True, exist_ok=True)
    written = []

    def keep(tap: Tap, name: str, what: str) -> None:
        """
        Write one exchange.

        Args:
            tap (Tap): The connection.
            name (str): The name of the file.
            what (str): What it is.

        Raises:
            ValueError: As in `image`.
        """
        request, response = tap.taken()
        record = {
            "what": what,
            "postgres": image().split("@")[0],
            "libpq": pq.version(),
            "request": request.hex(),
            "response": response.hex(),
        }
        path = out / f"{name}.json"
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        written.append(path)

    keep(Tap(port, "asks"), "password", "The start of a connection that needs a password.")
    by_index = Tap(port, "postgres", options="-c enable_seqscan=off")
    keep(by_index, "startup_by_index", "The start of a connection with enable_seqscan off.")
    tap = Tap(port, "postgres")
    for name, what in steps(tap):
        keep(tap, name, what)
    return written


def main(arguments: list[str] | None = None) -> int:
    """
    Capture every exchange with a new PostgreSQL, into the folder given.

    Args:
        arguments (list[str] | None): The command line, without the program.

    Returns:
        int: 0.

    Raises:
        ValueError: As in `capture` and `server`.
        RuntimeError: As in `server`.
        TimeoutError: As in `server`.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--out", type=Path, default=OUT, help="the folder of the JSON files")
    options = parser.parse_args(arguments)
    with server() as port:
        for path in capture(port, options.out):
            print(path)
    return 0


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
