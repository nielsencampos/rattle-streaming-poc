"""
Rattle Testdata

Write the bytes captured from Kafka 4.4.0 and from PostgreSQL 19.0 for the Rattle libraries: as
constants for their tests in `src/captured.rt`, since Rattle has no `include_bytes!`, and those of
Kafka also as lists for the lemmas that check its specs against them in `lemmas/CapturedBytes.antt`.
The examples of log lines and of messages become tests of `log` and of `event`, in
`src/examples.rt`, and the records of the three consumers in `src/records.rt`. What is UTF-8 for
Python goes to `event` too, in `src/utf8.rt`. A test in Python fails if a copy is not what this
script writes. In `python/`:

    uv run python ../scripts/rattle_testdata.py
"""

import json
import re
import sys
import textwrap
from itertools import product
from pathlib import Path
from typing import Any, Final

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
MESSAGES: Final[Path] = ROOT / "testdata" / "message-v1.json"
MESSAGE_TARGET: Final[Path] = ROOT / "rattle" / "event" / "src" / "examples.rt"
UTF8_TARGET: Final[Path] = MESSAGE_TARGET.with_name("utf8.rt")
RECORDS: Final[Path] = ROOT / "testdata" / "records-v1.json"
RECORDS_TARGET: Final[Path] = MESSAGE_TARGET.with_name("records.rt")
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


def sentence(name: str) -> str:
    """
    Make a sentence of the name of an example.

    Args:
        name (str): The name.

    Returns:
        str: The same, with a capital letter and a period.
    """
    return f"{name[0].upper()}{name[1:]}."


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
        what = sentence(one["name"])
        text, line = bytes.fromhex(one["text_hex"]), one["line"].encode("ascii")
        parts.append(array(f"TEXT_{place}", f"{what} The text.", text))
        parts.append(array(f"LINE_{place}", f"{what} The line.", line))
        parts.append(
            f"{comment('///', what)}\n#[test]\n#[partial]\nfn {name}() {{\n"
            f"    let made = line({one['time_ms']}, Level::{level}, &TEXT_{place});\n"
            f"    assert!(made[..] == LINE_{place}[..]);\n}}\n"
        )
    return "\n".join(parts)


MESSAGE_HEADER: Final[
    str
] = """//! The examples of messages, each one a test of `decode`: written by
//! `scripts/rattle_testdata.py` from `testdata/message-v1.json`. Do not edit: run the script.

use crate::tests::{is, is_there, only_whole};
use crate::{Decoded, decode};
"""


def field_checks(name: str, value: int | str | list[str] | None) -> list[str]:
    """
    Write what a Rattle test asserts of one field of a message.

    Args:
        name (str): The name of the field.
        value (int | str | list[str] | None): What it has to be.

    Returns:
        list[str]: The conditions.
    """
    field = f"message.{name}"
    if value is None:
        return [f"{field}.is_none()"]
    if isinstance(value, list):
        ids = [f"is(&{field}[{place}], {quoted(one)})" for place, one in enumerate(value)]
        return [f"{field}.len() == {len(value)}", *ids]
    if isinstance(value, str):
        test = "is_there" if name in ("place", "magnitude_type") else "is"
        return [f"{test}(&{field}, {quoted(value)})"]
    return [f"{field} == " + (f"Some({value})" if name in ("depth", "magnitude") else str(value))]


def quoted(text: str) -> str:
    """
    Write a text as Rattle does.

    Args:
        text (str): The text, with no control character.

    Returns:
        str: The text in quotes.
    """
    return json.dumps(text, ensure_ascii=False)


def message_test(constant: str, one: dict[str, Any]) -> str:
    """
    Write the Rattle test of one example. An invalid one is malformed, or has another version.

    Args:
        constant (str): The constant with its bytes.
        one (dict[str, Any]): The example.

    Returns:
        str: The test.
    """
    data = bytes.fromhex(one["hex"])
    if "fields" in one:
        checks = [each for item in one["fields"].items() for each in field_checks(*item)]
        body = [
            f"let message = only_whole(&{constant});",
            *(f"assert!({each});" for each in checks),
        ]
    else:
        other = data[:1] not in (b"", b"\x01")
        answer = f"Decoded::UnknownVersion({data[0]})" if other else "Decoded::Malformed"
        body = [f"assert!(matches!(decode(&{constant}), {answer}));"]
    name = re.sub(r"[^a-z0-9]+", "_", one["name"].lower())
    lines = "\n".join(f"    {line}" for line in body)
    doc = comment("///", sentence(one["name"]))
    return f"{doc}\n#[test]\n#[partial]\nfn {name}() {{\n{lines}\n}}\n"


def generate_messages(examples: Path = MESSAGES) -> str:
    """
    Write the Rattle tests of the messages: the bytes of each example, and its test.

    Args:
        examples (Path): The JSON file.

    Returns:
        str: The text of `examples.rt`.
    """
    parts = [MESSAGE_HEADER]
    groups = json.loads(examples.read_text(encoding="utf-8"))
    for group in ("valid", "invalid"):
        for place, one in enumerate(groups[group], 1):
            constant = f"{group.upper()}_{place}"
            parts.append(array(constant, sentence(one["name"]), bytes.fromhex(one["hex"])))
            parts.append(message_test(constant, one))
    return "\n".join(parts)


RECORDS_HEADER: Final[
    str
] = """//! The records of the topic of the three consumers, each one a test of `check`: written by
//! `scripts/rattle_testdata.py` from `testdata/records-v1.json`. Do not edit: run the script.

use crate::tests_check::{refused, saved, stops};
"""


# Where `rattle_format` breaks the arguments of a call, one in each line.
CALL_WIDTH: Final[int] = 60


def record_test(place: int, one: dict[str, Any]) -> str:
    """
    Write the Rattle test of one record, with the bytes of its key and of its value.

    Args:
        place (int): Its place in the file, for the names.
        one (dict[str, Any]): The record. One after the stop is a good one that nobody reads.

    Returns:
        str: The constants and the test.
    """
    parts = []
    arguments = ["None" if one["time"] is None else f"Some({one['time']})"]
    for field in ("key", "value"):
        if one[field] is None:
            arguments.append("None")
            continue
        constant = f"{field.upper()}_{place}"
        what = f"{sentence(one['name'])} The {field}."
        parts.append(array(constant, what, bytes.fromhex(one[field])))
        arguments.append(f"Some(&{constant})")
    expected = one.get("expected", "stop")
    if expected in ("saved", "not read"):
        call = "saved"
    elif expected == "stop":
        call = "stops"
        arguments.append(str(int(one["value"][:2], 16)))
    else:
        call = "refused"
        arguments.append(quoted(expected))
    line = ", ".join(arguments)
    if len(line) > CALL_WIDTH:
        line = "".join(f"\n        {each}," for each in arguments) + "\n    "
    doc = comment("///", sentence(one["name"]))
    parts.append(f"{doc}\n#[test]\n#[partial]\nfn record_{place}() {{\n    {call}({line});\n}}\n")
    return "\n".join(parts)


def generate_records(examples: Path = RECORDS) -> str:
    """
    Write the Rattle tests of the records: the ones of the topic, and the others that stop.

    Args:
        examples (Path): The JSON file.

    Returns:
        str: The text of `records.rt`.
    """
    listed = json.loads(examples.read_text(encoding="utf-8"))
    tests = (record_test(*one) for one in enumerate(listed["records"] + listed["stops"]))
    return "\n".join((RECORDS_HEADER, *tests))


UTF8_HEADER: Final[str] = """
//! What is UTF-8 for Python, to compare with `decode`. Written by `scripts/rattle_testdata.py`: do
//! not edit, run the script. Each row has the first bytes of a sequence, and then which last bytes
//! make it UTF-8: the first one, and how many, one after the other. Any other is refused.
"""
AROUND_THREE: Final[list[bytes]] = [
    bytes(pair)
    for pair in product((0xE0, 0xE1, 0xEC, 0xED, 0xEE, 0xEF), (0x7F, 0x80, 0x9F, 0xA0, 0xBF, 0xC0))
]
AROUND_FOUR: Final[list[bytes]] = [
    bytes(three)
    for three in product(
        (0xF0, 0xF1, 0xF3, 0xF4, 0xF5),
        (0x7F, 0x80, 0x8F, 0x90, 0xBF, 0xC0),
        (0x7F, 0x80, 0xBF, 0xC0),
    )
]


def is_utf8(data: bytes) -> bool:
    """
    Say if some bytes are UTF-8 for Python.

    Args:
        data (bytes): The bytes.

    Returns:
        bool: Whether they are.
    """
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def last_bytes(start: bytes) -> bytes:
    """
    Find which last bytes make a sequence UTF-8.

    Args:
        start (bytes): The first bytes of the sequence.

    Returns:
        bytes: The start, the first of those last bytes, or 0, and how many they are.

    Raises:
        ValueError: They are not one after the other, so a row can't say which they are.
    """
    good = [last for last in range(256) if is_utf8(start + bytes([last]))]
    first = good[0] if good else 0
    if good != list(range(first, first + len(good))):
        raise ValueError(f"{start.hex()}: the last bytes have gaps")
    return start + bytes([first, len(good)])


def generate_utf8() -> str:
    """
    Write what is UTF-8 for Python: all the sequences of 1 and 2 bytes, and the ones around each
    limit of those of 3 and 4.

    Returns:
        str: The text of `utf8.rt`.
    """
    tables = (
        ("ONE", "Every sequence of 1 byte.", [b""]),
        ("TWO", "Every sequence of 2 bytes.", [bytes([first]) for first in range(256)]),
        ("THREE", "Sequences of 3 bytes, around each limit.", AROUND_THREE),
        ("FOUR", "Sequences of 4 bytes, around each limit.", AROUND_FOUR),
    )
    rows = (array(name, doc, b"".join(map(last_bytes, starts))) for name, doc, starts in tables)
    return "\n".join((UTF8_HEADER.lstrip(), *rows))


def main() -> int:
    """
    Write the ten files. The login goes to two libraries: the tests of each one read their own.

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
        MESSAGE_TARGET: generate_messages(),
        UTF8_TARGET: generate_utf8(),
        RECORDS_TARGET: generate_records(),
    }
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
