"""
Rattle Testdata

Write the bytes captured from Kafka 4.4.0 as constants for the tests of the Rattle codec. Rattle has
no `include_bytes!`, so `rattle/tremor_kafka/codec/src/captured.rt` holds a copy, and a test in
Python fails if the copy and `testdata/kafka-4.4.0/` differ. In `python/`:

    uv run python ../scripts/rattle_testdata.py
"""

import json
import sys
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
CAPTURED: Final[Path] = ROOT / "testdata" / "kafka-4.4.0"
TARGET: Final[Path] = ROOT / "rattle" / "tremor_kafka" / "codec" / "src" / "captured.rt"
WIDTH: Final[int] = 100

HEADER: Final[
    str
] = """//! The bytes of a real Kafka 4.4.0, captured by `scripts/capture_kafka.py`: written by
//! `scripts/rattle_testdata.py` from `testdata/kafka-4.4.0/`. Do not edit: run the script.
"""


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
    return f"/// {doc}\npub const {name}: [u8; {len(data)}] = [\n{body}\n];\n"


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


def main() -> int:
    """
    Write `captured.rt`.

    Returns:
        int: 0.
    """
    TARGET.write_text(generate(), encoding="utf-8")
    print(TARGET.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
