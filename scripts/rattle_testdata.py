"""
Rattle Testdata

Write the bytes captured from Kafka 4.4.0 and from PostgreSQL 19.0 for the Rattle libraries: as
constants for their tests in `src/captured.rt`, since Rattle has no `include_bytes!`, and those of
Kafka also as lists for the lemmas that check its specs against them in `lemmas/CapturedBytes.antt`.
The examples of log lines and of messages become tests of `log` and of `event`, in
`src/examples.rt`, and the records of the three consumers in `src/records.rt`. What is UTF-8 for
Python goes to `event` too, in `src/utf8.rt`. The settings of the consumers become tests of
`consumer`, in `src/environments.rt`, and so do the sentences of docs/consumer.md, in `src/page.rt`:
a sentence of the page with no example here is an error. The lines of JSON become tests of `json`,
in `src/examples.rt`, and the tools of the MCP servers go next to it, as they are and as Python
writes them. What the MCP clients write becomes tests of `tremor_mcp`, in `src/examples.rt`, and
what the library has to answer goes next to it, in two files. The contract of the MCP servers goes
to `mcp` as it is, and its cases, its sentences and the settings that it shares with the consumers
go next to it, in three files for its tests. A test in Python fails if a copy is not what this
script writes. In `python/`:

    uv run python ../scripts/rattle_testdata.py
"""

import json
import re
import sys
import textwrap
from dataclasses import dataclass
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
SETTINGS: Final[Path] = ROOT / "testdata" / "settings-v1.json"
SETTINGS_TARGET: Final[Path] = ROOT / "rattle" / "consumer" / "src" / "environments.rt"
PAGE: Final[Path] = ROOT / "docs" / "consumer.md"
PAGE_TARGET: Final[Path] = SETTINGS_TARGET.with_name("page.rt")
JSON_LINES: Final[Path] = ROOT / "testdata" / "json-v1.json"
JSON_TARGET: Final[Path] = ROOT / "rattle" / "json" / "src" / "examples.rt"
# The tools of the MCP servers, a big value to read and to write: the text, and what Python writes
# of it, with no spaces.
TOOLS: Final[Path] = ROOT / "testdata" / "mcp-v1" / "tools.json"
TOOLS_TARGET: Final[Path] = JSON_TARGET.with_name("tools.json")
WRITTEN_TARGET: Final[Path] = JSON_TARGET.with_name("tools-written.json")
MCP_REQUESTS: Final[Path] = ROOT / "testdata" / "mcp-requests.json"
MCP_LINES: Final[Path] = ROOT / "testdata" / "mcp-lines.json"
MCP_TARGET: Final[Path] = ROOT / "rattle" / "tremor_mcp" / "src" / "examples.rt"
MCP_CAPTURED: Final[Path] = ROOT / "testdata" / "mcp-answers.json"
MCP_CAPTURED_TARGET: Final[Path] = MCP_TARGET.with_name("answers-captured.jsonl")
MCP_HAND_TARGET: Final[Path] = MCP_TARGET.with_name("answers-by-hand.jsonl")
# The MCP server: the files of the contract that the program has, and what its tests read.
QUERIES: Final[Path] = TOOLS.with_name("queries")
CASES: Final[Path] = TOOLS.with_name("cases.json")
MCP_PAGE: Final[Path] = ROOT / "docs" / "mcp.md"
SERVER: Final[Path] = ROOT / "rattle" / "mcp" / "src"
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


# Where `rattle_format` breaks the arguments of a call, or the items of an array.
CALL_WIDTH: Final[int] = 60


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
    items = ", ".join(f"0x{byte:02x}" for byte in data)
    whole = f"{start}{items}];"
    if len(whole) <= WIDTH and len(items) <= CALL_WIDTH:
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


SETTINGS_HEADER: Final[
    str
] = """//! The settings of the three consumers, each case one test of `settings`: written by
//! `scripts/rattle_testdata.py` from `testdata/settings-v1.json`. Do not edit: run the script.

use crate::Found;
use crate::tests_sentences::{stops, uses};
"""
VARIABLES: Final[dict[str, str]] = {
    "password": "POSTGRES_CONSUMER_PASSWORD",
    "topic": "TREMOR_TOPIC",
    "kafka_port": "TREMOR_KAFKA_PORT",
    "postgres_port": "TREMOR_POSTGRES_PORT",
}
LONGEST: Final[int] = 40


def byte_text(data: bytes) -> str:
    """
    Write bytes as Rattle does in quotes.

    Args:
        data (bytes): The bytes.

    Returns:
        str: The text, with what is not printable ASCII as two hexadecimal digits.
    """
    plain = (
        chr(byte) if 32 <= byte < 127 and byte not in b'"\\' else f"\\x{byte:02x}" for byte in data
    )
    return f'b"{"".join(plain)}"'


def settings_test(place: int, one: dict[str, Any]) -> str:
    """
    Write the Rattle test of one case. A long value is a constant, since a line has a limit.

    Args:
        place (int): Its place in the file, from 1.
        one (dict[str, Any]): The case.

    Returns:
        str: The constants, and the test.
    """
    constants: dict[str, str] = {}

    def value(name: str, text: str) -> str:
        """
        Write a value, or the name of its constant.

        Args:
            name (str): The setting.
            text (str): Its value.

        Returns:
            str: The bytes in Rattle.
        """
        data = text.encode()
        if len(data) <= LONGEST:
            return byte_text(data)
        constant = f"{name.upper()}_{place}"
        constants[constant] = array(constant, f"{sentence(one['name'])} The {name}.", data)
        return f"&{constant}"

    fields = []
    for name, variable in VARIABLES.items():
        text = one["variables"].get(variable)
        fields.append(f"{name}: " + ("None" if text is None else f"Some({value(name, text)})"))
    lines = ["let found = Found {", *(f"    {field}," for field in fields), "};"]
    if "error" in one:
        lines += [f"let text = {byte_text(f'stopped: {one["error"]}'.encode())};"]
        lines += ["stops(found, text);"]
    else:
        used = one["settings"]
        texts = ", ".join(value(name, used[name]) for name in ("password", "topic"))
        lines += [f"uses(found, {texts}, {used['kafka_port']}, {used['postgres_port']});"]
    name = re.sub(r"[^a-z0-9]+", "_", one["name"].lower())
    body = "\n".join(f"    {line}" for line in lines)
    doc = comment("///", sentence(one["name"]))
    test = f"{doc}\n#[test]\n#[partial]\nfn {name}() {{\n{body}\n}}\n"
    return "\n".join((*constants.values(), test))


def generate_settings(examples: Path = SETTINGS) -> str:
    """
    Write the Rattle tests of the settings.

    Args:
        examples (Path): The JSON file.

    Returns:
        str: The text of `environments.rt`.
    """
    cases = json.loads(examples.read_text(encoding="utf-8"))["cases"]
    return "\n".join((SETTINGS_HEADER, *(settings_test(*one) for one in enumerate(cases, 1))))


PAGE_HEADER: Final[
    str
] = """//! The sentences of the log in `docs/consumer.md`, each one a test of `sentence`: written by
//! `scripts/rattle_testdata.py` from the page. Do not edit: run the script.

use crate::tests_sentences::{SHUTDOWN, error, says};
use crate::{Sentence, Stop, Wrong};
use client::{Broken, Fault, Place};
use event::Reason;
use log::Level;
"""
# How to make each sentence of the page in Rattle, and what its words in capitals are then.
SAID: Final[dict[str, tuple[str, list[str]]]] = {
    "started: topic TOPIC, from the start": (
        'Sentence::FromTheStart { topic: b"quakes" }',
        ["TOPIC=quakes"],
    ),
    "started: topic TOPIC, from offset OFFSET": (
        'Sentence::FromOffset { topic: b"quakes", offset: 120 }',
        ["TOPIC=quakes", "OFFSET=120"],
    ),
    "batch saved: RECORDS records, next offset OFFSET, MS ms": (
        "Sentence::Saved { records: 37, next: 120, ms: 45 }",
        ["RECORDS=37", "OFFSET=120", "MS=45"],
    ),
    "stopped: a signal asked for it": ("Sentence::Signal", []),
    "refused: offset OFFSET, REASON": (
        "Sentence::Refused { offset: 7, reason: Reason::NoDepth }",
        ["OFFSET=7", "REASON=no depth"],
    ),
    "trying again in SECONDS s: WHY": (
        "Sentence::TryingAgain { wait_ms: 16_000, cause: &SHUTDOWN }",
        ["SECONDS=16", "WHY=PostgreSQL connection: the other side closed the connection"],
    ),
    "Kafka: WHY": (
        "Sentence::Kafka { fault: Fault::Connect { why: Broken::Lost { errno: 111 } } }",
        ["WHY=it did not connect: error 111 of Linux"],
    ),
    "LINES log lines lost": ("Sentence::LinesLost { lines: 3 }", ["LINES=3"]),
    "POSTGRES_CONSUMER_PASSWORD is missing or empty": (
        "Stop::Setting { wrong: Wrong::NoPassword }",
        [],
    ),
    "POSTGRES_CONSUMER_PASSWORD has a character that is not printable ASCII": (
        "Stop::Setting { wrong: Wrong::Password }",
        [],
    ),
    "TREMOR_TOPIC is not a name of a topic": ("Stop::Setting { wrong: Wrong::Topic }", []),
    "TREMOR_KAFKA_PORT is not a port": ("Stop::Setting { wrong: Wrong::KafkaPort }", []),
    "TREMOR_POSTGRES_PORT is not a port": ("Stop::Setting { wrong: Wrong::PostgresPort }", []),
    "offset OFFSET: version VERSION is unknown": (
        "Stop::UnknownVersion { offset: 8, version: 2 }",
        ["OFFSET=8", "VERSION=2"],
    ),
    "the record at offset OFFSET is not the one that was saved: the topic was made again, or lost "
    "its end": ("Stop::AnotherRecord { offset: 119 }", ["OFFSET=119"]),
    "offset OFFSET is not in the log, WHY": (
        "Stop::NotInTheLog { offset: 5, numbers: Some((9, 30, Place::Discarded { gone: 4 })) }",
        ["OFFSET=5", "WHY=which goes from 9 to 30: 4 offsets were discarded"],
    ),
    "there is no partition 0 of a topic TOPIC": (
        'Stop::NoPartition { topic: b"quakes" }',
        ["TOPIC=quakes"],
    ),
    "a refused record from OFFSET to OFFSET is already there, and the offset is not: is it another "
    "log with the same name?": (
        "Stop::RefusalThere { first: 10, last: 12 }",
        ["OFFSET=10", "OFFSET=12"],
    ),
    "the offset is OFFSET, and not from OFFSET to OFFSET: somebody else moves it": (
        "Stop::Moved { found: None, from: 10, to: 13 }",
        ["OFFSET=missing", "OFFSET=10", "OFFSET=13"],
    ),
    "Stop Kafka: WHY": (
        "Stop::Kafka { fault: Fault::Code { api: 1, code: 29 } }",
        ["WHY=error 29 in request 1"],
    ),
    "PostgreSQL CODE: WHY": (
        'Stop::Postgres { cause: &error(b"28P01") }',
        ["CODE=28P01", "WHY=the password is wrong"],
    ),
}
OF_ONE_LINE: Final[int] = 18


def laid_out(made: str) -> str:
    """
    Lay out a value as `rattle_format` does: fields of more than 18 characters go one on each line.

    Args:
        made (str): The value, in one line, with no comma nor brace in its texts.

    Returns:
        str: The value, whose first line has no indentation.
    """
    start, brace, rest = made.partition(" { ")
    fields, after = rest.rpartition(" }")[::2]
    if not brace or len(fields) <= OF_ONE_LINE or "(" in start:
        return made
    parts, depth = [""], 0
    for letter in fields:
        depth += (letter in "{(") - (letter in "})")
        if letter == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += letter
    lines = []
    for part in parts:
        name, value = part.strip().split(": ", 1)
        lines += f"{name}: {laid_out(value)},".split("\n")
    return "\n".join((f"{start} {{", *(f"    {line}" for line in lines), f"}}{after}"))


OF_ANOTHER_TABLE: Final[str] = "stopped: WHY"


def page_sentences(page: str) -> list[tuple[str, str, str]]:
    """
    Read the two tables of sentences that the consumer in Rattle writes.

    Args:
        page (str): The text of docs/consumer.md.

    Returns:
        list[tuple[str, str, str]]: The level, the sentence of the table, and what comes before it.
    """
    log, rest = page.split("## Sentences of the log")[1].split("## Why it stopped")
    why = rest.split("| Sentence | Program |")[0]
    said = re.findall(r"^\| `(INFO|WARNING|ERROR)` \| `([^`]+)` \|", log, re.MULTILINE)
    stops = re.findall(r"^\| `([^`]+)` \|", why, re.MULTILINE)
    return [(level, text, "") for level, text in said if text != OF_ANOTHER_TABLE] + [
        ("ERROR", text, "stopped: ") for text in stops
    ]


def page_test(level: str, text: str, before: str) -> str:
    """
    Write the Rattle test of one sentence of the page.

    Args:
        level (str): Its level.
        text (str): The sentence, with words in capitals.
        before (str): What comes before it in the log.

    Returns:
        str: The test.
    """
    twice = f"Stop {text}"
    how, words = SAID[twice if before and twice in SAID else text]
    whole = before + text
    for word in words:
        name, value = word.split("=")
        whole = whole.replace(name, value, 1)
    if before:
        how = f"Sentence::Stopped {{ why: {how} }}"
    name = re.sub(r"[^a-z0-9]+", "_", f"{before}{text}".lower())[:LONGEST].strip("_")
    doc = comment("///", f"`{before}{text}`")
    said = laid_out(how).replace("\n", "\n    ")
    line = f"    let text = {byte_text(whole.encode())};"
    constant = ""
    if len(line) > WIDTH:
        constant = array(name.upper()[:LONGEST].strip("_"), f"{sentence(whole)}", whole.encode())
        line = f"    let text = &{name.upper()[:LONGEST].strip('_')};"
    return (
        f"{constant}{chr(10) if constant else ''}{doc}\n#[test]\n#[partial]\nfn {name}() {{\n"
        f"    let said = {said};\n{line}\n"
        f"    says(said, Level::{level.capitalize()}, text);\n}}\n"
    )


def generate_page(page: Path = PAGE) -> str:
    """
    Write the Rattle tests of the sentences of the page.

    Args:
        page (Path): docs/consumer.md.

    Returns:
        str: The text of `page.rt`.
    """
    listed = page_sentences(page.read_text(encoding="utf-8"))
    return "\n".join((PAGE_HEADER, *(page_test(*one) for one in listed)))


JSON_HEADER: Final[
    str
] = """//! Lines that are JSON, with their nodes, and lines that are not, each one a test of `read`:
//! written by `scripts/rattle_testdata.py` from `testdata/json-v1.json`. Do not edit: run the
//! script.

use crate::tests::{gives, refuses, repeated};
"""


def json_nodes(value: Any) -> list[bytes]:
    """
    Write a value as the tests of `json` do: one line for each node, and a list or an object before
    what it has inside, with how many nodes that is.

    Args:
        value (Any): The value of an example.

    Returns:
        list[bytes]: The lines.
    """
    if isinstance(value, str):
        return [b"text " + value.encode()]
    if isinstance(value, list):
        inside = [node for one in value for node in json_nodes(one)]
        return [b"list %d" % len(inside), *inside]
    if not isinstance(value, dict):
        return [json.dumps(value).encode()]
    if "number" in value:
        return [b"number " + value["number"].encode()]
    inside = [node for name, one in value["object"] for node in json_nodes(name) + json_nodes(one)]
    return [b"object %d" % len(inside), *inside]


def json_test(place: int, one: dict[str, Any]) -> str:
    """
    Write the Rattle test of one line, with its bytes and the ones of its nodes.

    Args:
        place (int): Its place in the file, for the names.
        one (dict[str, Any]): The example.

    Returns:
        str: The constants and the test.
    """
    what = sentence(one["name"])
    data = bytes.fromhex(one["hex"]) if "hex" in one else one["line"].encode()
    parts = [array(f"LINE_{place}", what, data)]
    line, nodes = f"&LINE_{place}", f"&NODES_{place}"
    if "value" in one:
        text = b"\n".join(json_nodes(one["value"]))
        parts.append(array(f"NODES_{place}", f"{what} The nodes.", text))
    if "times" in one:
        kind = len(text) - len(data)
        line = f'&repeated(b"", {line}, {one["times"]})'
        nodes = f"&repeated(&NODES_{place}[..{kind}], &LINE_{place}, {one['times']})"
    call = f"gives({line}, {nodes});" if "value" in one else f"refuses({line});"
    if len(call) > CALL_WIDTH:
        call = f"gives(\n        {line},\n        {nodes},\n    );"
    doc = comment("///", what)
    parts.append(f"{doc}\n#[test]\n#[partial]\nfn line_{place}() {{\n    {call}\n}}\n")
    return "\n".join(parts)


def generate_json(examples: Path = JSON_LINES) -> str:
    """
    Write the Rattle tests of the lines of JSON.

    Args:
        examples (Path): The JSON file.

    Returns:
        str: The text of `examples.rt`.
    """
    listed = json.loads(examples.read_text(encoding="utf-8"))["examples"]
    return "\n".join((JSON_HEADER, *(json_test(*one) for one in enumerate(listed, 1))))


def generate_written(tools: Path = TOOLS) -> str:
    """
    Write a JSON file again as `json` has to: with no spaces, and escapes only where it needs them.

    Args:
        tools (Path): The JSON file.

    Returns:
        str: The text, in one line.
    """
    return compact(json.loads(tools.read_text(encoding="utf-8"))) + "\n"


MCP_HEADER: Final[
    str
] = """//! What the official MCP clients of Python and Go write, and lines written by hand that they
//! do not: each conversation and each group is a test of `decide`.
//! `scripts/rattle_testdata.py` writes this file from `testdata/mcp-requests.json` and
//! `testdata/mcp-lines.json`. Do not edit it: run the script.

use crate::Conversation;
use crate::tests::{decides, stays};
"""

# What the library answers by itself, as the tests of `tremor_mcp` write it.
MCP_ANSWERS: Final[dict[str, str]] = {
    "initialize": "initialize",
    "ping": "ping",
    "server/discover": "discover",
    "tools/list": "list",
}


def mcp_decision(message: dict[str, Any], version: str) -> str:
    """
    Say what a message of a client asks for, as the tests of `tremor_mcp` write it. Every message
    that was captured is a good one.

    Args:
        message (dict[str, Any]): The message.
        version (str): The version of its conversation.

    Returns:
        str: The decision.
    """
    if "id" not in message:
        return "silence"
    asks = f"{compact(message['id'])} {version}"
    if message["method"] != "tools/call":
        return f"{MCP_ANSWERS[message['method']]} {asks}"
    params = message["params"]
    return f"call {asks} {params['name']} {compact(params['arguments'])}"


def mcp_test(place: int, one: dict[str, Any]) -> str:
    """
    Write the Rattle test of one conversation, with the bytes of each line and of its decision.

    Args:
        place (int): Its place in the file, for the names.
        one (dict[str, Any]): The conversation.

    Returns:
        str: The constants and the test.
    """
    what = f"The client in {one['client'].title()}, in {one['version']}"
    parts, calls = [], []
    for number, line in enumerate(one["lines"], 1):
        name = f"{place}_{number}"
        wanted = mcp_decision(json.loads(line), one["version"])
        parts.append(array(f"LINE_{name}", f"{what}: line {number}.", line.encode()))
        parts.append(array(f"DECISION_{name}", f"{what}: line {number}, decided.", wanted.encode()))
        calls.append(f"    decides(&mut conversation, &LINE_{name}, &DECISION_{name});\n")
    body = "    let mut conversation = Conversation::new();\n" + "".join(calls)
    parts.append(f"/// {what}.\n#[test]\n#[partial]\nfn conversation_{place}() {{\n{body}}}\n")
    return "\n".join(parts)


def mcp_group(place: int, one: dict[str, Any]) -> str:
    """
    Write the Rattle test of a group of lines written by hand, with the bytes of each one and of its
    decision.

    Args:
        place (int): Its place in the file, for the names.
        one (dict[str, Any]): The group, which says if it is for before `initialize`, after it, or
            both.

    Returns:
        str: The constants and the test.
    """
    parts, calls = [], []
    for number, line in enumerate(one["lines"], 1):
        name, what = f"{place}_{number}", f"By hand, {place}: line {number}"
        parts.append(array(f"HAND_{name}", f"{what}.", line["line"].encode()))
        parts.append(array(f"WANTED_{name}", f"{what}, decided.", line["decision"].encode()))
        for started in one["started"]:
            calls.append(f"    stays({str(started).lower()}, &HAND_{name}, &WANTED_{name});\n")
    doc, body = comment("///", f"{one['name']}."), "".join(calls)
    parts.append(f"{doc}\n#[test]\n#[partial]\nfn by_hand_{place}() {{\n{body}}}\n")
    return "\n".join(parts)


def generate_mcp(requests: Path = MCP_REQUESTS, lines: Path = MCP_LINES) -> str:
    """
    Write the Rattle tests of what the MCP clients write, and of the lines that they do not.

    Args:
        requests (Path): The JSON file of the clients.
        lines (Path): The JSON file of the lines written by hand.

    Returns:
        str: The text of `examples.rt`.
    """
    listed = json.loads(requests.read_text(encoding="utf-8"))["conversations"]
    groups = json.loads(lines.read_text(encoding="utf-8"))["examples"]
    captured = (mcp_test(*one) for one in enumerate(listed, 1))
    by_hand = (mcp_group(*one) for one in enumerate(groups, 1))
    return "\n".join((MCP_HEADER, *captured, *by_hand))


# The errors of `tremor_mcp`, by the words of `mcp-lines.json`, and the one of a tool that is not
# there: the code, and what it says.
MCP_ERRORS: Final[dict[str, tuple[int, str]]] = {
    "request": (-32600, "this is not a request of JSON-RPC 2.0"),
    "version": (-32022, "the server does not speak this version of the protocol"),
    "meta": (-32602, "_meta is wrong, or has no capabilities of the client"),
    "no method": (-32601, "this version has no such method"),
    "not started": (-32600, "initialize has to come first"),
    "params": (-32602, "params is not what this method takes"),
    "no such tool": (-32602, "there is no such tool"),
}
# The versions that it speaks.
MCP_NEW: Final[str] = "2026-07-28"
MCP_OLD: Final[str] = "2025-11-25"


@dataclass(frozen=True)
class McpExchange:
    """A line of the assistant, what the tool says to it, and what has to go back."""

    line: str
    decision: str  # as in `mcp-lines.json`
    started: bool  # whether an `initialize` came before
    text: str = ""  # of the tool, if it is a call
    is_error: bool = False  # of the tool
    exists: bool = True  # the tool


def compact(value: object) -> str:
    """
    Write a value as `json` has to: with no spaces, and escapes only where it needs them.

    Args:
        value (object): The value.

    Returns:
        str: The JSON.
    """
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def mcp_error(reason: str) -> dict[str, Any]:
    """
    Make the error that a refusal gets.

    Args:
        reason (str): The reason, as in `mcp-lines.json`.

    Returns:
        dict[str, Any]: The error.
    """
    word, _, requested = reason.partition("version ")
    code, message = MCP_ERRORS[word or "version"]
    error: dict[str, Any] = {"code": code, "message": message}
    if not word:
        error["data"] = {"supported": [MCP_NEW, MCP_OLD], "requested": requested}
    return error


def mcp_result(kind: str, version: str, server: dict[str, Any], one: McpExchange) -> dict[str, Any]:
    """
    Make the result that a request gets.

    Args:
        kind (str): `discover`, `initialize`, `ping`, `list` or `call`.
        version (str): The version of the request.
        server (dict[str, Any]): What the server is: `name`, `version`, `instructions` and `tools`.
        one (McpExchange): The exchange, for what the tool says.

    Returns:
        dict[str, Any]: The result, with its names in the order of `tremor_mcp`.
    """
    info = {"name": server["name"], "version": server["version"]}
    can: dict[str, Any] = {"tools": {}}
    says = {"instructions": server["instructions"]}
    kept = {"ttlMs": 0, "cacheScope": "private"} if version == MCP_NEW else {}
    about = {"io.modelcontextprotocol/serverInfo": info}
    complete = {"resultType": "complete", "_meta": about} if version == MCP_NEW else {}
    match kind:
        case "discover":
            speaks = {"supportedVersions": [MCP_NEW, MCP_OLD], "capabilities": can}
            return speaks | says | kept | complete
        case "initialize":
            return {"protocolVersion": MCP_OLD, "capabilities": can, "serverInfo": info} | says
        case "list":
            return {"tools": server["tools"]} | kept | complete
        case "call":
            error = {"isError": True} if one.is_error else {}
            return {"content": [{"type": "text", "text": one.text}]} | error | complete
    return {}


def mcp_answer(server: dict[str, Any], one: McpExchange) -> str:
    """
    Write what `tremor_mcp` has to answer. The `id` goes back as it came, also a number such as
    `-0`, which Python would change.

    Args:
        server (dict[str, Any]): What the server is.
        one (McpExchange): The exchange.

    Returns:
        str: The line, or nothing if there is no answer.
    """
    kind, _, rest = one.decision.partition(" ")
    if kind == "silence":
        return ""
    end = json.JSONDecoder().raw_decode(rest)[1]
    number, about = rest[:end], rest[end + 1 :]
    if kind == "refuse" or not one.exists:
        name, inside = "error", mcp_error(about if kind == "refuse" else "no such tool")
    else:
        name, inside = "result", mcp_result(kind, about.partition(" ")[0], server, one)
    return f'{{"jsonrpc":"2.0","id":{number},"{name}":{compact(inside)}}}'


def mcp_refusal(message: dict[str, Any], error: dict[str, Any]) -> str:
    """
    Say why a request that was captured is refused, from the code that the servers gave.

    Args:
        message (dict[str, Any]): The request.
        error (dict[str, Any]): The error of a server.

    Returns:
        str: The decision, as in `mcp-lines.json`.
    """
    meta = message["params"].get("_meta", {})
    match error["code"]:
        case -32601:
            reason = "no method"
        case -32022:
            reason = f"version {error['data']['requested']}"
        case _:
            lacks = meta and "io.modelcontextprotocol/clientCapabilities" not in meta
            reason = "meta" if lacks else "params"
    return f"refuse {compact(message['id'])} {reason}"


def mcp_captured(captured: Path = MCP_CAPTURED) -> tuple[dict[str, Any], list[McpExchange]]:
    """
    Read the exchanges that the servers in Python and Go had, for the library in Rattle to answer.

    Args:
        captured (Path): The JSON file.

    Returns:
        tuple[dict[str, Any], list[McpExchange]]: What the server in Rattle is, with the
            instructions and the tools of all of them, and the exchanges.
    """
    found = []
    for talk in json.loads(captured.read_text(encoding="utf-8"))["conversations"]:
        for place, kept in enumerate(talk["exchanges"]):
            message, came = json.loads(kept["request"]), kept["python"] or {}
            result, error = came.get("result", {}), came.get("error")
            exists = message.get("params", {}).get("name") != "no_such_tool"
            found.append(
                McpExchange(
                    kept["request"],
                    mcp_refusal(message, error)
                    if error and exists
                    else mcp_decision(message, talk["version"]),
                    talk["version"] == MCP_OLD and place > 0,
                    result["content"][0]["text"] if "content" in result else "",
                    result.get("isError", False),
                    exists,
                )
            )
    announced = json.loads(TOOLS.read_text(encoding="utf-8"))
    says = {name: announced[name] for name in ("instructions", "tools")}
    return {"name": "tremor-rattle", "version": "1"} | says, found


def mcp_by_hand(lines: Path = MCP_LINES) -> tuple[dict[str, Any], list[McpExchange]]:
    """
    Give the exchanges of the lines written by hand. The tool says a text with characters that need
    care, and it is an error of the tool in the ones that come after `initialize`.

    Args:
        lines (Path): The JSON file.

    Returns:
        tuple[dict[str, Any], list[McpExchange]]: What the server is, with nothing of this project,
            and the exchanges.
    """
    strange = 'é "\\\n\t\x01\x7f\u2028🌋 </a>'
    server = {"name": strange, "version": "", "instructions": strange, "tools": []}
    groups = json.loads(lines.read_text(encoding="utf-8"))["examples"]
    return server, [
        McpExchange(line["line"], line["decision"], started, strange, started)
        for one in groups
        for line in one["lines"]
        for started in one["started"]
    ]


def generate_answers(server: dict[str, Any], exchanges: list[McpExchange]) -> str:
    """
    Write the exchanges for a test of `tremor_mcp`. The first line is the server. After it, each
    exchange has three: what the test needs to know, the line of the assistant, and the answer, or
    nothing if there is none.

    Args:
        server (dict[str, Any]): What the server is.
        exchanges (list[McpExchange]): The exchanges.

    Returns:
        str: The text of the file.
    """
    lines = [compact(server)]
    for one in exchanges:
        about = {"started": one.started, "text": one.text}
        about |= {"is_error": one.is_error, "exists": one.exists}
        lines += [compact(about), one.line, mcp_answer(server, one)]
    return "\n".join(lines) + "\n"


def generate_cases(cases: Path = CASES) -> str:
    """
    Write the cases of the MCP servers for a test of `mcp`. Each one has three lines: the tool, its
    arguments, and `asks`, the query and its values, or `refuses` and the sentence. That an event
    does not exist is what PostgreSQL says, so there the server asks.

    Args:
        cases (Path): The JSON file.

    Returns:
        str: The text of the file.
    """
    lines = []
    for one in json.loads(cases.read_text(encoding="utf-8"))["cases"]:
        came = one["arguments_text"] if "arguments_text" in one else compact(one["arguments"])
        asks = "query" in one
        end = f"asks {one['query']} {compact(one['values'])}" if asks else f"refuses {one['error']}"
        lines += [one["tool"], came, end]
    return "\n".join(lines) + "\n"


def generate_mcp_settings(examples: Path = SETTINGS) -> str:
    """
    Write the settings that the MCP servers share with the consumers, for a test of `mcp`: the
    password and the port of PostgreSQL. Each case has two lines: the variables, and `uses` with the
    list of the password and the port, or `stopped:` and the sentence.

    Args:
        examples (Path): The JSON file. The cases with a variable of Kafka stay out.

    Returns:
        str: The text of the file.
    """
    lines = []
    for one in json.loads(examples.read_text(encoding="utf-8"))["cases"]:
        found = one["variables"]
        if VARIABLES["topic"] in found or VARIABLES["kafka_port"] in found:
            continue
        both = [found.get(VARIABLES[name]) for name in ("password", "postgres_port")]
        lines.append(compact({"password": both[0], "port": both[1]}))
        if "error" in one:
            lines.append("stopped: " + one["error"].replace("CONSUMER", "MCP"))
        else:
            used = one["settings"]
            lines.append(f"uses {compact([used['password'], used['postgres_port']])}")
    return "\n".join(lines) + "\n"


# What the words in capitals of docs/mcp.md are in the test, and the only sentence that the server
# in Rattle does not have.
MCP_WORDS: Final[dict[str, str]] = {
    "stopped: WHY": "stopped: POSTGRES_MCP_PASSWORD is missing or empty",
    "SENTENCE": "limit must be a whole number from 1 to 100",
    "TOOL": "largest_earthquakes",
    "LINES": "3",
    "MS": "45",
    "CODE": "28P01",
    "WHY": "the password is wrong",
}
NOT_IN_RATTLE: Final[str] = "broke: "


def generate_mcp_page(page: Path = MCP_PAGE) -> str:
    """
    Write the sentences of the page for a test of `mcp`: each line of the log after its level, and
    then what the assistant gets when PostgreSQL fails. Both in the order of the page.

    Args:
        page (Path): docs/mcp.md.

    Returns:
        str: The text of the file.
    """
    text = page.read_text(encoding="utf-8")
    lines = []
    for level, said in re.findall(r"^\| `(INFO|WARNING|ERROR)` \| `(.+?)` \|", text, re.MULTILINE):
        whole = said
        for word, value in MCP_WORDS.items():
            whole = whole.replace(word, value)
        if not said.startswith(NOT_IN_RATTLE):
            lines.append(f"{level} {whole}")
    fails = text.split("\n## When PostgreSQL fails\n")[1].split("\n## ")[0]
    return "\n".join([*lines, *re.findall(r"^\| `(.+?)` \|", fails, re.MULTILINE)]) + "\n"


def main() -> int:
    """
    Write all the files. The login goes to two libraries: the tests of each one read their own.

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
        SETTINGS_TARGET: generate_settings(),
        PAGE_TARGET: generate_page(),
        JSON_TARGET: generate_json(),
        TOOLS_TARGET: TOOLS.read_text(encoding="utf-8"),
        WRITTEN_TARGET: generate_written(),
        MCP_TARGET: generate_mcp(),
        MCP_CAPTURED_TARGET: generate_answers(*mcp_captured()),
        MCP_HAND_TARGET: generate_answers(*mcp_by_hand()),
        SERVER / "cases.txt": generate_cases(),
        SERVER / "settings.txt": generate_mcp_settings(),
        SERVER / "page.txt": generate_mcp_page(),
        SERVER / "contract" / TOOLS.name: TOOLS.read_text(encoding="utf-8"),
    }
    for query in sorted(QUERIES.glob("*.sql")):
        files[SERVER / "contract" / "queries" / query.name] = query.read_text(encoding="utf-8")
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
