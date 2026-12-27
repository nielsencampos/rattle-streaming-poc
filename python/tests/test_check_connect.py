"""
Test Check Connect

The check that opens connections with the proved client must accept a right one and refuse a wrong
one. A small Python client takes its place, since the real one needs the compiler of Rattle, and
small scripts take the place of `strace` and `gdb`, which the CI may not have.
"""

import socket
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest

import check_connect

# Does what the opener does, for the brokers of the cases: ApiVersions, Metadata and ListOffsets.
PROGRAM = f"""#!{sys.executable}
import os, select, signal, socket, struct, sys
port, ask, times = map(int, sys.argv[1:])
asleep, awake = os.pipe()
os.set_blocking(awake, False)
signal.set_wakeup_fd(awake)
signal.signal(signal.SIGTERM, lambda *_: None)
NAME = struct.pack(">h", 6) + b"tremor"
QUAKES = struct.pack(">h", 6) + b"quakes"
kept = []

def request(server, number, api, version, body, step):
    message = struct.pack(">hhi", api, version, number) + NAME + body
    try:
        server.sendall(struct.pack(">i", len(message)) + message)
        header = server.recv(4, socket.MSG_WAITALL)
        size = struct.unpack(">i", header)[0] if header else 0
        response = server.recv(size, socket.MSG_WAITALL) if size else b""
    except OSError as error:
        raise SystemError(f"request {{api}}: lost {{error.errno}}")
    if not response:
        raise SystemError(f"request {{api}}: closed")
    (came,) = struct.unpack(">i", response[:4])
    if came != number:
        raise SystemError(f"request {{api}}: asked {{number}}, came {{came}}")
    return response[4:]

def versions(body):
    code, count = struct.unpack(">hb", body[:3])
    if code == 35:
        found = [struct.unpack(">hhh", body[at:at + 6]) for at in range(6, len(body), 6)]
        needed = [(18, 3)]
    elif code:
        raise SystemError(f"request 18: code {{code}}")
    else:
        found = [struct.unpack(">hhh", body[3 + at * 7:9 + at * 7]) for at in range(count - 1)]
        needed = [(18, 3), (3, 4), (2, 1), (1, 4)]
    known = {{api: (low, high) for api, low, high in found}}
    for api, wanted in needed:
        low, high = known.get(api, (1, 0))
        if not low <= wanted <= high:
            said = f"accepted {{low}} to {{high}}" if api in known else "none informed"
            raise SystemError(f"api {{api}}: wanted {{wanted}}, {{said}}")

def place(body):
    (count,) = struct.unpack(">i", body[4:8])
    nodes = [struct.unpack(">i", body[8 + at * 17:12 + at * 17])[0] for at in range(count)]
    topic = body[8 + count * 17 + 9 + 4 + 4:]
    (code, size) = struct.unpack(">hh", topic[:4])
    if topic[4:4 + size] != b"quakes":
        raise SystemError("request 3: something else")
    part, index, leader = struct.unpack(">hii", topic[4 + size + 5:4 + size + 15])
    if code:
        raise SystemError(f"request 3: code {{code}}")
    if index:
        raise SystemError("no partition 0 of 1")
    if part:
        raise SystemError(f"request 3: code {{part}}")
    if count != 1:
        raise SystemError(f"{{count}} brokers")
    if nodes != [leader]:
        raise SystemError(f"leader {{leader}}, broker {{nodes[0]}}")

def offset(server, number, time):
    asked = struct.pack(">ii", -1, 1) + QUAKES + struct.pack(">iiq", 1, 0, time)
    code, _, found = struct.unpack(">hqq", request(server, number, 2, 1, asked, 2)[-18:])
    if code:
        raise SystemError(f"request 2: code {{code}}")
    if found < 0:
        raise SystemError(f"offset {{found}}")
    return found

def talk(server):
    server.setblocking(False)
    server.connect_ex(("127.0.0.1", port))
    ready = select.select([asleep], [server], [], 3)
    if ready[0]:
        raise SystemError("connect: signal")
    if not ready[1]:
        raise SystemError("connect: timed out")
    if error := server.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
        raise SystemError(f"connect: lost {{error}}")
    server.settimeout(9)
    versions(request(server, 1, 18, 3, b"", 18))
    place(request(server, 2, 3, 4, struct.pack(">i", 1) + QUAKES + b"\\0", 3))
    if ask == 0:
        return "open, port 9092"
    if ask == 1:
        return f"starts at {{offset(server, 3, -2)}}"
    try:
        start, end = offset(server, 3, -2), offset(server, 4, -1)
    except SystemError:
        return "no numbers"
    wanted = ask - 2
    where = f"{{start - wanted}} gone" if wanted < start else "above" if wanted > end else "between"
    return f"{{start}} to {{end}}: {{where}}"

def once():
    server = socket.socket()
    try:
        return talk(server)
    except SystemError as error:
        return str(error)
    finally:
        server.close()

before = os.dup(0)
os.close(before)
for _ in range(1 if times == 60000 else times):
    last = once()
if times == 60000:
    last = "connect: itself"
after = os.dup(0)
same = str(before == after).lower()
sys.stderr.write(f"{{last}}; {{times - 1}} tries before, same descriptors: {{same}}")
sys.stderr.flush()
os._exit(0)
"""

# Writes the calls that it is told to, and then becomes the program.
STRACE = """#!/bin/sh
while [ "$1" != -o ]; do shift; done
log=$2
shift 2
while [ "${1#/}" = "$1" ]; do shift; done
cat > "$log" <<'END'
MADE
END
"$@"
"""
GDB = """#!/bin/sh
while [ "$1" != --args ]; do shift; done
shift
exec "$@"
"""
SOCKET = "socket(AF_INET, SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK, IPPROTO_IP) = 5"
CONNECT = "connect(5, {sa_family=AF_INET}, 16) = -1 EINPROGRESS (Operation now in progress)"
CLOSE = "close(5) = 0"
# The program opens one more at the end, with the same number.
AGAIN = "socket(AF_INET, SOCK_STREAM, IPPROTO_IP) = 5\nclose(5) = 0"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    The right client, a `strace` that saw the right calls and a `gdb` that changes nothing.

    Args:
        tmp_path (Path): Where they are written.
        monkeypatch (pytest.MonkeyPatch): Puts the folder first in the PATH.

    Returns:
        Path: Where the client is.
    """
    write(tmp_path / "strace", STRACE.replace("MADE", "\n".join([SOCKET, CONNECT, CLOSE, AGAIN])))
    write(tmp_path / "gdb", GDB)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    program = tmp_path / "opener"
    write(program, PROGRAM)
    monkeypatch.setattr(sys, "argv", ["check_connect.py", str(program)])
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
    Leaves only these cases, or all that need no answer of `strace`, as new. Python starts slowly,
    so none has a time to keep, and none repeats more than 3 times.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts the cases in place.
        *names (str): The names of the cases, or none for all of them.
    """
    cases = [
        replace(
            case,
            broker=replace(case.broker, asked=[]),
            seconds=(0, 20),
            times=min(case.times, 3),
            problems=[],
        )
        for case in check_connect.CASES
        if case.name in names or not (names or case.inject)
    ]
    monkeypatch.setattr(check_connect, "CASES", cases)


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

    code = check_connect.main()

    said = capsys.readouterr().out
    assert (code, "WRONG" in said) == (0, False), said


@pytest.mark.parametrize(
    ("case", "right", "wrong", "problem"),
    [
        ("it connects", "os._exit(0)", "os._exit(1)", "exit code 1"),
        ("it connects", "os._exit(0)", "import time; time.sleep(30 * (times < 9))", "exit code -9"),
        ("5,000 refused", "server.close()", "kept.append(server)", "same descriptors: false"),
        ("nobody listens", "connect: lost", "request 18: lost", "it ended with 'request 18: lost"),
        ("two brokers", "count != 1", "count < 1", "it ended with 'leader 1, broker 1"),
        ("no partition 0", "if index:", "if index > 1:", "it ended with '2 brokers"),
        (
            "an offset above the end",
            "offset(server, 4, -1)",
            "offset(server, 4, -2)",
            "it ended with '7 to 7: above",
        ),
        (
            "it connects",
            "    place(",
            '    request(server, 1, 18, 3, b"", 18)\n    place(',
            "the broker was asked for",
        ),
        ("it connects", "times == 60000:\n    last", "times == 9:\n    last", "no socket was"),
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
    monkeypatch.setattr(check_connect, "HUNG_AFTER_S", 2)

    assert check_connect.main() == 1
    assert problem in capsys.readouterr().out


@pytest.mark.parametrize(
    ("calls", "problem"),
    [
        ([SOCKET, CONNECT, AGAIN], "it closed the socket 0 times"),
        ([SOCKET, CONNECT, CLOSE, CLOSE, AGAIN], "it closed the socket 2 times"),
        ([SOCKET, CLOSE, CONNECT, AGAIN], "it closed the socket 1 times"),
        ([SOCKET, CONNECT, CONNECT, CLOSE, AGAIN], "it called connect again"),
        ([AGAIN], "it opened 0 sockets"),
        (
            [SOCKET, "poll([{fd=5, events=POLLOUT}], 2, 0) = 0 (Timeout)", CLOSE, AGAIN],
            "it waited for 0 ms",
        ),
    ],
)
def test_a_wrong_call_is_refused(
    calls: list[str],
    problem: str,
    client: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    A client that ends well, but after calls that it must not make, does not pass.

    Args:
        calls (list[str]): What `strace` saw.
        problem (str): What the check must say.
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write(client.parent / "strace", STRACE.replace("MADE", "\n".join(calls)))
    use_cases(monkeypatch, "it connects")

    assert check_connect.main() == 1
    assert problem in capsys.readouterr().out


def test_a_port_that_is_still_taken_is_refused(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    After a socket that was connected to itself, a server has to be able to take the port.

    Args:
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Says that the port is free before, and not after.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    use_cases(monkeypatch, "it connects")
    answers = iter([True, False])
    monkeypatch.setattr(check_connect, "is_free", lambda _: next(answers))

    assert check_connect.main() == 1
    assert "a server could not take the port" in capsys.readouterr().out


def test_a_row_that_linux_gives_twice_is_one_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    While sockets come and go, `/proc/net/tcp` may repeat rows. One more is still seen.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts the table with repeated rows in the place of the real
            one.
    """
    texts = []

    class Table:
        """The table of Linux, where the first reading has every row twice."""

        def __init__(self, name: str) -> None:
            """
            Keeps which table it is.

            Args:
                name (str): The file of the table.
            """
            self.path = Path(name)

        def read_text(self) -> str:
            """
            Gives the rows.

            Returns:
                str: All the lines of the file. The first time, they come twice.
            """
            texts.append(self.path.read_text())
            return texts[-1] * 2 if len(texts) == 1 else texts[-1]

    monkeypatch.setattr(check_connect, "Path", Table)
    came = threading.Event()
    with socket.create_server(("127.0.0.1", 0), backlog=0) as listener:
        port = listener.getsockname()[1]
        with check_connect.full(port, came.set), socket.socket() as one_more:
            assert not came.wait(0.1)
            one_more.setblocking(False)
            one_more.connect_ex(("127.0.0.1", port))
            assert came.wait(5)
