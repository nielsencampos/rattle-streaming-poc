"""
Test Rattle Testdata

The bytes in the `captured.rt` of each codec must be the ones in `testdata/`, since the Rattle tests
use the first and the captures write the second. The digests in the tests of `scram` must be
the ones of Python.
"""

import base64
import hashlib
import hmac
import json
import re
from pathlib import Path

import pytest

from rattle_testdata import (
    JSON_LINES,
    JSON_TARGET,
    LEMMAS,
    LOG_TARGET,
    LOGIN_TARGET,
    MCP_CAPTURED_TARGET,
    MCP_HAND_TARGET,
    MCP_LINES,
    MCP_REQUESTS,
    MCP_TARGET,
    MESSAGE_TARGET,
    PAGE,
    PAGE_TARGET,
    POSTGRES,
    POSTGRES_HEADER,
    POSTGRES_TARGET,
    QUERIES,
    RECORDS,
    RECORDS_TARGET,
    ROOT,
    SCRAM,
    SCRAM_HEADER,
    SCRAM_TARGET,
    SERVER,
    SESSION,
    SESSION_HEADER,
    SESSION_TARGET,
    SETTINGS_TARGET,
    TARGET,
    TOOLS,
    TOOLS_TARGET,
    UTF8_TARGET,
    WIDTH,
    WRITTEN_TARGET,
    antt_list,
    array,
    comment,
    generate,
    generate_answers,
    generate_cases,
    generate_json,
    generate_lemmas,
    generate_log_lines,
    generate_mcp,
    generate_mcp_page,
    generate_mcp_settings,
    generate_messages,
    generate_page,
    generate_records,
    generate_settings,
    generate_utf8,
    generate_written,
    last_bytes,
    main,
    mcp_by_hand,
    mcp_captured,
)


def test_the_rattle_copy_is_up_to_date() -> None:
    """`captured.rt` is what the script writes today."""
    assert TARGET.read_text(encoding="utf-8") == generate()


def test_the_settings_and_the_sentences_are_up_to_date() -> None:
    """The tests of the consumer in Rattle come from the JSON and from the page."""
    assert SETTINGS_TARGET.read_text(encoding="utf-8") == generate_settings()
    assert PAGE_TARGET.read_text(encoding="utf-8") == generate_page()


def test_a_sentence_without_an_example_is_an_error(tmp_path: Path) -> None:
    """
    A sentence that is new in the page, or that changed, needs its Rattle code.

    Args:
        tmp_path (Path): Where the changed page goes.
    """
    page = tmp_path / "consumer.md"
    text = PAGE.read_text(encoding="utf-8")
    page.write_text(text.replace("log lines lost`", "lines lost`"), encoding="utf-8")
    with pytest.raises(KeyError, match="LINES lines lost"):
        generate_page(page)


def test_the_copy_of_postgres_is_up_to_date() -> None:
    """The `captured.rt` of the PostgreSQL codec is what the script writes today."""
    assert POSTGRES_TARGET.read_text(encoding="utf-8") == generate(POSTGRES, POSTGRES_HEADER)
    assert SESSION_TARGET.read_text(encoding="utf-8") == generate(SESSION, SESSION_HEADER)
    assert SCRAM_TARGET.read_text(encoding="utf-8") == generate(SCRAM, SCRAM_HEADER)
    assert LOGIN_TARGET.read_text(encoding="utf-8") == generate(SCRAM, SCRAM_HEADER)


def digests(name: str) -> bytes:
    """
    Read all the bytes that a file of Rattle tests of `scram` expects, in order.

    Args:
        name (str): The name of the file.

    Returns:
        bytes: The bytes.
    """
    text = (ROOT / "rattle/tremor_pg/scram/src" / name).read_text(encoding="utf-8")
    return bytes(int(byte, 16) for byte in re.findall(r"0x([0-9A-F]{2})\b", text))


def test_the_digests_of_scram_are_the_ones_of_hashlib() -> None:
    """The Rattle tests of SHA-256 expect what Python gives for the same bytes."""
    each_size = b"".join(hashlib.sha256(bytes(range(size))).digest() for size in range(131))
    two_blocks = b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"
    examples = (b"", b"abc", two_blocks, b"a" * 1_000_000, each_size)
    expected = b"".join(hashlib.sha256(one).digest() for one in examples)
    assert digests("tests_sha256.rt") == expected


def test_the_keys_of_scram_are_the_ones_of_python() -> None:
    """The Rattle tests of HMAC and PBKDF2 expect what Python gives for the same bytes."""
    long_key = b"Test Using Larger Than Block-Size Key - Hash Key First"
    each_size = b"".join(
        hmac.digest(key, key, "sha256") for key in map(bytes, map(range, range(131)))
    )
    expected = (
        hmac.digest(b"\x0b" * 20, b"Hi There", "sha256"),
        hmac.digest(b"Jefe", b"what do ya want for nothing?", "sha256"),
        hmac.digest(b"\xaa" * 131, long_key, "sha256"),
        hashlib.sha256(each_size).digest(),
        hashlib.pbkdf2_hmac("sha256", b"passwd", b"salt", 1),
        hashlib.pbkdf2_hmac("sha256", b"Password", b"NaCl", 80_000),
        hashlib.pbkdf2_hmac("sha256", b"passwd", b"salt", 4096),
    )
    assert digests("tests_keys.rt") == b"".join(expected)


def test_the_base64_of_scram_is_the_one_of_python() -> None:
    """The Rattle tests of Base64 expect the texts that Python writes, for each size to 256."""
    each_size = b"".join(base64.b64encode(bytes(range(size))) for size in range(257))
    assert digests("tests_base64.rt") == hashlib.sha256(each_size).digest()


def test_the_antt_copy_is_up_to_date() -> None:
    """`CapturedBytes.antt`, which the lemmas on the specs read, is what the script writes today."""
    assert LEMMAS.read_text(encoding="utf-8") == generate_lemmas()


def test_the_examples_of_the_log_are_up_to_date() -> None:
    """The tests of `log` have the examples of `log-lines.json`, as the script writes them today."""
    assert LOG_TARGET.read_text(encoding="utf-8") == generate_log_lines()


def test_the_examples_of_messages_are_up_to_date() -> None:
    """The tests of `event` have what `message-v1.json` and the UTF-8 of Python say today."""
    assert MESSAGE_TARGET.read_text(encoding="utf-8") == generate_messages()
    assert UTF8_TARGET.read_text(encoding="utf-8") == generate_utf8()


def test_the_records_are_up_to_date() -> None:
    """The tests of `event` have every record of `records-v1.json`, and what is expected of it."""
    text = generate_records()
    assert RECORDS_TARGET.read_text(encoding="utf-8") == text
    listed = json.loads(RECORDS.read_text(encoding="utf-8"))
    assert text.count("#[test]") == len(listed["records"]) + len(listed["stops"])


def test_the_lines_of_json_are_up_to_date() -> None:
    """The tests of `json` have every line of `json-v1.json`, with the nodes of its value."""
    text = generate_json()
    assert JSON_TARGET.read_text(encoding="utf-8") == text
    assert text.count("#[test]") == len(json.loads(JSON_LINES.read_text())["examples"])
    assert TOOLS_TARGET.read_bytes() == TOOLS.read_bytes()
    assert WRITTEN_TARGET.read_text(encoding="utf-8") == generate_written()


def test_the_tests_of_the_protocol_are_the_examples() -> None:
    """The tests of `tremor_mcp` have what the clients wrote and the lines written by hand."""
    text = generate_mcp()
    assert MCP_TARGET.read_text(encoding="utf-8") == text
    files = {MCP_REQUESTS: "conversations", MCP_LINES: "examples"}
    groups = [one for file, key in files.items() for one in json.loads(file.read_text())[key]]
    assert text.count("#[test]") == len(groups)
    assert text.count("    decides(") + text.count("    stays(") == sum(
        len(one["lines"]) * len(one.get("started", [None])) for one in groups
    )
    files_of_answers = {MCP_CAPTURED_TARGET: mcp_captured(), MCP_HAND_TARGET: mcp_by_hand()}
    for target, exchanges in files_of_answers.items():
        assert target.read_text(encoding="utf-8") == generate_answers(*exchanges)


def test_the_copies_of_the_server_are_up_to_date() -> None:
    """The contract of the server in Rattle, and what its tests read, are what the script writes."""
    assert (SERVER / "cases.txt").read_text(encoding="utf-8") == generate_cases()
    assert (SERVER / "settings.txt").read_text(encoding="utf-8") == generate_mcp_settings()
    assert (SERVER / "page.txt").read_text(encoding="utf-8") == generate_mcp_page()
    copy = SERVER / "contract"
    queries = {f"queries/{one.name}" for one in QUERIES.iterdir()}
    assert {str(one.relative_to(copy)) for one in copy.rglob("*.*")} == {TOOLS.name, *queries}
    for name in (TOOLS.name, *queries):
        assert (copy / name).read_bytes() == (TOOLS.parent / name).read_bytes(), name


def test_the_last_bytes_of_utf8() -> None:
    """The rows for `event` say what Unicode does: no surrogate, and nothing above U+10FFFF."""
    assert last_bytes(b"") == b"\x00\x80"
    assert last_bytes(b"\xc1") == b"\xc1\x00\x00"
    assert last_bytes(b"\xed\x9f") == b"\xed\x9f\x80\x40"
    assert last_bytes(b"\xed\xa0") == b"\xed\xa0\x00\x00"
    assert last_bytes(b"\xf4\x90\x80") == b"\xf4\x90\x80\x00\x00"


def test_last_bytes_with_a_gap(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Last bytes that are not one after the other are an error, and not a wrong row.

    Args:
        monkeypatch (pytest.MonkeyPatch): Makes only the even bytes UTF-8.
    """
    monkeypatch.setattr("rattle_testdata.is_utf8", lambda data: data[-1] % 2 == 0)
    with pytest.raises(ValueError, match="have gaps"):
        last_bytes(b"")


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
    scram = tmp_path / "rattle" / "captured_scram.rt"
    login = tmp_path / "rattle" / "captured_login.rt"
    log = tmp_path / "rattle" / "examples.rt"
    messages = tmp_path / "rattle" / "examples_messages.rt"
    utf8 = tmp_path / "rattle" / "utf8.rt"
    records = tmp_path / "rattle" / "records.rt"
    settings = tmp_path / "rattle" / "environments.rt"
    page = tmp_path / "rattle" / "page.rt"
    lines = tmp_path / "rattle" / "examples_json.rt"
    tools = tmp_path / "rattle" / "tools.json"
    written = tmp_path / "rattle" / "tools-written.json"
    protocol = tmp_path / "rattle" / "examples_mcp.rt"
    captured = tmp_path / "rattle" / "answers-captured.jsonl"
    by_hand = tmp_path / "rattle" / "answers-by-hand.jsonl"
    server = tmp_path / "rattle" / "mcp"
    (server / "contract" / "queries").mkdir(parents=True)
    monkeypatch.setattr("rattle_testdata.SERVER", server)
    monkeypatch.setattr("rattle_testdata.MESSAGE_TARGET", messages)
    monkeypatch.setattr("rattle_testdata.UTF8_TARGET", utf8)
    monkeypatch.setattr("rattle_testdata.RECORDS_TARGET", records)
    monkeypatch.setattr("rattle_testdata.SETTINGS_TARGET", settings)
    monkeypatch.setattr("rattle_testdata.PAGE_TARGET", page)
    monkeypatch.setattr("rattle_testdata.JSON_TARGET", lines)
    monkeypatch.setattr("rattle_testdata.TOOLS_TARGET", tools)
    monkeypatch.setattr("rattle_testdata.WRITTEN_TARGET", written)
    monkeypatch.setattr("rattle_testdata.MCP_TARGET", protocol)
    monkeypatch.setattr("rattle_testdata.MCP_CAPTURED_TARGET", captured)
    monkeypatch.setattr("rattle_testdata.MCP_HAND_TARGET", by_hand)
    monkeypatch.setattr("rattle_testdata.LOG_TARGET", log)
    monkeypatch.setattr("rattle_testdata.POSTGRES_TARGET", postgres)
    monkeypatch.setattr("rattle_testdata.SESSION_TARGET", session)
    monkeypatch.setattr("rattle_testdata.SCRAM_TARGET", scram)
    monkeypatch.setattr("rattle_testdata.LOGIN_TARGET", login)
    monkeypatch.setattr("rattle_testdata.TARGET", target)
    monkeypatch.setattr("rattle_testdata.LEMMAS", lemmas)
    monkeypatch.setattr("rattle_testdata.ROOT", tmp_path)
    assert main() == 0
    assert target.read_text(encoding="utf-8") == generate()
    assert lemmas.read_text(encoding="utf-8") == generate_lemmas()
    assert postgres.read_text(encoding="utf-8") == generate(POSTGRES, POSTGRES_HEADER)
    assert session.read_text(encoding="utf-8") == generate(SESSION, SESSION_HEADER)
    assert scram.read_text(encoding="utf-8") == generate(SCRAM, SCRAM_HEADER)
    assert login.read_text(encoding="utf-8") == generate(SCRAM, SCRAM_HEADER)
    assert log.read_text(encoding="utf-8") == generate_log_lines()
    assert messages.read_text(encoding="utf-8") == generate_messages()
    assert utf8.read_text(encoding="utf-8") == generate_utf8()
    assert records.read_text(encoding="utf-8") == generate_records()
    assert settings.read_text(encoding="utf-8") == generate_settings()
    assert page.read_text(encoding="utf-8") == generate_page()
    assert lines.read_text(encoding="utf-8") == generate_json()
    assert tools.read_text(encoding="utf-8") == TOOLS.read_text(encoding="utf-8")
    assert written.read_text(encoding="utf-8") == generate_written()
    assert protocol.read_text(encoding="utf-8") == generate_mcp()
    assert captured.read_text(encoding="utf-8") == generate_answers(*mcp_captured())
    assert by_hand.read_text(encoding="utf-8") == generate_answers(*mcp_by_hand())
    assert (server / "cases.txt").read_text(encoding="utf-8") == generate_cases()
    assert (server / "settings.txt").read_text(encoding="utf-8") == generate_mcp_settings()
    assert (server / "page.txt").read_text(encoding="utf-8") == generate_mcp_page()
    assert len(list((server / "contract" / "queries").iterdir())) == len(list(QUERIES.iterdir()))
