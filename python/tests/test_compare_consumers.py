"""
Tests of scripts/compare_consumers.py: it has to see each difference, and a consumer that does not
get to the end. The consumer in Python and the servers are real, and the wrong ones are made here.
"""

import json
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import LiteralString

import pytest

import capture_feed
import compare_consumers
from compare_consumers import (
    Case,
    Failed,
    Tables,
    cases,
    compare,
    differences,
    main,
    of_the_examples,
    outcome,
    read_log,
    read_tables,
    saved,
    started,
    tell,
)
from conftest import Stack
from doc_files import ROOT
from real_kafka import Broker, Raw
from test_consumer import kafka
from test_records import EXAMPLES, RECORDS
from test_store import Database, database
from test_validate import to_record
from tremor_consumer.main import check_until_unknown

__all__ = ["database", "kafka"]

EVERYTHING, UNKNOWN = cases()
# The consumer in Python, which then writes in the tables what nobody asked for.
LIAR = """
import os, psycopg
from tremor_consumer.main import main
main()
with psycopg.connect(
    host="127.0.0.1", port=os.environ["TREMOR_POSTGRES_PORT"], dbname="tremor",
    user="tremor_consumer", password=os.environ["POSTGRES_CONSUMER_PASSWORD"],
) as database:
    database.execute("UPDATE earthquakes SET magnitude = 9.99 WHERE event_id = 'us1'")
"""


@pytest.fixture
def python(tmp_path: Path) -> Callable[[str], str]:
    """
    Make commands that run a program in Python.

    Args:
        tmp_path (Path): Where the programs are written.

    Returns:
        Callable[[str], str]: Writes a program, and gives the command that runs it.
    """

    def command(program: str) -> str:
        """
        Write the program, and give its command.

        Args:
            program (str): The text of the program.

        Returns:
            str: The command.
        """
        file = tmp_path / f"program{len(list(tmp_path.iterdir()))}.py"
        file.write_text(program)

        return f"{sys.executable} -u {file}"

    return command


def test_the_consumer_in_python_and_one_that_lies(
    capfd: pytest.CaptureFixture[str], python: Callable[[str], str]
) -> None:
    """
    From end to end: the first one is as expected in both topics, and the only difference of the
    other one is said twice in each, with the table, the row, the column and both values.

    Args:
        capfd (pytest.CaptureFixture[str]): Reads what the script says.
        python (Callable[[str], str]): Makes the command of the one that lies.
    """
    assert main(["--consumer", "python=uv run consume", "--consumer", f"liar={python(LIAR)}"]) == 1

    where = "  earthquakes, row us1, column magnitude"
    said = []

    for case in (EVERYTHING.about, UNKNOWN.about):
        said += [
            f"{case}, python and what is expected: equal",
            f"{case}, liar and what is expected: 1 different",
            f"{where}: the expected has '3.30', liar has '9.99'",
            f"{case}, liar and python: 1 different",
            f"{where}: python has '3.30', liar has '9.99'",
        ]

    assert capfd.readouterr().out.splitlines() == said


@pytest.fixture
def found(database: Database) -> Iterator[Callable[[], Tables]]:
    """
    Fill the real tables with the examples, and give what reads them.

    Args:
        database (Database): The empty tables.

    Yields:
        Callable[[], Tables]: Reads the tables, with the times in UTC.
    """
    store = database.store()
    database.admin.execute("SET timezone = 'UTC'")
    store.save(check_until_unknown([to_record(one) for one in RECORDS])[0])

    yield lambda: read_tables(database.admin)

    store.close()


def expected() -> Tables:
    """
    Give the tables of the examples, with the topic that the tests of the store use.

    Returns:
        Tables: The rows of each table.
    """
    return of_the_examples("earthquakes", EXAMPLES)


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (
            "UPDATE earthquakes SET place = NULL WHERE event_id = 'us1'",
            "earthquakes, row us1, column place: A has '1 km N of Nowhere', B has None",
        ),
        (
            "UPDATE earthquake_revisions SET published_at = published_at + '1 microsecond'"
            " WHERE event_id = 'B1'",
            "earthquake_revisions, row B1, 1797980007000, column published_at:"
            " A has 1797980012000, B has '1797980012000 ms and 1 us'",
        ),
        (
            "DELETE FROM rejected_events WHERE record_offset = 30",
            "rejected_events, row earthquakes, 0, 30: only in A",
        ),
        (
            "INSERT INTO earthquake_revisions VALUES ('new', 'epoch', 1, 'automatic', now())",
            "earthquake_revisions, row new, 0: only in B",
        ),
        (
            "UPDATE consumer_offsets SET next_offset = 97, last_record_offset = 96",
            "consumer_offsets, row earthquakes, 0, column next_offset: A has 96, B has 97\n"
            "consumer_offsets, row earthquakes, 0, column last_record_offset: A has 95, B has 96",
        ),
    ],
)
def test_a_change_in_the_tables(
    database: Database, found: Callable[[], Tables], change: LiteralString, said: str
) -> None:
    """
    A value, a row less, a row more and the offset: it sees each one, and nothing else.

    Args:
        database (Database): Who changes the tables.
        found (Callable[[], Tables]): Reads them.
        change (LiteralString): The command that changes them.
        said (str): What the script has to say, one line for each difference.
    """
    assert differences("A", expected(), "B", found()) == []

    database.admin.execute(change)

    assert differences("A", expected(), "B", found()) == said.split("\n")


def test_new_columns_and_tables(database: Database, found: Callable[[], Tables]) -> None:
    """
    What a new migration adds is compared too, and only the times of the saving are left out.

    Args:
        database (Database): Who adds a column and a table.
        found (Callable[[], Tables]): Reads the tables.
    """
    compared = {table: set(next(iter(rows.values()))) for table, rows in found().items()}
    columns: dict[str, set[str]] = {}

    for table, column in database.admin.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema ="
        " 'public' AND table_name NOT IN ('alembic_version', 'current_earthquakes')"
    ):
        columns.setdefault(table, set()).add(column)

    columns["earthquake_revisions"].remove("ingested_at")
    columns["rejected_events"].remove("rejected_at")

    assert compared == columns

    database.admin.execute("ALTER TABLE consumer_offsets ADD COLUMN more integer")
    database.admin.execute("CREATE TABLE another (id integer PRIMARY KEY)")

    try:
        database.admin.execute("INSERT INTO another VALUES (1)")

        assert differences("A", expected(), "B", found()) == [
            "consumer_offsets, row earthquakes, 0, column more: A has 'no such column', B has None",
            "another, row 1: only in B",
        ]
    finally:
        database.admin.execute("DROP TABLE another")
        database.admin.execute("ALTER TABLE consumer_offsets DROP COLUMN more")


def test_the_model() -> None:
    """
    What it says of the good examples is what their file has, also for the IDs that change.
    """
    good: list[Raw] = [
        (one["time"], None, bytes.fromhex(one["value"]))
        for one in RECORDS
        if one["expected"] == "saved"
    ]
    tables = {name: expected()[name] for name in ("earthquakes", "earthquake_revisions")}

    assert differences("the file", tables, "the model", saved(good)) == []


def test_the_real_messages() -> None:
    """
    They are more than one part of 1,000 records, and some have other IDs.
    """
    real = EVERYTHING.records[UNKNOWN.end :]

    assert len(real) > 1_000
    assert any(compare_consumers.decoded(value or b"")[1] for _, _, value in real)


def log_of(*texts: str) -> list[str]:
    """
    Write lines as a consumer does.

    Args:
        *texts (str): The level and the text of each line.

    Returns:
        list[str]: The lines, all with the same time.
    """
    return [f"2026-12-26T00:00:00.000Z {text}\n" for text in texts]


def test_the_log() -> None:
    """
    The size of the parts does not matter, and the sum and the refusals do.
    """
    refused = "WARNING refused: offset 1, no key"
    first = read_log(
        ["a line of uv\n", *log_of("INFO batch saved: 3 records, next offset 3, 9 ms", refused)], 0
    )
    second = read_log(
        log_of(
            "INFO batch saved: 1 records, next offset 1, 5 ms",
            "INFO batch saved: 1 records, next offset 2, 5 ms",
            "ERROR stopped: x",
        ),
        1,
    )

    assert differences("A", {"log": first}, "B", {"log": second}) == [
        "log, row refusal, 1: only in A",
        "log, row records saved, column value: A has 3, B has 2",
        f"log, row last line, column value: A has {refused!r}, B has 'ERROR stopped: x'",
        "log, row exit code, column value: A has 0, B has 1",
    ]

    with pytest.raises(Failed, match="the log lost 5 lines, so it cannot be compared"):
        read_log(log_of("WARNING 2 log lines lost", refused, "WARNING 3 log lines lost"), 0)


def test_many_differences(capsys: pytest.CaptureFixture[str]) -> None:
    """
    Only the first ones are shown, and how many are left.

    Args:
        capsys (pytest.CaptureFixture[str]): Reads what the script says.
    """
    assert not tell("all", [str(number) for number in range(25)])
    assert capsys.readouterr().out.splitlines()[-2:] == ["  19", "  and 5 more"]


SAVES = """
import os, signal, subprocess, sys, time
import psycopg
database = psycopg.connect(
    host="127.0.0.1", port=os.environ["TREMOR_POSTGRES_PORT"], dbname="tremor",
    user="tremor_consumer", password=os.environ["POSTGRES_CONSUMER_PASSWORD"], autocommit=True,
)
def save(offset):
    database.execute(
        "INSERT INTO consumer_offsets VALUES (%s, 0, %s, %s) ON CONFLICT (topic, partition_id)"
        " DO UPDATE SET next_offset = excluded.next_offset,"
        " last_record_offset = excluded.last_record_offset",
        [os.environ["TREMOR_TOPIC"], offset, offset - 1])
print("the end of its log", file=sys.stderr)
"""


@pytest.mark.parametrize(
    ("case", "program", "why"),
    [
        (EVERYTHING, "save(7); sys.exit(3)", "it left by itself, code 3, at offset 7, and it had"),
        (EVERYTHING, "sys.exit(0)", "it left by itself, code 0, at offset None, and it had"),
        (EVERYTHING, "save(7); time.sleep(60)", "nothing moved for 5 s: at offset 7, and it had"),
        (UNKNOWN, "save(96); time.sleep(60)", "nothing moved for 5 s: at offset 96, and it had"),
        (
            EVERYTHING,
            "signal.signal(signal.SIGTERM, signal.SIG_IGN); save(9999); time.sleep(60)",
            "it still runs 1 s after SIGTERM",
        ),
        (
            EVERYTHING,
            "subprocess.Popen(['sleep', '60']); save(9999); time.sleep(60)",
            r"the command ended, and left 1 process\(es\) running",
        ),
    ],
)
def test_a_consumer_that_does_not_get_there(
    database: Database,
    migrated: Stack,
    python: Callable[[str], str],
    monkeypatch: pytest.MonkeyPatch,
    case: Case,
    program: str,
    why: str,
) -> None:
    """
    One that leaves before, that never ends, that does not hear SIGTERM or that does not hand it
    over: a clear error, with the end of its log, and nothing left behind.

    Args:
        database (Database): The empty tables, where the program writes the offset.
        migrated (Stack): The containers, for the variables.
        python (Callable[[str], str]): Makes the command of the program.
        monkeypatch (pytest.MonkeyPatch): Makes the waits shorter, and keeps the program that was
            started.
        case (Case): The topic, and where a consumer has to get to.
        program (str): What it does after it is ready to save an offset.
        why (str): What the error has to say.
    """
    monkeypatch.setattr(compare_consumers, "STILL_S", 5.0)
    monkeypatch.setattr(compare_consumers, "LEAVES_IN_S", 1.0)
    groups = []
    original = compare_consumers.Program

    def remember(process: subprocess.Popen[str]) -> compare_consumers.Program:
        """
        Keep the program, to look for it later.

        Args:
            process (subprocess.Popen[str]): The process of the consumer.

        Returns:
            compare_consumers.Program: The program, as the script makes it.
        """
        groups.append(original(process))

        return groups[-1]

    monkeypatch.setattr(compare_consumers, "Program", remember)

    with pytest.raises(Failed, match=f"{why}[^$]*\n    the end of its log"):
        outcome(python(SAVES + program), case, migrated.environment, database.admin)

    assert groups[0].alive() == []


def test_one_fails_and_the_others_go_on(
    kafka: Broker, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The rest is compared with the first one that got there, and the result is still an error.

    Args:
        kafka (Broker): The Kafka of the tests. The consumers are not real.
        monkeypatch (pytest.MonkeyPatch): Puts what each consumer leaves in the place of running it.
        capsys (pytest.CaptureFixture[str]): Reads what the script says.
    """

    def pretend(command: str, case: Case, *_: object) -> Tables:
        """
        Leave what is expected, or fail.

        Args:
            command (str): What takes the place of the command of a consumer.
            case (Case): What is expected.

        Returns:
            Tables: The tables that are expected.

        Raises:
            Failed: If the command is `fails`.
        """
        if command == "fails":
            raise Failed("why")

        return case.expected

    monkeypatch.setattr(compare_consumers, "postgres", lambda: nullcontext(({}, None)))
    monkeypatch.setattr(compare_consumers, "outcome", pretend)

    assert not compare(kafka, UNKNOWN, {"a": "fails", "b": "works", "c": "works"})
    assert capsys.readouterr().out.splitlines() == [
        "an unknown version, a: why",
        "an unknown version, b and what is expected: equal",
        "an unknown version, c and what is expected: equal",
        "an unknown version, c and b: equal",
    ]
    assert not compare(kafka, UNKNOWN, {"a": "fails"})


def test_a_command_that_is_not_there() -> None:
    """
    It is an error of that consumer.
    """
    with pytest.raises(Failed, match="it did not start"), started("/nowhere/consumer", {}):
        pass


@pytest.mark.parametrize("names", [["python"], ["=a"], ["a="], ["a='"], ["a=b", "a=c"]])
def test_wrong_arguments(names: list[str]) -> None:
    """
    Each consumer needs a command and a name of its own.

    Args:
        names (list[str]): What comes after each `--consumer`.
    """
    with pytest.raises(SystemExit):
        main([part for name in names for part in ("--consumer", name)])


def test_capture_of_the_feed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    The file has the messages of the feed, in its form.

    Args:
        tmp_path (Path): Where the file goes.
        capsys (pytest.CaptureFixture[str]): Reads what the script says.
    """
    source = (Path(__file__).parent / "fixtures" / "feed.geojson").as_uri()

    assert capture_feed.main(["--source", source, "--out", str(tmp_path)]) == 0

    made = json.loads((tmp_path / "feed-week.json").read_text())
    kept = json.loads((ROOT / "testdata" / "feed-week.json").read_text())

    assert made["messages"]
    assert capsys.readouterr().out.startswith(f"{len(made['messages'])} messages, and ")
    assert made.keys() == kept.keys()
    assert made["about"] == kept["about"]
