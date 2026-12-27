"""
Test Check Stops

The check of why the consumer stops must accept a right consumer and refuse a wrong one. The CI does
not have the compiler of Rattle, so the right one is the consumer in Python. The servers are real.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import check_consumer
import check_outages
import check_postgres
import check_stops
from check_outages import group
from check_stops import GROUPS, cancelled, full_log, no_topic
from compare_consumers import MARK, Failed, started
from test_check_consumer import RIGHT, WRONG

# The others look at sentences that are only of the one in Rattle, or measure waits, and the
# machine of the CI does other things at the same time. The waits of `no_topic` have seconds to
# spare.
SHARED = (no_topic, full_log, cancelled)


def test_the_consumer_in_python(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    It warns and stops with no topic, loses only lines of the log, and saves what was cancelled.
    """
    names = [one.__name__ for one in SHARED]
    monkeypatch.setattr(sys, "argv", ["check_stops.py", RIGHT, *names, "--logs"])
    code = check_outages.main(GROUPS)
    said = capsys.readouterr().out
    assert code == 0, said
    assert all(f"---- {name}" in said for name in names)


def test_a_wrong_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Every group sees a program that does nothing, and none waits for it without end.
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


@pytest.mark.parametrize("told", ["a-password", MARK])
def test_a_log_that_tells(told: str) -> None:
    """
    No program may write a password in its log, nor a text of a message.
    """
    variables = {"POSTGRES_CONSUMER_PASSWORD": "a-password"}
    command = f"sh -c 'echo it is {told}, and more >&2'"
    with (
        pytest.raises(Failed, match="the log has what it may never have"),
        started(command, variables) as program,
    ):
        assert program.is_whole.wait(10)
