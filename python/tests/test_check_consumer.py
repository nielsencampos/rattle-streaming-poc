"""
Test Check Consumer

The check of the consumer in Rattle must accept a right consumer and refuse a wrong one. The CI does
not have the compiler of Rattle, so the right one is the consumer in Python, which has the same log
(docs/consumer.md). The servers are real.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import check_consumer
import check_postgres
from check_consumer import GROUPS, group
from real_kafka import broker

RIGHT = f"{Path(sys.executable).parent}/consume"
# It writes a line that nobody expects, and leaves at once with a wrong code.
WRONG = "import sys; sys.stderr.write('2026-01-01T00:00:00.000Z INFO hello\\n'); sys.exit(3)"
# The other groups look at what is only of the one in Rattle, such as when it opens a connection.
SHARED = ("unknown", "between", "without_kafka")


def test_the_consumer_in_python(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The groups are right with a consumer that does what the page of the consumers says.
    """
    monkeypatch.setattr(sys, "argv", ["check_consumer.py", RIGHT, *SHARED])
    code = check_consumer.main()
    assert code == 0, capsys.readouterr().out


def test_a_wrong_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Every group sees a program that does nothing, and none waits for it without end.
    """
    file = tmp_path / "wrong.py"
    file.write_text(WRONG)
    monkeypatch.setattr(check_consumer, "LIMIT_S", 1.0)
    monkeypatch.setattr(check_postgres, "WAIT_S", 1.0)
    with broker("wrong") as kafka, ThreadPoolExecutor(3) as pool:
        found = list(pool.map(lambda one: group(one, f"{sys.executable} {file}", kafka), GROUPS))
    seen = [any(got != wanted for _, got, wanted in cases) for cases in found]
    assert seen == [True] * len(GROUPS)
