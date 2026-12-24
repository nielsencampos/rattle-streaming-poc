"""
Capture Kafka

Send requests to a real Kafka 4.4.0 and keep the bytes that go each way, so that the Rattle codec
can be tested against the broker and not only against itself. Each request is built here by hand,
field by field, from the official schemas of Kafka 4.4.0
(`clients/src/main/resources/common/message/`), and shares no code with the codec. The bytes go to
`testdata/kafka-4.4.0/`, one JSON file each.

Start the Kafka of `docker/docker-compose.yml` first (a project of its own, such as
`-p tremor-capture`, keeps the data of the development stack apart), then, in `python/`:

    uv run python ../scripts/capture_kafka.py --port 9092
"""

import argparse
import json
import socket
import struct
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
OUT: Final[Path] = ROOT / "testdata" / "kafka-4.4.0"
CLIENT_ID: Final[str] = "tremor"
API_VERSIONS: Final[int] = 18


def unsigned_varint(value: int) -> bytes:
    """
    Write Kafka's unsigned varint: 7 bits a byte, the lowest first, the top bit on all but the last.

    Args:
        value (int): A number from 0 to 2^32 - 1.

    Returns:
        bytes: Its bytes.
    """
    out = bytearray()
    while value >= 0x80:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def compact_string(text: str) -> bytes:
    """
    Write a COMPACT_STRING: the length plus one as an unsigned varint, then the UTF-8 bytes.

    Args:
        text (str): The text.

    Returns:
        bytes: Its bytes.
    """
    data = text.encode()
    return unsigned_varint(len(data) + 1) + data


def request_header_v2(api_key: int, api_version: int, correlation_id: int) -> bytes:
    """
    Write a request header v2: the key, the version, the correlation id, the client id as a
    NULLABLE_STRING (its length as an int16, since the field is not flexible), and no tagged field.

    Args:
        api_key (int): Which API.
        api_version (int): Which version of it.
        correlation_id (int): The number that the response repeats.

    Returns:
        bytes: Its bytes.
    """
    client = CLIENT_ID.encode()
    fixed = struct.pack(">hhih", api_key, api_version, correlation_id, len(client))
    return fixed + client + unsigned_varint(0)


def api_versions_v3() -> bytes:
    """
    Write an ApiVersions request v3, with its header: the client's software name and version as
    COMPACT_STRINGs, and no tagged field.

    Returns:
        bytes: The request, without the size in front.
    """
    body = compact_string("tremor-kafka") + compact_string("0.1.0") + unsigned_varint(0)
    return request_header_v2(API_VERSIONS, 3, 1) + body


CAPTURES: Final[dict[str, tuple[str, Callable[[], bytes]]]] = {
    "api_versions_v3": ("ApiVersions v3: what the broker supports.", api_versions_v3),
}


def exchange(port: int, request: bytes) -> bytes:
    """
    Send one request, with its size in front, and read one response.

    Args:
        port (int): The port of Kafka on 127.0.0.1.
        request (bytes): The request, without the size.

    Returns:
        bytes: The response, without the size.
    """
    with socket.create_connection(("127.0.0.1", port), timeout=10) as connection:
        connection.sendall(struct.pack(">i", len(request)) + request)
        (size,) = struct.unpack(">i", read_exactly(connection, 4))
        return read_exactly(connection, size)


def read_exactly(connection: socket.socket, count: int) -> bytes:
    """
    Read exactly this many bytes, or fail if the broker closes first.

    Args:
        connection (socket.socket): The open connection.
        count (int): How many bytes.

    Returns:
        bytes: The bytes.

    Raises:
        ConnectionError: The broker closed the connection first.
    """
    data = bytearray()
    while len(data) < count:
        chunk = connection.recv(count - len(data))
        if not chunk:
            raise ConnectionError(f"Kafka closed after {len(data)} of {count} bytes")
        data += chunk
    return bytes(data)


def capture(port: int, out: Path = OUT) -> list[Path]:
    """
    Send each request of CAPTURES and write what went each way.

    Args:
        port (int): The port of Kafka on 127.0.0.1.
        out (Path): The folder of the JSON files.

    Returns:
        list[Path]: The files written.
    """
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, (what, build) in CAPTURES.items():
        request = build()
        response = exchange(port, request)
        record = {
            "what": what,
            "kafka": "apache/kafka:4.4.0",
            "request": request.hex(),
            "response": response.hex(),
        }
        path = out / f"{name}.json"
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        written.append(path)
    return written


def main(arguments: list[str] | None = None) -> int:
    """
    Capture every request against the Kafka on the port given.

    Args:
        arguments (list[str] | None): The command line, without the program.

    Returns:
        int: 0.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--port", type=int, default=9092)
    for path in capture(parser.parse_args(arguments).port):
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
