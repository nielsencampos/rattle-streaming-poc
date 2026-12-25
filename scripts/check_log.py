"""Runs the program that writes log lines with each kind of standard error, and checks every byte.

The proof says which system calls `write` makes and which bytes it hands to Linux. This says that
Linux answers as the specification supposes: it never waits for a pipe that is full or that nobody
reads, and what comes out is only whole lines, with the time of this computer. `expected_line` is a
second definition of a line, in Python, which `testdata/log-lines.json` is compared with too.
`strace` shows the calls and gives the answers that are hard to provoke. It does not see the clock,
which is read with no system call, so a clock that Linux refuses is not tested. Each case has its
own program and its own pipe or file, so all run at the same time, and none waits for a fixed time.
Needs `strace`, and takes about a second.
"""

import datetime
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

# Only a program that waits forever takes this long.
HUNG_AFTER_S = 20.0
LAST_MS = 253_402_300_799_999
EPOCH = datetime.datetime(1970, 1, 1)
LEVELS = ("INFO", "WARNING", "ERROR")
EVIL = b"refused\n2026-12-25T18:59:03.123Z ERROR stopped \x1b[31m\\ Petr\xc3\xb3polis \xff"
LONG = b"\xfe" * 600
CALLS = "poll,write"
ASKS = "poll([{fd=2, events=POLLOUT}], 1, 0)"


def expected_line(time_ms: int, level: str, text: bytes) -> str:
    """Writes the line that the decision 45 asks for."""
    moment = EPOCH + datetime.timedelta(milliseconds=min(time_ms, LAST_MS))
    shown = "".join(
        chr(byte) if 32 <= byte <= 126 and byte != ord("\\") else f"\\x{byte:02x}"
        for byte in text[:512]
    )
    dots = "..." if len(text) > 512 else ""
    return f"{moment.isoformat(timespec='milliseconds')}Z {level} {shown}{dots}\n"


def milliseconds(stamp: str) -> int:
    """Reads the time of a line as milliseconds since 1970."""
    moment = datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ")
    return round((moment - EPOCH) / datetime.timedelta(milliseconds=1))


@dataclass
class Told:
    """What a program did: what it said of itself, and how it ended."""

    said: str
    code: int


def tell(
    program: str,
    error: int | None,
    text: bytes,
    times: int,
    level: int = 0,
    inject: str | None = None,
) -> tuple[Told, list[str]]:
    """Runs the program with this standard error, or with none, and gives the calls it made on it.

    `inject` is what `strace` answers in the place of Linux, or an empty text to only look. With
    `None` it does not run, since it gives a program without a standard error one of its own.
    """
    command = [program, str(level), str(times)]
    with tempfile.TemporaryDirectory() as folder:
        trace = Path(folder) / "calls"
        if error is None:
            command = ["/bin/sh", "-c", 'exec "$0" "$@" 2>&-', *command]
        elif inject is not None:
            rules = [f"--inject={inject}"] if inject else []
            command = ["strace", "-qq", "-o", str(trace), "-e", f"trace={CALLS}", *rules, *command]
        done = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=error,
            env={**os.environb, b"TELLER_TEXT": text},
            timeout=HUNG_AFTER_S,
            check=False,
        )
        calls = trace.read_text().splitlines() if trace.exists() else []
    return Told(done.stdout.decode(), done.returncode), calls


def judge(told: Told, went: str) -> list[str]:
    """Compares what the program said with what it had to say."""
    expected = Told(f"{went}\n", 0)
    return [] if told == expected else [f"it gave {told}, not {expected}"]


def read_all(pipe: int) -> bytes:
    """Reads what is in a pipe that nobody writes any more."""
    with os.fdopen(pipe, "rb") as reader:
        return reader.read()


def right_lines(data: bytes, level: str, text: bytes, since: int) -> list[str]:
    """Checks that there are only whole lines, each with a time between `since` and now."""
    until, last = time.time_ns() // 1_000_000, since
    for line in data.decode("ascii").splitlines(keepends=True):
        try:
            at = milliseconds(line.split(" ")[0])
        except ValueError:
            return [f"no time in {line[:60]!r}"]
        if line != expected_line(at, level, text):
            return [f"a wrong line: {line[:200]!r}"]
        if not last <= at <= until:
            return [f"the time {at} is not from {last} to {until}"]
        last = at
    return []


def to_a_reader(program: str, text: bytes, level: int = 0) -> list[str]:
    """Writes three lines on a pipe that somebody reads."""
    since = time.time_ns() // 1_000_000
    reader, writer = os.pipe()
    told, _ = tell(program, writer, text, 3, level)
    os.close(writer)
    data = read_all(reader)
    problems = judge(told, "3 of 3") + right_lines(data, LEVELS[level], text, since)
    return problems + ([] if data.count(b"\n") == 3 else ["there are not three lines"])


def fill(writer: int) -> int:
    """Fills a pipe, and says how many bytes that took."""
    os.set_blocking(writer, False)
    size = 0
    try:
        while True:
            size += os.write(writer, b"x" * 4096)
    except BlockingIOError:
        os.set_blocking(writer, True)  # as it is for a program that does not ask
        return size


def full(program: str) -> list[str]:
    """Nobody reads, and the pipe is full: the lines are lost, and the program goes on."""
    reader, writer = os.pipe()
    size = fill(writer)
    told, _ = tell(program, writer, EVIL, 3)
    os.close(writer)
    same = len(read_all(reader)) == size
    return judge(told, "0 of 3") + ([] if same else ["something was added"])


def fills_up(program: str) -> list[str]:
    """Nobody reads, and the longest lines fill the pipe: only whole ones are there."""
    since = time.time_ns() // 1_000_000
    reader, writer = os.pipe()
    told, _ = tell(program, writer, LONG, 200, 1)
    os.close(writer)
    data = read_all(reader)
    count = data.count(b"\n")
    problems = [] if 0 < count < 200 else [f"{count} lines went out"]
    return problems + judge(told, f"{count} of 200") + right_lines(data, LEVELS[1], LONG, since)


def nobody(program: str) -> list[str]:
    """The other end of the pipe is closed."""
    reader, writer = os.pipe()
    os.close(reader)
    told, _ = tell(program, writer, EVIL, 3)
    os.close(writer)
    return judge(told, "0 of 3")


def no_descriptor(program: str) -> list[str]:
    """The program starts with no standard error, and opens nothing."""
    told, _ = tell(program, None, EVIL, 3)
    return judge(told, "0 of 3")


def no_space(program: str) -> list[str]:
    """A disk with no space."""
    with open("/dev/full", "wb") as error:
        told, _ = tell(program, error.fileno(), EVIL, 3)
    return judge(told, "0 of 3")


def to_a_file(program: str) -> list[str]:
    """A file that had something already, which stays."""
    since = time.time_ns() // 1_000_000
    with tempfile.TemporaryFile("a+b") as error:
        error.write(b"before\n")
        error.flush()
        told, _ = tell(program, error.fileno(), EVIL, 3, 2)
        error.seek(0)
        data = error.read()
    kept = [] if data.startswith(b"before\n") and data.count(b"\n") == 4 else ["not 3 more lines"]
    after = data.removeprefix(b"before\n")
    return judge(told, "3 of 3") + kept + right_lines(after, LEVELS[2], EVIL, since)


def traced(program: str, inject: str, went: str, expected: list[str]) -> list[str]:
    """Writes one line under `strace`, and compares its calls."""
    reader, writer = os.pipe()
    told, calls = tell(program, writer, b"seen", 1, 0, inject)
    os.close(writer)
    os.close(reader)
    # The last call is the one of the test program, on its standard output.
    made = [re.sub(r"^(write\(\d+|poll\(.*?\)).*", r"\1", call) for call in calls[:-1]]
    problems = [] if made == expected else [f"it called {made}, not {expected}"]
    return problems + judge(told, went)


def cases(program: str) -> dict[str, Callable[[], list[str]]]:
    """Lists every case, by its name."""
    both = [ASKS, "write(2"]
    return {
        "a reader": lambda: to_a_reader(program, b"batch saved"),
        "a text that wants another line": lambda: to_a_reader(program, EVIL, 1),
        "a text that is cut": lambda: to_a_reader(program, LONG, 2),
        "no text": lambda: to_a_reader(program, b""),
        "a full pipe": lambda: full(program),
        "a pipe that fills up": lambda: fills_up(program),
        "nobody reads": lambda: nobody(program),
        "no standard error": lambda: no_descriptor(program),
        "no space on the disk": lambda: no_space(program),
        "a file": lambda: to_a_file(program),
        "the calls": lambda: traced(program, "", "1 of 1", both),
        "a poll that fails": lambda: traced(program, "poll:error=ENOMEM", "0 of 1", [ASKS]),
        "an interruption": lambda: traced(program, "write:error=EINTR:when=1", "0 of 1", both),
        "a part of the line": lambda: traced(program, "write:retval=5:when=1", "0 of 1", both),
    }


def run(case: Callable[[], list[str]]) -> list[str]:
    """Runs one case, and says so if the program waits forever."""
    try:
        return case()
    except subprocess.TimeoutExpired:
        return [f"it did not end in {HUNG_AFTER_S:.0f} s"]


def main() -> int:
    """Runs every case at the same time, and says which are wrong."""
    if len(sys.argv) != 2:
        print("usage: check_log.py PROGRAM", file=sys.stderr)
        return 2
    every = cases(os.path.abspath(sys.argv[1]))
    with ThreadPoolExecutor(len(every)) as pool:
        results = list(pool.map(run, every.values()))
    for name, problems in zip(every, results, strict=True):
        print(f"{'WRONG' if problems else 'right'}: {name}{': ' if problems else ''}", end="")
        print("; ".join(problems))
    right = sum(not problems for problems in results)
    print(f"{right} of {len(every)} cases are right")
    return 0 if right == len(every) else 1


if __name__ == "__main__":
    sys.exit(main())
