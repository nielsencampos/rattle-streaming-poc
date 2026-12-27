"""
Test Check SQL

The check of the SQL must accept the right one and refuse a wrong one, in a real PostgreSQL.
`fake_keeper.py` takes the place of the program, since the real one needs the compiler of Rattle,
but the SQL is the one of `rattle/consumer`.
"""

import re
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import check_consumer
import check_outages
import check_sql
import check_stops
import check_try
from check_sql import Admin, counted, group, in_parts, of_the_ids, undone
from doc_files import ROOT

FAKE = (Path(__file__).parent / "fake_keeper.py").read_text(encoding="utf-8")
START = f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {str(ROOT / 'scripts')!r})\n"
# What each break changes in the program or in its SQL, and the group of cases that sees it.
BREAKS = {
    "two times that change places": (
        "[event.event_id, instant(event.time), updated,",
        "[event.event_id, updated, instant(event.time),",
        in_parts,
    ),
    "an old version that takes the place of a new one": (
        "SQL[name]",
        "SQL[name].replace(' WHERE earthquakes.updated_at < excluded.updated_at', '')",
        in_parts,
    ),
    "the offset, whatever is there": (
        "SQL[name]",
        "SQL[name].replace(' AND next_offset = $7', ' AND $7::bigint IS NOT NULL')",
        undone,
    ),
    "the offset before the events": (
        "return self.save(made)",
        "return self.save(made[-1:] + made[:-1])",
        undone,
    ),
    "an offset that is the last record": ("offset + 1, offset,", "offset, offset,", undone),
    "a payload that is NULL": ('answer, value or b""]', "answer, value]", undone),
    "a tie in the order of the database": (
        "SQL[name]",
        "SQL[name].replace(' COLLATE \"C\"', '')",
        of_the_ids,
    ),
    "an event with no ids": ('("ids", [ids], None)', '("ids", [ids[:1]], None)', of_the_ids),
    "whole tables": (
        "enable_seqscan=off",
        "enable_indexscan=off -c enable_bitmapscan=off",
        counted,
    ),
}


def write(folder: Path, old: str = "", new: str = "") -> str:
    """
    Write the program, with one thing changed.

    Args:
        folder (Path): Where it goes.
        old (str): What changes, which is there once, or nothing.
        new (str): What takes its place.

    Returns:
        str: Its path.
    """
    text = FAKE
    if old:
        assert text.count(old) == 1
        text = text.replace(old, new)
    program = folder / f"keeper-{abs(hash(new))}"
    program.write_text(START + text, encoding="utf-8")
    program.chmod(0o755)
    return str(program)


@pytest.fixture(autouse=True)
def smaller(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Fewer histories and events, since Python starts slowly.

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the numbers of the check.
    """
    monkeypatch.setattr(check_sql, "HISTORIES", 15)
    monkeypatch.setattr(check_sql, "LARGE", 2_000)
    monkeypatch.setattr(check_sql, "COUNTED", 200)


def test_the_right_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    Every case is right with the SQL of `rattle/consumer`.

    Args:
        tmp_path (Path): Where the program is written.
        monkeypatch (pytest.MonkeyPatch): Changes the command line.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    monkeypatch.setattr(sys, "argv", ["check_sql.py", write(tmp_path)])
    code = check_sql.main()
    said = capsys.readouterr().out
    assert code == 0, said
    assert re.search(r"^36 of 36 cases$", said, re.MULTILINE)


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
        which = name.replace(" ", "-").replace(",", "").lower()
        results = group(cases, write(folder, old, new), which)
        # A program that broke says nothing, which would be another reason to go wrong.
        assert all(found not in ("", ["", ""]) for _, found, _ in results), name
        return any(found != wanted for _, found, wanted in results)

    with ThreadPoolExecutor(3) as pool:
        found = dict(zip(BREAKS, pool.map(seen, BREAKS), strict=True))
    assert [name for name, was_seen in found.items() if not was_seen] == []


def test_a_wrong_case_gives_the_code_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    One wrong case is enough for the check to fail.

    Args:
        tmp_path (Path): Where the program is written. It never runs.
        monkeypatch (pytest.MonkeyPatch): Puts the wrong case in the place of the groups.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """

    def wrong(_path: str, _variables: dict[str, str], _admin: Admin) -> Iterator[check_sql.Case]:
        """
        Gives a case that went wrong.

        Args:
            _path (str): Not used.
            _variables (dict[str, str]): Not used.
            _admin (Admin): Not used.

        Yields:
            check_sql.Case: The case.
        """
        yield "a case", 1, 2

    def alone(cases: check_sql.Group, path: str) -> list[check_sql.Case]:
        """
        Runs the case with no PostgreSQL.

        Args:
            cases (check_sql.Group): The group that the check asked for. Only one of them gets the
                case.
            path (str): The program.

        Returns:
            list[check_sql.Case]: The case, or none.
        """
        return list(wrong(path, {}, None)) if cases is counted else []  # type: ignore[arg-type]

    monkeypatch.setattr(check_sql, "group", alone)
    monkeypatch.setattr(sys, "argv", ["check_sql.py", write(tmp_path)])
    assert check_sql.main() == 1
    assert "WRONG: a case: 1\n0 of 1 cases" in capsys.readouterr().out


@pytest.mark.parametrize("names", [["limit"], ["{right}", "limit"]])
@pytest.mark.parametrize(
    ("run", "right"),
    [
        (check_try.main, "limits"),
        (check_consumer.main, "known"),
        (check_outages.main, "kills"),
        (lambda: check_outages.main(check_stops.GROUPS), "no_topic"),
    ],
    ids=["try", "consumer", "outages", "stops"],
)
def test_a_group_that_does_not_exist(
    run: Callable[[], int], right: str, names: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A wrong name ends the check before it starts anything, also together with a right one.

    Args:
        run (Callable[[], int]): The check.
        right (str): The name of one of its groups.
        names (list[str]): The names in the command, with `{right}` for that one.
        monkeypatch (pytest.MonkeyPatch): Changes the command line, and lets nothing start.
    """
    given = [name.format(right=right) for name in names]
    monkeypatch.setattr(sys, "argv", ["a check", "/bin/false", *given])
    monkeypatch.setattr("subprocess.Popen", lambda *_, **__: pytest.fail("it started something"))
    with pytest.raises(SystemExit, match=f"no such group: limit. There are: .*{right}"):
        run()


def test_no_case_is_no_success(capsys: pytest.CaptureFixture[str]) -> None:
    """
    With no case, nothing was checked.

    Args:
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    assert check_sql.verdict([("a case", 1, 1)]) == 0
    assert check_sql.verdict([("a case", 1, 1), ("another", 1, 2)]) == 1
    assert check_sql.verdict([]) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "0 of 0 cases"
