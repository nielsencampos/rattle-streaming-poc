"""
Test Check Run

The check that runs the proved loop against a broker that fails must accept a right client and
refuse a wrong one. A small Python client takes its place, since the real one needs the compiler of
Rattle, and small scripts take the place of `strace` and `gdb`, which the CI may not have.
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

import check_run

# Does what the reader does, with the same lines, for the cases that need no answer of `strace`.
PROGRAM = f"""#!{sys.executable}
import os, select, signal, socket, struct, sys, time
port, path, start, partition, longest, plan, slow = sys.argv[1:]
port, partition, longest = int(port), int(partition), int(longest)
asleep, awake = os.pipe()
os.set_blocking(awake, False)
signal.set_wakeup_fd(awake)
signal.signal(signal.SIGTERM, lambda *_: None)
CLIENT = struct.pack(">h", 6) + b"tremor"
QUAKES = struct.pack(">h", 6) + b"quakes"
lines, calls = "", 0
if os.path.exists(path):
    start, lines = open(path).read().split("\\n", 1)
saved = asked = None if start == "earliest" else int(start)
wait, number, missing = 100, 0, None

class Fault(Exception):
    pass

class Over(Exception):
    pass

def say(line):
    print(line, file=sys.stderr, flush=True)

def pause(ms):
    if select.select([asleep], [], [], ms / 1000)[0]:
        raise Over("signal in a wait")

def receive(server, api, count):
    data = b""
    while len(data) < count:
        if asleep in select.select([asleep, server], [], [], 15)[0]:
            raise Fault(f"request {{api}} signal")
        try:
            part = server.recv(count - len(data))
        except OSError as error:
            raise Fault(f"request {{api}} lost {{error.errno}}")
        if not part:
            raise Fault(f"request {{api}} closed")
        data += part
    return data

def request(server, sent, api, version, body):
    message = struct.pack(">hhi", api, version, sent) + CLIENT + body
    if select.select([asleep], [], [], 0)[0]:
        raise Fault(f"request {{api}} signal")
    try:
        server.sendall(struct.pack(">i", len(message)) + message)
    except OSError as error:
        raise Fault(f"request {{api}} lost {{error.errno}}")
    size = struct.unpack(">i", receive(server, api, 4))[0]
    response = receive(server, api, size)
    came = struct.unpack(">i", response[:4])[0]
    if came != sent:
        raise Fault(f"request {{api}} {{sent}} not {{came}}")
    return response[4:]

def offset(server, sent, when):
    asks = struct.pack(">ii", -1, 1) + QUAKES + struct.pack(">iiq", 1, 0, when)
    return struct.unpack(">q", request(server, sent, 2, 1, asks)[-8:])[0]

def records(data, first):
    found, lowest = [], 0
    while data:
        base, size = struct.unpack(">qi", data[:12])
        if base < lowest:
            raise Fault(f"batch {{base}} below {{lowest}}")
        body, data = data[12:12 + size], data[12 + size:]
        if b"\\xff" in body[-4:]:
            raise Fault("request 1 unreadable")
        control, last = struct.unpack(">hi", body[9:15])
        lowest = first_after = base + last + 1
        found += [
            (at, f"{{at}} value-{{at}}\\n") for at in range(base, first_after)
            if not control and at >= first and f"value-{{at}}".encode() + b"\\0" in body
        ]
    return found, lowest

def save(found, first, after):
    global saved, asked, lines, calls
    again = 0, 500
    while found:
        say(f"save {{first}} {{after}}: {{len(found)}} records")
        time.sleep(int(slow) / 1000)
        letter = plan[calls % len(plan)]
        calls += 1
        half = len(found) // 2
        count = dict(z=0, t=half, x=half).get(letter, len(found))
        upto = after if count == len(found) else found[count][0] if count else first
        lines += "".join(line for _, line in found[:count])
        with open(path + ".new", "w") as file:
            file.write(f"{{upto}}\\n" + lines)
        os.rename(path + ".new", path)
        progress, first, found, saved, asked = upto > first, upto, found[count:], upto, upto
        if letter == "x":
            raise Over("told 120")
        if letter in "zta":
            again = (1, 1000) if progress else (again[0] + 1, min(30000, again[1] * 2))
            say(f"again {{again[0]}} in {{again[1]}}: saved {{upto}}")
            pause(again[1])
    asked = after

def serve(server):
    global asked, wait, number, missing
    server.setblocking(False)
    server.connect_ex(("127.0.0.1", port))
    signalled, came, _ = select.select([asleep], [server], [], 9)
    if signalled:
        raise Fault("connect signal")
    if error := server.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
        raise Fault(f"connect lost {{error}}")
    server.settimeout(9)
    request(server, 1, 18, 3, b"")
    request(server, 2, 3, 4, struct.pack(">i", 1) + QUAKES + b"\\0")
    say("connected 9092")
    sent = 3
    if asked is None:
        asked = offset(server, sent, -2)
        sent += 1
    while True:
        part = struct.pack(">iiiib", -1, longest, 1, 65536, 0) + struct.pack(">i", 1) + QUAKES
        body = request(server, sent, 1, 4, part + struct.pack(">iiqi", 1, 0, asked, 65536))
        sent += 1
        throttle, topics = struct.unpack(">ii", body[:8])
        if not topics:
            raise Fault(f"quota {{throttle}}")
        code = struct.unpack(">h", body[24:26])[0]
        if code == 1:
            low, high = offset(server, sent, -2), offset(server, sent + 1, -1)
            raise Over(f"out of range {{low}} to {{high}}, {{low - asked}} gone")
        found, after = records(body[50:], asked)
        wait, number = 100, 0
        if after:
            save(found, asked, after)
            asked = after

def forever():
    global wait, number
    while True:
        server = socket.socket()
        try:
            serve(server)
        except Fault as fault:
            why = str(fault)
        finally:
            server.close()
        if why.endswith("signal"):
            raise Over(f"signal in {{why}}")
        if "unreadable" in why or " not " in why or "below" in why:
            raise Over(f"fault {{why}}")
        now = min(30000, max(wait, int(why[6:]))) if why.startswith("quota") else wait
        number += 1
        say(f"retry {{number}} in {{now}}: {{why}}")
        wait = min(5000, wait * 2)
        pause(now)

refused = (
    f"refused partition {{partition}}" if partition < 0
    else f"refused offset {{saved}}" if saved is not None and saved < 0
    else f"refused max wait {{longest}}" if longest < 1 else ""
)
why = refused
if not refused:
    try:
        forever()
    except Over as over:
        why = str(over)
        say("stopping: " + ("told" if why.startswith("told") else why))
none = lambda value: "none" if value is None else value
say(f"end saved {{none(saved)}} asked {{none(asked)}}: {{why}}")
os._exit(0)
"""

SOCKET = "socket(AF_INET, SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK, IPPROTO_IP) = 5"
CLOSE = "close(5) = 0"
EVENT = 'write(2, "retry 1 in 100: connect lost 111"..., 33) = 33'
RENAME = 'renameat2(AT_FDCWD, "kept.new", AT_FDCWD, "kept", 0) = 0'
# Writes the calls that it is told to, and runs the program below it. When it has to kill the
# program before one of the first calls, it kills it a little later.
STRACE = """#!/bin/sh
wanted="$*"
while [ "$1" != -o ]; do shift; done
log=$2
shift 2
while [ "${1#/}" = "$1" ]; do shift; done
cat > "$log" <<'END'
MADE
END
"$@" &
pid=$!
trap 'kill $pid' TERM
case $wanted in *SIGKILL:when=[123]\\ *) sleep 0.2; kill -9 $pid ;; esac
wait $pid
wait $pid
"""


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    The right client, and a `strace` that saw the right calls.

    Args:
        tmp_path (Path): Where they are written.
        monkeypatch (pytest.MonkeyPatch): Puts the folder first in the PATH.
    """
    write(tmp_path / "strace", STRACE.replace("MADE", "\n".join([SOCKET, CLOSE, EVENT, RENAME])))
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setattr(check_run, "ROUNDS_S", 1.0)
    monkeypatch.setattr(check_run, "WORKERS", 2)
    # Python starts slowly, so nothing has to come at once.
    monkeypatch.setattr(check_run, "LATE_S", 5.0)
    program = tmp_path / "reader"
    write(program, PROGRAM)
    monkeypatch.setattr(sys, "argv", ["check_run.py", str(program), "1"])
    return program


def write(path: Path, content: str) -> None:
    """
    Writes a program.

    Args:
        path (Path): The file.
        content (str): What goes in it.
    """
    path.write_text(content)
    path.chmod(0o755)


def use_cases(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """
    Leaves only these cases, as new. With no name, all but the longest and those that need an answer
    of `strace` or `gdb`.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts the cases in place.
        names (str): The names of the cases.
    """
    cases = [
        replace(case, seconds=(0, 20), problems=[])
        for case in check_run.CASES
        if case.name in names
        or not (names or case.inject or case.clock_fails or case.seconds[1] > 15)
    ]
    monkeypatch.setattr(check_run, "CASES", cases)


def test_the_right_client_passes(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    No case, and no kill, may refuse a client that does what the specification says.

    Args:
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Makes the cases new.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    use_cases(monkeypatch)

    code = check_run.main()

    said = capsys.readouterr().out
    assert (code, "WRONG" in said) == (0, False), said


GROWS = "a good Fetch starts the waits again, also with nothing in it"
SAME = "the same offset again after a lost connection"
MEMORY = "SIGTERM in the wait of the function, with records in memory"


@pytest.mark.parametrize(
    ("case", "right", "wrong", "problem"),
    [
        (GROWS, "wait, number = 100, 0\n        if", "if", "it said 'retry 3 in 400"),
        (GROWS, "    pause(now)", "    pause(0 * now)", "took 0."),
        (
            SAME,
            'part + struct.pack(">iiqi", 1, 0, asked',
            'part + struct.pack(">iiqi", 1, 0, asked - number',
            "in place of",
        ),
        (SAME, 'say("connected', 'say("connected 1"); say("connected', "it said 'connected 1'"),
        (MEMORY, "os._exit(0)\n", "os._exit(3)\n", "exit code 3"),
        (MEMORY, "    pause(again[1])", "    time.sleep(60)", "it did not end"),
        (
            "a negative partition",
            "why = refused\n",
            "why = refused; request(socket.create_connection"
            '(("127.0.0.1", port)), 1, 1, 4, bytes(12) + struct.pack(">iq", 0, 9))\n',
            "asked from",
        ),
        ("an offset that is gone", ", offset(server, sent + 1, -1)", ", 42", "it asked 1 times"),
    ],
)
def test_a_wrong_client_is_refused(
    case: str,
    right: str,
    wrong: str,
    problem: str,
    client: Path,
    monkeypatch: pytest.MonkeyPatch,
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
    """
    assert right in PROGRAM
    write(client, PROGRAM.replace(right, wrong))
    use_cases(monkeypatch, case)
    monkeypatch.setattr(check_run, "HUNG_AFTER_S", 2.0)
    (one,) = check_run.CASES
    one.seconds = (0, 3)

    check_run.check(str(client), one)

    assert problem in " ".join(one.problems)


@pytest.mark.parametrize(
    ("right", "wrong", "problem"),
    [
        # The offset goes first, and the records come after it.
        (
            '    with open(path + ".new", "w")',
            "    before = open(path).read() if os.path.exists("
            'path) else "0\\n"\n        open(path, "w").write(f"{upto}\\n" + before.split("\\n",'
            ' 1)[1]); time.sleep(0.2)\n        with open(path + ".new", "w")',
            "the file has",
        ),
        (
            "found, after = records(body[50:], asked)",
            "found, after = records(body[50:], asked); found = found[1:]",
            "the file has",
        ),
    ],
)
def test_a_client_that_loses_records_is_refused(
    right: str, wrong: str, problem: str, client: Path
) -> None:
    """
    An offset that goes on before the records, or without one of them, is seen after a kill.

    Args:
        right (str): The part of the client that is changed.
        wrong (str): What takes its place.
        problem (str): What the check must say.
        client (Path): The right client, which is broken here.
    """
    assert right in PROGRAM
    write(client, PROGRAM.replace(right, wrong))

    found = [check_run.killed_before_call(str(client), ("poll", number))[1] for number in (1, 2)]
    found += check_run.killed_at_random(str(client), 3, time.monotonic() + 5)[1]

    assert any(problem in wrong for wrong in found)


def test_a_client_that_goes_back_is_refused(client: Path) -> None:
    """
    A saved offset never goes back.

    Args:
        client (Path): Where the wrong client is written.
    """
    write(client, '#!/bin/sh\n[ -e "$2" ] && echo 7 > "$2" || echo 9 > "$2"\n')

    problems = check_run.killed_at_random(str(client), 1, time.monotonic() + 5)[1]

    assert problems


def test_a_file_with_no_offset_is_refused(tmp_path: Path) -> None:
    """
    An empty file is what is left of a program that was killed while it wrote over the only one.

    Args:
        tmp_path (Path): Where the file goes.
    """
    write(tmp_path / "kept", "")

    assert check_run.is_whole(check_run.small_log(), tmp_path / "kept")[1] == "the file has ''"


def test_a_client_that_never_finishes_is_refused(
    client: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A client that saves nothing is stopped, and the check goes on.

    Args:
        client (Path): Where the wrong client is written.
        monkeypatch (pytest.MonkeyPatch): Gives a short patience.
    """
    write(client, "#!/bin/sh\nexec sleep 20\n")
    monkeypatch.setattr(check_run, "HUNG_AFTER_S", 1.0)

    assert check_run.killed_before_call(str(client), ("poll", 1))[1] == "poll 1: it never finished"


def test_a_client_that_ignores_sigterm_is_refused(
    client: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A client that saved everything has to leave after SIGTERM.

    Args:
        client (Path): Where the wrong client is written.
        monkeypatch (pytest.MonkeyPatch): Gives a short patience.
    """
    write(client, "#!/bin/sh\ntrap '' TERM\necho 15 > \"$2\"\nwhile :; do sleep 1; done\n")
    monkeypatch.setattr(check_run, "HUNG_AFTER_S", 1.0)
    log = check_run.small_log()

    wrong = check_run.finish(
        [str(client), "0", str(client.parent / "kept")], log, client.parent / "kept"
    )

    assert wrong == "it did not leave after SIGTERM"


def test_a_file_that_never_changes_is_refused(
    client: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    With no kill before the file changes, the check says so.

    Args:
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Takes that call away.
    """
    monkeypatch.setattr(check_run, "calls_made", lambda _: [("poll", 1)])
    with ThreadPoolExecutor(1) as pool:
        problems = check_run.check_kills(str(client), pool)[1]

    assert problems == ["it was never killed before the file changes"]


@pytest.mark.parametrize(
    ("calls", "problem"),
    [
        ([SOCKET, EVENT], "came as oe"),
        ([SOCKET, CLOSE, CLOSE, EVENT], "came as occe"),
        ([SOCKET, EVENT, CLOSE], "came as oec"),
        ([SOCKET, CLOSE, EVENT, EVENT, EVENT], "came as oceee"),
        ([SOCKET, CLOSE, SOCKET, CLOSE, EVENT], "came as ococe"),
        ([SOCKET, CLOSE, EVENT, "poll([{fd=-1}], 2, 0) = 0 (Timeout)"], "it waited for 0 ms"),
    ],
)
def test_wrong_calls_are_refused(calls: list[str], problem: str) -> None:
    """
    A connection closes once and has one event, after it.

    Args:
        calls (list[str]): What `strace` saw.
        problem (str): What the check must say.
    """
    case = check_run.Case("", [])

    check_run.check_calls(case, calls)

    assert problem in " ".join(case.problems)


def test_the_clock_is_broken_by_gdb(tmp_path: Path) -> None:
    """
    The third reading of the clock fails after its call returns, which is the sixth stop.

    Args:
        tmp_path (Path): Where the script goes.
    """
    said = check_run.command(["reader"], check_run.Case("", [], clock_fails=3), tmp_path)

    script = (tmp_path / "gdb").read_text()
    assert (said[0], said[-1]) == ("gdb", "reader")
    assert script.split("clock_gettime\n")[1].count("continue") == 7


def test_the_crc_is_the_public_one() -> None:
    """The value that every CRC32C gives for these nine digits."""
    assert check_run.crc32c(b"123456789") == 0xE3069283
