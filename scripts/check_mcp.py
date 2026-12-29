"""Runs the MCP server in Rattle with bad inputs, outputs and logs, and checks what it answers, its
log and its code.

`compare_mcp.py` says that it answers what the others answer, on a good day. This is about what the
proof leaves out: when a wait ends, how the end of the input is seen in a pipe, a socket, a file
and a terminal, what happens when nobody reads the output or the log, a missing descriptor, the
memory and the time to start (ADR 72).

The groups run at the same time, since they mostly wait for an event, and the time to start is
measured after them, alone. Only `questions` needs PostgreSQL, and has one of its own. Needs Docker,
and takes less than a minute. In `python/`:

    uv run python ../scripts/check_mcp.py ../rattle/bazel-bin/mcp/program/mcp_server

With names of groups after the program, such as `full_output terminal`, only those run.
"""

import contextlib
import fcntl
import io
import json
import os
import pty
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from check_postgres import one, waits
from check_sql import Admin, Case, named, verdict
from compare_consumers import postgres
from compare_mcp import ENDED, FOLDER, NO_ANSWER, PASSWORD, PORT, STARTED
from real_kafka import free_ports

type Act = Callable[[subprocess.Popen[bytes], io.FileIO], object]
type Group = Callable[[str, dict[str, str]], Iterator[Case]]
# How long something may take to happen, how long the server may take to leave after a signal or the
# end of the input, and how long it may take to answer for the first time.
LIMIT_S, SOON_S, START_S = 20.0, 1.0, 1.0
# The most memory that it may have used, in KiB, with an answer of almost 1 MiB.
MEMORY_KIB = 32 * 1024
# The size of a small pipe, and of the longest line, with its line break (docs/mcp.md).
PAGE, LONGEST = 4_096, 65_536
SIGNAL = "INFO stopped: a signal asked for it"
NO_BY = "WARNING refused: earthquake_counts, by is missing"


# ---- Helpers of the cases


def request(number: int, method: str = "ping", params: str = "{}") -> bytes:
    """
    Writes a request of the old version, which has a `ping`.

    Args:
        number (int): Its `id`.
        method (str): The method.
        params (str): The parameters, as JSON.

    Returns:
        bytes: The line, with its line break.
    """
    text = f'{{"jsonrpc":"2.0","id":{number},"method":"{method}","params":{params}}}\n'
    return text.encode()


def question(number: int, tool: str = "data_freshness", arguments: str = "{}") -> bytes:
    """
    Writes a call of a tool.

    Args:
        number (int): Its `id`.
        tool (str): The tool.
        arguments (str): Its arguments, as JSON.

    Returns:
        bytes: The line, with its line break.
    """
    return request(number, "tools/call", f'{{"name":"{tool}","arguments":{arguments}}}')


HELLO = request(
    0,
    "initialize",
    '{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"c","version":"1"}}',
)
# The new version needs no start, so the first answer has more than one page.
META = '"io.modelcontextprotocol/protocolVersion":"2026-07-28"'
META += ',"io.modelcontextprotocol/clientCapabilities":{}'
LISTS = b"".join(request(number, "tools/list", f'{{"_meta":{{{META}}}}}') for number in range(9))


@dataclass
class Running:
    """A server that runs. What it writes in a pipe is kept as it comes."""

    process: subprocess.Popen[bytes]
    out: bytearray = field(default_factory=bytearray)
    log: bytearray = field(default_factory=bytearray)
    threads: list[threading.Thread] = field(default_factory=list)

    def keep(self, source: int, target: bytearray) -> None:
        """
        Reads a pipe until its end, in a thread, and closes it.

        Args:
            source (int): The pipe.
            target (bytearray): Where the bytes go.
        """

        def read() -> None:
            """Reads it."""
            with os.fdopen(source, "rb", buffering=0) as pipe:
                while data := pipe.read(LONGEST):
                    target.extend(data)

        self.threads.append(threading.Thread(target=read))
        self.threads[-1].start()

    def ids(self) -> list[object]:
        """
        Gives the requests that were answered.

        Returns:
            list[object]: The `id` of each whole line of the output, in order, or the line, if it is
                not JSON.
        """
        found: list[object] = []
        for line in bytes(self.out).splitlines(keepends=True):
            try:
                found.append(json.loads(line)["id"] if line.endswith(b"\n") else line)
            except ValueError:
                found.append(line)
        return found

    def lines(self) -> list[str]:
        """
        Gives the log.

        Returns:
            list[str]: Its lines, with no time.
        """
        return re.sub(r"(?m)^[0-9T:.-]{23}Z ", "", self.log.decode(errors="replace")).splitlines()

    def answered(self, count: int) -> bool:
        """
        Waits for some answers.

        Args:
            count (int): How many lines the output must have.

        Returns:
            bool: True if they came in `LIMIT_S`.
        """
        return until(lambda: self.out.count(b"\n") >= count)

    def leaves(self, limit_s: float | None = None) -> tuple[int | None, bool]:
        """
        Waits for the server to leave.

        Args:
            limit_s (float | None): In how long it has to, or None for `SOON_S`.

        Returns:
            tuple[int | None, bool]: Its code, or None if it did not leave in `LIMIT_S`, and whether
                it was in time.
        """
        begin = time.monotonic()
        code = None
        with contextlib.suppress(subprocess.TimeoutExpired):
            code = self.process.wait(LIMIT_S)
        in_time = time.monotonic() - begin < (limit_s or SOON_S)
        if code is None:
            self.process.kill()
        for thread in self.threads:
            thread.join(LIMIT_S)
        return code, in_time


def until(is_there: Callable[[], object]) -> bool:
    """
    Waits until something is true.

    Args:
        is_there (Callable[[], object]): What to look at.

    Returns:
        bool: True if it was true in `LIMIT_S`.
    """
    late = time.monotonic() + LIMIT_S
    while time.monotonic() < late:
        if is_there():
            return True
        time.sleep(0.005)
    return False


@contextlib.contextmanager
def running(
    path: str,
    variables: dict[str, str],
    source: int,
    out: int | None = None,
    log: int | None = None,
) -> Iterator[Running]:
    """
    Starts the server, and leaves nothing of it behind.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.
        source (int): Its input. Here it closes.
        out (int | None): Its output, which closes here, or None to keep all that it writes.
        log (int | None): The same, for its log.

    Yields:
        Running: The server.
    """
    kept: list[tuple[int, bytearray]] = []
    given: list[int] = []
    out_bytes, log_bytes = bytearray(), bytearray()
    for pipe, target in ((out, out_bytes), (log, log_bytes)):
        if pipe is None:
            reader, writer = os.pipe()
            kept.append((reader, target))
            given.append(writer)
        else:
            given.append(pipe)
    process = subprocess.Popen(
        [path],
        env=os.environ | variables,
        stdin=source,
        stdout=given[0],
        stderr=given[1],
        start_new_session=True,
    )
    for number in {source, *given}:
        os.close(number)
    server = Running(process, out_bytes, log_bytes)
    for reader, target in kept:
        server.keep(reader, target)
    try:
        yield server
    finally:
        process.kill()
        process.wait()
        for thread in server.threads:
            thread.join()


def send(pipe: int, data: bytes) -> None:
    """
    Writes in a pipe. If the server is gone, or does not read, what it answered says so.

    Args:
        pipe (int): The side to write.
        data (bytes): The bytes.
    """
    os.set_blocking(pipe, False)
    with contextlib.suppress(BrokenPipeError):
        while data and select.select([], [pipe], [], LIMIT_S)[1]:
            data = data[os.write(pipe, data) :]


def small_pipe() -> tuple[int, int]:
    """
    Makes a pipe with room for one page.

    Returns:
        tuple[int, int]: The side to read and the side to write.
    """
    reader, writer = os.pipe()
    fcntl.fcntl(writer, fcntl.F_SETPIPE_SZ, PAGE)
    return reader, writer


def waiting_bytes(pipe: int) -> int:
    """
    Counts what is in a pipe.

    Args:
        pipe (int): The side to read.

    Returns:
        int: How many bytes nobody read yet.
    """
    return int.from_bytes(fcntl.ioctl(pipe, termios.FIONREAD, bytes(4)), sys.byteorder)


def memory_kib(process: subprocess.Popen[bytes]) -> int:
    """
    Reads the most memory that a program had.

    Args:
        process (subprocess.Popen[bytes]): The program.

    Returns:
        int: `VmHWM`, in KiB, or 0 if it is gone.
    """
    with open(f"/proc/{process.pid}/status") as file:
        return int(next((line.split()[1] for line in file if line.startswith("VmHWM")), 0))


# ---- The groups


def descriptors(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Starts it with one of its descriptors closed: no answer or line may go anywhere else.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The code, the output and the log.
    """
    for number in range(3):
        found: object = "it did not leave"
        with contextlib.suppress(subprocess.TimeoutExpired):
            ended = subprocess.run(
                ["sh", "-c", f'exec "$0" {number}<&-', path],
                env=os.environ | variables,
                input=HELLO if number else None,
                capture_output=True,
                timeout=LIMIT_S,
            )
            found = ended.returncode, ended.stdout, ended.stderr
        yield f"with no descriptor {number}", found, (1, b"", b"")


def files(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Gives it its whole input at once: in a file, where all is answered, and in a pipe whose writer
    is gone, where the first question ends it.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The code, the answers and the log.
    """
    whole = HELLO + request(1) + question(2) + request(3) + request(4, "tools/list").rstrip(b"\n")
    failed = "ERROR failed: data_freshness, PostgreSQL connection: "
    with tempfile.TemporaryFile() as file:
        file.write(whole)
        file.seek(0)
        with running(path, variables, os.dup(file.fileno())) as server:
            code = server.leaves()
        lines = [line if not line.startswith(failed) else failed for line in server.lines()]
        yield (
            "a file",
            (*code, server.ids(), lines),
            (
                0,
                True,
                [0, 1, 2, 3, 4],
                [STARTED, failed, ENDED],
            ),
        )
        yield "its question", NO_ANSWER.encode() in server.out, True
    reader, writer = os.pipe()
    send(writer, whole)
    os.close(writer)
    with running(path, variables, reader) as server:
        code = server.leaves()
    yield (
        "a pipe with no writer",
        (*code, server.ids(), server.lines()),
        (
            0,
            True,
            [0, 1],
            [STARTED, ENDED],
        ),
    )
    with running(path, variables, os.open(os.devnull, os.O_RDONLY)) as server:
        code = server.leaves()
    yield "/dev/null", (*code, server.ids(), server.lines()), (0, True, [], [STARTED, ENDED])


def pieces(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Writes the input in pieces, with lines at the limit of the size and far over it.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The answers, and the memory.
    """
    source, writer = os.pipe()
    with running(path, variables, source) as server:
        for byte in HELLO + request(1):
            send(writer, bytes([byte]))
        yield "one byte at a time", (server.answered(2), server.ids()), (True, [0, 1])
        before = memory_kib(server.process)
        for number, size in ((2, LONGEST), (3, LONGEST + 1), (4, 64 << 20)):
            send(writer, request(number)[:-1].ljust(size - 1) + b"\n")
        send(writer, request(5))
        came = server.answered(4)
        about = "lines of 64 KiB, of one more byte and of 64 MiB"
        yield about, (came, server.ids()), (True, [0, 1, 2, 5])
        grew = memory_kib(server.process) - before
        yield "at most 1 MiB more of memory after them", grew <= 1024, True
        send(writer, request(6)[:-1])
        os.close(writer)
        code = server.leaves()
    yield "a last line with no line break", (*code, server.ids()[-1:]), (0, True, [6])


def sockets(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Gives it sockets in the place of the pipes, as an assistant made with Node does.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The code, whether it was in time, the answers and the last line of the log.
    """
    ours, source = socket.socketpair()
    theirs, out = socket.socketpair()
    with running(path, variables, source.detach(), out.detach()) as server:
        server.keep(theirs.detach(), server.out)
        send(ours.fileno(), HELLO + request(1))
        came = server.answered(2)
        ours.shutdown(socket.SHUT_WR)
        code = server.leaves()
    ours.close()
    yield (
        "sockets, and the input ends",
        (came, *code, server.ids(), server.lines()),
        (True, 0, True, [0, 1], [STARTED, ENDED]),
    )

    def stuck(how: Callable[[socket.socket, socket.socket], object], limit_s: float) -> object:
        """
        Fills its output, does something and waits for it to leave.

        Args:
            how (Callable[[socket.socket, socket.socket], object]): What to do with our side of its
                input and of its output.
            limit_s (float): In how long it has to leave.

        Returns:
            object: Whether the output was full, the code, whether it was in time, and the last line
                of the log.
        """
        ours, source = socket.socketpair()
        theirs, out = socket.socketpair()
        out.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, PAGE)
        seen = out.dup()
        with (
            ours,
            theirs,
            seen,
            running(path, variables, source.detach(), out.detach()) as server,
        ):
            send(ours.fileno(), LISTS)
            is_full = until(lambda: not select.select([], [seen], [], 0)[1])
            how(ours, theirs)
            code = server.leaves(limit_s)
        return is_full, *code, server.lines()[-1:]

    with ThreadPoolExecutor() as pool:
        by_input = pool.submit(stuck, lambda one, _: one.shutdown(socket.SHUT_WR), 7.0)
        by_reader = pool.submit(stuck, lambda _, one: one.close(), SOON_S)
    yield "full sockets, and the input ends", by_input.result(), (True, 0, True, [ENDED])
    yield "full sockets, and the reader leaves", by_reader.result(), (True, 0, True, [ENDED])


def full_output(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Reads its output slowly, or not at all.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The code, the answers and the last line of the log.
    """

    def stuck(how: Act, limit_s: float) -> object:
        """
        Fills its output, does something and waits for it to leave.

        Args:
            how (Act): What to do with the program and the pipe of its input.
            limit_s (float): In how long it has to leave.

        Returns:
            object: Whether the output was full, the code, whether it was in time, and the last line
                of the log.
        """
        source, writer = os.pipe()
        reader, out = small_pipe()
        # A file, since closing one twice does nothing, and never closes the pipe of another group.
        with io.FileIO(writer, "w") as pipe, running(path, variables, source, out) as server:
            send(writer, LISTS)
            is_full = until(lambda: waiting_bytes(reader) == PAGE)
            how(server.process, pipe)
            code = server.leaves(limit_s)
        os.close(reader)
        return is_full, *code, server.lines()[-1:]

    with ThreadPoolExecutor() as pool:
        by_signal = pool.submit(stuck, lambda one, _: one.send_signal(signal.SIGTERM), SOON_S)
        by_input = pool.submit(stuck, lambda _, pipe: pipe.close(), 7.0)
    yield "full, and SIGTERM", by_signal.result(), (True, 0, True, [SIGNAL])
    yield "full, and the input ends", by_input.result(), (True, 0, True, [ENDED])
    source, writer = os.pipe()
    reader, out = small_pipe()
    with running(path, variables, source, out) as server:
        send(writer, LISTS)
        os.close(writer)
        is_full = until(lambda: waiting_bytes(reader) == PAGE)
        server.keep(reader, server.out)
        code = server.leaves()
    yield (
        "full, the input ends, and somebody reads",
        (is_full, *code, server.ids()),
        (
            True,
            0,
            True,
            list(range(9)),
        ),
    )
    source, writer = os.pipe()
    reader, out = os.pipe()
    os.close(reader)
    with running(path, variables, source, out) as server:
        send(writer, HELLO)
        code = server.leaves()
    os.close(writer)
    yield "nobody reads", (*code, server.lines()), (0, True, [STARTED, ENDED])


def terminal(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Gives it a terminal as its input.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The code, the answers and the log.
    """
    for about in ("Ctrl+D", "the terminal closes"):
        ours, theirs = pty.openpty()
        with running(path, variables, theirs) as server:
            send(ours, HELLO + request(1))
            came = server.answered(2)
            if about == "Ctrl+D":
                send(ours, b"\x04")
            else:
                os.close(ours)
            code = server.leaves()
        if about == "Ctrl+D":
            os.close(ours)
        yield (
            about,
            (came, *code, server.ids(), server.lines()),
            (
                True,
                0,
                True,
                [0, 1],
                [STARTED, ENDED],
            ),
        )


def idle(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Sends a signal while it waits for a line.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The code and the log.
    """
    for which in (signal.SIGTERM, signal.SIGINT):
        source, writer = os.pipe()
        with running(path, variables, source) as server:
            send(writer, HELLO + request(1)[:20])
            came = server.answered(1)
            server.process.send_signal(which)
            code = server.leaves()
        os.close(writer)
        yield (
            f"{which.name} in the middle of a line",
            (came, *code, server.lines()),
            (
                True,
                0,
                True,
                [STARTED, SIGNAL],
            ),
        )


def lost_lines(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Gives it a log with no room, and one that nobody reads.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: The answers and the log.
    """
    refused = [question(number, "earthquake_counts") for number in range(1, 4)]
    source, writer = os.pipe()
    reader, log = os.pipe()
    room = fcntl.fcntl(log, fcntl.F_GETPIPE_SZ)
    os.write(log, b"x" * room)
    with running(path, variables, source, log=log) as server:
        send(writer, HELLO + refused[0] + refused[1])
        came = server.answered(3)
        os.read(reader, room)
        server.keep(reader, server.log)
        send(writer, refused[2])
        os.close(writer)
        code = server.leaves()
    yield (
        "a full log",
        (came, *code, server.ids(), server.lines()),
        (
            True,
            0,
            True,
            [0, 1, 2, 3],
            ["WARNING 3 log lines lost", NO_BY, ENDED],
        ),
    )
    source, writer = os.pipe()
    reader, log = os.pipe()
    os.close(reader)
    with running(path, variables, source, log=log) as server:
        send(writer, HELLO + refused[0])
        os.close(writer)
        code = server.leaves()
    yield "a log that nobody reads", (*code, server.ids()), (0, True, [0, 1])


def questions(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Ends it in the middle of a question, and asks for an answer of almost 1 MiB.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Not used: PostgreSQL has its own.

    Yields:
        Case: The code, the answers and the log.

    Raises:
        RuntimeError: As in `postgres`.
        psycopg.OperationalError: As in `postgres`.
    """
    with postgres("check-mcp", user="MCP") as (own, admin):
        admin.execute((FOLDER / "rows.sql").read_bytes())
        for about, last in (("the input ends", ENDED), ("SIGTERM", SIGNAL), ("both", SIGNAL)):
            yield (
                about,
                in_a_question(path, own, admin, about),
                (True, True, 0, True, [0, 1], [last]),
            )
        about = "a question that comes with the end does not go to PostgreSQL"
        yield about, not_asked(path, own, admin), (True, 0, True, [0, 1], True)
        yield from large(path, own, admin)


def in_a_question(path: str, variables: dict[str, str], admin: Admin, how: str) -> object:
    """
    Ends it while PostgreSQL waits for a lock.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.
        admin (Admin): The connection of the owner of the tables.
        how (str): `the input ends`, `SIGTERM` or `both`, which come while the server is stopped.

    Returns:
        object: Whether the first question was answered, whether the second one waited, the code,
            whether it was soon, the answers and the last line of the log.
    """
    source, writer = os.pipe()
    with running(path, variables, source) as server:
        send(writer, HELLO + question(1))
        came = server.answered(2)
        with admin.transaction():
            admin.execute("LOCK TABLE earthquakes")
            send(writer, question(2))
            waited = waits(
                admin,
                "SELECT count(*) > 0 FROM pg_locks WHERE NOT granted",
            )
            if how == "both":
                server.process.send_signal(signal.SIGSTOP)
            if how != "SIGTERM":
                os.close(writer)
            if how != "the input ends":
                server.process.send_signal(signal.SIGTERM)
            server.process.send_signal(signal.SIGCONT)
            code = server.leaves()
        if how == "SIGTERM":
            os.close(writer)
    return came, waited, *code, server.ids(), server.lines()[-1:]


def not_asked(path: str, variables: dict[str, str], admin: Admin) -> object:
    """
    Sends a question and the end at once, with a connection open and the table locked. If the
    question went out, its session would stay behind, waiting for the lock.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.
        admin (Admin): The connection of the owner of the tables.

    Returns:
        object: Whether the first question was answered, the code, whether it was soon, the answers,
            and whether no session waited for the lock.
    """
    source, writer = os.pipe()
    with running(path, variables, source) as server:
        send(writer, HELLO + question(1))
        came = server.answered(2)
        with admin.transaction():
            admin.execute("LOCK TABLE earthquakes")
            server.process.send_signal(signal.SIGSTOP)
            send(writer, question(2))
            os.close(writer)
            server.process.send_signal(signal.SIGCONT)
            code = server.leaves()
            sessions = "SELECT count(*) FROM pg_stat_activity WHERE usename = 'tremor_mcp'"
            waiting = "SELECT count(*) FROM pg_locks WHERE NOT granted"
            until(lambda: one(admin, sessions) == 0 or one(admin, waiting))
            is_free = one(admin, waiting) == 0
    return came, *code, server.ids(), is_free


def large(path: str, variables: dict[str, str], admin: Admin) -> Iterator[Case]:
    """
    Asks many times for an answer of almost 1 MiB.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.
        admin (Admin): The connection of the owner of the tables.

    Yields:
        Case: The size of the answers, and the memory.
    """
    row = admin.execute(
        "UPDATE earthquakes SET place = repeat('x', 1048000) WHERE event_id ="
        " (SELECT min(event_id) FROM earthquakes) RETURNING event_id"
    ).fetchone()
    assert row is not None
    asked = [
        question(number, "get_earthquake", json.dumps({"event_id": row[0]}))
        for number in range(1, 21)
    ]
    source, writer = os.pipe()
    with running(path, variables, source) as server:
        send(writer, HELLO + b"".join(asked))
        came = server.answered(21)
        memory = memory_kib(server.process)
        os.close(writer)
        code = server.leaves()
    sizes = {len(line) > 1_048_000 for line in bytes(server.out).splitlines()[1:]}
    yield (
        "20 answers of almost 1 MiB",
        (came, *code, server.ids(), sizes),
        (
            True,
            0,
            True,
            list(range(21)),
            {True},
        ),
    )
    print(f"the most memory with them: {memory} KiB")
    yield "the memory with them", memory <= MEMORY_KIB, True


def start(path: str, variables: dict[str, str]) -> Iterator[Case]:
    """
    Measures the time from the start of the program to its first answer. It runs alone.

    Args:
        path (str): The path of the program.
        variables (dict[str, str]): Its settings.

    Yields:
        Case: Whether the slowest of 10 is fast enough.
    """
    times = []
    for _ in range(10):
        source, writer = os.pipe()
        send(writer, HELLO)
        begin = time.monotonic()
        with running(path, variables, source) as server:
            server.answered(1)
            times.append(time.monotonic() - begin)
        os.close(writer)
    print(f"from the start to the first answer: at most {max(times) * 1000:.0f} ms")
    yield "the time to start", max(times) < START_S, True


GROUPS: list[Group] = [
    descriptors,
    files,
    pieces,
    sockets,
    full_output,
    terminal,
    idle,
    lost_lines,
    questions,
    start,
]


def main() -> int:
    """
    Runs the groups with the names that the command has, or all of them, and shows each case.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.

    Raises:
        SystemExit: As in `named`.
        RuntimeError: As in `questions`.
        psycopg.OperationalError: As in `questions`.
    """
    path, chosen = os.path.abspath(sys.argv[1]), named(GROUPS, sys.argv[2:])
    # Nobody listens in this port, so a question gets its answer at once.
    variables = {PASSWORD: "made-up", PORT: str(free_ports(1)[0])}
    together = [one for one in chosen if one is not start]
    with ThreadPoolExecutor() as pool:
        done = list(pool.map(lambda one: list(one(path, variables)), together))
    if start in chosen:
        done.append(list(start(path, variables)))
    return verdict([case for cases in done for case in cases])


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
