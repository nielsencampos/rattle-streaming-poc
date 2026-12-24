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
    OUT,
    api_versions_v3,
    capture,
    compact_string,
    main,
    read_exactly,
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


def test_the_kept_request_is_the_one_built() -> None:
    """The request in `testdata/` is the one that the tool builds now."""
    record = json.loads((OUT / "api_versions_v3.json").read_text(encoding="utf-8"))
    assert bytes.fromhex(record["request"]) == api_versions_v3()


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
    A real Kafka 4.4.0 answers: correlation id 1, no error, and ApiVersions 0 to 5 among its APIs.

    Args:
        stack (Stack): The running containers.
        tmp_path (Path): Where the capture goes.
        capsys (pytest.CaptureFixture[str]): What the tool prints.
    """
    port = int(stack.environment["TREMOR_KAFKA_PORT"])
    (path,) = capture(port, tmp_path)
    response = bytes.fromhex(json.loads(path.read_text(encoding="utf-8"))["response"])
    correlation, error = struct.unpack_from(">ih", response)
    assert (correlation, error) == (1, 0)
    assert bytes.fromhex("0012000000050000") in response

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("capture_kafka.ROOT", tmp_path)
        patch.setattr("capture_kafka.capture", lambda port: [path])
        assert main(["--port", str(port)]) == 0
