"""
Capture Answers

Keep what our MCP servers in Python and Go answer, which the official library of each language
writes. The answers of the library in Rattle are compared with these. They go to
`testdata/mcp-answers.json`. In `python/`:

    uv run python ../scripts/capture_answers.py --out /tmp/capture

The requests are the ones that the client in Python wrote, in `testdata/mcp-requests.json`, some
questions of `testdata/mcp-v1/cases.json` whose answers have characters that need care, and requests
that are wrong. The servers share a PostgreSQL of its own, with the rows of
`testdata/mcp-v1/rows.sql`. Needs Docker and Go.
"""

import argparse
import json
import signal
import sys
import tempfile
from pathlib import Path
from typing import Any, Final

from capture_mcp import NAME as REQUESTS
from capture_mcp import OUT, built
from compare_consumers import postgres
from compare_mcp import CASES, FOLDER, NEW, OLD, started

NAME: Final[str] = "mcp-answers.json"
ABOUT: Final[str] = (
    "What our MCP servers in Python and Go answered to each request, as scripts/capture_answers.py"
    " kept it. Do not edit: run the script."
)
# The cases of cases.json that are asked too, by their names.
ASKED: Final[list[str]] = [
    "quotes, a backslash, a tab and a line break in the place",
    "characters that are not ASCII, and one of the ends of a line in Unicode",
    "a control character in the place",
    "no earthquake in the period",
    "a limit of 0",
]
PREFIX: Final[str] = "io.modelcontextprotocol/"


def request(version: str, number: int | str, method: str, params: dict[str, Any]) -> str:
    """
    Write a request.

    Args:
        version (str): The version of the protocol. The new one says itself in each request.
        number (int | str): The `id`.
        method (str): The method.
        params (dict[str, Any]): The parameters. Its `_meta`, if it has one, stays as it is.

    Returns:
        str: The line, with no line break.
    """
    meta = {f"{PREFIX}protocolVersion": NEW, f"{PREFIX}clientCapabilities": {}}
    if version == NEW:
        params = {"_meta": meta} | params
    whole = {"jsonrpc": "2.0", "id": number, "method": method, "params": params}
    return json.dumps(whole, ensure_ascii=False)


def requests(version: str) -> list[str]:
    """
    Give the requests of a version, in their order.

    Args:
        version (str): The version of the protocol.

    Returns:
        list[str]: The lines, also the notifications, which have no answer.
    """
    kept = json.loads((OUT / REQUESTS).read_text(encoding="utf-8"))["conversations"]
    lines = next(
        list(one["lines"]) for one in kept if (one["client"], one["version"]) == ("python", version)
    )
    cases = {case["name"]: case for case in CASES}
    for name in ASKED:
        call = {"name": cases[name]["tool"], "arguments": cases[name]["arguments"]}
        lines.append(request(version, f'é "{len(lines)}"', "tools/call", call))
    lines += [
        request(version, 101, "tools/call", {"name": "data_freshness", "arguments": []}),
        request(version, 102, "tools/drop", {}),
    ]
    if version == NEW:
        other = {f"{PREFIX}protocolVersion": "2020-01-01", f"{PREFIX}clientCapabilities": {}}
        lines += [
            request(version, 103, "tools/list", {"_meta": other}),
            request(version, 104, "tools/list", {"_meta": {f"{PREFIX}protocolVersion": NEW}}),
        ]
    return lines


def answers(command: str, variables: dict[str, str], lines: list[str]) -> list[Any]:
    """
    Ask a server, one request after the other.

    Args:
        command (str): Its command, as in a shell.
        variables (dict[str, str]): Its settings.
        lines (list[str]): The requests.

    Returns:
        list[Any]: The answer to each one, or None for a notification.

    Raises:
        Failed: If the server does not answer.
    """
    found: list[Any] = []
    with started(command, variables) as server:
        for line in lines:
            server.write(line.encode())
            asked = json.loads(line)
            found.append(server.wait(asked["id"]) if "id" in asked else None)
    return found


def capture(servers: dict[str, str]) -> list[dict[str, Any]]:
    """
    Ask each server everything, in each version.

    Args:
        servers (dict[str, str]): The command of each server, by its name.

    Returns:
        list[dict[str, Any]]: The conversations, each one with its version and its exchanges: the
            request, and the answer of each server.

    Raises:
        Failed: As in `answers`.
        RuntimeError: As in `postgres`.
        psycopg.OperationalError: As in `postgres`.
    """
    found = []
    with postgres("answers", user="MCP") as (variables, owner):
        owner.execute((FOLDER / "rows.sql").read_bytes())
        for version in (NEW, OLD):
            lines = requests(version)
            columns = [answers(command, variables, lines) for command in servers.values()]
            exchanges = [
                {"request": line, **dict(zip(servers, row, strict=True))}
                for line, *row in zip(lines, *columns, strict=True)
            ]
            found.append({"version": version, "exchanges": exchanges})
    return found


def main(arguments: list[str] | None = None) -> int:
    """
    Capture the answers.

    Args:
        arguments (list[str] | None): The command line, or None for the real one.

    Returns:
        int: 0.

    Raises:
        Failed: As in `capture`.
        RuntimeError: As in `capture`.
        psycopg.OperationalError: As in `capture`.
        subprocess.CalledProcessError: As in `built`.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[1])
    parser.add_argument("--out", type=Path, default=OUT, help=f"the folder of {NAME}")
    out: Path = parser.parse_args(arguments).out

    with tempfile.TemporaryDirectory() as name:
        servers = {
            "python": f"{sys.executable} -m tremor_mcp.main",
            "go": built(Path(name), "mcp-server")[0],
        }
        found = {"about": ABOUT, "conversations": capture(servers)}

    out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(found, ensure_ascii=False, indent=1) + "\n"
    (out / NAME).write_text(text, encoding="utf-8")
    print(out / NAME)

    return 0


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
