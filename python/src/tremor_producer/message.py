"""
The message of the topic: one version of one earthquake, in bytes.

docs/message-format.md describes each byte, and testdata/message-v1.json has examples that the
Rattle code uses too. The decoder here serves the consumer, the tests and `show-messages`.
"""

import struct
from dataclasses import dataclass
from typing import Final

VERSION: Final[int] = 1
HAS_MAGNITUDE: Final[int] = 0b01
HAS_DEPTH: Final[int] = 0b10
# Version, flags, updated, time, latitude, longitude, depth and magnitude. ">" is big-endian.
HEAD: Final[struct.Struct] = struct.Struct(">BBqqiiih")
MAX_STRING: Final[int] = 2**15 - 1
# The Kafka library takes up to 1,000,000 bytes, counting the key, of up to MAX_STRING, and about 36
# bytes around them. So 967,197 always fit, and this leaves room if a new version adds some.
MAX_MESSAGE: Final[int] = 900_000


class MessageError(ValueError):
    """
    An event that does not fit the message, or bytes that are not a message.
    """


@dataclass(frozen=True)
class Event:
    """
    One version of an earthquake, only with integers and text. Times are in ms since 1970, in UTC.
    """

    updated: int
    time: int
    latitude: int  # millionths of a degree
    longitude: int  # millionths of a degree
    depth: int | None  # meters
    magnitude: int | None  # hundredths
    event_id: str
    other_ids: tuple[str, ...]
    place: str | None
    magnitude_type: str | None
    event_type: str
    status: str
    network: str


def encode_string(text: str | None) -> bytes:
    """
    Write a string: its size in bytes, as an i16, then UTF-8. The size of a null one is -1.

    Args:
        text (str | None): The string.

    Returns:
        bytes: The size and the text.

    Raises:
        MessageError: If it is too long, or if UTF-8 cannot write it.
    """
    if text is None:
        return struct.pack(">h", -1)

    try:
        data: bytes = text.encode()
    except UnicodeEncodeError as error:
        raise MessageError("a string is not valid Unicode") from error

    if len(data) > MAX_STRING:
        raise MessageError(f"a string has {len(data)} bytes, more than {MAX_STRING}")

    return struct.pack(">h", len(data)) + data


def encode(event: Event) -> bytes:
    """
    Write an event as a message.

    Args:
        event (Event): The event.

    Returns:
        bytes: The message.

    Raises:
        MessageError: If a number or a string does not fit its field, or if the message is larger
            than what goes to Kafka.
    """
    flags: int = (HAS_MAGNITUDE if event.magnitude is not None else 0) | (
        HAS_DEPTH if event.depth is not None else 0
    )

    try:
        head: bytes = HEAD.pack(
            VERSION,
            flags,
            event.updated,
            event.time,
            event.latitude,
            event.longitude,
            event.depth or 0,
            event.magnitude or 0,
        )
    except struct.error as error:
        raise MessageError(f"a number does not fit its field: {error}") from error

    strings: tuple[str | None, ...] = (
        event.place,
        event.magnitude_type,
        event.event_type,
        event.status,
        event.network,
    )

    message: bytes = b"".join(
        [
            head,
            encode_string(event.event_id),
            struct.pack(">i", len(event.other_ids)),
            *map(encode_string, event.other_ids),
            *map(encode_string, strings),
        ]
    )

    if len(message) > MAX_MESSAGE:
        raise MessageError(f"the message has {len(message)} bytes, more than {MAX_MESSAGE}")

    return message


class Reader:
    """
    Reads a message from its start to its end, and never past it.
    """

    def __init__(self, data: bytes) -> None:
        """
        Start at the first byte.

        Args:
            data (bytes): The message.
        """
        self.data: bytes = data
        self.position: int = 0

    def take(self, size: int) -> bytes:
        """
        Read the next bytes.

        Args:
            size (int): How many.

        Returns:
            bytes: The bytes.

        Raises:
            MessageError: If the message ends before.
        """
        end: int = self.position + size

        if end > len(self.data):
            raise MessageError("the message ends too early")

        self.position, start = end, self.position

        return self.data[start:end]

    def integer(self, size: int) -> int:
        """
        Read a signed integer.

        Args:
            size (int): Its size in bytes.

        Returns:
            int: The number.

        Raises:
            MessageError: If the message ends before.
        """
        return int.from_bytes(self.take(size), "big", signed=True)

    def nullable_string(self) -> str | None:
        """
        Read a string that may be null.

        Returns:
            str | None: The string.

        Raises:
            MessageError: If the size is below -1, if the message ends before, or if the text is not
                UTF-8.
        """
        size: int = self.integer(2)

        if size == -1:
            return None

        if size < -1:
            raise MessageError(f"a string has size {size}")

        try:
            return self.take(size).decode()
        except UnicodeDecodeError as error:
            raise MessageError("a string is not UTF-8") from error

    def string(self) -> str:
        """
        Read a string that may not be null.

        Returns:
            str: The string.

        Raises:
            MessageError: If it is null, or as in `nullable_string`.
        """
        text: str | None = self.nullable_string()

        if text is None:
            raise MessageError("a required string is null")

        return text

    def strings(self) -> tuple[str, ...]:
        """
        Read an array of strings: how many, as an i32, then each one.

        Returns:
            tuple[str, ...]: The strings.

        Raises:
            MessageError: If the count is negative, or as in `string`.
        """
        count: int = self.integer(4)

        if count < 0:
            raise MessageError(f"an array has {count} items")

        return tuple(self.string() for _ in range(count))


def optional(flags: int, flag: int, value: int) -> int | None:
    """
    Read a number that may be missing.

    Args:
        flags (int): The flags of the message.
        flag (int): The flag that says that the number is there.
        value (int): The number in its field.

    Returns:
        int | None: The number, or None if the flag is off.

    Raises:
        MessageError: If the flag is off and the field is not 0.
    """
    if flags & flag:
        return value

    if value != 0:
        raise MessageError("a missing number is not 0")

    return None


def decode(data: bytes) -> Event:
    """
    Read a message. Each event has only one way to be written, and anything else is refused.

    Args:
        data (bytes): The message.

    Returns:
        Event: The event.

    Raises:
        MessageError: If the bytes are not a message of version 1.
    """
    reader: Reader = Reader(data)
    version: int = reader.take(1)[0]

    if version != VERSION:
        raise MessageError(f"version {version} is unknown")

    reader.position = 0
    _, flags, updated, time, latitude, longitude, depth, magnitude = HEAD.unpack(
        reader.take(HEAD.size)
    )

    if flags & ~(HAS_MAGNITUDE | HAS_DEPTH):
        raise MessageError(f"flags {flags:#010b} are unknown")

    event: Event = Event(
        updated=updated,
        time=time,
        latitude=latitude,
        longitude=longitude,
        depth=optional(flags, HAS_DEPTH, depth),
        magnitude=optional(flags, HAS_MAGNITUDE, magnitude),
        event_id=reader.string(),
        other_ids=reader.strings(),
        place=reader.nullable_string(),
        magnitude_type=reader.nullable_string(),
        event_type=reader.string(),
        status=reader.string(),
        network=reader.string(),
    )

    if reader.position != len(data):
        raise MessageError(f"{len(data) - reader.position} byte(s) left at the end")

    return event
