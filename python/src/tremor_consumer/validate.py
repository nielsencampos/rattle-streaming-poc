"""
Checks a record of Kafka, with no IO: an event to save, or the reason to refuse it.

docs/message-format.md has the reasons and their order, and testdata/records-v1.json has examples
for the three consumers.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from tremor_producer.message import VERSION, Event, MessageError, decode

# From the year 1 to the year 9999, in ms since 1970, in UTC.
TIMES: Final[tuple[int, int]] = (-62_135_596_800_000, 253_402_300_799_999)
LATITUDES: Final[tuple[int, int]] = (-90_000_000, 90_000_000)  # millionths of a degree
LONGITUDES: Final[tuple[int, int]] = (-180_000_000, 180_000_000)  # millionths of a degree
DEPTHS: Final[tuple[int, int]] = (-10_000, 1_000_000)  # meters
MAGNITUDES: Final[tuple[int, int]] = (-300, 1_000)  # hundredths
MAX_ID_BYTES: Final[int] = 255


class Reason(StrEnum):
    """
    Why a record is refused, as it goes to `rejected_events`, in the order of the checks.
    """

    NO_VALUE = "no value"
    EMPTY = "empty message"
    MALFORMED = "malformed message"
    NO_KEY = "no key"
    OTHER_KEY = "key is not the event id"
    NO_RECORD_TIME = "no record time"
    RECORD_TIME = "record time out of range"
    UPDATED = "updated out of range"
    TIME = "time out of range"
    LATITUDE = "latitude out of range"
    LONGITUDE = "longitude out of range"
    NO_DEPTH = "no depth"
    DEPTH = "depth out of range"
    NO_MAGNITUDE = "no magnitude"
    MAGNITUDE = "magnitude out of range"
    EMPTY_ID = "empty event id"
    LONG_ID = "event id too long"
    CHARACTER_ZERO = "character zero in a text"


class UnknownVersion(Exception):
    """
    A message of a version that this program does not know. The next ones will be like it, so the
    consumer stops (docs/adr/0039-what-is-refused-and-what-stops.md).
    """


@dataclass(frozen=True)
class Record:
    """
    What the consumer uses of a record of Kafka. A null key or value is None, and not empty bytes.
    """

    offset: int
    time: int | None  # ms since 1970, in UTC
    key: bytes | None
    value: bytes | None


def is_outside(number: int | None, limits: tuple[int, int]) -> bool:
    """
    Tell whether a number is beyond its limits, which are accepted themselves.

    Args:
        number (int | None): The number. A missing one is not outside: it has a reason of its own.
        limits (tuple[int, int]): The smallest and the largest.

    Returns:
        bool: True when it is.
    """
    return number is not None and not limits[0] <= number <= limits[1]


def has_character_zero(event: Event) -> bool:
    """
    Tell whether any text has the character zero, which PostgreSQL does not accept.

    Args:
        event (Event): The event.

    Returns:
        bool: True when one has.
    """
    texts: tuple[str | None, ...] = (
        event.event_id,
        *event.other_ids,
        event.place,
        event.magnitude_type,
        event.event_type,
        event.status,
        event.network,
    )

    return any("\0" in text for text in texts if text is not None)


def first_defect(record: Record, event: Event) -> Reason | None:
    """
    Look for the first defect of a record whose message could be read.

    Args:
        record (Record): The record.
        event (Event): Its message.

    Returns:
        Reason | None: The reason to refuse it, or None if it is good.
    """
    event_id: bytes = event.event_id.encode()
    checks: tuple[tuple[bool, Reason], ...] = (
        (record.key is None, Reason.NO_KEY),
        (record.key != event_id, Reason.OTHER_KEY),
        (record.time is None, Reason.NO_RECORD_TIME),
        (is_outside(record.time, TIMES), Reason.RECORD_TIME),
        (is_outside(event.updated, TIMES), Reason.UPDATED),
        (is_outside(event.time, TIMES), Reason.TIME),
        (is_outside(event.latitude, LATITUDES), Reason.LATITUDE),
        (is_outside(event.longitude, LONGITUDES), Reason.LONGITUDE),
        (event.depth is None, Reason.NO_DEPTH),
        (is_outside(event.depth, DEPTHS), Reason.DEPTH),
        (event.magnitude is None, Reason.NO_MAGNITUDE),
        (is_outside(event.magnitude, MAGNITUDES), Reason.MAGNITUDE),
        (not event_id, Reason.EMPTY_ID),
        (len(event_id) > MAX_ID_BYTES, Reason.LONG_ID),
        (has_character_zero(event), Reason.CHARACTER_ZERO),
    )

    return next((reason for is_wrong, reason in checks if is_wrong), None)


def check(record: Record) -> Event | Reason:
    """
    Read and check a record.

    Args:
        record (Record): The record.

    Returns:
        Event | Reason: The event, inside every limit, or the first reason to refuse the record.

    Raises:
        UnknownVersion: If the consumer has to stop here, whatever else is wrong.
    """
    if record.value is None:
        return Reason.NO_VALUE

    if not record.value:
        return Reason.EMPTY

    if (version := record.value[0]) != VERSION:
        raise UnknownVersion(f"offset {record.offset}: version {version} is unknown")

    try:
        event: Event = decode(record.value)
    except MessageError:
        return Reason.MALFORMED

    return first_defect(record, event) or event
