"""
Test Check Try

The check of a try must accept a right program and refuse a wrong one, in a real PostgreSQL.
`fake_keeper.py` takes the place of the program, since the real one needs the compiler of Rattle. A
try has 2 seconds here, and not 8, so that the tests wait less.
"""

import re
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import check_try
from check_sql import Admin, Case, Group, group
from check_try import cuts, errors, limits, no_answer, offsets, places, signals, waiting
from test_check_sql import write

TRY = ("TRY_S = 8.0", "TRY_S = 2.0")
# What each break changes in the program, and the group of cases that sees it.
BREAKS = {
    "two offsets that do not follow": (" or row[0] != row[1] + 1", "", places),
    "the place of any topic": (
        'cast(LiteralString, SQL["place"])',
        'cast(LiteralString, SQL["place"].replace("AND partition", "OR partition"))',
        places,
    ),
    "the offset is not used": (
        "there, None if row is None else row[0])",
        "there, before)",
        offsets,
    ),
    "another log is tried again": ('return "another log" if there else ""', 'return ""', offsets),
    "a wrong password is tried again": ('"again" if passes else "stopped"', '"again"', errors),
    "a lost COMMIT is saved": ('return f"unsure: {told(error)}"', 'return "saved"', cuts),
    "the middle of a part is saved": (
        'return f"inside: {sum(offset < found for offset in offsets)} saved, next {found}"',
        'return "saved"',
        waiting,
    ),
    "a time for each step": (
        "return self.save(made)",
        "signal.setitimer(signal.ITIMER_REAL, TRY_S); return self.save(made)",
        limits,
    ),
    "a signal stops a transaction": (
        "self.hears = False\n        if row",
        "self.hears = True\n        if row",
        signals,
    ),
    "a signal does not stop the question": (
        "self.hears = True\n        if self.asked:",
        "self.hears = False\n        if self.asked:",
        no_answer,
    ),
}


def program(folder: Path, old: str = "", new: str = "") -> str:
    """
    Write the program with 2 seconds for each try, and perhaps with one thing changed.

    Args:
        folder (Path): Where it goes.
        old (str): What changes, or nothing.
        new (str): What takes its place.

    Returns:
        str: Its path.
    """
    path = Path(write(folder, old, new))
    text = path.read_text(encoding="utf-8")
    assert text.count(TRY[0]) == 1
    path.write_text(text.replace(*TRY), encoding="utf-8")
    return str(path)


@pytest.fixture(autouse=True)
def shorter(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Less time for a try, more for Python to end it, and fewer cuts.

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the numbers of the check.
    """
    monkeypatch.setattr(check_try, "TRY_S", 2.0)
    monkeypatch.setattr(check_try, "LATE_S", 1.2)
    monkeypatch.setattr(check_try, "STEP", 90)


def test_the_right_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    Every case is right with a program that does what the specification says.

    Args:
        tmp_path (Path): Where the program is written.
        monkeypatch (pytest.MonkeyPatch): Changes the command line.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    monkeypatch.setattr(sys, "argv", ["check_try.py", program(tmp_path)])
    code = check_try.main()
    said = capsys.readouterr().out
    assert code == 0, said
    assert re.search(r"^70 of 70 cases$", said, re.MULTILINE)


def test_a_wrong_program(tmp_path: Path) -> None:
    """
    Every break is seen by its group of cases. Each one has a PostgreSQL of its own, a few at the
    same time.

    Args:
        tmp_path (Path): Where the programs are written.
    """

    def seen(name: str) -> bool:
        """
        Whether some case went wrong.

        Args:
            name (str): Which break.

        Returns:
            bool: True if one did.
        """
        old, new, cases = BREAKS[name]
        folder = tmp_path / name.replace(" ", "-")
        folder.mkdir()
        which = name.replace(" ", "-").lower()
        results = group(cases, program(folder, old, new), which)
        # A program that broke says nothing, which would be another reason to go wrong.
        assert all(found != "" for _, found, _ in results), name
        return any(found != wanted for _, found, wanted in results)

    with ThreadPoolExecutor(3) as pool:
        found = dict(zip(BREAKS, pool.map(seen, BREAKS), strict=True))
    assert [name for name, was_seen in found.items() if not was_seen] == []


def test_only_the_groups_that_are_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    With a name, only that group runs, and one wrong case is enough for the check to fail.

    Args:
        tmp_path (Path): Stands for the program, which never runs.
        monkeypatch (pytest.MonkeyPatch): Changes the command line, and puts the wrong case in the
            place of the groups.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """

    def wrong(_path: str, _variables: dict[str, str], _admin: Admin) -> Iterator[Case]:
        """
        Gives a case that went wrong.

        Args:
            _path (str): Not used.
            _variables (dict[str, str]): Not used.
            _admin (Admin): Not used.

        Yields:
            Case: The case.
        """
        yield "a case", 1, 2

    def alone(_cases: Group, path: str) -> list[Case]:
        """
        Runs the case with no PostgreSQL.

        Args:
            _cases (Group): Not used: there is one name, so one group.
            path (str): The program.

        Returns:
            list[Case]: The case.
        """
        return list(wrong(path, {}, None))  # type: ignore[arg-type]

    monkeypatch.setattr(check_try, "group", alone)
    monkeypatch.setattr(sys, "argv", ["check_try.py", str(tmp_path), "limits"])
    assert check_try.main() == 1
    assert "WRONG: a case: 1\n0 of 1 cases" in capsys.readouterr().out
