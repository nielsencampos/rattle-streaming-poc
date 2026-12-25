"""
Test Capture Postgres

The capture runs a PostgreSQL of its own and libpq against it. What it gets today must be what is
kept in `testdata/`, except for what changes with each connection.
"""

import json
import re
from pathlib import Path

import pytest

from capture_postgres import OUT, image, main

KEY = re.compile(rb"K\x00\x00\x00\x0c.{8}", re.DOTALL)


def exchanges(folder: Path) -> dict[str, tuple[bytes, bytes]]:
    """
    Read the captures of a folder, without the number and the key of the server's process, which are
    others each time.

    Args:
        folder (Path): The folder of the JSON files.

    Returns:
        dict[str, tuple[bytes, bytes]]: What each side sent, for each name.
    """
    found = {}
    for path in folder.glob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        response = KEY.sub(b"K", bytes.fromhex(record["response"]))
        found[path.stem] = (bytes.fromhex(record["request"]), response)
    return found


def test_a_new_capture_is_the_one_kept(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    libpq and a real PostgreSQL 19 still send the bytes that the Rattle tests use.

    Args:
        tmp_path (Path): Where the capture goes.
        capsys (pytest.CaptureFixture[str]): What the tool prints.
    """
    assert main(["--out", str(tmp_path)]) == 0
    assert exchanges(tmp_path) == exchanges(OUT)
    assert len(capsys.readouterr().out.splitlines()) == len(exchanges(OUT)) == 12


def test_the_image_has_to_be_pinned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    An image without a digest is refused.

    Args:
        tmp_path (Path): Where the wrong Compose file goes.
        monkeypatch (pytest.MonkeyPatch): Points the tool there.
    """
    compose = tmp_path / "docker-compose.yml"
    compose.write_text("image: postgres:19.0\n", encoding="utf-8")
    monkeypatch.setattr("capture_postgres.COMPOSE", compose)
    with pytest.raises(ValueError, match="no image"):
        image()
