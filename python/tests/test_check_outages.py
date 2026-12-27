"""
Test Check Outages

The check that kills the consumer and its servers must accept a right consumer and refuse a wrong
one. The CI does not have the compiler of Rattle, so the right one is the consumer in Python. The
servers are real.
"""

import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import check_consumer
import check_outages
import check_postgres
from check_consumer import leave
from check_outages import GROUPS, Place, group, kills, postgres_away
from check_sql import Case
from test_check_consumer import RIGHT, WRONG

# late_commit and the groups of Kafka look at what is only of the one in Rattle: when it says that
# it tries again (decision 61), and how far it reads before it saves. The frozen PostgreSQL is left
# out for its time: more than a minute.
SHARED = (kills, postgres_away)
# What a consumer that loses, repeats or miscounts would leave, and the start of what is said of it.
MISTAKES = (
    ("DELETE FROM rejected_events WHERE record_offset = 999", "rejected_events, row t"),
    (
        "DELETE FROM earthquake_revisions WHERE event_id = 'id998'",
        "earthquake_revisions, row id998",
    ),
    ("UPDATE consumer_offsets SET last_record_time_ms = 0", "consumer_offsets, row t"),
)


def test_the_consumer_in_python(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    It goes through its own death and through the outages of PostgreSQL.

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the command line.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    names = [one.__name__ for one in SHARED]
    monkeypatch.setattr(sys, "argv", ["check_outages.py", RIGHT, *names, "--logs"])
    code = check_outages.main()
    said = capsys.readouterr().out
    assert code == 0, said
    assert all(f"---- {name}" in said for name in names)


def test_a_wrong_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Every group sees a program that does nothing, and none waits for it without end.

    Args:
        tmp_path (Path): Where the program is written.
        monkeypatch (pytest.MonkeyPatch): Makes the waits of the check shorter, and its topics
            smaller.
    """
    file = tmp_path / "wrong.py"
    file.write_text(WRONG)
    monkeypatch.setattr(check_consumer, "LIMIT_S", 0.2)
    monkeypatch.setattr(check_postgres, "WAIT_S", 0.2)
    monkeypatch.setattr(check_outages, "LOAD", 100)
    monkeypatch.setattr(check_outages, "LONG", 100)
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(lambda one: group(one, f"{sys.executable} {file}")[0], GROUPS))
    seen = [any(got != wanted for _, got, wanted in cases) for cases in found]
    assert seen == [True] * len(GROUPS)


def test_small_mistakes() -> None:
    """
    One record that is missing or repeated is seen, in the tables and in the log.
    """

    def cases(place: Place) -> Iterator[Case]:
        """
        Save a topic, and then spoil what the consumer left.

        Args:
            place (Place): Where the consumer works.

        Yields:
            Case: What the check says of each mistake, and what it has to say.
        """
        place.fill(1_000)
        with place.running() as program:
            assert place.finishes()
            yield "how it left", leave(program), (0, True)
        yield "the tables", place.wrong_rows(), []
        yield "the log", place.wrong_log(), []

        for sql, about in MISTAKES:
            with place.admin.transaction(force_rollback=True):
                place.admin.execute(sql)
                yield sql, [one.startswith(about) for one in place.wrong_rows()], [True]

        lines = program.lines
        kept, refused = list(lines), next(one for one in lines if "refused" in one)
        lines.remove(refused)
        yield "a refusal with no line", bool(place.wrong_log()), True
        lines[:] = [*kept, kept[-2]]
        yield "a part that is told twice", place.wrong_log(), ["2000 of 1000 records"]

    cases.__name__ = "t"
    found, _ = group(cases, RIGHT)
    assert [case for case in found if case[1] != case[2]] == []
