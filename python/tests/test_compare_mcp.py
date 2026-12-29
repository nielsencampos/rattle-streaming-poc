"""
Tests of scripts/compare_mcp.py: the server in Python, which has to be right, beside one that lies
in many places.
"""

import subprocess
import sys
from pathlib import Path

import pytest

import compare_mcp
from compare_mcp import Failed, differences, main, named, started
from doc_files import ROOT

# The server in Python, with some lies.
LIAR = """
import sys
import tremor_mcp.check as check, tremor_mcp.database as database, tremor_mcp.main as main
check.LONGEST_BY_DAY *= 2
database.TOO_LONG = "it was slow"
main.LARGEST_ANSWER = 1 << 30
main.signal.signal = lambda *_: None
sys.exit(main.main())
"""


def test_the_server_in_python_and_a_liar(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The first is equal to the contract, and each lie of the second is there.

    Args:
        monkeypatch (pytest.MonkeyPatch): Gives the command line.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    liar = f"{sys.executable} -c '{LIAR}'"
    python = f"{sys.executable} -m tremor_mcp.main"
    monkeypatch.setattr(
        sys, "argv", ["compare", "--server", f"python={python}", "--server", f"liar={liar}"]
    )

    assert main() == 1

    first, *lies = capsys.readouterr().out.split("liar and ")
    assert first == "python and what is expected: equal\n"
    assert len(lies) == 2

    for lie in lies:
        assert "2026-07-28: 366 days and one second: " in lie
        assert "2025-11-25: 366 days and one second: " in lie
        assert "outages: a question of more than 5 seconds: 'error: it was slow'" in lie
        assert "outages: an answer of more than 1 MiB: " in lie
        assert "outages: the code: -15, and not 0" in lie
        assert max(map(len, lie.splitlines())) <= compare_mcp.LONGEST_LINE + 2


def test_the_server_in_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    It is equal to the contract too. The CI runs this one in the job of Go.

    Args:
        tmp_path (Path): Where the program goes.
        monkeypatch (pytest.MonkeyPatch): Gives the command line.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    program = tmp_path / "server"
    build = ["go", "build", "-o", str(program), "./cmd/mcp-server"]
    subprocess.run(build, cwd=ROOT / "go", check=True)
    monkeypatch.setattr(sys, "argv", ["compare", "--server", f"go={program}"])
    code = main()

    assert capsys.readouterr().out == "go and what is expected: equal\n"
    assert code == 0


@pytest.mark.parametrize(
    ("code", "why"),
    [
        ("pass", "it left before it answered"),
        ("print('hello', flush=True); input(); input()", "a line of its standard output is not"),
        ("import time; time.sleep(60)", "no answer in 1 s"),
    ],
)
def test_a_server_that_does_not_answer(
    code: str, why: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    It says why, and never waits for ever.

    Args:
        code (str): The program that takes the place of the server.
        why (str): What the comparison says.
        monkeypatch (pytest.MonkeyPatch): Makes the wait shorter.
    """
    monkeypatch.setattr(compare_mcp, "ANSWER_LIMIT_S", 1.0)

    with started(f'{sys.executable} -c "{code}"', {}) as server, pytest.raises(Failed, match=why):
        server.greet()


def test_a_server_that_does_not_leave(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Its code is a sentence, and the program is killed.

    Args:
        monkeypatch (pytest.MonkeyPatch): Makes the wait shorter.
    """
    monkeypatch.setattr(compare_mcp, "LEAVE_LIMIT_S", 0.2)

    with started(f'{sys.executable} -c "import time; time.sleep(60)"', {}) as server:
        assert server.leave("input") == "it still runs after 0.2 s"


def test_a_server_that_does_not_start(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The comparison says it, and leaves with 1.

    Args:
        monkeypatch (pytest.MonkeyPatch): Gives the command line, and what fails.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    with pytest.raises(Failed, match="it did not start"), started("/no/such/program", {}):
        pass

    def fails(*_: str) -> None:
        """
        Fail.

        Raises:
            Failed: Always.
        """
        raise Failed("it did not start")

    monkeypatch.setattr(compare_mcp, "outcomes", fails)
    monkeypatch.setattr(sys, "argv", ["compare", "--server", "python=x"])

    assert main() == 1
    assert capsys.readouterr().out == "python: it did not start\n"


def test_the_differences() -> None:
    """A step that only one has, another value, and a log with a line more."""
    assert differences({"a": 1, "b": ["x"]}, {"b": ["x", "y"], "c": 2}) == [
        "a: 1, and not 'nothing'",
        "b: 'nothing', and not 'y'",
        "c: 'nothing', and not 2",
    ]


def test_the_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A server needs a name and a command, and two need different names.

    Args:
        monkeypatch (pytest.MonkeyPatch): Gives the command line.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    assert named("go=./server --fast=1") == ("go", "./server --fast=1")

    for wrong in ("go", "go=", "=x", "Go=x"):
        with pytest.raises(Exception, match="not NAME=COMMAND"):
            named(wrong)

    monkeypatch.setattr(sys, "argv", ["compare", "--server", "go=x", "--server", "go=y"])
    with pytest.raises(SystemExit):
        main()
    assert "two servers have the same name" in capsys.readouterr().err
