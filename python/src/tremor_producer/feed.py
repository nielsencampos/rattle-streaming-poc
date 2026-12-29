"""
The feed of the USGS, from its text to messages.

https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php describes it. Numbers are read as
Decimal, never as float, so what is rounded is what the USGS wrote.
"""

import json
import logging
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, Field, ValidationError

from tremor_producer.message import Event, encode

log: Final[logging.Logger] = logging.getLogger(__name__)

Number = Annotated[Decimal, Field(allow_inf_nan=False)]
Milliseconds = Annotated[int, Field(strict=True)]


class Properties(BaseModel):
    """
    The properties of an event that the project uses. There are others, which are left out.
    """

    mag: Number | None
    place: str | None
    time: Milliseconds
    updated: Milliseconds
    status: str
    net: str
    ids: str
    mag_type: str | None = Field(alias="magType")
    type: str


class Geometry(BaseModel):
    """
    Where it happened: longitude, latitude and depth, in this order.
    """

    coordinates: tuple[Number, Number, Number | None]


class Feature(BaseModel):
    """
    One event of the feed.
    """

    id: str = Field(min_length=1)
    properties: Properties
    geometry: Geometry


class Feed(BaseModel):
    """
    A whole feed. Each event is checked later, by itself, so a bad one does not stop the others.
    """

    type: Literal["FeatureCollection"]
    features: list[Any]


@dataclass(frozen=True)
class Record:
    """
    What goes to Kafka, and what tells one version of an event from another.
    """

    event_id: str
    updated: int
    value: bytes


def scale(value: Decimal, places: int) -> int:
    """
    Round a number to some decimal places, a tie going to the even digit, and drop the point.

    Args:
        value (Decimal): The number, such as 5.125.
        places (int): How many decimal places to keep, such as 2.

    Returns:
        int: The integer, such as 512.

    Raises:
        decimal.InvalidOperation: If the number is too large.
    """
    return int(value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_EVEN).scaleb(places))


def to_event(feature: Feature) -> Event:
    """
    Turn an event of the feed into the event of the message.

    Args:
        feature (Feature): The event of the feed.

    Returns:
        Event: The same event, in the units of the message.

    Raises:
        decimal.InvalidOperation: If a number is too large.
    """
    properties: Properties = feature.properties
    longitude, latitude, depth = feature.geometry.coordinates
    # Written as ",one,two,", with the preferred id among them.
    ids: dict[str, None] = dict.fromkeys(properties.ids.split(","))

    return Event(
        updated=properties.updated,
        time=properties.time,
        latitude=scale(latitude, 6),
        longitude=scale(longitude, 6),
        depth=None if depth is None else scale(depth, 3),
        magnitude=None if properties.mag is None else scale(properties.mag, 2),
        event_id=feature.id,
        other_ids=tuple(one for one in ids if one not in ("", feature.id)),
        place=properties.place,
        magnitude_type=properties.mag_type,
        event_type=properties.type,
        status=properties.status,
        network=properties.net,
    )


def explain(error: Exception) -> str:
    """
    Say in one line what is wrong with an event, or with a feed. What does not fit is not shown.

    Args:
        error (Exception): What was raised.

    Returns:
        str: The fields and their problems.
    """
    if not isinstance(error, ValidationError):
        return f"{type(error).__name__}: {error}"

    problems = error.errors(include_url=False, include_input=False, include_context=False)

    # Without a field, it is the whole that is wrong.
    parts = ((".".join(map(str, one["loc"])), one["msg"]) for one in problems)

    return "; ".join(": ".join(filter(None, part)) for part in parts)


def read_decimal(text: str) -> Decimal:
    """
    Read a number with a fraction or an exponent.

    Args:
        text (str): The number, as JSON writes it.

    Returns:
        Decimal: The number, or NaN if its exponent is beyond what Decimal has. Then only the event
            that has it is refused, and not the whole feed.
    """
    try:
        return Decimal(text)
    except InvalidOperation:
        return Decimal("NaN")


def read_integer(text: str) -> int | Decimal:
    """
    Read a number with no fraction and no exponent.

    Args:
        text (str): The number, as JSON writes it.

    Returns:
        int | Decimal: The number, or NaN if it has more digits than Python reads, for the same
            reason.
    """
    try:
        return int(text)
    except ValueError:
        return Decimal("NaN")


def parse(text: bytes) -> tuple[list[Record], int]:
    """
    Read a feed. A malformed event is logged, counted and left out.

    Args:
        text (bytes): The GeoJSON.

    Returns:
        tuple[list[Record], int]: The messages, and how many events were malformed.

    Raises:
        ValueError: If the whole text is not a feed.
    """
    feed: Feed = Feed.model_validate(
        json.loads(text, parse_float=read_decimal, parse_int=read_integer)
    )
    records: list[Record] = []

    for index, item in enumerate(feed.features):
        try:
            event: Event = to_event(Feature.model_validate(item))
            records.append(Record(event.event_id, event.updated, encode(event)))
        except (ValueError, ArithmeticError) as error:
            name: Any = item.get("id") if isinstance(item, dict) else None
            log.warning("malformed event %d, id %.50r: %s", index, name, explain(error))

    return records, len(feed.features) - len(records)
