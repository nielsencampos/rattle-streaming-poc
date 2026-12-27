"""
Test Check Client

The check that runs the proved client must accept a right one and refuse a wrong one. A small Python
client takes its place, since the real one needs the compiler of Rattle, and a small script takes
the place of `strace`, which the CI may not have.
"""

import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest

import check_client

# Does what the probe does: one request, one time limit, and a signal that ends the wait.
PROGRAM = f"""#!{sys.executable}
import os, select, signal, socket, struct, sys, time
port, size, limit_ms, limit, number = map(int, sys.argv[1:])
asleep, awake = os.pipe()
os.set_blocking(awake, False)
signal.set_wakeup_fd(awake)
signal.signal(signal.SIGTERM, lambda *_: None)
server = socket.create_connection(("127.0.0.1", port))
server.setblocking(False)
request = (bytes(range(251)) * (size // 251 + 1))[:size]
deadline = time.monotonic() + limit_ms / 1000

def end(outcome, response=b""):
    sys.stdout.buffer.write(response)
    sys.stdout.flush()
    sys.stderr.write(outcome)
    sys.stderr.flush()
    os._exit(0)

def wait(event):
    left = deadline - time.monotonic()
    poll = select.poll()
    poll.register(number or server.fileno(), event)
    poll.register(asleep, select.POLLIN)
    found = dict(poll.poll(max(left, 0) * 1000))
    if asleep in found:
        end("signal, pending 15")
    if select.POLLNVAL in found.values():
        end("descriptor")
    if not found or left <= 0:
        end("timed out")

def receive(size):
    done = b""
    while len(done) < size:
        wait(select.POLLIN)
        part = server.recv(min(size - len(done), 65536))
        if not part:
            end("closed")
        done += part
    return done

try:
    left = memoryview(request)
    while left:
        wait(select.POLLOUT)
        left = left[server.send(left):]
    size = struct.unpack(">i", receive(4))[0]
    if not 4 <= size <= limit:
        end(f"size {{size}} of {{limit}}")
    end("whole", receive(size))
except OSError as error:
    end(f"lost {{error.errno}}")
"""

# Writes the calls that it is told to, each with the time, and then becomes the program.
STRACE = """#!/bin/sh
while [ "$1" != -o ]; do shift; done
log=$2
shift 2
sed "s/^/$(date +%s.%N) /" > "$log" <<'END'
MADE
END
exec "$@"
"""
FEW_CALLS = "poll([{fd=3}], 2, 1000) = 0 (Timeout)"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    The right client and a `strace` that saw one call, both ready to run.

    Args:
        tmp_path (Path): Where they are written.
        monkeypatch (pytest.MonkeyPatch): Puts the folder first in the PATH.

    Returns:
        Path: Where the client is.
    """
    write(tmp_path / "strace", STRACE.replace("MADE", FEW_CALLS))
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    program = tmp_path / "probe"
    write(program, PROGRAM)
    monkeypatch.setattr(sys, "argv", ["check_client.py", str(program)])
    return program


def write(path: Path, text: str) -> None:
    """
    Writes a program.

    Args:
        path (Path): The file.
        text (str): What goes in it.
    """
    path.write_text(text)
    path.chmod(0o755)


def use_cases(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """
    Leaves only these cases, or all, as new. Python starts slowly, so none has a longest time.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts the cases in place.
        *names (str): The names of the cases, or none for all of them.
    """
    cases = [
        replace(case, seconds=(case.seconds[0], 9), ended=threading.Event(), problems=[])
        for case in check_client.CASES
        if not names or case.name in names
    ]
    monkeypatch.setattr(check_client, "CASES", cases)


def test_the_right_client_passes_every_case(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    No case may refuse a client that does what the specification says.

    Args:
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Makes the cases new.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    use_cases(monkeypatch)

    code = check_client.main()

    assert (code, "WRONG" in capsys.readouterr().out) == (0, False)


@pytest.mark.parametrize(
    ("case", "right", "wrong", "problem"),
    [
        ("a small response", "receive(size))", "receive(size)[1:])", "it gave 99 bytes"),
        ("a small response", "[:size]", "[:size][::-1]", "did not get the request"),
        ("a small response", "os._exit(0)", "os._exit(1)", "exit code 1"),
        ("a small response", "deadline = ", "time.sleep(9)\ndeadline = ", "exit code -9"),
        ("size 3", "4 <= size", "0 <= size", "it ended with 'whole'"),
        ("silence", "limit_ms / 1000", "limit_ms / 2000", "it took 0."),
    ],
)
def test_a_wrong_client_is_refused(
    case: str,
    right: str,
    wrong: str,
    problem: str,
    client: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    Each kind of mistake is seen, with its reason.

    Args:
        case (str): The case that must see it.
        right (str): The part of the client that is changed.
        wrong (str): What takes its place.
        problem (str): What the check must say.
        client (Path): The right client, which is broken here.
        monkeypatch (pytest.MonkeyPatch): Leaves one case, and a short patience.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    assert right in PROGRAM
    write(client, PROGRAM.replace(right, wrong))
    use_cases(monkeypatch, case)
    monkeypatch.setattr(check_client, "HUNG_AFTER_S", 2)

    assert check_client.main() == 1
    assert problem in capsys.readouterr().out


@pytest.mark.parametrize(
    ("calls", "problem"),
    [
        ("\n".join([FEW_CALLS] * 5), "it made 5 calls"),
        ("poll([{fd=3}], 2, 0) = 0 (Timeout)", "it waited for 0 ms"),
        ("--- SIGPIPE {si_signo=SIGPIPE} ---", "a SIGPIPE was sent"),
    ],
)
def test_a_wrong_call_is_refused(
    calls: str,
    problem: str,
    client: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    A client that ends well, but after calls that it must not make, does not pass.

    Args:
        calls (str): What `strace` saw.
        problem (str): What the check must say.
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write(client.parent / "strace", STRACE.replace("MADE", calls))
    use_cases(monkeypatch, "silence for 5 ms")

    assert check_client.main() == 1
    assert problem in capsys.readouterr().out


def test_a_slow_client_gets_the_signal_when_it_is_ready(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The signal waits until the client connects.

    Args:
        client (Path): The right client, made slow here.
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    first, rest = PROGRAM.split("\n", 1)
    write(client, f"{first}\nimport time; time.sleep(1)\n{rest}")
    use_cases(monkeypatch, "SIGTERM in a receive")

    assert (check_client.main(), "1 of 1 cases" in capsys.readouterr().out) == (0, True)
