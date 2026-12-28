"""
Test Capture Mcp

The official clients still write the lines that are kept, and nothing in them is of who captured
them.
"""

import io
import json
import sys
from pathlib import Path
from typing import Any

import anyio
import pytest

import capture_mcp
from capture_mcp import CALLS, NAME, NEW, OLD, OUT, ask, capture, main, relay

KEPT: list[dict[str, Any]] = json.loads((OUT / NAME).read_text(encoding="utf-8"))["conversations"]
SERVER = [sys.executable, "-m", "tremor_mcp.main"]
CLIENT = [sys.executable, capture_mcp.__file__, "--ask"]


def leaves(value: object) -> set[str]:
    """
    Find every text of a JSON value, but for the names of the objects.

    Args:
        value (object): The value.

    Returns:
        set[str]: The texts.
    """
    if isinstance(value, dict):
        return leaves(list(value.values()))
    if isinstance(value, list):
        return {text for one in value for text in leaves(one)}
    return {value} if isinstance(value, str) else set()


def test_nothing_is_of_who_captured_them() -> None:
    """
    Every text in the lines is of the protocol, is in `CALLS`, or is the name `example`, version 1.
    So no name of a machine, folder or person can be there.
    """
    methods = {"server/discover", "initialize", "notifications/initialized", "ping"}
    protocol = methods | {"tools/list", "tools/call", "2.0", NEW, OLD, "example", "1"}
    lines = [json.loads(line) for one in KEPT for line in one["lines"]]
    assert leaves(lines) == protocol | leaves(CALLS)


def test_the_client_in_python_writes_what_is_kept() -> None:
    """
    A new conversation in each version is the one of `testdata/`.
    """
    assert capture({"python": CLIENT}, [SERVER]) == KEPT[:2]


def test_the_client_in_go_writes_what_is_kept(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The whole capture, with both clients and both servers, is the one of `testdata/`. The CI runs
    this one in the job of Go.

    Args:
        tmp_path (Path): Where the capture goes.
        capsys (pytest.CaptureFixture[str]): What it prints.
    """
    assert main(["--out", str(tmp_path / "new")]) == 0
    assert capsys.readouterr().out == f"{tmp_path / 'new' / NAME}\n"
    assert (tmp_path / "new" / NAME).read_bytes() == (OUT / NAME).read_bytes()


@pytest.mark.parametrize("version", [NEW, OLD])
def test_the_two_that_the_capture_starts(
    version: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    The client in Python and what stands between it and a server, each one in this process, where
    the coverage sees them.

    Args:
        version (str): The version of the protocol.
        tmp_path (Path): Where the lines go.
        monkeypatch (pytest.MonkeyPatch): Gives the settings of the server, and its input.
    """
    monkeypatch.setenv("POSTGRES_MCP_PASSWORD", "example")
    monkeypatch.setenv("TREMOR_POSTGRES_PORT", "1")
    assert main(["--ask", version, *SERVER]) == 0

    kept = tmp_path / "lines"
    lines = b"one\ntwo\n"
    reads_all = [sys.executable, "-c", "import sys; sys.exit(len(sys.stdin.readlines()))"]
    assert relay(kept, reads_all, io.BytesIO(lines)) == 2
    assert kept.read_bytes() == lines

    class Input:
        """A standard input with the lines."""

        buffer = io.BytesIO(lines)

    monkeypatch.setattr(sys, "stdin", Input)
    assert main(["--relay", str(kept), *reads_all]) == 2


def test_a_server_that_is_not_there() -> None:
    """
    The client gives an error, and does not wait for ever.
    """
    with pytest.raises(ExceptionGroup, match="TaskGroup"):
        anyio.run(ask, NEW, [sys.executable, "-c", ""])


def test_two_servers_that_did_not_get_the_same(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    The capture stops, since the lines would depend on our servers.

    Args:
        monkeypatch (pytest.MonkeyPatch): Puts an echo of the server in the place of the talk.
    """
    monkeypatch.setattr(capture_mcp, "conversation", lambda _client, _version, server: server)
    with pytest.raises(ValueError, match="python, 2026-07-28: the servers did not get the same"):
        capture({"python": []}, [["one"], ["other"]])
