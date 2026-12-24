"""
Rattle Testdata

Write the bytes captured from Kafka 4.4.0 for the Rattle codec, in two copies: as constants for its
tests in `src/captured.rt`, since Rattle has no `include_bytes!`, and as lists for the lemmas that
check its specs against them in `lemmas/CapturedBytes.antt`. A test in Python fails if a copy and
`testdata/kafka-4.4.0/` differ. In `python/`:

    uv run python ../scripts/rattle_testdata.py
"""

import json
import sys
import textwrap
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
CAPTURED: Final[Path] = ROOT / "testdata" / "kafka-4.4.0"
CODEC: Final[Path] = ROOT / "rattle" / "tremor_kafka" / "codec"
TARGET: Final[Path] = CODEC / "src" / "captured.rt"
LEMMAS: Final[Path] = CODEC / "lemmas" / "CapturedBytes.antt"
WIDTH: Final[int] = 100

HEADER: Final[
    str
] = """//! The bytes of a real Kafka 4.4.0, captured by `scripts/capture_kafka.py`: written by
//! `scripts/rattle_testdata.py` from `testdata/kafka-4.4.0/`. Do not edit: run the script.
"""


def comment(mark: str, doc: str) -> str:
    """
    Write a comment, in lines that fit in the width of `rattle/`.

    Args:
        mark (str): What starts each line: `///` or `--`.
        doc (str): The text.

    Returns:
        str: The lines of the comment.
    """
    return "\n".join(
        textwrap.wrap(doc, WIDTH, initial_indent=f"{mark} ", subsequent_indent=f"{mark} ")
    )


def array(name: str, doc: str, data: bytes) -> str:
    """
    Write one constant: an array of bytes, packed in lines of at most WIDTH characters.

    Args:
        name (str): The name of the constant.
        doc (str): What it holds.
        data (bytes): The bytes.

    Returns:
        str: The Rattle text.
    """
    lines, line = [], "   "
    for byte in data:
        item = f" 0x{byte:02x},"
        if len(line) + len(item) > WIDTH:
            lines.append(line)
            line = "   "
        line += item
    lines.append(line)
    body = "\n".join(lines)
    return f"{comment('///', doc)}\npub const {name}: [u8; {len(data)}] = [\n{body}\n];\n"


def generate(captured: Path = CAPTURED) -> str:
    """
    Write the Rattle file for every capture.

    Args:
        captured (Path): The folder of the JSON files.

    Returns:
        str: The text of `captured.rt`.
    """
    parts = [HEADER]
    for path in sorted(captured.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        stem = path.stem.upper()
        parts.append(
            array(
                f"{stem}_REQUEST",
                f"{record['what']} The request.",
                bytes.fromhex(record["request"]),
            )
        )
        parts.append(
            array(
                f"{stem}_RESPONSE",
                f"{record['what']} The response.",
                bytes.fromhex(record["response"]),
            )
        )
    return "\n".join(parts)


LEMMAS_HEADER: Final[
    str
] = """-- The bytes of a real Kafka 4.4.0, captured by `scripts/capture_kafka.py`: written by
-- `scripts/rattle_testdata.py` from `testdata/kafka-4.4.0/`. Do not edit: run the script.

from Prim.Native.Nat use ℕ
from std.List use List, [], ◌∷◌
"""


def antt_list(name: str, doc: str, data: bytes) -> str:
    """
    Write one AnTT definition: a list of bytes, laid out as `antt fmt` lays it out.

    Args:
        name (str): The name of the definition.
        doc (str): What it holds.
        data (bytes): The bytes.

    Returns:
        str: The AnTT text.
    """
    lines, line = [], f"{name} = ["
    for index, byte in enumerate(data):
        item = f" {byte}," if index < len(data) - 1 else f" {byte} ]"
        if len(line) + len(item) > WIDTH:
            lines.append(line)
            line = "   "
        line += item
    lines.append(line)
    body = "\n".join(lines)
    return f"\n{comment('--', doc)}\nabbrev pub {name} : List ℕ\n{body}\n"


def generate_lemmas(captured: Path = CAPTURED) -> str:
    """
    Write the AnTT file of the bytes of every capture.

    Args:
        captured (Path): The folder of the JSON files.

    Returns:
        str: The text of `CapturedBytes.antt`.
    """
    parts = [LEMMAS_HEADER]
    for path in sorted(captured.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        for side in ("request", "response"):
            doc = f"{record['what']} The {side}."
            parts.append(antt_list(f"{path.stem}_{side}", doc, bytes.fromhex(record[side])))
    return "".join(parts)


def main() -> int:
    """
    Write `captured.rt`.

    Returns:
        int: 0.
    """
    TARGET.write_text(generate(), encoding="utf-8")
    LEMMAS.write_text(generate_lemmas(), encoding="utf-8")
    print(TARGET.relative_to(ROOT))
    print(LEMMAS.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
