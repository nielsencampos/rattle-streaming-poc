"""
Test Capture Catalog

The catalog comes whole, in order and with nothing twice, from a server of the test that refuses, as
the USGS does, a period with too many events.
"""

import gzip
import hashlib
import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

import capture_catalog

UNTIL = datetime(2001, 1, 1, tzinfo=UTC)
# The two ends of a year, a crowd in a few days, and one that is already out.
TIMES = [
    datetime(1568, 1, 1, tzinfo=UTC),
    datetime(1999, 12, 31, 23, 59, 59, 999000, tzinfo=UTC),
    *(datetime(2000, 7, 1, tzinfo=UTC) + timedelta(hours=hour) for hour in range(40)),
    datetime(2000, 12, 31, 23, 59, 59, 999000, tzinfo=UTC),
    UNTIL,
]
MOST = 7


@dataclass
class Service:
    """
    A catalog like the one of the USGS, with fewer events in each answer.
    """

    address: str = ""
    asked: int = 0
    failures: list[int] = field(default_factory=list)  # codes to give before anything else
    missing: int = 0  # how many events less than it says

    def answer(self, query: dict[str, list[str]]) -> tuple[int, bytes]:
        """
        Answer one request.

        Args:
            query (dict[str, list[str]]): What comes after the address.

        Returns:
            tuple[int, bytes]: The code and the body.
        """
        self.asked += 1
        if self.failures:
            return self.failures.pop(0), b"not now"

        start, end = (
            datetime.fromisoformat(query[name][0]).replace(tzinfo=UTC)
            for name in ("starttime", "endtime")
        )
        found = [number for number, one in enumerate(TIMES) if start <= one <= end]

        if len(found) > MOST:
            return 400, b"%d matching events exceeds search limit of %d." % (len(found), MOST)

        features = ",\n".join(json.dumps({"id": f"e{one}"}) for one in found[self.missing :])

        return 200, b'{"metadata":{"count":%d},"features":[%s]}' % (len(found), features.encode())


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Iterator[Service]:
    """
    Start the server, and make the script wait for nothing after an error.

    Args:
        monkeypatch (pytest.MonkeyPatch): Takes the waits away.

    Yields:
        Service: The server.
    """
    monkeypatch.setattr(capture_catalog, "WAITS_S", (0, 0))
    made = Service()

    class Handler(BaseHTTPRequestHandler):
        """
        Gives the requests to the service.
        """

        def do_GET(self) -> None:
            """
            Answer, compressed.
            """
            code, body = made.answer(parse_qs(urlsplit(self.path).query))
            packed = gzip.compress(body) if code == 200 else body
            self.send_response(code)
            self.send_header("Content-Length", str(len(packed)))
            if code == 200:
                self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            self.wfile.write(packed)

        def log_message(self, format: str, *args: Any) -> None:
            """
            Write nothing.

            Args:
                format (str): The text.
                *args (Any): What goes in it.
            """

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    made.address = f"http://127.0.0.1:{server.server_port}/query"
    yield made
    server.shutdown()
    server.server_close()


def run(service: Service, out: Path) -> Path:
    """
    Download the catalog.

    Args:
        service (Service): The server.
        out (Path): The folder.

    Returns:
        Path: The file.

    Raises:
        OSError: As in `capture_catalog.main`.
        ValueError: As in `capture_catalog.main`.
    """
    arguments = ["--until", "2001-01-01", "--source", service.address, "--out", str(out)]
    assert capture_catalog.main(arguments) == 0

    return out / "catalog-2001-01-01.jsonl.gz"


def ids(file: Path) -> list[str]:
    """
    Read the events of a file.

    Args:
        file (Path): The file.

    Returns:
        list[str]: Their IDs, in order.
    """
    lines = gzip.decompress(file.read_bytes()).splitlines()

    return [event["id"] for line in lines for event in json.loads(line)["features"]]


def test_it_has_everything_once(
    service: Service, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    Every event before the end is there once, in order, and what it says is what the file has.

    Args:
        service (Service): The server.
        tmp_path (Path): The folder.
        capsys (pytest.CaptureFixture[str]): Has what it prints.
    """
    file = run(service, tmp_path)

    assert ids(file) == [f"e{number}" for number in range(len(TIMES) - 1)]
    printed = capsys.readouterr().out
    assert f"{len(TIMES) - 1} events in " in printed
    assert hashlib.sha256(file.read_bytes()).hexdigest() in printed


def test_it_goes_on_from_where_it_stopped(service: Service, tmp_path: Path) -> None:
    """
    An error that passes is tried again. With more of them it stops, and the next time it asks only
    for what is missing.

    Args:
        service (Service): The server.
        tmp_path (Path): The folder.
    """
    service.failures = [503, 503]
    whole = run(service, tmp_path / "whole").read_bytes()

    out = tmp_path / "cut"
    last = sorted((tmp_path / "whole" / "parts-2001-01-01").glob("*.gz"))[-1]
    first = run(service, out)
    first.unlink()
    (out / "parts-2001-01-01" / last.name).unlink()
    service.failures = [503] * 3
    with pytest.raises(OSError, match="503"):
        run(service, out)
    assert not first.exists()

    service.asked = 0
    assert run(service, out).read_bytes() == whole
    assert service.asked == 1


@pytest.mark.parametrize(("code", "missing"), [(400, 0), (0, 1)])
def test_a_wrong_answer(service: Service, tmp_path: Path, code: int, missing: int) -> None:
    """
    It stops at another error 400, and at an answer with fewer events than it says.

    Args:
        service (Service): The server.
        tmp_path (Path): The folder.
        code (int): The error, or 0.
        missing (int): How many events are missing in each answer.
    """
    service.failures = [code] * 3 if code else []
    service.missing = missing

    with pytest.raises((OSError, ValueError), match="400|and 0 came"):
        run(service, tmp_path)


def test_too_short_to_split() -> None:
    """
    A single moment with too many events is an error, and not a loop.
    """
    with pytest.raises(ValueError, match="too many events"):
        capture_catalog.halves((UNTIL, UNTIL))
