"""Runs the client's proved `ask` against a fake server on this computer, and checks how it ends.

The proof says which system calls `ask` makes, and what it does with each answer. This says that
Linux answers as the specification supposes. `strace` counts the calls, without those to the clock,
which don't enter the kernel, and `prlimit` keeps the memory small. It takes a few seconds.
"""

import contextlib
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

CALLS = "poll,sendto,recvfrom"
MIB = 1024 * 1024
HUNG_AFTER_S = 10.0


@dataclass
class Case:
    """One request, what the server does with it, and how it must end."""

    name: str
    serve: Callable[[socket.socket, Case], None]
    outcome: str
    request: int = 100
    limit_ms: int = 5000
    limit: int = 64 * MIB
    response: bytes = b""
    seconds: tuple[float, float] = (0, 2)
    most_calls: int | None = None
    most_memory: int | None = None
    signal_after: float | None = None
    socket_number: int = 0
    received: bytes = b""
    ended: threading.Event = field(default_factory=threading.Event)
    # Set when the program connected, so it is ready for a signal.
    held: threading.Event = field(default_factory=threading.Event, init=False)
    problems: list[str] = field(default_factory=list)


def message(size: int) -> bytes:
    """
    Gives the bytes that the probe sends, or a response with this many bytes.

    Args:
        size (int): How many bytes.

    Returns:
        bytes: The numbers from 0 to 250, again and again.
    """
    return (bytes(range(251)) * (size // 251 + 1))[:size]


def framed(body: bytes) -> bytes:
    """
    Puts the size in front, as Kafka does.

    Args:
        body (bytes): The message.

    Returns:
        bytes: Its size, in 4 bytes, and the message.
    """
    return struct.pack(">i", len(body)) + body


def take(client: socket.socket, case: Case, chunk: int = MIB, pause: float = 0) -> None:
    """
    Reads the whole request, perhaps slowly, and keeps it in the case.

    Args:
        client (socket.socket): The connection.
        case (Case): Says how many bytes to read, and gets them.
        chunk (int): How many bytes to ask for at once, at most.
        pause (float): How long to wait after each piece, in seconds.
    """
    parts = []
    left = case.request
    while left > 0 and (part := client.recv(min(chunk, left))):
        parts.append(part)
        left -= len(part)
        time.sleep(pause)
    case.received = b"".join(parts)


def reply(chunk: int) -> Callable[[socket.socket, Case], None]:
    """
    Makes a server that answers with the whole response, in pieces of this size.

    Args:
        chunk (int): How many bytes go in each piece, at most.

    Returns:
        Callable[[socket.socket, Case], None]: What the server does with a client.
    """

    def serve(client: socket.socket, case: Case) -> None:
        """
        Answers in pieces, and waits for the client to close.

        Args:
            client (socket.socket): The connection.
            case (Case): Has the response.
        """
        take(client, case)
        client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        data = framed(case.response)
        for start in range(0, len(data), chunk):
            client.sendall(data[start : start + chunk])
        client.recv(1)

    return serve


def slow_reader(client: socket.socket, case: Case) -> None:
    """
    Takes the request in small pieces, with pauses, and answers.

    Args:
        client (socket.socket): The connection.
        case (Case): Has the response.
    """
    take(client, case, chunk=256 * 1024, pause=0.005)
    client.sendall(framed(case.response))
    client.recv(1)


def raw(data: bytes, *, stay: bool) -> Callable[[socket.socket, Case], None]:
    """
    Makes a server that sends these bytes, and then closes or stays.

    Args:
        data (bytes): What it sends, as it is, with no size in front.
        stay (bool): Whether it waits for the client to close.

    Returns:
        Callable[[socket.socket, Case], None]: What the server does with a client.
    """

    def serve(client: socket.socket, case: Case) -> None:
        """
        Sends the bytes after the whole request.

        Args:
            client (socket.socket): The connection.
            case (Case): Gets the request.
        """
        take(client, case)
        client.sendall(data)
        if stay:
            client.recv(1)

    return serve


def silent(client: socket.socket, case: Case) -> None:
    """
    Takes the request and never answers.

    Args:
        client (socket.socket): The connection.
        case (Case): Gets the request.
    """
    take(client, case)
    client.recv(1)


def deaf(_: socket.socket, case: Case) -> None:
    """
    Never reads: the buffers fill, and the send can't end. The connection stays open until the
    program ended.

    Args:
        case (Case): Says when the program ended.
    """
    case.ended.wait(10)


def trickle(client: socket.socket, case: Case) -> None:
    """
    Sends one byte each 20 ms, for as long as the client is there.

    Args:
        client (socket.socket): The connection.
        case (Case): Gets the request.
    """
    take(client, case)
    for byte in framed(message(100_000)):
        client.sendall(bytes([byte]))
        time.sleep(0.02)


def reset(client: socket.socket, case: Case) -> None:
    """
    Drops the connection with an RST after a part of the request.

    Args:
        client (socket.socket): The connection.
        case (Case): Not used.
    """
    client.recv(10)
    client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))


def finish_and_reset(client: socket.socket, _: Case) -> None:
    """
    Says that it is done, and then drops what still comes: a send gives EPIPE, and a SIGPIPE.

    A program in Rattle starts by ignoring SIGPIPE, so it would live: strace says if one was sent.

    Args:
        client (socket.socket): The connection.
    """
    client.recv(10)
    client.shutdown(socket.SHUT_WR)
    time.sleep(0.05)


def close_early(client: socket.socket, _: Case) -> None:
    """
    Reads a part of the request and closes, with bytes still to be read.

    Args:
        client (socket.socket): The connection.
    """
    client.recv(10)


BIG = message(5 * MIB)
CASES = [
    Case("a small response", reply(MIB), "whole", response=message(100)),
    Case("byte by byte", reply(1), "whole", response=message(3000)),
    Case("pieces of 1,021 bytes", reply(1021), "whole", response=message(MIB)),
    Case("5 MiB at once", reply(8 * MIB), "whole", response=BIG),
    Case("a response of 4 bytes, the least", reply(MIB), "whole", response=b"abcd"),
    Case(
        "bytes after the response",
        raw(framed(b"abcd") + b"more", stay=True),
        "whole",
        response=b"abcd",
    ),
    Case("a response as large as the limit", reply(MIB), "whole", response=BIG, limit=len(BIG)),
    Case(
        "one byte over the limit",
        reply(MIB),
        f"size {len(BIG)} of {len(BIG) - 1}",
        response=BIG,
        limit=len(BIG) - 1,
    ),
    Case(
        "a request of 20 MiB, read slowly",
        slow_reader,
        "whole",
        request=20 * MIB,
        response=message(100),
    ),
    Case("size -1", raw(b"\xff\xff\xff\xff", stay=True), "size -1 of 67108864"),
    Case("the least int32", raw(b"\x80\0\0\0", stay=True), "size -2147483648 of 67108864"),
    Case("size 0", raw(b"\0\0\0\0", stay=True), "size 0 of 67108864"),
    Case("size 3", raw(b"\0\0\0\3abc", stay=True), "size 3 of 67108864"),
    Case(
        "a size of 2 GiB",
        raw(b"\x7f\xff\xff\xff", stay=True),
        "size 2147483647 of 67108864",
    ),
    Case(
        "an allowed size of 2 GiB with 10 bytes, then silence",
        raw(b"\x7f\xff\xff\xff" + b"x" * 10, stay=True),
        "timed out",
        limit_ms=300,
        seconds=(0.299, 0.4),
        limit=2**31 - 1,
        most_memory=512 * MIB,
    ),
    Case("closed before the size", raw(b"", stay=False), "closed"),
    Case("closed after 2 bytes of the size", raw(b"\0\0", stay=False), "closed"),
    Case("closed after the size", raw(b"\0\0\0\x0a", stay=False), "closed"),
    Case("closed in the middle", raw(b"\0\0\0\x0a12345", stay=False), "closed"),
    Case("reset in the middle of a send", reset, "lost 104", request=20 * MIB),
    Case("closed in the middle of a send", close_early, "lost 104", request=20 * MIB),
    Case(
        "a send that would get a SIGPIPE",
        finish_and_reset,
        "lost 32",
        request=20 * MIB,
        most_calls=4,
    ),
    # The last millisecond is where a wait of 0 ms would come, and Linux ends a long wait late.
    *(
        Case(f"silence for {ms} ms", silent, "timed out", limit_ms=ms, most_calls=4)
        for ms in range(1, 6)
    ),
    Case("silence", silent, "timed out", limit_ms=1000, seconds=(0.99, 1.1), most_calls=4),
    Case(
        "one byte each 20 ms",
        trickle,
        "timed out",
        limit_ms=1000,
        seconds=(0.99, 1.1),
        most_calls=110,
    ),
    Case(
        "a server that never reads",
        deaf,
        "timed out",
        request=20 * MIB,
        limit_ms=1000,
        seconds=(0.99, 1.1),
        most_calls=4,
    ),
    Case(
        "SIGTERM in a receive", silent, "signal, pending 15", signal_after=0.3, seconds=(0.3, 0.4)
    ),
    Case(
        "SIGTERM in a send",
        deaf,
        "signal, pending 15",
        request=20 * MIB,
        signal_after=0.3,
        seconds=(0.3, 0.4),
    ),
    Case(
        "SIGTERM while bytes keep coming",
        trickle,
        "signal, pending 15",
        signal_after=0.3,
        seconds=(0.3, 0.4),
    ),
    Case("a descriptor that is not open", silent, "descriptor", socket_number=77),
]


def accept(listener: socket.socket, case: Case) -> None:
    """
    Takes one client and serves it. A client that leaves early is what some cases want.

    Args:
        listener (socket.socket): Where the client comes in.
        case (Case): What to do with it. It is told when the client is there.
    """
    with contextlib.suppress(OSError):
        client, _ = listener.accept()
        case.held.set()
        with client:
            case.serve(client, case)


def started(
    program: str, port: int, case: Case, log: str, files: tuple[IO[bytes], IO[bytes]]
) -> subprocess.Popen[bytes]:
    """
    Starts the probe, with its calls counted or its memory limited if the case says so.

    Args:
        program (str): The path of the probe.
        port (int): Where the server is.
        case (Case): The numbers for the probe, and what is counted or limited.
        log (str): Where `strace` writes the calls.
        files (tuple[IO[bytes], IO[bytes]]): Where the standard output and the standard error go.

    Returns:
        subprocess.Popen[bytes]: The process, which is `strace` or `prlimit` if the case needs them.
    """
    numbers = [port, case.request, case.limit_ms, case.limit, case.socket_number]
    command = [program, *map(str, numbers)]
    if case.most_calls is not None:
        command = ["strace", "-qq", "-ttt", "-e", f"trace={CALLS}", "-o", log, *command]
    if case.most_memory is not None:
        command = ["prlimit", f"--as={case.most_memory}", *command]
    return subprocess.Popen(command, stdout=files[0], stderr=files[1])


def ending(process: subprocess.Popen[bytes]) -> int:
    """
    Waits for the end. A program that hangs is killed.

    Args:
        process (subprocess.Popen[bytes]): The probe.

    Returns:
        int: The exit code.
    """
    try:
        return process.wait(timeout=HUNG_AFTER_S)
    except subprocess.TimeoutExpired:
        process.kill()
        return process.wait()


def judge(case: Case, code: int, output: tuple[bytes, bytes], seconds: float) -> None:
    """
    Compares how it ended with how it had to end. What is wrong goes in the case.

    Args:
        case (Case): How it had to end.
        code (int): The exit code.
        output (tuple[bytes, bytes]): The standard output and the standard error.
        seconds (float): How long it took.
    """
    response, outcome = output[0], output[1].decode()
    low, high = case.seconds
    if code != 0 or not re.fullmatch(case.outcome, outcome):
        case.problems.append(f"it ended with {outcome!r} and exit code {code}")
    if response != (case.response if case.outcome == "whole" else b""):
        case.problems.append(f"it gave {len(response)} bytes, which are not the response")
    if case.outcome == "whole" and case.received != message(case.request):
        case.problems.append("the server did not get the request as it was")
    if not low <= seconds <= high:
        case.problems.append(f"it took {seconds:.3f} s")


def run(program: str, case: Case) -> str:
    """
    Runs one case. What is wrong goes in the case.

    Args:
        program (str): The path of the probe.
        case (Case): The case.

    Returns:
        str: A line about it: how it ended, how long it took and how many calls it made.
    """
    with (
        socket.create_server(("127.0.0.1", 0)) as listener,
        tempfile.TemporaryDirectory() as folder,
        tempfile.TemporaryFile() as out,
        tempfile.TemporaryFile() as err,
    ):
        listener.settimeout(3)
        server = threading.Thread(target=accept, args=(listener, case))
        server.start()
        log = Path(folder) / "calls"
        start = time.time()
        process = started(program, listener.getsockname()[1], case, str(log), (out, err))
        if case.signal_after is not None:
            case.held.wait(HUNG_AFTER_S)
            time.sleep(case.signal_after)
            process.send_signal(signal.SIGTERM)
        code = ending(process)
        end = time.time()
        case.ended.set()
        server.join()
        out.seek(0)
        err.seek(0)
        output = (out.read(), err.read())
        made = log.read_text().splitlines() if log.exists() else []
    # What the probe does before its first call, such as making a large request, is not the wait.
    seconds = end - (float(made[0].split()[0]) if made else start)
    if case.most_calls is not None and len(made) > case.most_calls:
        case.problems.append(f"it made {len(made)} calls")
    if any(re.search(r" poll\(.*, 0\) ", line) for line in made):
        case.problems.append("it waited for 0 ms, which is a turn for nothing")
    if any("SIGPIPE" in line for line in made):
        case.problems.append("a SIGPIPE was sent")
    judge(case, code, output, seconds)
    counted = f", {len(made)} calls" if made else ""
    return f"{output[1].decode()}, {seconds:.3f} s{counted}"


def main() -> int:
    """
    Runs every case.

    Returns:
        int: 1 if any went wrong, or 0.
    """
    program = os.path.abspath(sys.argv[1])
    failures = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        lines = list(pool.map(lambda case: run(program, case), CASES))
    for case, line in zip(CASES, lines, strict=True):
        failures += bool(case.problems)
        print(f"{'WRONG' if case.problems else 'ok'}: {case.name}: {line}")
        for problem in case.problems:
            print(f"    {problem}")
    print(f"{len(CASES) - failures} of {len(CASES)} cases")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
