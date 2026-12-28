"""
Test Check Login

The check that enters with a password must accept a right client and refuse a wrong one.
`fake_saver.py` takes the place of the client, since the real one needs the compiler of Rattle, and
a small script the place of `strace`, which the CI may not have.
"""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

import check_login
from test_check_connect import AGAIN, CLOSE, CONNECT, SOCKET
from test_check_save import FAKE, give

DRAWN = r'getrandom("\x01"..., 18, GRND_NONBLOCK) = 18'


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
    program = give(tmp_path, FAKE, [DRAWN, SOCKET, CONNECT, CLOSE, AGAIN])
    monkeypatch.setattr(sys, "argv", ["check.py", str(program)])
    return program


def use_cases(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """
    Leaves only these cases, or all that need no answer of `strace`, with one cut in every ten.
    Python starts slowly, so none has a time to keep, and none repeats more than 3 times. The false
    `strace` always saw one socket, so the cases with none run twice, which is without it.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts the cases in place.
        *names (str): The names of the cases, or none for all of them.
    """
    every = [
        replace(
            case,
            seconds=(0, 20),
            times=min(case.times, 3) if case.sockets else 2,
            randoms=1,
        )
        for case in check_login.cases()
        if case.name in names or not (names or case.inject or (case.cut or 0) % 10)
    ]
    monkeypatch.setattr(check_login, "cases", lambda: every)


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

    code = check_login.main()

    said = capsys.readouterr().out
    assert (code, "WRONG" in said) == (0, False), said


UNSIGNED = "if authentication(line) != (12, signature) or authentication(line)[0]:"


@pytest.mark.parametrize(
    ("case", "right", "wrong", "problem"),
    [
        ("another signature", UNSIGNED, "if [authentication(line)] == 0:", "after the login"),
        ("200 logins", "os.getrandom(18)", "bytes(18)", "it used a random text twice"),
        ("all goes well", "os.getrandom(18)", "os.getrandom(15)", "it began with"),
        ("all goes well", 'line.say(message(b"p", proof))',
         'line.say(message(b"p", proof[::-1]))',
         "it proved with"),
        ("an empty password", '"[ -~]+"', '"[ -~]*"', "it connected 2 times"),
        ("a wrong password", 'return None, f"not open: {reason(error)}"',
         'return start(asleep) if line.deadline else (None, "")', "exit code"),
        ("another random text", 'raise Ended("exchange: nonce")',
         'raise Ended(f"exchange: {nonce.decode()}")', "it said a secret"),
        ("all goes well", 'prepared(event, question, moves, *sys.argv[11:])]', "b'']",
         "after the login"),
    ],
)  # fmt: skip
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
    give(client.parent, FAKE.replace(right, wrong), [DRAWN, SOCKET, CONNECT, CLOSE, AGAIN])
    use_cases(monkeypatch, case)

    assert check_login.main() == 1
    assert problem in capsys.readouterr().out


def test_a_second_random_text_is_refused(
    client: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A client that asks Linux twice for one connection does not pass.

    Args:
        client (Path): The right client.
        monkeypatch (pytest.MonkeyPatch): Leaves one case.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    give(client.parent, FAKE, [DRAWN, DRAWN, SOCKET, CONNECT, CLOSE, AGAIN])
    use_cases(monkeypatch, "all goes well")

    assert check_login.main() == 1
    assert "it asked for random bytes 2 times" in capsys.readouterr().out
