"""
Test Rehearse

The rehearsal runs whole, with the public images and a small catalog, and sees when a consumer does
not save and when two tables are different.
"""

import gzip
import hashlib
import json
import os
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

import rehearse
from compare_consumers import Failed, connect
from doc_files import ROOT
from real_kafka import docker

GOOD, SHALLOW = 1_100, 50


def feature(number: int) -> dict[str, Any]:
    """
    Make an event as the USGS writes it.

    Args:
        number (int): Its place in the catalog. The first ones have no depth, so they are refused.

    Returns:
        dict[str, Any]: The event.
    """
    depth = None if number < SHALLOW else 10.5

    return {
        "id": f"us{number}",
        "properties": {
            "mag": 1.5,
            "place": "Nowhere",
            "time": number * 1000,
            "updated": 1_700_000_000_000 + number,
            "status": "reviewed",
            "net": "us",
            "ids": f",us{number},",
            "magType": "ml",
            "type": "earthquake",
        },
        "geometry": {"coordinates": [-122.5, 38.25, depth]},
    }


@pytest.fixture
def arguments(tmp_path: Path) -> list[str]:
    """
    Write a catalog with two answers and a malformed event, and its SHA-256.

    Args:
        tmp_path (Path): The folder.

    Returns:
        list[str]: The options of the rehearsal.
    """
    whole = [feature(number) for number in range(GOOD + SHALLOW)]
    answers = [whole[:700], [*whole[700:], {"id": "bad"}]]
    lines = [json.dumps({"type": "FeatureCollection", "features": one}) for one in answers]
    catalog = tmp_path / "catalog.jsonl.gz"
    catalog.write_bytes(gzip.compress("".join(f"{one}\n" for one in lines).encode()))
    sums = tmp_path / "sums"
    sums.write_text(f"{hashlib.sha256(catalog.read_bytes()).hexdigest()}  {catalog.name}\n")

    return [str(catalog), "--sums", str(sums), "--out", str(tmp_path / "out"), "--without-disk"]


def notebook(folder: Path) -> list[list[str]]:
    """
    Run the notebook on the tables that are there now, with the packages of its own group.

    Args:
        folder (Path): Where the results are, in `out`, and where the copy with its answers goes.

    Returns:
        list[list[str]]: The words of each line of its answers.
    """
    done = subprocess.run(
        [
            *("uv", "run", "--locked", "--group", "notebook", "jupyter", "nbconvert", "--execute"),
            *("--to", "notebook", "--output-dir", str(folder), "--output", "done.ipynb"),
            str(ROOT / "notebooks" / "rehearsal-phase-6.ipynb"),
        ],
        cwd=ROOT / "python",
        env=os.environ | {"REHEARSAL": str(folder / "out")},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    cells = json.loads((folder / "done.ipynb").read_text())["cells"]
    answers = [one for cell in cells for one in cell.get("outputs", [])]
    texts = ["".join(one["data"]["text/plain"]) for one in answers if "data" in one]

    return [line.split() for text in texts for line in text.splitlines()]


def test_the_three(
    arguments: list[str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    The three save everything, and the results have the numbers, the measures and the whole logs. A
    second time does not write over them. The tables stay, and there a lost record is seen, also by
    the notebook.

    Args:
        arguments (list[str]): The options.
        tmp_path (Path): The folder.
        capsys (pytest.CaptureFixture[str]): Has what it prints.
        monkeypatch (pytest.MonkeyPatch): Chooses the password of the administrator.
    """
    monkeypatch.setenv("POSTGRES_ADMIN_PASSWORD", "chosen")
    code = rehearse.main([*arguments, "--keep"])
    said = capsys.readouterr().out
    name = said.split("docker rm -fv ")[1].split()[0]
    try:
        with connect(said.split("on the port ")[1].split(".")[0], "chosen", "postgres") as admin:
            assert rehearse.lost(admin, "go_1", GOOD + SHALLOW) == []
            admin.execute("DELETE FROM go_1.earthquake_revisions WHERE event_id = 'us77'")
            admin.execute(
                "UPDATE go_1.rejected_events SET record_offset = 9999 WHERE record_offset = 3"
            )
            assert rehearse.lost(admin, "go_1", GOOD + SHALLOW) == [
                "2 records in no table, the first one with offset 3",
                "1 records more than once, or not of the topic, the first one with offset 9999",
            ]
        seen = notebook(tmp_path)
    finally:
        docker("rm", "-fv", name)
    assert code == 0, said
    # In the topic, saved, refused, lost, twice and not of the topic.
    assert ["go_1", "1150", "1099", "50", "2", "0", "1"] in seen
    assert ["rattle_1", "1150", "1100", "50", "0", "0", "0"] in seen
    # A wide table comes in two parts: in both and only in the first, then only in the second.
    assert ["5", "rejected_events", "go_1", "and", "rattle_1", "49", "1"] in seen
    assert ["2", "earthquake_revisions", "go_1", "and", "python_1", "1099", "0"] in seen
    assert ["2", "1", "0"] in seen

    out = tmp_path / "out"
    found = json.loads((out / "results.json").read_text())
    assert (found["catalog"]["records"], found["catalog"]["malformed"]) == (GOOD + SHALLOW, 1)
    assert found["differences"] == {"rattle_1 and python_1": [], "rattle_1 and go_1": []}
    assert list(found["runs"]) == ["rattle_1", "python_1", "go_1"]
    for name, run in found["runs"].items():
        assert run["tables"]["earthquakes"]["rows"] == GOOD
        assert run["refused"] == {"no depth": SHALLOW}
        assert run["seconds"] > run["seconds_to_the_first_commit"] > 0
        assert min(run["cpu_ns"], run["peak_memory_kib"], run["postgres_cpu_ns"]) > 0
        log = gzip.decompress((out / f"{name}.log.gz").read_bytes()).decode().splitlines()
        assert log[0].endswith("INFO started: topic earthquakes, from the start")
        assert log[-1].endswith("INFO stopped: a signal asked for it")
        assert (out / f"{name}.csv").read_text().count("\n") > 1

    with pytest.raises(Failed, match="nobody writes over them"):
        rehearse.main(arguments)


def test_one_that_does_not_save(
    arguments: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A consumer that cannot get to Kafka is given up, and the result says what is missing, both in
    its own numbers and in the comparison.

    Args:
        arguments (list[str]): The options.
        monkeypatch (pytest.MonkeyPatch): Sends the second consumer to a port where nobody is.
        capsys (pytest.CaptureFixture[str]): Has what it prints.
    """
    start = rehearse.Run.start

    def lost(self: rehearse.Run) -> None:
        """
        Start the consumer, and the one in Rattle with the wrong port.
        """
        port = self.kafka.port
        self.kafka.port = 1 if self.consumer == "rattle" else port
        start(self)
        self.kafka.port = port

    monkeypatch.setattr(rehearse.Run, "start", lost)
    monkeypatch.setattr(rehearse, "STILL_S", 8)
    monkeypatch.setattr(
        rehearse, "IMAGES", {name: rehearse.IMAGES[name] for name in ("go", "rattle")}
    )

    assert rehearse.main(arguments) == 1
    said = capsys.readouterr().out
    assert f"WRONG: rattle_1: it stood still at 0 of {GOOD + SHALLOW}" in said
    assert f"WRONG: rattle_1: records in the log: 0, and not {GOOD + SHALLOW}" in said
    assert f"WRONG: rattle_1: {GOOD + SHALLOW} records in no table, the first one with" in said
    assert "WRONG: rattle_1: strange in the log: " in said
    assert "WRONG: go_1 and rattle_1: earthquakes: only in go_1: ('us" in said


def test_no_count_of_the_disk(arguments: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """
    It does not start to measure where Docker says that nothing was written.

    Args:
        arguments (list[str]): The options.
        monkeypatch (pytest.MonkeyPatch): Makes Docker say that.
    """
    monkeypatch.setattr(rehearse, "used", lambda container: (1, 0))

    with pytest.raises(Failed, match="does not count the bytes"):
        rehearse.main(arguments[:-1])


def test_another_catalog(arguments: list[str], tmp_path: Path) -> None:
    """
    A file that is not the one of the repository is refused before anything starts.

    Args:
        arguments (list[str]): The options.
        tmp_path (Path): The folder.
    """
    (tmp_path / "sums").write_text(f"{'0' * 64}  catalog.jsonl.gz\n")

    with pytest.raises(Failed, match="which is not in sums"):
        rehearse.main(arguments)


def test_a_line_of_the_log() -> None:
    """
    Every line is counted, and a line that a good run does not have is strange.
    """
    said = rehearse.Log()
    at = "2026-12-28T12:00:0"
    for line in (
        f"{at}0.000Z INFO started: topic earthquakes, from the start\n",
        f"{at}1.000Z WARNING refused: offset 3, no depth\n",
        f"{at}1.500Z INFO batch saved: 1000 records, next offset 1000, 20 ms\n",
        f"{at}2.500Z INFO batch saved: 10 records, next offset 1010, 2 ms\n",
        f"{at}3.000Z WARNING 4 log lines lost\n",
    ):
        said.read(line)

    assert (said.batches, said.records, said.refused) == (2, 1010, Counter({"no depth": 1}))
    assert said.last_saved - said.first_saved == 1
    assert round(said.last_wait, 3) == 0.998
    assert said.strange == [f"{at}3.000Z WARNING 4 log lines lost"]


@pytest.mark.parametrize(
    ("threads", "wanted"),
    [
        ({0: "0,2", 1: "1,3", 2: "0,2", 3: "1,3"}, ("2,3", "0,1")),
        (
            {one: f"{one // 2 * 2}-{one // 2 * 2 + 1}" for one in range(12)},
            ("8,10", "0,1,2,3,4,5,6,7"),
        ),
        ({0: "0"}, ("0", "0")),
    ],
)
def test_processors(
    monkeypatch: pytest.MonkeyPatch, threads: dict[int, str], wanted: tuple[str, str]
) -> None:
    """
    The consumer has two cores for itself if there are three or more, and two threads if not.

    Args:
        monkeypatch (pytest.MonkeyPatch): Makes the computer another one.
        threads (dict[int, str]): The threads, and with which others each one shares its core.
        wanted (tuple[str, str]): The ones of the consumer and the ones of the servers.
    """
    monkeypatch.setattr(os, "sched_getaffinity", lambda process: set(threads))
    monkeypatch.setattr(Path, "exists", lambda self: True)
    monkeypatch.setattr(
        Path, "read_text", lambda self: threads[int(self.parts[-3].removeprefix("cpu"))]
    )

    assert rehearse.split_processors() == wanted
