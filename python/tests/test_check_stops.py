"""
Test Check Stops

The check of why the consumer stops must accept a right consumer and refuse a wrong one. The CI does
not have the compiler of Rattle, so the right ones are the consumers in Python and in Go. The
servers are real.
"""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import check_consumer
import check_outages
import check_postgres
import check_stops
from check_outages import Place, group
from check_stops import GROUPS, Words, kafka_long, no_topic, postgres_late
from compare_consumers import MARK, Failed, started
from test_check_consumer import RIGHT, WRONG

# What the one in Python says in its own way: these are the words of `librdkafka` and of `libpq`.
PYTHON = Words(
    "which goes from 5 to before 5",
    "which goes from 0 to before 2",
    'PostgreSQL connection: connection failed: connection to server at "127.0.0.1", port {port}'
    ' failed: FATAL:  password authentication failed for user "tremor_consumer"',
    "PostgreSQL 42501: permission denied for table earthquake_revisions",
    'PostgreSQL 42P01: relation "earthquake_revisions" does not exist',
    passing=(
        "WARNING Kafka: ",
        "WARNING trying again in 1 s: another transaction has already saved a part of this",
    ),
    tail=" (after ",
    leads=True,
    asks_ahead=True,
)
# The same of the one in Go: the words of `franz-go` and of `pgx`. No warning may come before it
# stops, and none of its warnings of Kafka has a part that changes.
GO = Words(
    "which goes from 5 to 5",
    "which goes from 0 to 2",
    'PostgreSQL 28P01: password authentication failed for user "tremor_consumer"',
    "PostgreSQL 42501: permission denied for table earthquake_revisions",
    'PostgreSQL 42P01: relation "earthquake_revisions" does not exist',
    asks_ahead=True,
)
# With all the groups at once, the machine of the CI would have 16 servers.
halves = pytest.mark.parametrize("half", [GROUPS[::2], GROUPS[1::2]], ids=["one half", "the other"])


@pytest.fixture(scope="module")
def go_consumer(tmp_path_factory: pytest.TempPathFactory) -> str:
    """
    Build the consumer in Go.

    Args:
        tmp_path_factory (pytest.TempPathFactory): Makes the folder of the program.

    Returns:
        str: The path of the program.
    """
    program = tmp_path_factory.mktemp("go") / "consume"
    folder = Path(__file__).parents[2] / "go"
    subprocess.run(["go", "build", "-o", program, "./cmd/consume"], cwd=folder, check=True)
    return str(program)


def every_case_is_right(
    path: str,
    words: Words,
    half: list[check_outages.Group],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    Take a consumer through some groups, with its own words.

    Args:
        path (str): The program.
        words (Words): What it says in its own way.
        half (list[check_outages.Group]): The groups that run together.
        monkeypatch (pytest.MonkeyPatch): Changes the words and the command line.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    names = [one.__name__ for one in half]
    monkeypatch.setattr(check_stops, "WORDS", words)
    monkeypatch.setattr(sys, "argv", ["check_stops.py", path, *names, "--logs"])
    code = check_outages.main(GROUPS)
    said = capsys.readouterr().out
    assert code == 0, said
    assert all(f"---- {name}" in said for name in names)


@halves
def test_the_consumer_in_python(
    half: list[check_outages.Group],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    It goes through every group.

    Args:
        half (list[check_outages.Group]): The groups that run together.
        monkeypatch (pytest.MonkeyPatch): Changes the words and the command line.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    every_case_is_right(RIGHT, PYTHON, half, monkeypatch, capsys)


@halves
def test_the_consumer_in_go(
    half: list[check_outages.Group],
    go_consumer: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    It goes through every group too. The CI runs this one in the job of Go.

    Args:
        half (list[check_outages.Group]): The groups that run together.
        go_consumer (str): The program.
        monkeypatch (pytest.MonkeyPatch): Changes the words and the command line.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    every_case_is_right(go_consumer, GO, half, monkeypatch, capsys)


def test_a_wrong_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Every group sees a program that does nothing, and none waits for it without end.

    Args:
        tmp_path (Path): Where the program goes.
        monkeypatch (pytest.MonkeyPatch): Makes the waits short.
    """
    file = tmp_path / "wrong.py"
    file.write_text(WRONG)
    monkeypatch.setattr(check_consumer, "LIMIT_S", 0.2)
    monkeypatch.setattr(check_postgres, "WAIT_S", 0.2)
    for name, value in {"MISSING_S": 0, "LATE_S": 0.2, "WAITS": [0], "QUIET_S": 0}.items():
        monkeypatch.setattr(check_stops, name, value)
    monkeypatch.setattr(check_stops, "MANY", 100)
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(lambda one: group(one, f"{sys.executable} {file}")[0], GROUPS))
    seen = [any(got != wanted for _, got, wanted in cases) for cases in found]
    assert seen == [True] * len(GROUPS)


class NoServers(Place):
    """
    A place with no server, where everything that a group does to one works.
    """

    def __post_init__(self) -> None:
        """
        Look for nothing.
        """

    def nothing(self, *_: object) -> None:
        """
        Take the place of what changes a server.
        """

    fill = down = up = nothing  # type: ignore[assignment]

    def finishes(self) -> bool:
        """
        Wait for the first line, and say that all is saved.

        Returns:
            bool: True if the line came in time.
        """
        return check_consumer.until(lambda: self.programs[-1].lines)

    def wrong_rows(self) -> list[str]:
        """
        Say that the tables are right.

        Returns:
            list[str]: No difference.
        """
        return []


# It writes each line with the time that the test says, and then ends, or waits for SIGTERM.
TELLS = """
import signal, sys, time
signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
for at, text in LINES:
    print(f"2026-01-01T00:{at // 60:02}:{at % 60:06.3f}Z {text}", file=sys.stderr, flush=True)
if ENDS:
    time.sleep(1)
else:
    signal.sigwait([signal.SIGTERM])
"""
HELLO = "INFO started: topic never, from the start"
GONE = "ERROR stopped: there is no partition 0 of a topic never"
ONCE, AGAIN = "    it warns at once", "    and again, only after 30 seconds"
WAIT_1, WAIT_2 = (f"WARNING trying again in {wait} s: why" for wait in (1, 2))


@pytest.mark.parametrize(
    ("cases", "lines", "wrong"),
    [
        (no_topic, [(0, HELLO), (1, "K"), (31, "K"), (61, GONE)], []),
        (no_topic, [(0, HELLO), (1, "K"), (31, "K"), (61, "K"), (61, GONE)], []),
        (no_topic, [(0, HELLO), (61, GONE)], [ONCE, AGAIN]),
        (no_topic, [(0, HELLO), (1, "K"), (61, GONE)], [AGAIN]),
        (no_topic, [(0, HELLO), (1, "K"), (21, "K"), (51, "K"), (61, GONE)], [AGAIN]),
        (no_topic, [(0, HELLO), (20, "K"), (50, "K"), (61, GONE)], [ONCE]),
        (kafka_long, [(0, "K"), (31, "K")], []),
        (kafka_long, [(0, "K")], ["the same warning goes out again"]),
        (kafka_long, [(0, "K"), (20, "K")], ["    after 30 seconds"]),
        (postgres_late, [(0, WAIT_1), (1, WAIT_2), (3, WAIT_2)], []),
        (postgres_late, [(0, WAIT_1), (1, WAIT_1), (2, WAIT_1)], ["    the waits of the log"]),
        (
            postgres_late,
            [(0, WAIT_1), (0, WAIT_2), (0, WAIT_2)],
            ["    and the ones that happened"],
        ),
    ],
)
def test_what_the_log_has_to_say(
    cases: check_outages.Group,
    lines: list[tuple[int, str]],
    wrong: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    A consumer that says too little, too much or at the wrong time is seen by the case that looks at
    that, and by no other. The times are those of the log, so nobody waits for them.

    Args:
        cases (check_outages.Group): The group.
        lines (list[tuple[int, str]]): The second and the text of each line, where `K` is a warning
            of Kafka.
        wrong (list[str]): The cases that must be wrong.
        tmp_path (Path): Where the program goes.
        monkeypatch (pytest.MonkeyPatch): Makes the waits short.
    """
    monkeypatch.setattr(check_stops, "MISSING_S", 1)
    monkeypatch.setattr(check_stops, "WAITS", [1, 2, 2])
    file = tmp_path / "tells.py"
    told = [(at, "WARNING Kafka: gone" if text == "K" else text) for at, text in lines]
    file.write_text(f"LINES, ENDS = {told}, {cases is no_topic}\n{TELLS}")
    kafka: Any = SimpleNamespace(topics=list)
    place = NoServers(f"{sys.executable} {file}", {}, None, kafka, "never")  # type: ignore[arg-type]
    if wrong and cases is kafka_long and len(lines) == 1:
        monkeypatch.setattr(check_stops, "LATE_S", 1 - check_stops.QUIET_S)
    found = [about for about, got, wanted in cases(place) if got != wanted]
    assert found == wrong


@pytest.mark.parametrize("told", ["a-password", MARK])
def test_a_log_that_tells(told: str) -> None:
    """
    No program may write a password in its log, nor a text of a message.

    Args:
        told (str): What the program writes.
    """
    variables = {"POSTGRES_CONSUMER_PASSWORD": "a-password"}
    command = f"sh -c 'echo it is {told}, and more >&2'"
    with (
        pytest.raises(Failed, match="the log has what it may never have"),
        started(command, variables) as program,
    ):
        assert program.is_whole.wait(10)
