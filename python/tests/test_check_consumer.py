"""
Test Check Consumer

The check of the consumer in Rattle must accept a right consumer and refuse a wrong one. The CI does
not have the compiler of Rattle, so the right one is the consumer in Python, which has the same log
(docs/consumer.md). The servers are real.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

import check_consumer
import check_postgres
from check_consumer import GROUPS, group, without_kafka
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

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the command line.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    monkeypatch.setattr(sys, "argv", ["check_consumer.py", RIGHT, *SHARED])
    code = check_consumer.main()
    assert code == 0, capsys.readouterr().out


def test_a_wrong_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Every group sees a program that does nothing, and none waits for it without end.

    Args:
        tmp_path (Path): Where the program is written.
        monkeypatch (pytest.MonkeyPatch): Makes the waits of the check shorter.
    """
    file = tmp_path / "wrong.py"
    file.write_text(WRONG)
    monkeypatch.setattr(check_consumer, "LIMIT_S", 1.0)
    monkeypatch.setattr(check_postgres, "WAIT_S", 1.0)
    with broker("wrong") as kafka, ThreadPoolExecutor(3) as pool:
        found = list(pool.map(lambda one: group(one, f"{sys.executable} {file}", kafka), GROUPS))
    seen = [any(got != wanted for _, got, wanted in cases) for cases in found]
    assert seen == [True] * len(GROUPS)


# It asks its port for something five times, and warns this many times.
KNOCKS = """
import os, signal, socket, sys
signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
def say(text): print(f"2026-01-01T00:00:00.000Z {text}", file=sys.stderr, flush=True)
say("INFO started: topic nothing, from the start")
for number in range(5):
    with socket.create_connection(("127.0.0.1", int(os.environ["TREMOR_KAFKA_PORT"]))) as one:
        one.sendall(b"hello")
        one.recv(1)
    if number < WARNS:
        say("WARNING Kafka: gone")
signal.sigwait([signal.SIGTERM])
say("INFO stopped: a signal asked for it")
"""


@pytest.mark.parametrize(("warns", "is_right"), [(0, False), (1, True), (2, False)])
def test_how_many_warnings(tmp_path: Path, warns: int, is_right: bool) -> None:
    """
    With no Kafka, a consumer that says nothing is seen, and so is one that repeats itself. No
    server is needed.

    Args:
        tmp_path (Path): Where the program is written.
        warns (int): How many times the program warns.
        is_right (bool): Whether that is right.
    """
    file = tmp_path / "knocks.py"
    file.write_text(KNOCKS.replace("WARNS", str(warns)))
    nobody: Any = None
    found = list(without_kafka(f"{sys.executable} {file}", {}, nobody, nobody))
    wrong = [about.strip() for about, got, wanted in found if got != wanted]
    assert wrong == ([] if is_right else ["its lines"])
