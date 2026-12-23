"""
Test Check Here

The check that runs the proved program must accept a right one and refuse a wrong one. Two small
Python programs take its place, since the real one needs the compiler of Rattle.
"""

import sys
from pathlib import Path

import pytest

from check_here import main

# Does what `rattle/here` does. WRONG_REPLY is the exit code for a reply that is not the greeting.
PROGRAM = f"""#!{sys.executable}
import socket, sys
try:
    server = socket.create_connection(("127.0.0.1", 7777), timeout=5)
except OSError:
    sys.exit(2)
server.sendall(b"I'm here, World!")
reply = server.recv(16)
if len(reply) != 16:
    sys.exit(4)
sys.exit(0 if reply == b"I'm here, World!" else WRONG_REPLY)
"""


@pytest.mark.parametrize(("wrong_reply", "expected"), [("5", 0), ("0", 1)])
def test_only_the_right_program_passes(
    wrong_reply: str, expected: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A program that says 0 for any reply must not pass.

    Args:
        wrong_reply (str): The exit code of the program when the server lies.
        expected (int): What the check must return.
        tmp_path (Path): Where the program is written.
        monkeypatch (pytest.MonkeyPatch): Sets the arguments of the command.
    """
    program = tmp_path / "here"
    program.write_text(PROGRAM.replace("WRONG_REPLY", wrong_reply))
    program.chmod(0o755)
    monkeypatch.setattr(sys, "argv", ["check_here.py", str(program)])

    assert main() == expected
