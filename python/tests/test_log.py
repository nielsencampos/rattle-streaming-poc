"""
Tests of the log lines, on the examples that the three consumers use.
"""

import json
import os
import subprocess
import sys

import pytest

from doc_files import ROOT
from tremor_consumer.log import STANDARD_ERROR, Log, line_of

EXAMPLES = json.loads((ROOT / "testdata" / "log-lines.json").read_text(encoding="utf-8"))[
    "examples"
]


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda one: one["name"])
def test_each_line(example: dict[str, str | int]) -> None:
    """
    Every byte is the expected one.

    Args:
        example (dict[str, str | int]): The time, the level and the text of a line, and the line.
    """
    line = line_of(example["time_ms"], example["level"], bytes.fromhex(example["text_hex"]))  # type: ignore[arg-type]

    assert line.decode() == example["line"]


def test_a_full_pipe_waits_for_nobody(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    With no room the lines are lost, and a line of its own says how many, before the next one. The
    count only starts over when that line goes out.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts the pipe in the place of the standard error.
    """
    reader, writer = os.pipe()
    os.set_blocking(writer, False)

    try:
        while os.write(writer, bytes(4096)):
            pass
    except BlockingIOError:
        os.set_blocking(writer, True)  # as a program gets it: a write would wait here

    monkeypatch.setattr("tremor_consumer.log.STANDARD_ERROR", writer)
    log = Log()
    log.write("INFO", "one")
    log.write("INFO", "two")
    os.set_blocking(reader, False)

    try:
        while os.read(reader, 65_536):
            pass
    except BlockingIOError:
        log.write("INFO", "three")

    def texts() -> list[str]:
        """
        Read the lines that came, with no time.

        Returns:
            list[str]: The level and the text of each one.
        """
        return [line[25:] for line in os.read(reader, 65_536).decode().splitlines()]

    assert texts() == ["WARNING 2 log lines lost", "INFO three"]
    log.write("INFO", "x" * 600)
    assert texts() == [f"INFO {'x' * 512}..."]
    os.close(reader)
    log.write("INFO", "to nobody")
    assert log.lost == 1
    os.close(writer)
    log.write("INFO", "to nothing")
    assert log.lost == 2


def test_a_closed_standard_error() -> None:
    """
    Nothing that the program opens takes the number 2, where the log would be written.
    """
    code = (
        "import os; os.close(2); from tremor_consumer.log import Log; log = Log();"
        "one = os.open('/dev/null', os.O_RDONLY); log.write('INFO', 'x'); print(one, log.lost)"
    )
    done = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)

    assert done.returncode == 0
    assert int(done.stdout.split()[0]) != STANDARD_ERROR


@pytest.mark.parametrize(
    "last",
    [
        "fail()",
        "import threading; one = threading.Thread(target=fail); one.start(); one.join()",
    ],
)
def test_no_traceback(last: str) -> None:
    """
    An error that nobody expected gives one line, with neither its text nor that of its cause.

    Args:
        last (str): The end of the program, which makes the error: in its main part, or in a thread.
    """
    code = f"""
from tremor_consumer.log import Log

def fail():
    try:
        raise ValueError("Failing row contains (secret)")
    except ValueError as error:
        raise RuntimeError("secret") from error

Log().catch_the_rest()
{last}
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)

    assert done.returncode == ("Thread" not in last)
    assert done.stderr.count("\n") == 1
    assert "Z ERROR broke: RuntimeError at <string>:" in done.stderr
    assert "secret" not in done.stderr
