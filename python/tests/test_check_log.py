"""
Test Check Log

The check of the log lines must accept a right program and refuse a wrong one, and its definition of
a line must give the examples of `testdata/log-lines.json`. `fake_teller.py` takes the place of the
program, since the real one needs the compiler of Rattle, and a small script the place of `strace`,
which the CI may not have.
"""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

import check_log
from doc_files import ROOT
from test_check_connect import STRACE, write

EXAMPLES: list[dict[str, Any]] = json.loads(
    (ROOT / "testdata" / "log-lines.json").read_text(encoding="utf-8")
)["examples"]
FAKE = (Path(__file__).parent / "fake_teller.py").read_text(encoding="utf-8")
START = f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
SEEN = (
    "poll([{fd=2, events=POLLOUT}], 1, 0) = 1 ([{fd=2, revents=POLLOUT}])\n"
    'write(2, "2026-12-25T18:59:03.123Z INFO se"..., 35) = 35\n'
    'write(1, "1 of 1\\n", 7) = 7'
)
# These need the real `strace`, which gives answers in the place of Linux.
INJECTED = ("a poll that fails", "an interruption", "a part of the line")


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda one: one["name"])
def test_the_examples_are_the_ones_of_the_definition(example: dict[str, Any]) -> None:
    """
    Each example is what the check expects, and is one line of printable ASCII.

    Args:
        example (dict[str, Any]): One of them.
    """
    line = example["line"]
    text = bytes.fromhex(example["text_hex"])

    assert line == check_log.expected_line(example["time_ms"], example["level"], text)
    assert line.endswith("\n") and len(line) <= 2085
    assert all(" " <= letter <= "~" for letter in line[:-1])


def test_the_longest_line_is_an_example() -> None:
    """The examples reach the limit that the proof gives."""
    assert max(len(example["line"]) for example in EXAMPLES) == 2085


def give(
    folder: Path, monkeypatch: pytest.MonkeyPatch, text: str, *names: str, seen: str = SEEN
) -> None:
    """
    Writes the program and a `strace`, and leaves some cases, or all that need no real `strace`.

    Args:
        folder (Path): Where they go.
        monkeypatch (pytest.MonkeyPatch): Puts everything in place.
        text (str): The program.
        *names (str): The names of the cases, or none for all of them.
        seen (str): What `strace` says.
    """
    program = str(folder / "teller")
    left = {
        name: case
        for name, case in check_log.cases(program).items()
        if name in names or not (names or name in INJECTED)
    }
    write(folder / "strace", STRACE.replace("MADE", seen))
    write(folder / "teller", START + text)
    monkeypatch.setenv("PATH", str(folder), prepend=":")
    monkeypatch.setattr(check_log, "cases", lambda _: left)
    monkeypatch.setattr(sys, "argv", ["check_log.py", program])


def test_the_right_program_passes_every_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    No case may refuse a program that does what the decision says.

    Args:
        tmp_path (Path): Where the program goes.
        monkeypatch (pytest.MonkeyPatch): Puts it in place.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    give(tmp_path, monkeypatch, FAKE)

    code = check_log.main()

    said = capsys.readouterr().out
    assert (code, "11 of 11 cases" in said) == (0, True), said


@pytest.mark.parametrize(
    ("case", "right", "wrong", "problem"),
    [
        ("a full pipe", "!= [(2, select.POLLOUT)]", "== [(9, 9)]", "it did not end in"),
        ("a reader", "text).encode()", "text).encode() * 2", "there are not three lines"),
        ("a reader", "// 1_000_000", "// 1_000_000 - 3_600_000", "the time"),
        ("a reader", "text).encode()", "text)[1:].encode()", "no time in"),
        (
            "a text that wants another line",
            "text).encode()",
            "text.split()[0]).encode()",
            "a wrong line",
        ),
        ("a pipe that fills up", "return False", "return True", "it gave"),
        ("nobody reads", "return False", "sys.exit(3)", "it gave"),
        ("a file", "return os.write", "os.truncate(2, 0)\n        return os.write", "3 more lines"),
    ],
)
def test_a_wrong_program_is_refused(
    case: str,
    right: str,
    wrong: str,
    problem: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    Each kind of mistake is seen, with its reason.

    Args:
        case (str): The case that must see it.
        right (str): The part of the program that is changed.
        wrong (str): What takes its place.
        problem (str): What the check must say.
        tmp_path (Path): Where the program goes.
        monkeypatch (pytest.MonkeyPatch): Puts it in place.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    assert right in FAKE
    give(tmp_path, monkeypatch, FAKE.replace(right, wrong), case)
    if "did not end" in problem:
        monkeypatch.setattr(check_log, "HUNG_AFTER_S", 2.0)

    assert check_log.main() == 1
    assert problem in capsys.readouterr().out


@pytest.mark.parametrize(
    "seen",
    [
        SEEN.replace("1, 0) = 1 (", "1, 5) = 1 ("),  # it waits
        "\n".join(SEEN.splitlines()[1:]),  # it does not ask
        SEEN.replace("write(2", "write(1"),  # it is another descriptor
        SEEN.splitlines()[1] + "\n" + SEEN,  # it writes twice
    ],
)
def test_wrong_calls_are_refused(
    seen: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    The calls have to be the question, with no wait, and one write on the standard error.

    Args:
        seen (str): What `strace` says.
        tmp_path (Path): Where the program goes.
        monkeypatch (pytest.MonkeyPatch): Puts it in place.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    give(tmp_path, monkeypatch, FAKE, "the calls", seen=seen)

    assert check_log.main() == 1
    assert "it called" in capsys.readouterr().out


def test_it_needs_the_program(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    Without the program, it says how to use it.

    Args:
        monkeypatch (pytest.MonkeyPatch): Leaves the program out.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    monkeypatch.setattr(sys, "argv", ["check_log.py"])

    assert check_log.main() == 2
    assert "usage" in capsys.readouterr().err
