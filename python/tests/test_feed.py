"""
Tests of the reading of the feed, on six real events of the USGS.
"""

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from tremor_producer.feed import parse
from tremor_producer.message import decode

FEED = Path(__file__).parent / "fixtures" / "feed.geojson"


def feed_with(change: dict[str, Any]) -> bytes:
    """
    Take the real feed and change some fields of its second event.

    Args:
        change (dict[str, Any]): The new values. A field that has fields inside keeps the ones that
            are not here.

    Returns:
        bytes: The feed, as JSON.
    """
    feed = json.loads(FEED.read_bytes())
    event = feed["features"][1]

    for name, value in change.items():
        event[name] = event[name] | value if isinstance(value, dict) else value

    return json.dumps(feed).encode()


def test_real_events() -> None:
    """
    Every event of the feed becomes a message, with its id and its `updated` outside too.
    """
    records, malformed = parse(FEED.read_bytes())
    events = [decode(record.value) for record in records]

    assert malformed == 0
    assert [(one.event_id, one.updated) for one in records] == [
        (one.event_id, one.updated) for one in events
    ]
    assert [one.magnitude for one in events] == [None, 340, -99, 47, 251, 540]


@pytest.mark.parametrize(
    "change",
    [
        {"id": ""},
        {"id": None},
        {"geometry": None},
        {"geometry": {"coordinates": [1, 2]}},
        {"geometry": {"coordinates": [None, 2, 3]}},
        {"geometry": {"coordinates": [1e40, 2, 3]}},
        {"geometry": {"coordinates": [99999, 2, 3]}},
        {"properties": {"updated": None}},
        {"properties": {"time": 1.5}},
        {"properties": {"time": "2026-12-23"}},
        {"properties": {"mag": "strong"}},
        {"properties": {"mag": float("nan")}},
        {"properties": {"mag": float("inf")}},
        {"properties": {"mag": 400}},
        {"properties": {"status": None}},
        {"properties": {"place": "x" * 40000}},
        {"properties": {"place": "\ud800"}},
        {"properties": {"ids": ",".join(f"us{number:07}" for number in range(90_000))}},
    ],
)
def test_a_malformed_event_does_not_stop_the_others(
    change: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    """
    It is logged and counted, and the other five go on.

    Args:
        change (dict[str, Any]): What makes the second event malformed.
        caplog (pytest.LogCaptureFixture): Has the log.
    """
    records, malformed = parse(feed_with(change))

    assert (len(records), malformed) == (5, 1)
    assert "malformed event 1, id " in caplog.text
    assert "\n" not in caplog.text.strip()


@pytest.mark.parametrize("number", ["1e9999999999999999999", "9" * 5000])
@pytest.mark.parametrize("field", ["mag", "time"])
def test_a_number_that_python_cannot_read(field: str, number: str) -> None:
    """
    It costs only its own event too, and not the whole feed.

    Args:
        field (str): The property that has it.
        number (str): The number, which `json.dumps` cannot write.
    """
    text = feed_with({"properties": {field: "here"}}).replace(b'"here"', number.encode())
    records, malformed = parse(text)

    assert (len(records), malformed) == (5, 1)


def test_an_event_that_is_not_an_object(caplog: pytest.LogCaptureFixture) -> None:
    """
    Even something that is not an event is only one malformed event.

    Args:
        caplog (pytest.LogCaptureFixture): Has the log.
    """
    caplog.set_level(logging.WARNING)

    assert parse(b'{"type": "FeatureCollection", "features": [null, 1, "x", []]}') == ([], 4)
    assert len(caplog.records) == 4


def test_numbers_are_never_floats() -> None:
    """
    As a float, this magnitude would be 2.355, which rounds to 236.
    """
    text = FEED.read_bytes().replace(b'"mag":3.4,', b'"mag":2.35499999999999999999,')
    records, _ = parse(text)

    assert decode(records[1].value).magnitude == 235


@pytest.mark.parametrize("change", [{"mag": 99}, {"mag": -99}])
def test_physical_limits_are_not_checked_here(change: dict[str, Any]) -> None:
    """
    An impossible magnitude goes on to Kafka: the consumers are the ones that refuse it.

    Args:
        change (dict[str, Any]): Properties that no earthquake has.
    """
    assert parse(feed_with({"properties": change}))[1] == 0


@pytest.mark.parametrize("text", [b"", b"<html>", b"[]", b'{"type": "Feature", "features": []}'])
def test_what_is_not_a_feed(text: bytes) -> None:
    """
    A whole text that is not a feed is an error, and not a feed with nothing in it.

    Args:
        text (bytes): What came in the place of a feed.
    """
    with pytest.raises(ValueError):
        parse(text)
