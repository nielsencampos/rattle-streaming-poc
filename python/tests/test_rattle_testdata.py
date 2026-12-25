"""
Test Rattle Testdata

The bytes in the `captured.rt` of each codec must be the ones in `testdata/`, since the Rattle tests
use the first and the captures write the second. The digests in the tests of `scram` must be
the ones of `hashlib`.
"""

import hashlib
import re
from pathlib import Path

import pytest

from rattle_testdata import (
    LEMMAS,
    POSTGRES,
    POSTGRES_HEADER,
    POSTGRES_TARGET,
    ROOT,
    SESSION,
    SESSION_HEADER,
    SESSION_TARGET,
    TARGET,
    WIDTH,
    antt_list,
    array,
    comment,
    generate,
    generate_lemmas,
    main,
)


def test_the_rattle_copy_is_up_to_date() -> None:
    """`captured.rt` is what the script writes today."""
    assert TARGET.read_text(encoding="utf-8") == generate()


def test_the_copy_of_postgres_is_up_to_date() -> None:
    """The `captured.rt` of the PostgreSQL codec is what the script writes today."""
    assert POSTGRES_TARGET.read_text(encoding="utf-8") == generate(POSTGRES, POSTGRES_HEADER)
    assert SESSION_TARGET.read_text(encoding="utf-8") == generate(SESSION, SESSION_HEADER)


def test_the_digests_of_scram_are_the_ones_of_hashlib() -> None:
    """The Rattle tests of SHA-256 expect what Python gives for the same bytes."""
    text = (ROOT / "rattle/tremor_pg/scram/src/tests_sha256.rt").read_text(encoding="utf-8")
    found = bytes(int(byte, 16) for byte in re.findall(r"0x([0-9A-F]{2})", text))
    each_size = b"".join(hashlib.sha256(bytes(range(size))).digest() for size in range(131))
    two_blocks = b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"
    examples = (b"", b"abc", two_blocks, b"a" * 1_000_000, each_size)
    assert found == b"".join(hashlib.sha256(one).digest() for one in examples)


def test_the_antt_copy_is_up_to_date() -> None:
    """`CapturedBytes.antt`, which the lemmas on the specs read, is what the script writes today."""
    assert LEMMAS.read_text(encoding="utf-8") == generate_lemmas()


def test_comments_fit() -> None:
    """A long description becomes a comment in several lines, each within the width of `rattle/`."""
    text = comment("///", "word " * 60)
    assert len(text.splitlines()) > 1
    assert all(len(line) <= WIDTH and line.startswith("/// ") for line in text.splitlines())


def test_antt_lines_fit() -> None:
    """Every line of a long AnTT list fits in the width of `rattle/`."""
    text = antt_list("long", "Many bytes.", bytes(range(256)))
    assert all(len(line) <= WIDTH for line in text.splitlines())
    assert text.rstrip().endswith("255 ]")


def test_lines_fit() -> None:
    """Every line of a long array fits in the width of `rattle/`."""
    text = array("LONG", "Many bytes.", bytes(range(256)))
    assert all(len(line) <= WIDTH for line in text.splitlines())
    assert text.count("0x") == 256


def test_a_short_array_is_one_line() -> None:
    """An array that fits in one line stays there, also an empty one, as `rattle_format` wants."""
    assert array("X", "Two.", b"\x00\xff") == "/// Two.\npub const X: [u8; 2] = [0x00, 0xff];\n"
    assert array("X", "None.", b"").endswith("= [];\n")


def test_main_writes_the_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    The script writes the files where it is asked.

    Args:
        tmp_path (Path): Where the files go.
        monkeypatch (pytest.MonkeyPatch): Points the script there.
    """
    target = tmp_path / "rattle" / "captured.rt"
    lemmas = tmp_path / "rattle" / "CapturedBytes.antt"
    postgres = tmp_path / "rattle" / "captured_postgres.rt"
    session = tmp_path / "rattle" / "captured_session.rt"
    target.parent.mkdir()
    monkeypatch.setattr("rattle_testdata.POSTGRES_TARGET", postgres)
    monkeypatch.setattr("rattle_testdata.SESSION_TARGET", session)
    monkeypatch.setattr("rattle_testdata.TARGET", target)
    monkeypatch.setattr("rattle_testdata.LEMMAS", lemmas)
    monkeypatch.setattr("rattle_testdata.ROOT", tmp_path)
    assert main() == 0
    assert target.read_text(encoding="utf-8") == generate()
    assert lemmas.read_text(encoding="utf-8") == generate_lemmas()
    assert postgres.read_text(encoding="utf-8") == generate(POSTGRES, POSTGRES_HEADER)
    assert session.read_text(encoding="utf-8") == generate(SESSION, SESSION_HEADER)
