"""
Test Rattle Testdata

The bytes in `rattle/tremor_kafka/codec/src/captured.rt` must be the ones in
`testdata/kafka-4.4.0/`, since the Rattle tests use the first and the captures write the second.
"""

from pathlib import Path

import pytest

from rattle_testdata import (
    LEMMAS,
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


def test_main_writes_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    The script writes the file where it is asked.

    Args:
        tmp_path (Path): Where the file goes.
        monkeypatch (pytest.MonkeyPatch): Points the script there.
    """
    target = tmp_path / "rattle" / "captured.rt"
    lemmas = tmp_path / "rattle" / "CapturedBytes.antt"
    target.parent.mkdir()
    monkeypatch.setattr("rattle_testdata.TARGET", target)
    monkeypatch.setattr("rattle_testdata.LEMMAS", lemmas)
    monkeypatch.setattr("rattle_testdata.ROOT", tmp_path)
    assert main() == 0
    assert target.read_text(encoding="utf-8") == generate()
    assert lemmas.read_text(encoding="utf-8") == generate_lemmas()
