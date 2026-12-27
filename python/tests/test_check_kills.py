"""
Test Check Kills

The check that kills the client and PostgreSQL must accept a right client and refuse one that lies
about a batch. `fake_saver.py` takes the place of the Rattle one, and a small script the place of
`strace`: it kills the program before its first call, or just after its last one. The PostgreSQL is
a real one.
"""

import sys
from pathlib import Path

import pytest

import check_kills
from test_check_connect import write
from test_check_save import FAKE, START

STRACE = """#!/bin/sh
out=$3
when=
while [ "${1#/}" = "$1" ] || [ "$1" = "$out" ]; do
  case "$1" in *when=*) when="${1##*=}" ;; esac
  shift
done
case "$when" in
  "") printf 'sendto(1) = 1\\nsendto(1) = 1\\n' > "$out" && exec "$@" ;;
  1) exit 137 ;;
  *) exec "$@" 2> /dev/null ;;
esac
"""


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    The right client, with less time and fewer batches. Python starts slowly, so it lives longer.

    Args:
        tmp_path (Path): Where it is written.
        monkeypatch (pytest.MonkeyPatch): Puts the folder first in the PATH, and changes the times.

    Returns:
        Path: Where the client is.
    """
    write(tmp_path / "strace", STRACE)
    write(tmp_path / "saver", START + FAKE)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setattr(sys, "argv", ["check_kills.py", str(tmp_path / "saver"), "1"])
    monkeypatch.setattr(check_kills, "ROUNDS_S", 12.0)
    monkeypatch.setattr(check_kills, "LIVES_S", (2.0,))
    monkeypatch.setattr(check_kills, "OUTAGES", ("restart", "process", "kill"))
    monkeypatch.setattr(check_kills, "CALM_S", (0.5, 1.0))
    monkeypatch.setattr(check_kills, "END", 50)
    monkeypatch.setattr(check_kills, "DEATHS", 0)
    return tmp_path / "saver"


def test_the_right_client_keeps_every_event_once(
    client: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    Nothing is lost or repeated. With so few batches, two slow programs may never meet, and the
    false `strace` never kills in the middle: only those two lines may be wrong.

    Args:
        client (Path): The right client.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    check_kills.main()

    lines = capsys.readouterr().out.splitlines()
    may_be = ("batches, ", " 0 of them with rows written")
    wrong = [
        line
        for line in lines
        if line.startswith("WRONG") and not any(words in line for words in may_be)
    ]
    assert (wrong, len(lines)) == ([], 29)


@pytest.mark.parametrize(
    ("right", "wrong", "problem"),
    [
        ('else f"not known: ', 'else f"not saved: ', "WRONG: COMMIT, it arrived: not saved"),
        ('not tag.endswith(" 1")', "not tag", "WRONG: with the WHERE, it ends: offset 0; saved"),
    ],
)
def test_a_client_that_lies_is_refused(
    right: str,
    wrong: str,
    problem: str,
    client: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    A client that says "not saved" when nobody knows, or that does not look at the rows, is seen.

    Args:
        right (str): The part of the client that is changed.
        wrong (str): What takes its place.
        problem (str): What the check must say.
        client (Path): The right client, which is broken here.
        monkeypatch (pytest.MonkeyPatch): Leaves the groups where each step is chosen.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    assert right in FAKE
    write(client, START + FAKE.replace(right, wrong))
    for group in ("by_chance", "without_server"):
        monkeypatch.setattr(check_kills, group, lambda *_: [])
    monkeypatch.setattr(check_kills, "END", 10)

    assert check_kills.main() == 1
    assert problem in capsys.readouterr().out
