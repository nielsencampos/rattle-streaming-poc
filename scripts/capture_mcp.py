"""
Capture Mcp

Keep what the official MCP clients of Python and Go write, line by line, in the two versions of the
protocol. The library in Rattle reads these lines in its tests, so they come from programs that know
nothing of it. They go to `testdata/mcp-requests.json`. In `python/`:

    uv run python ../scripts/capture_mcp.py --out /tmp/capture

Each client talks to our servers in Python and in Go, and has to write the same to both. Between
them there is this same program, which keeps each line and hands it over. The servers have no
PostgreSQL, since here only the questions matter. The client gives an example as its name, so
nothing of who runs this is in the lines. Needs Go.
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import Any, BinaryIO, Final
from warnings import catch_warnings

import anyio
from mcp import Client, StdioServerParameters
from mcp.client.client import ConnectMode
from mcp.shared.exceptions import MCPDeprecationWarning, MCPError
from mcp.types import Implementation

from doc_files import ROOT

OUT: Final[Path] = ROOT / "testdata"
NAME: Final[str] = "mcp-requests.json"
ABOUT: Final[str] = (
    "What the official MCP clients of Python and Go wrote, a line for each message, as"
    " scripts/capture_mcp.py kept them. Do not edit: run the script."
)
NEW: Final[str] = "2026-07-28"
OLD: Final[str] = "2025-11-25"
LIMIT_S: Final[int] = 60
# Texts of other languages and with escapes, a number, a null, a list, and a tool that is not there.
CALLS: Final[list[dict[str, Any]]] = [
    {"name": "data_freshness", "arguments": {}},
    {"name": "get_earthquake", "arguments": {"event_id": 'é "quoted" \\ \n 地震 🌋'}},
    {"name": "search_earthquakes", "arguments": {"limit": 5, "start": None, "end": "2026-12-28"}},
    {"name": "no_such_tool", "arguments": {"list": [1, -2, {"deep": True}]}},
]


def relay(kept: Path, command: list[str], source: BinaryIO) -> int:
    """
    Start a server, and hand it each line that comes, after keeping it. Its answers go straight to
    who started this.

    Args:
        kept (Path): The file of the lines.
        command (list[str]): The command of the server.
        source (BinaryIO): Where the lines come from.

    Returns:
        int: The code of the server.
    """
    with (
        subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as server,
        kept.open("wb", buffering=0) as file,
    ):
        assert server.stdin is not None

        for line in source:
            file.write(line)
            server.stdin.write(line)
            server.stdin.flush()

    return server.returncode


async def ask(version: str, command: list[str]) -> None:
    """
    Ask a server as the program in Go does, with the client of Python.

    Args:
        version (str): The version of the protocol.
        command (list[str]): The command of the server.

    Raises:
        MCPError: If the server does not list its tools.
        TimeoutError: If the server takes too long.
    """
    mode: ConnectMode = "auto" if version == NEW else "legacy"
    server = StdioServerParameters(command=command[0], args=command[1:], env=dict(os.environ))

    with anyio.fail_after(LIMIT_S):
        async with Client(
            server, mode=mode, client_info=Implementation(name="example", version="1")
        ) as client:
            await client.list_tools()

            for one in CALLS:
                with suppress(MCPError):
                    await client.call_tool(one["name"], one["arguments"])

            if version == OLD:
                with catch_warnings(action="ignore", category=MCPDeprecationWarning):
                    await client.send_ping()


def conversation(client: list[str], version: str, server: list[str]) -> list[str]:
    """
    Let a client talk to a server.

    Args:
        client (list[str]): The command of the client. The version and the server go after it.
        version (str): The version of the protocol.
        server (list[str]): The command of the server.

    Returns:
        list[str]: The lines that the client wrote, with no line break.

    Raises:
        subprocess.CalledProcessError: If the client failed.
        subprocess.TimeoutExpired: If it took too long.
    """
    # A port that is taken and where nobody listens: nothing here gets to a PostgreSQL.
    with tempfile.TemporaryDirectory() as folder, socket.socket() as nobody:
        nobody.bind(("127.0.0.1", 0))
        kept = Path(folder) / "lines"
        between = [sys.executable, str(Path(__file__).resolve()), "--relay", str(kept), *server]
        settings = {
            "POSTGRES_MCP_PASSWORD": "example",
            "TREMOR_POSTGRES_PORT": str(nobody.getsockname()[1]),
        }
        subprocess.run(
            [*client, version, *between],
            env=os.environ | settings,
            input=json.dumps(CALLS).encode(),
            stdout=subprocess.DEVNULL,
            timeout=LIMIT_S,
            check=True,
        )

        return kept.read_text(encoding="utf-8").splitlines()


def capture(clients: dict[str, list[str]], servers: list[list[str]]) -> list[dict[str, Any]]:
    """
    Let each client talk to each server, in each version.

    Args:
        clients (dict[str, list[str]]): The command of each client, by its name.
        servers (list[list[str]]): The commands of the servers.

    Returns:
        list[dict[str, Any]]: The conversations, each one with its client, its version and its
            lines.

    Raises:
        ValueError: If a client does not write the same to every server.
        subprocess.CalledProcessError: As in `conversation`.
        subprocess.TimeoutExpired: As in `conversation`.
    """
    found = []

    for name, client in clients.items():
        for version in (NEW, OLD):
            first, *others = [conversation(client, version, server) for server in servers]

            if any(other != first for other in others):
                raise ValueError(f"{name}, {version}: the servers did not get the same")

            found.append({"client": name, "version": version, "lines": first})

    return found


def built(folder: Path, name: str) -> list[str]:
    """
    Build a program in Go.

    Args:
        folder (Path): Where it goes.
        name (str): Its name in `go/cmd/`.

    Returns:
        list[str]: Its command.

    Raises:
        subprocess.CalledProcessError: If it does not build.
    """
    program = folder / name
    command = ["go", "build", "-o", str(program), f"./cmd/{name}"]
    subprocess.run(command, cwd=ROOT / "go", check=True)

    return [str(program)]


def main(arguments: list[str] | None = None) -> int:
    """
    Capture the lines, or be what stands between a client and a server.

    Args:
        arguments (list[str] | None): The command line, or None for the real one.

    Returns:
        int: 0, or the code of the server when it stands in the middle.

    Raises:
        MCPError: As in `ask`.
        TimeoutError: As in `ask`.
        ValueError: As in `capture`.
        subprocess.CalledProcessError: As in `built` and `conversation`.
        subprocess.TimeoutExpired: As in `conversation`.
    """
    given = sys.argv[1:] if arguments is None else arguments

    # The two that this program starts by itself take a whole command, which argparse would read.
    match given:
        case ["--relay", kept, *command]:
            return relay(Path(kept), command, sys.stdin.buffer)
        case ["--ask", version, *command]:
            anyio.run(ask, version, command)
            return 0

    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[1])
    parser.add_argument("--out", type=Path, default=OUT, help=f"the folder of {NAME}")
    out: Path = parser.parse_args(given).out

    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        clients = {
            "python": [sys.executable, str(Path(__file__).resolve()), "--ask"],
            "go": built(folder, "mcp-client"),
        }
        servers = [[sys.executable, "-m", "tremor_mcp.main"], built(folder, "mcp-server")]
        found = {"about": ABOUT, "conversations": capture(clients, servers)}

    out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(found, ensure_ascii=False, indent=1) + "\n"
    (out / NAME).write_text(text, encoding="utf-8")
    print(out / NAME)

    return 0


if __name__ == "__main__":
    sys.exit(main())
