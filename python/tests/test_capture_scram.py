"""
Test Capture Scram

The login that is kept is right, and a real PostgreSQL still accepts one made in the same way.
"""

from pathlib import Path

import pytest

from capture_scram import NONCE, OUT, PASSWORD, answer, main
from test_capture_postgres import exchanges


def test_the_login_that_is_kept_is_right() -> None:
    """
    The proof and the signature in `testdata/` are the ones that Python calculates from the first
    message of each side.
    """
    kept = exchanges(OUT)
    message, expected = answer(PASSWORD, b"n=,r=" + NONCE, kept["first"][1][9:])
    assert kept["last"][0][5:] == message
    assert kept["last"][1][9:].startswith(expected)


def test_a_wrong_password_gives_another_proof() -> None:
    """
    The password changes both the proof and the signature.
    """
    given = exchanges(OUT)["first"][1][9:]
    right = answer(PASSWORD, b"n=,r=" + NONCE, given)
    wrong = answer("another", b"n=,r=" + NONCE, given)
    assert right[0] != wrong[0]
    assert right[1] != wrong[1]


def test_a_real_postgres_accepts_a_new_login(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    PostgreSQL 19 enters and signs. Its random text and its salt are others each time, so only what
    does not depend on them is the same.

    Args:
        tmp_path (Path): Where the capture goes.
        capsys (pytest.CaptureFixture[str]): What the tool prints.
    """
    assert main(["--out", str(tmp_path)]) == 0
    new, kept = exchanges(tmp_path), exchanges(OUT)
    assert new["start"] == kept["start"]
    assert new["first"][0] == kept["first"][0]
    assert len(capsys.readouterr().out.splitlines()) == len(new) == len(kept) == 3
