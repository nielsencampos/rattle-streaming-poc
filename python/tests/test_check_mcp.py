"""
Test Check MCP

The check of the MCP server in Rattle must accept a right server and refuse a wrong one. The CI does
not have the compiler of Rattle, so the right one is the server in Python, in the groups that are
only about what all the servers do. The PostgreSQL is real.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import check_mcp
import check_postgres
from check_mcp import GROUPS
from compare_mcp import PASSWORD, PORT

RIGHT = f"{Path(sys.executable).parent}/mcp-server"
# It answers nothing, writes a line that nobody expects, and leaves with a wrong code.
WRONG = "import sys; sys.stderr.write('2026-01-01T00:00:00.000Z INFO hello\\n'); sys.exit(3)"
# It answers nothing, and never leaves.
DEAF = "import signal; signal.pthread_sigmask(signal.SIG_BLOCK, [2, 15]); signal.pause()"


def test_the_server_in_python(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    These groups are right with a server that does what the page of the servers says.

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the command line, and gives it more time.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    monkeypatch.setattr(sys, "argv", ["check_mcp.py", RIGHT, "idle", "sockets", "start"])
    monkeypatch.setattr(check_mcp, "SOON_S", 10.0)
    monkeypatch.setattr(check_mcp, "START_S", 10.0)
    code = check_mcp.main()
    assert code == 0, capsys.readouterr().out


@pytest.mark.parametrize("body", [WRONG, DEAF])
def test_a_wrong_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """
    Every group sees a server that does not answer, and none waits for it without end.

    Args:
        tmp_path (Path): Where the program is written.
        monkeypatch (pytest.MonkeyPatch): Makes the waits of the check shorter.
        body (str): The program.
    """
    file = tmp_path / "wrong"
    file.write_text(f"#!{sys.executable} -S\n{body}\n")
    file.chmod(0o755)
    monkeypatch.setattr(check_mcp, "LIMIT_S", 0.5)
    monkeypatch.setattr(check_mcp, "START_S", 0.1)
    monkeypatch.setattr(check_postgres, "WAIT_S", 0.5)
    variables = {PASSWORD: "made-up", PORT: "1"}
    with ThreadPoolExecutor() as pool:
        found = list(pool.map(lambda one: list(one(str(file), variables)), GROUPS))
    seen = [any(got != wanted for _, got, wanted in cases) for cases in found]
    assert seen == [True] * len(GROUPS)
