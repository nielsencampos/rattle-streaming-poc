"""
Test Check Save

The two checks that save with the proved client must accept a right one and refuse a wrong one:
against a fake server, and against a real PostgreSQL. `fake_saver.py` takes the place of the client,
since the real one needs the compiler of Rattle, and a small script the place of `strace`, which the
CI may not have.
"""

import re
import sys
import threading
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

import check_kills
import check_postgres
import check_save
from doc_files import ROOT
from test_check_connect import AGAIN, CLOSE, CONNECT, SOCKET, STRACE, write

FAKE = (Path(__file__).parent / "fake_saver.py").read_text(encoding="utf-8")
START = f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {str(ROOT / 'scripts')!r})\n"


def give(folder: Path, text: str, calls: list[str]) -> Path:
    """
    Write the client, and a `strace` that says what it saw.

    Args:
        folder (Path): Where they go.
        text (str): The client.
        calls (list[str]): What `strace` says.

    Returns:
        Path: The client.
    """
    write(folder / "strace", STRACE.replace("MADE", "\n".join(calls)))
    write(folder / "saver", START + text)
    return folder / "saver"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    The right client.

    Args:
        tmp_path (Path): Where it is written.
        monkeypatch (pytest.MonkeyPatch): Puts the folder first in the PATH.

    Returns:
        Path: Where the client is.
    """
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    program = give(tmp_path, FAKE, [SOCKET, CONNECT, CLOSE, AGAIN])
    monkeypatch.setattr(sys, "argv", ["check.py", str(program)])
    return program


def use_cases(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """
    Leaves only these cases, or all that need no answer of `strace`, with one cut in every ten.
    Python starts slowly, so none has a time to keep, and none repeats more than 3 times.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts the cases in place.
        *names (str): The names of the cases, or none for all of them.
    """
    every = [
        replace(
            case,
            seconds=(0, 20),
            times=min(case.times, 3),
            late=dict.fromkeys(case.late, 1.5 if case.signal_after else 0.35),
            sockets=1,
            header_only=False,
        )
        for case in check_save.cases()
        if case.name in names or not (names or case.inject or (case.cut or 0) % 10)
    ]
    monkeypatch.setattr(check_save, "cases", lambda: every)


def test_the_right_client_passes_every_case(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    No case may refuse a client that does what the specification says.

    Args:
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Leaves the cases that need no `strace`.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    use_cases(monkeypatch)

    code = check_save.main()

    said = capsys.readouterr().out
    assert (code, "WRONG" in said) == (0, False), said


def test_a_slow_client_gets_the_signal_when_it_is_ready(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The signal waits for the request of its step. A busy computer once started the client so slowly
    that the signal came first, and killed it.

    Args:
        client (Path): The right client, made slow here.
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write(client, START + "import time\ntime.sleep(2)\n" + FAKE)
    use_cases(monkeypatch, "SIGTERM in the opening")

    assert (check_save.main(), "1 of 1 cases" in capsys.readouterr().out) == (0, True)


@pytest.mark.parametrize(
    ("case", "right", "wrong", "problem"),
    [
        ("all goes well", "os._exit(0)", "os._exit(1)", "exit code 1"),
        ("500 that save", "line.socket.close()", "line.socket.detach()", "same descriptors: false"),
        ("no answer to COMMIT", 'else f"not known: ', 'else f"not saved: ', "not saved: timed out"),
        ("SIGTERM in COMMIT", "line.signals, []", "line.signals, line.signals", "known: signal"),
        ("an offset that somebody moved", '.endswith(" 1")', '.startswith("U")', "command 0"),
        ("all goes well", "first, count)[4]", "first + 1, count)[4]", "it sent [b'"),
        ("no events", "line.say(GOODBYE)", "pass", "the server got 3 requests"),
        (
            "two questions, in any order",
            "ask(line, run(name",
            'ask(line, run("question"',
            "it sent [b'",
        ),
        (
            "the name of a command",
            "if name not in questions()",
            "if False",
            "the server got 3 requests",
        ),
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
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    assert right in FAKE
    write(client, START + FAKE.replace(right, wrong))
    use_cases(monkeypatch, case)

    assert check_save.main() == 1
    assert problem in capsys.readouterr().out


HEARS = "poll([{fd=5, events=POLLOUT}, {fd=3, events=POLLIN}], 2, 9) = 1"
DEAF = "poll([{fd=5, events=POLLOUT}, {fd=-1}], 2, 9) = 1"
SAYS = 'sendto(5, "P", 1, MSG_DONTWAIT, NULL, 0) = 1'
GOODBYE = r'sendto(5, "X\0\0\0\4", 5, MSG_DONTWAIT, NULL, 0) = 5'


@pytest.mark.parametrize(
    ("calls", "header_only", "problem"),
    [
        ([HEARS, SAYS, SAYS, SAYS, DEAF, SAYS, SAYS, SAYS, HEARS, SAYS, DEAF, GOODBYE], False, ""),
        ([HEARS, SAYS, SAYS, SAYS, SAYS], False, "it waited for the wrong descriptors"),
        ([DEAF, SAYS], False, "it waited for the wrong descriptors"),
        ([HEARS, SAYS, HEARS, GOODBYE], False, "it waited for the wrong descriptors"),
        ([r'recvfrom(5, "Z\0\0\0\3", 5, MSG_DONTWAIT, NULL, NULL) = 5'], True, ""),
        (['recvfrom(5, "abc", 95, MSG_DONTWAIT, NULL, NULL) = 3'], True, "it asked for more"),
        ([CLOSE], False, "it closed the socket 2 times"),
    ],
)
def test_a_wrong_call_is_refused(
    calls: list[str],
    header_only: bool,
    problem: str,
    client: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    A client that ends well, but after calls that it must not make, does not pass.

    Args:
        calls (list[str]): What `strace` saw between the opening and the end.
        header_only (bool): Nothing may be read after the first 5 bytes.
        problem (str): What the check must say, or nothing if they are right.
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    give(client.parent, FAKE, [SOCKET, CONNECT, *calls, CLOSE, AGAIN])
    use_cases(monkeypatch, "all goes well")
    check_save.cases()[0].header_only = header_only

    assert check_save.main() == int(bool(problem))
    assert problem in capsys.readouterr().out


def test_the_right_client_saves_in_a_real_postgres(
    client: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    PostgreSQL does what ADRs 33 and 35 suppose, also with a client that is not ours.

    Args:
        client (Path): The right client.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    code = check_postgres.main()

    said = capsys.readouterr().out
    assert (code, "WRONG" in said) == (0, False), said


def test_a_wrong_end_is_refused_with_a_real_postgres(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A client that says "not saved" when nobody knows does not pass.

    Args:
        client (Path): The right client, which is broken here.
        monkeypatch (pytest.MonkeyPatch): Leaves one part of the check, and one try.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write(client, START + FAKE.replace('else f"not known: ', 'else f"not saved: '))

    def nothing(*_arguments: object) -> Iterator[tuple[str, object, object]]:
        """
        Check nothing.

        Args:
            *_arguments (object): Not used.

        Yields:
            tuple[str, object, object]: Nothing: there is no case.
        """
        yield from ()

    parts = (
        "right_entries",
        "refused_entries",
        "unsigned",
        "plain",
        "refused",
        "chosen",
        "cut",
        "gap",
    )
    for part in (*parts, "by_index"):
        monkeypatch.setattr(check_postgres, part, nothing)
    monkeypatch.setattr(check_postgres, "WAIT_S", 0.1)

    assert check_postgres.main() == 1
    wrong = "WRONG: the time ends after COMMIT: offset [0-9]+; not saved: timed out"
    assert re.search(wrong, capsys.readouterr().out)


REASON = 'return None, f"not open: {reason(error)}"'


@pytest.mark.parametrize(
    ("right", "wrong", "problem"),
    [
        (REASON, REASON.replace("None", "Line(int(sys.argv[1]), asleep).connect()"), "connected"),
        ('raise Ended(f"password {code}" if code else "unproven")', "return", "asks for nothing"),
        (
            "    if code != 10 or b",
            '    if code == 3:\n        line.say(message(b"p", b"clear"))\n    if code != 10 or b',
            "it only said who it is",
        ),
        ("4096 <= int(parts[3]) <= 100_000", "int(parts[3])", "100001 iterations"),
        ("{str(before == after).lower()}", "{PASSWORD}", "a password with the 95 printable bytes"),
        ("enable_seqscan=off", "enable_seqscan=on", "if the client asks: off"),
    ],
)
def test_a_wrong_entry_is_refused_with_a_real_postgres(
    right: str,
    wrong: str,
    problem: str,
    client: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    A client that tries again, that needs no signature, that takes any number of iterations, that
    shows a password, or that asks for the wrong setting does not pass.

    Args:
        right (str): The part of the client that is changed.
        wrong (str): What takes its place.
        problem (str): The case that must see it.
        client (Path): The right client, which is broken here.
        monkeypatch (pytest.MonkeyPatch): Leaves the part about the password.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    assert right in FAKE
    write(client, START + FAKE.replace(right, wrong))
    for part in ("plain", "refused", "chosen", "cut", "unknown", "gap", "same_key"):
        monkeypatch.setattr(check_postgres, part, lambda *_: iter(()))
    monkeypatch.setattr(check_postgres, "SALTS", 2)

    assert check_postgres.main() == 1
    assert re.search(f"WRONG: .*{problem}", capsys.readouterr().out)


def test_a_client_that_never_connects_ends_the_wait() -> None:
    """
    The two proxies end with the program, also when it left before it connected. Without that, a
    broken client would hold the check forever, and not be refused.
    """
    heard, before = bytearray(), threading.active_count()
    with check_postgres.listening(1, heard), check_kills.cutting(1, "it arrived"):
        pass

    assert (bytes(heard), threading.active_count()) == (b"", before)
