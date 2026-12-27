"""
Test Measure Consumer

The measurement of the consumer has to count right: what is in the load, what is in the tables, and
what the log says. The CI does not have the compiler of Rattle, so the consumer is the one in
Python, with a small load. Nothing here looks at how fast it is.
"""

import sys
from pathlib import Path

import pytest

import measure_consumer
from compare_consumers import Failed, saved
from measure_consumer import Sample, by_part, jumps, load, parts
from test_check_consumer import RIGHT, WRONG

LINE = "2026-12-27T10:00:0{}.500Z INFO batch saved: {} records, next offset {}, {} ms\n"


@pytest.fixture(autouse=True)
def small(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Make one round of three parts, where the events also change after a while.

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the numbers of the script.
    """
    monkeypatch.setattr(measure_consumer, "ROUNDS", (3,))
    monkeypatch.setattr(measure_consumer, "LATER", 100)


def test_what_the_load_says_of_itself() -> None:
    """
    The model of the tables finds as many events, versions and replaced IDs as the load says.
    """
    made = load(3_000)
    tables = saved(made.records)
    replaced = [row for row in tables["earthquakes"].values() if row["superseded_by"] is not None]

    assert len(made.records) == made.events + made.changes + made.versions >= 3_000
    assert len(tables["earthquakes"]) == made.events + made.changes
    assert len(tables["earthquake_revisions"]) == len(made.records)
    assert len(replaced) == made.changes > 200
    assert made.versions > 100
    assert abs((made.real_ids + made.invented_ids) / made.events - 0.5) < 0.05
    assert made.real_ids > 100


def test_a_round(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """
    The consumer in Python saves the load, and the counts agree. Then the load says one more.

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the command line, and then the load.
        capsys (pytest.CaptureFixture[str]): Reads what the script says.
    """
    monkeypatch.setattr(sys, "argv", ["measure_consumer.py", RIGHT])
    assert measure_consumer.main() == 0
    said = capsys.readouterr().out
    assert "ok: the tables have what the load has" in said
    assert "parts 1 to 3: median" in said

    def one_more(count: int) -> measure_consumer.Load:
        """
        Make a load that counts an event that is not there.

        Args:
            count (int): How many records.

        Returns:
            measure_consumer.Load: The load, with the wrong count.
        """
        made = load(count)
        made.events += 1
        return made

    monkeypatch.setattr(measure_consumer, "load", one_more)
    assert measure_consumer.main() == 1
    assert "WRONG: events: " in capsys.readouterr().out


def test_a_wrong_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    A program that leaves is not measured.

    Args:
        tmp_path (Path): Where the program is written.
        monkeypatch (pytest.MonkeyPatch): Changes the command line.
    """
    file = tmp_path / "wrong.py"
    file.write_text(WRONG)
    monkeypatch.setattr(sys, "argv", ["measure_consumer.py", f"{sys.executable} {file}"])
    with pytest.raises(Failed, match="it stopped at 0 of 300"):
        measure_consumer.main()


def test_what_it_says_of_the_parts() -> None:
    """
    The parts come from the log, and each time that the peak of the memory goes up is counted.
    """
    lines = ["something else\n", LINE.format(1, 1000, 1000, 200), LINE.format(2, 500, 1500, 90)]
    found = parts(lines)
    samples = [Sample(0, 5, 5), Sample(1, 20, 20), Sample(1, 30, 30), Sample(2, 25, 30)]

    assert [(one.records, one.end, one.ms) for one in found] == [(1000, 1000, 200), (500, 1500, 90)]
    assert found[1].at - found[0].at == 1
    assert jumps(samples) == ["20 to 30 KiB, with 1 parts saved"]
    assert list(by_part(found, samples)) == [
        "    parts 1 to 2: median 145 ms, from 90 to 200",
        "        memory 25 KiB, and 30 at the most so far",
    ]
