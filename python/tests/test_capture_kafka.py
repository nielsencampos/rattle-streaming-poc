"""
Test Capture Kafka

The capture tool builds each request by hand from Kafka's schemas. These check the pieces, that the
request it builds today is the one kept in `testdata/`, and that a real Kafka 4.4.0 answers it.
"""

import json
import struct
from pathlib import Path

import pytest

from capture_kafka import (
    CAPTURES,
    OUT,
    capture,
    compact_string,
    fetch_v4,
    list_offsets_v1,
    main,
    metadata_v4,
    read_exactly,
    string,
    unsigned_varint,
)
from conftest import Stack


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, "00"), (127, "7f"), (128, "8001"), (300, "ac02"), (2**32 - 1, "ffffffff0f")],
)
def test_unsigned_varint(value: int, expected: str) -> None:
    """
    Kafka's unsigned varint: 7 bits a byte, the lowest first.

    Args:
        value (int): The number.
        expected (str): Its bytes, in hex.
    """
    assert unsigned_varint(value).hex() == expected


def test_compact_string() -> None:
    """A COMPACT_STRING is its length plus one, then its bytes."""
    assert compact_string("abc") == b"\x04abc"


def test_string() -> None:
    """A STRING of the versions that are not flexible is its length as an int16, then its bytes."""
    assert string("abc") == b"\x00\x03abc"


def test_metadata_v4() -> None:
    """Metadata v4: key 3, version 4, one topic, and AllowAutoTopicCreation false at the end."""
    request = metadata_v4("t", 7)
    assert request[:8] == bytes.fromhex("0003000400000007")
    assert request.endswith(bytes.fromhex("0000000100017400"))


def test_list_offsets_v1() -> None:
    """ListOffsets v1: key 2, version 1, replica -1, and partition 0 with its timestamp last."""
    request = list_offsets_v1(-2, 7)
    assert request[:8] == bytes.fromhex("0002000100000007")
    assert request.endswith(bytes.fromhex("0000000100000000fffffffffffffffe"))


def test_fetch_v4() -> None:
    """Fetch v4: key 1, version 4, replica -1, isolation 0, and partition 0 with its offset last."""
    request = fetch_v4("t", 2, 184, 7)
    assert request[:8] == bytes.fromhex("0001000400000007")
    assert bytes.fromhex("ffffffff00000064000000010010000000") in request
    assert request.endswith(bytes.fromhex("00000001000000000000000000000002000000b8"))


@pytest.mark.parametrize("name", sorted(CAPTURES))
def test_the_kept_request_is_the_one_built(name: str) -> None:
    """
    Each request in `testdata/` is the one that the tool builds now.

    Args:
        name (str): The name of the capture.
    """
    record = json.loads((OUT / f"{name}.json").read_text(encoding="utf-8"))
    assert bytes.fromhex(record["request"]) == CAPTURES[name][1]()
    assert record["what"] == CAPTURES[name][0]


def test_read_exactly_fails_when_kafka_closes() -> None:
    """A connection that closes too early is an error, not a short read."""

    class Closed:
        """A connection with nothing more to read."""

        def recv(self, count: int) -> bytes:
            """
            Give nothing, as a closed socket does.

            Args:
                count (int): How many bytes were asked for.

            Returns:
                bytes: Nothing.
            """
            return b""

    with pytest.raises(ConnectionError):
        read_exactly(Closed(), 4)  # type: ignore[arg-type]


def test_capture_against_kafka(
    stack: Stack, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A real Kafka 4.4.0 answers each request with its correlation id, and ApiVersions with no error
    and ApiVersions 0 to 5 among its APIs. Asked for a version of ApiVersions that it does not have,
    it says 35. The topic may not exist here: it answers all the same.

    Args:
        stack (Stack): The running containers.
        tmp_path (Path): Where the capture goes.
        capsys (pytest.CaptureFixture[str]): What the tool prints.
    """
    port = int(stack.environment["TREMOR_KAFKA_PORT"])
    paths = capture(port, tmp_path)
    assert [path.stem for path in paths] == list(CAPTURES)
    responses = [
        bytes.fromhex(json.loads(path.read_text(encoding="utf-8"))["response"]) for path in paths
    ]
    assert [struct.unpack_from(">i", response)[0] for response in responses] == list(range(1, 12))
    assert struct.unpack_from(">h", responses[0], 4)[0] == 0
    assert bytes.fromhex("0012000000050000") in responses[0]
    assert responses[-1][4:] == bytes.fromhex("002300000001001200000005")

    with pytest.MonkeyPatch.context() as patch:
        asked: list[Path] = []

        def fake(port: int, out: Path) -> list[Path]:
            """
            Remember where the capture was asked to go, and give the files already written.

            Args:
                port (int): The port of Kafka.
                out (Path): The folder of the JSON files.

            Returns:
                list[Path]: The files of the capture above.
            """
            asked.append(out)
            return paths

        patch.setattr("capture_kafka.capture", fake)
        assert main(["--port", str(port), "--out", str(tmp_path)]) == 0
        assert asked == [tmp_path]
