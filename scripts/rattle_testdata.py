"""
Rattle Testdata

Write the bytes captured from Kafka 4.4.0 and from PostgreSQL 19.0 for the Rattle libraries: as
constants for their tests in `src/captured.rt`, since Rattle has no `include_bytes!`, and those of
Kafka also as lists for the lemmas that check its specs against them in `lemmas/CapturedBytes.antt`.
The examples of log lines become tests of `log`, in `src/examples.rt`. A test in Python fails if a
copy and `testdata/` differ. In `python/`:

    uv run python ../scripts/rattle_testdata.py
"""

import json
import re
import sys
import textwrap
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
CAPTURED: Final[Path] = ROOT / "testdata" / "kafka-4.4.0"
CODEC: Final[Path] = ROOT / "rattle" / "tremor_kafka" / "codec"
TARGET: Final[Path] = CODEC / "src" / "captured.rt"
LEMMAS: Final[Path] = CODEC / "lemmas" / "CapturedBytes.antt"
POSTGRES: Final[Path] = ROOT / "testdata" / "postgres-19.0"
POSTGRES_TARGET: Final[Path] = ROOT / "rattle" / "tremor_pg" / "codec" / "src" / "captured.rt"
SESSION: Final[Path] = POSTGRES / "session"
SESSION_TARGET: Final[Path] = ROOT / "rattle" / "tremor_pg" / "session" / "src" / "captured.rt"
SCRAM: Final[Path] = POSTGRES / "scram"
SCRAM_TARGET: Final[Path] = ROOT / "rattle" / "tremor_pg" / "scram" / "src" / "captured.rt"
LOGIN_TARGET: Final[Path] = SESSION_TARGET.with_name("captured_login.rt")
LOG_LINES: Final[Path] = ROOT / "testdata" / "log-lines.json"
LOG_TARGET: Final[Path] = ROOT / "rattle" / "log" / "src" / "examples.rt"
WIDTH: Final[int] = 100

HEADER: Final[
    str
] = """//! The bytes of a real Kafka 4.4.0, captured by `scripts/capture_kafka.py`: written by
//! `scripts/rattle_testdata.py` from `testdata/kafka-4.4.0/`. Do not edit: run the script.
"""

POSTGRES_HEADER: Final[
    str
] = """//! The bytes of libpq 18 and of a real PostgreSQL 19.0, captured by
//! `scripts/capture_postgres.py`: written by `scripts/rattle_testdata.py` from
//! `testdata/postgres-19.0/`. Do not edit: run the script.
"""


SESSION_HEADER: Final[
    str
] = """//! What a real PostgreSQL 19.0 answered to the messages of a session, written in Python by
//! `scripts/capture_session.py`: made by `scripts/rattle_testdata.py` from
//! `testdata/postgres-19.0/session/`. Do not edit: run the script.
"""


SCRAM_HEADER: Final[
    str
] = """//! A login in a real PostgreSQL 19.0, with a password that is an example, made up. The
//! client is in Python, `scripts/capture_scram.py`: made by `scripts/rattle_testdata.py` from
//! `testdata/postgres-19.0/scram/`. Do not edit: run the script.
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
    Write one constant, as `rattle_format` lays it out: an array of bytes in one line if it fits, or
    packed in lines of at most WIDTH characters.

    Args:
        name (str): The name of the constant.
        doc (str): What it holds.
        data (bytes): The bytes.

    Returns:
        str: The Rattle text.
    """
    start = f"pub const {name}: [u8; {len(data)}] = ["
    whole = f"{start}{', '.join(f'0x{byte:02x}' for byte in data)}];"
    if len(whole) <= WIDTH:
        return f"{comment('///', doc)}\n{whole}\n"
    lines, line = [], "   "
    for byte in data:
        item = f" 0x{byte:02x},"
        if len(line) + len(item) > WIDTH:
            lines.append(line)
            line = "   "
        line += item
    lines.append(line)
    body = "\n".join(lines)
    return f"{comment('///', doc)}\n{start}\n{body}\n];\n"


def generate(captured: Path = CAPTURED, header: str = HEADER) -> str:
    """
    Write the Rattle file for every capture.

    Args:
        captured (Path): The folder of the JSON files.
        header (str): The first lines of the file.

    Returns:
        str: The text of `captured.rt`.
    """
    parts = [header]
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


LOG_HEADER: Final[str] = """//! The examples of log lines, each one a test of `line`: written by
//! `scripts/rattle_testdata.py` from `testdata/log-lines.json`. Do not edit: run the script.

use crate::{Level, line};
"""


def generate_log_lines(examples: Path = LOG_LINES) -> str:
    """
    Write the Rattle tests of the log lines: the text and the line of each example, and its test.

    Args:
        examples (Path): The JSON file.

    Returns:
        str: The text of `examples.rt`.
    """
    parts = [LOG_HEADER]
    listed = json.loads(examples.read_text(encoding="utf-8"))["examples"]
    for place, one in enumerate(listed, 1):
        name = re.sub(r"[^a-z0-9]+", "_", one["name"].lower())
        level = one["level"].capitalize()
        what = one["name"][0].upper() + one["name"][1:]
        text, line = bytes.fromhex(one["text_hex"]), one["line"].encode("ascii")
        parts.append(array(f"TEXT_{place}", f"{what}. The text.", text))
        parts.append(array(f"LINE_{place}", f"{what}. The line.", line))
        parts.append(
            f"{comment('///', what + '.')}\n#[test]\n#[partial]\nfn {name}() {{\n"
            f"    let made = line({one['time_ms']}, Level::{level}, &TEXT_{place});\n"
            f"    assert!(made[..] == LINE_{place}[..]);\n}}\n"
        )
    return "\n".join(parts)


def main() -> int:
    """
    Write the seven files. The login goes to two libraries: the tests of each one read their own.

    Returns:
        int: 0.
    """
    files = {
        TARGET: generate(),
        LEMMAS: generate_lemmas(),
        POSTGRES_TARGET: generate(POSTGRES, POSTGRES_HEADER),
        SESSION_TARGET: generate(SESSION, SESSION_HEADER),
        SCRAM_TARGET: generate(SCRAM, SCRAM_HEADER),
        LOGIN_TARGET: generate(SCRAM, SCRAM_HEADER),
        LOG_TARGET: generate_log_lines(),
    }
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
