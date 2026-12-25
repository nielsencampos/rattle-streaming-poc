"""
Test Capture Session

A real PostgreSQL still answers what the tests of the Rattle session are given.
"""

import socket
import threading
from pathlib import Path

import pytest

from capture_session import COMMIT, OUT, Client, leave_waiting, main
from test_capture_postgres import exchanges


def test_a_new_capture_is_the_one_kept(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    PostgreSQL 19 answers the same bytes to each step of a session, also to the one where the row of
    a COMMIT with no answer is there.

    Args:
        tmp_path (Path): Where the capture goes.
        capsys (pytest.CaptureFixture[str]): What the tool prints.
    """
    assert main(["--out", str(tmp_path)]) == 0
    assert exchanges(tmp_path) == exchanges(OUT)
    assert len(capsys.readouterr().out.splitlines()) == len(exchanges(OUT)) == 12


def test_a_commit_that_never_waits_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    If every COMMIT is answered, the tool says so and does not go on forever.

    Args:
        monkeypatch (pytest.MonkeyPatch): Takes the pause away.
    """
    monkeypatch.setattr("capture_session.time.sleep", lambda _seconds: None)
    ready = b"Z\0\0\0\5I"

    def answer(connection: socket.socket) -> None:
        """
        Say that all is well after each Sync.

        Args:
            connection (socket.socket): The other end.
        """
        while data := connection.recv(65536):
            connection.sendall(ready * data.count(b"S\0\0\0\4"))

    with socket.create_server(("127.0.0.1", 0)) as listener:
        client = Client(listener.getsockname()[1])
        server, _ = listener.accept()
        thread = threading.Thread(target=answer, args=(server,))
        thread.start()
        with pytest.raises(TimeoutError, match="no COMMIT"):
            leave_waiting(client)
        client.close()
        thread.join()
        server.close()
    assert COMMIT.endswith(b"S\0\0\0\4")
