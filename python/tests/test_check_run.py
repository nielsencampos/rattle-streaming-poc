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

# Does what the reader does, for the cases that need no answer of `strace`.
PROGRAM = f"#!{sys.executable}\n" + (Path(__file__).parent / "fake_reader.py").read_text()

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

    Returns:
        Path: Where the client is.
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
        *names (str): The names of the cases.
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


def test_a_slow_client_gets_the_signal_when_it_is_ready(
    client: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    The signal in the connect waits until the client tries to connect.

    Args:
        client (Path): The right client, made slow here.
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
    """
    first, rest = PROGRAM.split("\n", 1)
    write(client, f"{first}\nimport time; time.sleep(2)\n{rest}")
    use_cases(monkeypatch, "SIGTERM in the connect")

    said = check_run.check(str(client), check_run.CASES[0])

    assert check_run.CASES[0].problems == [], said


GROWS = "a good Fetch starts the waits again, also with nothing in it"
SAME = "the same offset again after a lost connection"
AGAIN = "the function tries again"
IN_A_WAIT = "SIGTERM in the wait of a new try"
MEMORY = "SIGTERM in the wait of the function, with records in memory"


@pytest.mark.parametrize(
    ("case", "right", "wrong", "problem"),
    [
        (
            GROWS,
            "self.wait, self.number, self.missing = 100, 0, None\n        if",
            "if",
            "retry 3 in 400",
        ),
        (
            GROWS,
            "        self.pause(wait)",
            "        self.pause(0 * wait)",
            "closed' came back ",
        ),
        (AGAIN, "    self.pause(again[1])", "    self.pause(again[1] // 2)", "saved 7' came back "),
        (
            SAME,
            'part + struct.pack(">iiqi", 1, 0, start',
            'part + struct.pack(">iiqi", 1, 0, start - self.number',
            "in place of",
        ),
        (SAME, "    self.pause(wait)", "    say('retry'); self.pause(wait)", "it said 'retry'"),
        (SAME, 'say(f"save', 'say("save"); say(f"save', "it said 'save'"),
        (SAME, 'say(f"connected', 'say("connected 1"); say(f"connected', "it said 'connected 1'"),
        (MEMORY, "os._exit(0)\n", "os._exit(3)\n", "exit code 3"),
        (MEMORY, "    self.pause(again[1])", "    time.sleep(60)", "it did not end"),
        (
            "a negative partition",
            "    why = refused(client.saved)\n",
            "    why = refused(client.saved); request(socket.create_connection"
            '(("127.0.0.1", port)), 1, 1, 4, bytes(12) + struct.pack(">iq", 0, 9))\n',
            "asked from",
        ),
        ("an offset that is gone", ", offset(server, sent + 2, -1)", ", 42", "it asked 1 times"),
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
    ("case", "right", "wrong"),
    [
        (GROWS, "self.pause(wait)", "self.pause(0 * wait)"),
        (IN_A_WAIT, "self.pause(wait)", "self.pause(0 * wait)"),
        (AGAIN, "self.pause(again[1])", "self.pause(again[1] // 2)"),
    ],
)
def test_lines_that_are_read_late(
    case: str, right: str, wrong: str, client: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A busy machine reads a line when its wait is already going on. The right client passes all the
    same, and one that waits too little does not.

    Args:
        case (str): The case with the waits.
        right (str): The part of the client that waits.
        wrong (str): What takes its place in the wrong one.
        client (Path): The right client, which is broken here at the end.
        monkeypatch (pytest.MonkeyPatch): Makes the reading late.
    """
    tell = check_run.Story.tell

    def tell_late(story: check_run.Story, line: str) -> None:
        """
        Keeps a line of the program 120 ms after it came, and one of the broker at once.

        Args:
            story (check_run.Story): Where the lines are kept.
            line (str): The line. The ones of the broker start with `>`.
        """
        time.sleep(0 if line.startswith(">") else 0.12)
        tell(story, line)

    monkeypatch.setattr(check_run.Story, "tell", tell_late)
    use_cases(monkeypatch, case)
    (one,) = check_run.CASES
    check_run.check(str(client), one)

    assert one.problems == []

    write(client, PROGRAM.replace(right, wrong))
    check_run.check(str(client), one)

    assert "came back" in " ".join(one.problems)


@pytest.mark.parametrize(
    ("right", "wrong", "problem"),
    [
        # The offset goes first, and the records come after it.
        (
            '        with open(path + ".new", "w")',
            "        before = open(path).read() if os.path.exists("
            'path) else "0\\n"\n        open(path, "w").write(f"{upto}\\n" + before.split("\\n",'
            ' 1)[1]); time.sleep(0.2)\n        with open(path + ".new", "w")',
            "the file has",
        ),
        (
            "found, after = records(body[name + 26 :], start)",
            "found, after = records(body[name + 26 :], start); found = found[1:]",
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


def test_a_client_that_saves_nothing_ends_the_kills(
    client: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A client that leaves at once is refused, and does not hold the check.

    Args:
        client (Path): Where the wrong client is written.
        monkeypatch (pytest.MonkeyPatch): Gives a short patience.
    """
    write(client, "#!/bin/sh\n")
    monkeypatch.setattr(check_run, "STUCK_AFTER_S", 1.0)

    problems = check_run.killed_at_random(str(client), 1, time.monotonic() + 1)[1]

    assert problems == [f"it stayed at {check_run.FIRST}"]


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
        ([SOCKET, EVENT], "are oe"),
        ([SOCKET, CLOSE, CLOSE, EVENT], "are oxxe"),
        ([SOCKET, EVENT, CLOSE], "are oex"),
        ([SOCKET, CLOSE, EVENT, EVENT, EVENT], "are oxeee"),
        ([SOCKET, CLOSE, SOCKET, CLOSE, EVENT], "are oxoxe"),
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
