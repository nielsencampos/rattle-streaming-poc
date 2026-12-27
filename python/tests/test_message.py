"""
Tests of the message, on the examples that the Rattle code uses too.
"""

import json
import re
from dataclasses import asdict, replace
from decimal import Decimal
from typing import Any

import pytest

from doc_files import ENGLISH, ROOT, TRANSLATIONS, translate
from tremor_producer.feed import Feature, to_event
from tremor_producer.message import Event, MessageError, decode, encode

EXAMPLES: dict[str, list[dict[str, Any]]] = json.loads(
    (ROOT / "testdata" / "message-v1.json").read_text(encoding="utf-8"), parse_float=Decimal
)
VALID = pytest.mark.parametrize("example", EXAMPLES["valid"], ids=lambda one: one["name"])
INVALID = pytest.mark.parametrize("example", EXAMPLES["invalid"], ids=lambda one: one["name"])
EVENT = decode(bytes.fromhex(EXAMPLES["valid"][0]["hex"]))


@VALID
def test_from_the_feed_to_bytes(example: dict[str, Any]) -> None:
    """
    An event of the feed gives exactly the fields and the bytes of the example.

    Args:
        example (dict[str, Any]): An event of the feed, with its fields and its bytes.
    """
    event = to_event(Feature.model_validate(example["feature"]))

    assert asdict(event) == example["fields"] | {"other_ids": tuple(example["fields"]["other_ids"])}
    assert encode(event).hex() == example["hex"]
    assert decode(bytes.fromhex(example["hex"])) == event


@INVALID
def test_bytes_that_are_not_a_message(example: dict[str, Any]) -> None:
    """
    The decoder refuses them, and with its own error.

    Args:
        example (dict[str, Any]): The wrong bytes.
    """
    with pytest.raises(MessageError):
        decode(bytes.fromhex(example["hex"]))


@VALID
def test_no_part_of_a_message_is_a_message(example: dict[str, Any]) -> None:
    """
    A message cut at any point is refused.

    Args:
        example (dict[str, Any]): A good message, to be cut.
    """
    data = bytes.fromhex(example["hex"])

    for size in range(len(data)):
        with pytest.raises(MessageError):
            decode(data[:size])


@pytest.mark.parametrize(
    "event",
    [
        replace(EVENT, magnitude=2**15),
        replace(EVENT, depth=-(2**31) - 1),
        replace(EVENT, latitude=2**31),
        replace(EVENT, updated=2**63),
        replace(EVENT, place="é" * 2**14),
        replace(EVENT, place="\ud800"),
    ],
)
def test_events_that_do_not_fit(event: Event) -> None:
    """
    What does not fit a field is refused, and never cut.

    Args:
        event (Event): An event with one field that is too large, or that has no UTF-8.
    """
    with pytest.raises(MessageError):
        encode(event)


def test_the_longest_string_fits() -> None:
    """
    A string may have up to 32,767 bytes.
    """
    event = replace(EVENT, place="x" * (2**15 - 1))

    assert decode(encode(event)) == event


@pytest.mark.parametrize("language", (ENGLISH, *TRANSLATIONS))
def test_example_of_the_page(language: str) -> None:
    """
    The bytes that docs/message-format.md explains, one field per row, are the ones of an example.

    Args:
        language (str): The language of the page.
    """
    page = translate(ROOT / "docs" / "message-format.md", language).read_text(encoding="utf-8")
    rows = re.findall(r"^\| `([0-9a-f ]+)` \|", page, re.MULTILINE)
    example = next(one for one in EXAMPLES["valid"] if one["name"] == "negative magnitude")

    assert "".join(rows).replace(" ", "") == example["hex"]
