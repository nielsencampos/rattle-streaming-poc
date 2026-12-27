"""
Capture Kafka

Send requests to a real Kafka 4.4.0 and keep the bytes that go each way, so that the Rattle codec
can be tested against the broker and not only against itself. Each request is built here by hand,
field by field, from the official schemas of Kafka 4.4.0
(`clients/src/main/resources/common/message/`), and shares no code with the codec. The bytes go to
`testdata/kafka-4.4.0/`, one JSON file each.

Start the Kafka of `docker/docker-compose.yml` first (a project of its own, such as
`-p tremor-capture`, keeps the data of the development stack apart). The requests expect this, which
the tool does not create, since the broker does not create topics by itself here:

- the topic `earthquakes`, with 1 partition and exactly 3 messages, for Metadata and ListOffsets;
- the topic `batches`, with 1 partition and exactly 2 batches, for Fetch: first 5 records sent
  together, then 3 more sent together. Kafka's console producer, with `linger.ms` long enough,
  sends each group as one batch. The first group has a null key, an empty key, a null value, an
  empty value and a header, so that the bytes of each case come from the broker.

Then, in `python/`, capture into a folder of your own, and copy into `testdata/kafka-4.4.0/` only
the files that are new or that should change: the response of ApiVersions changes with each new
cluster, so a new capture of it is not a reason to change the one that the tests use.

    uv run python ../scripts/capture_kafka.py --port 9092 --out /tmp/capture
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
METADATA: Final[int] = 3
LIST_OFFSETS: Final[int] = 2
FETCH: Final[int] = 1
TOPIC: Final[str] = "earthquakes"
BATCHES: Final[str] = "batches"
WHOLE: Final[int] = 1 << 20
CUT: Final[int] = 184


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


def api_versions_unknown() -> bytes:
    """
    Write an ApiVersions request of version 99, which no broker has: the body is the one of version
    3, and only the version and the correlation id are others.

    Returns:
        bytes: The request, without the size in front.
    """
    header = request_header_v2(API_VERSIONS, 3, 1)
    return request_header_v2(API_VERSIONS, 99, 11) + api_versions_v3()[len(header) :]


def string(text: str) -> bytes:
    """
    Write a STRING of the versions that are not flexible: its length as an int16, then its bytes.

    Args:
        text (str): The text.

    Returns:
        bytes: Its bytes.
    """
    data = text.encode()
    return struct.pack(">h", len(data)) + data


def request_header_v1(api_key: int, api_version: int, correlation_id: int) -> bytes:
    """
    Write a request header v1, for the versions that are not flexible: the key, the version, the
    correlation id and the client id as a NULLABLE_STRING, with no tagged fields.

    Args:
        api_key (int): Which API.
        api_version (int): Which version of it.
        correlation_id (int): The number that the response repeats.

    Returns:
        bytes: Its bytes.
    """
    return struct.pack(">hhi", api_key, api_version, correlation_id) + string(CLIENT_ID)


def metadata_v4(topic: str, correlation_id: int) -> bytes:
    """
    Write a Metadata request v4 for one topic, which the broker must not create: an ARRAY of one
    STRING, and AllowAutoTopicCreation as a BOOLEAN that is false.

    Args:
        topic (str): The name of the topic.
        correlation_id (int): The number that the response repeats.

    Returns:
        bytes: The request, without the size in front.
    """
    body = struct.pack(">i", 1) + string(topic) + b"\x00"
    return request_header_v1(METADATA, 4, correlation_id) + body


def list_offsets_v1(timestamp: int, correlation_id: int) -> bytes:
    """
    Write a ListOffsets request v1 for partition 0 of the topic: the replica id -1, as a consumer,
    then an ARRAY of one topic with an ARRAY of one partition and its timestamp: -2 for the
    earliest offset, -1 for the latest.

    Args:
        timestamp (int): -2 or -1.
        correlation_id (int): The number that the response repeats.

    Returns:
        bytes: The request, without the size in front.
    """
    partition = struct.pack(">iq", 0, timestamp)
    body = struct.pack(">ii", -1, 1) + string(TOPIC) + struct.pack(">i", 1) + partition
    return request_header_v1(LIST_OFFSETS, 1, correlation_id) + body


def fetch_v4(topic: str, offset: int, partition_max_bytes: int, correlation_id: int) -> bytes:
    """
    Write a Fetch request v4 for partition 0 of a topic: the replica id -1, as a
    consumer, a wait of at most 100 ms for at least 1 byte, at most 1 MiB in all, the isolation
    level 0, READ_UNCOMMITTED, then an ARRAY of one topic with an ARRAY of one partition, with the
    offset to start from and the most bytes for it.

    Args:
        topic (str): The name of the topic.
        offset (int): The offset to fetch from.
        partition_max_bytes (int): The most bytes of records for the partition.
        correlation_id (int): The number that the response repeats.

    Returns:
        bytes: The request, without the size in front.
    """
    head = struct.pack(">iiiib", -1, 100, 1, WHOLE, 0)
    partition = struct.pack(">iqi", 0, offset, partition_max_bytes)
    body = head + struct.pack(">i", 1) + string(topic) + struct.pack(">i", 1) + partition
    return request_header_v1(FETCH, 4, correlation_id) + body


CAPTURES: Final[dict[str, tuple[str, Callable[[], bytes]]]] = {
    "api_versions_v3": ("ApiVersions v3: what the broker supports.", api_versions_v3),
    "metadata_v4": (
        "Metadata v4: the brokers, and the topic earthquakes with its partition.",
        lambda: metadata_v4(TOPIC, 2),
    ),
    "metadata_v4_missing": (
        "Metadata v4: a topic that does not exist, which the broker must not create.",
        lambda: metadata_v4("no-such-topic", 3),
    ),
    "list_offsets_v1_earliest": (
        "ListOffsets v1: the earliest offset of partition 0 of earthquakes.",
        lambda: list_offsets_v1(-2, 4),
    ),
    "list_offsets_v1_latest": (
        "ListOffsets v1: the latest offset of partition 0 of earthquakes.",
        lambda: list_offsets_v1(-1, 5),
    ),
    "fetch_v4_records": (
        "Fetch v4 from offset 0 of batches: both batches, 8 records.",
        lambda: fetch_v4(BATCHES, 0, WHOLE, 6),
    ),
    "fetch_v4_middle": (
        "Fetch v4 from offset 2 of batches: the first batch comes whole, with offsets 0 and 1.",
        lambda: fetch_v4(BATCHES, 2, WHOLE, 7),
    ),
    "fetch_v4_empty": (
        "Fetch v4 from offset 8 of batches, the end of the log: no record.",
        lambda: fetch_v4(BATCHES, 8, WHOLE, 8),
    ),
    "fetch_v4_cut": (
        "Fetch v4 from offset 0 of batches with at most 184 bytes: the second batch comes cut.",
        lambda: fetch_v4(BATCHES, 0, CUT, 9),
    ),
    "fetch_v4_missing": (
        "Fetch v4 from a topic that does not exist: error code 3, and no record.",
        lambda: fetch_v4("no-such-topic", 0, WHOLE, 10),
    ),
    "api_versions_unknown": (
        "ApiVersions v99, which the broker does not have: error code 35, and a body of version 0.",
        api_versions_unknown,
    ),
}


def exchange(port: int, request: bytes) -> bytes:
    """
    Send one request, with its size in front, and read one response.

    Args:
        port (int): The port of Kafka on 127.0.0.1.
        request (bytes): The request, without the size.

    Returns:
        bytes: The response, without the size.

    Raises:
        ConnectionError: As in `read_exactly`.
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

    Raises:
        ConnectionError: As in `exchange`.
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
    Capture every request against the Kafka on the port given, into the folder given.

    Args:
        arguments (list[str] | None): The command line, without the program.

    Returns:
        int: 0.

    Raises:
        ConnectionError: As in `capture`.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--port", type=int, default=9092)
    parser.add_argument("--out", type=Path, default=OUT, help="the folder of the JSON files")
    options = parser.parse_args(arguments)
    for path in capture(options.port, options.out):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
