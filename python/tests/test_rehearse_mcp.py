"""
Tests of scripts/rehearse_mcp.py: the server in Python, which has to be right, beside one that lies,
over the rows of the contract.
"""

import csv
import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

import rehearse_mcp
from check_mcp import until
from compare_consumers import postgres
from compare_mcp import FOLDER, Failed, started
from real_kafka import docker
from rehearse_mcp import Place, Turn, main, memory, questions, read

PYTHON = f"{sys.executable} -m tremor_mcp.main"
# The server in Python, with some lies.
LIAR = """
import sys
import tremor_mcp.check as check, tremor_mcp.main as main
for name, sql in check.QUERIES.items():
    sql = sql.replace(b"magnitude DESC", b"magnitude ASC")
    check.QUERIES[name] = sql.replace(b", count(*)", b", 1")
main.NO_EVENT = "what?"
sys.exit(main.main())
"""


@pytest.fixture(scope="module")
def container() -> Iterator[str]:
    """
    Start a PostgreSQL with the rows of the contract, in a schema as the ones of `rehearse.py`.

    Yields:
        str: The name of its container.
    """
    with postgres("rehearse", user="MCP") as (_, owner):
        owner.execute((FOLDER / "rows.sql").read_bytes())
        name = f"tremor-compare-{os.getpid()}-rehearse-postgres-1"
        place = Place(name, "public")
        place.find()
        with place.admin() as admin:
            admin.execute("ALTER SCHEMA public RENAME TO rattle_1")
        yield name


def test_a_good_server_and_a_liar(
    container: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    Nothing is wrong with the first, also when PostgreSQL stops, and each lie of the other is seen.

    Args:
        container (str): The PostgreSQL.
        tmp_path (Path): Where the files go.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    servers = ["--server", f"python={PYTHON}", "--server", f"liar={sys.executable} -c '{LIAR}'"]

    assert main([container, *servers, "--out", str(tmp_path)]) == 1
    assert "python: 0 wrong" in capsys.readouterr().out

    results = json.loads((tmp_path / "results.json").read_text())
    wrong = results["wrong"]
    assert [one for one in wrong if not one.startswith("liar: ")] == []

    for lie in (
        "2026-07-28: the largest of all: {",
        "2025-11-25: magnitudes of all: {",
        "2025-11-25: magnitudes of all: the bytes of the first server: ",
        "2026-07-28: an id that does not exist",
        "an empty line: ",
    ):
        assert [one for one in wrong if one.startswith(f"liar: {lie}")], lie

    assert results["rows"]["earthquakes"] == 12
    assert all(kib > 10_000 for one in results["memory_kib"].values() for kib in one.values())

    # Not `splitlines`: a place has a character that also ends a line.
    lines = (tmp_path / "answers.jsonl").read_text().strip("\n").split("\n")
    answers = [json.loads(one) for one in lines]
    with (tmp_path / "times.csv").open() as file:
        times = list(csv.DictReader(file))
    assert len(times) == len(answers) * rehearse_mcp.ROUNDS * 4
    assert "a replaced one, itself" in {one["question"] for one in answers}

    with pytest.raises(Failed, match="has results already"):
        main([container, *servers, "--out", str(tmp_path)])


def test_what_ends_the_rehearsal_early(
    container: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    A server that leaves, stops that fail and a table that changed are all in the results.

    Args:
        container (str): The PostgreSQL.
        tmp_path (Path): Where the files go.
        monkeypatch (pytest.MonkeyPatch): Changes the sums of the tables.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    sums = iter([{"earthquakes": ["13", "1"]}, {"earthquakes": ["12", "2"]}])
    monkeypatch.setattr(Place, "sums", lambda _: next(sums))
    server = f"gone={sys.executable} -c pass"

    assert main([container, "--server", server, "--out", str(tmp_path)]) == 1

    said = capsys.readouterr().out
    assert "WRONG: gone: it left before it answered" in said
    assert "WRONG: the stops: it left before it answered" in said
    assert "the table earthquakes changed: ['13', '1'], and then ['12', '2']" in said


def test_a_question_that_does_not_get_there(
    container: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    PostgreSQL does not stop if nobody waits for the table.

    Args:
        container (str): The PostgreSQL.
        monkeypatch (pytest.MonkeyPatch): Makes the wait shorter.
    """
    monkeypatch.setattr(rehearse_mcp, "WAIT_S", 0.1)
    place = Place(container, "rattle_1")
    place.find()
    one = rehearse_mcp.Question("none", "get_earthquake", {})
    stops = rehearse_mcp.Stops(place, [], [None], one)  # type: ignore[list-item]

    with pytest.raises(Failed, match="did not get to PostgreSQL"):
        stops.stop_in_the_middle()


def test_empty_tables(container: str) -> None:
    """
    There is nothing to ask about.

    Args:
        container (str): The PostgreSQL.
    """
    place = Place(container, "rattle_1")
    place.find()

    with place.admin() as admin, admin.transaction(force_rollback=True):
        admin.execute("DELETE FROM earthquakes")
        with pytest.raises(Failed, match="no earthquake"):
            questions(admin)


def test_the_port_of_the_other_rehearsal(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    PostgreSQL there has its port in its command, and not in Docker.

    Args:
        monkeypatch (pytest.MonkeyPatch): Takes the place of Docker and PostgreSQL.
    """
    about = [{"Config": {"Env": ["A=b=c"], "Cmd": ["postgres", "-c", "port=1234"]}}]
    monkeypatch.setattr(rehearse_mcp, "docker", lambda *_: json.dumps(about))

    def refuses(_: Place) -> None:
        """
        Fail as a PostgreSQL that is not there.

        Raises:
            psycopg.OperationalError: Always.
        """
        raise psycopg.OperationalError

    monkeypatch.setattr(Place, "admin", refuses)
    place = Place("box", "rattle_1")

    with pytest.raises(psycopg.OperationalError):
        place.find()

    assert (place.port, place.passwords) == ("1234", {"A": "b=c"})


def test_the_memory_of_a_container(container: str) -> None:
    """
    It is the one of what runs inside, and not the one of the program that talks to Docker, which
    is much larger than `cat`.

    Args:
        container (str): The PostgreSQL, only for its image, which is already here.
    """
    image = docker("inspect", "--format={{.Config.Image}}", container).strip()
    command = f"docker run --rm --interactive --entrypoint=cat {image}"
    turn = Turn("cat", command, Place("", ""))
    mine = f"label={turn.label}"

    with started(turn.labeled, {}) as server:
        assert until(lambda: docker("ps", "--quiet", "--filter", mine))
        pid = server.process.pid
        assert 0 < memory(pid, turn.label) < 5_000 < memory(pid, "nobody")
        assert server.leave("input") == 0

    assert Turn("other", "uv run mcp-server", Place("", "")).labeled == "uv run mcp-server"


@pytest.mark.parametrize("back", ["not JSON", -32602, '{"now":"2020-01-01T00:00:00.000Z"}'])
def test_an_answer_that_is_not_as_it_should(back: object) -> None:
    """
    It never looks like a right one.

    Args:
        back (object): What came.
    """
    assert "NOW" not in str(read(back))


def test_two_servers_with_the_same_name(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """
    Nothing starts, since only one of them would be asked.

    Args:
        capsys (pytest.CaptureFixture[str]): What it prints.
        tmp_path (Path): Where the files would go.
    """
    with pytest.raises(SystemExit):
        main(["none", "--server", "go=x", "--server", "go=y", "--out", str(tmp_path)])
    assert "two servers have the same name" in capsys.readouterr().err
