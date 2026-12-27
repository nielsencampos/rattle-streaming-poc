"""
Tests of the checks of a record, on the examples that the three consumers use.
"""

from typing import Any

import pytest

from test_records import EXAMPLES, RECORDS
from tremor_consumer.validate import Reason, Record, UnknownVersion, check
from tremor_producer.message import Event

STOPS = [one for one in RECORDS if one["expected"] == "stop"] + EXAMPLES["stops"]


def to_record(example: dict[str, Any]) -> Record:
    """
    Turn an example into the record that Kafka would give.

    Args:
        example (dict[str, Any]): One of the examples, with its key and its value in hexadecimal.

    Returns:
        Record: The same record. Without an offset in the example, it is 0.
    """
    key, value = (
        None if example[name] is None else bytes.fromhex(example[name]) for name in ("key", "value")
    )

    return Record(example.get("offset", 0), example["time"], key, value)


@pytest.mark.parametrize(
    "example",
    [one for one in RECORDS if one["expected"] != "stop"],
    ids=lambda one: f"{one['offset']}: {one['name']}",
)
def test_each_record(example: dict[str, Any]) -> None:
    """
    A good record gives its event, and any other one gives the first reason of the list.

    Args:
        example (dict[str, Any]): A record, and what is expected of it.
    """
    found = check(to_record(example))

    if example["expected"] in ("saved", "not read"):
        assert isinstance(found, Event)
    else:
        assert found is Reason(example["expected"])


@pytest.mark.parametrize("example", STOPS, ids=lambda one: one["name"])
def test_an_unknown_version_stops(example: dict[str, Any]) -> None:
    """
    It is not a reason to refuse, not even with no key and no time.

    Args:
        example (dict[str, Any]): A record of another version.
    """
    with pytest.raises(UnknownVersion):
        check(to_record(example))


def test_every_reason_has_an_example() -> None:
    """
    The reasons here are those of the examples, in the same order. Another test compares the
    examples with docs/message-format.md.
    """
    expected = dict.fromkeys(one["expected"] for one in RECORDS)

    assert list(Reason) == [reason for reason in expected if reason in set(Reason)]
    assert len(expected) == len(Reason) + 3  # and saved, stop and not read
