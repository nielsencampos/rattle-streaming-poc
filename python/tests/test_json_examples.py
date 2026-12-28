"""
Test JSON Examples

The lines of `testdata/json-v1.json` are what the `json` of Python says too, but for the ones where
the file says that it accepts more. They were written by hand, so this looks for our mistakes in
them, and not in Python.
"""

import json
import re
from typing import Any

import pytest

from doc_files import ROOT

EXAMPLES: list[dict[str, Any]] = json.loads((ROOT / "testdata" / "json-v1.json").read_text())[
    "examples"
]


def read(line: bytes) -> Any:
    """
    Read a line with the `json` of Python, and write the value as the file does.

    Args:
        line (bytes): The line.

    Returns:
        Any: The value, with the numbers as they were written, and the names in their order, also
            one that comes twice.

    Raises:
        ValueError: If it is not UTF-8, or not JSON for Python.
    """
    return json.loads(
        line.decode(),
        parse_int=lambda digits: {"number": digits},
        parse_float=lambda digits: {"number": digits},
        object_pairs_hook=lambda pairs: {"object": [list(pair) for pair in pairs]},
    )


@pytest.mark.parametrize("one", EXAMPLES, ids=[one["name"] for one in EXAMPLES])
def test_python_says_the_same(one: dict[str, Any]) -> None:
    """
    A line that is JSON has the value of the file, and one that is not is refused.

    Args:
        one (dict[str, Any]): The example.
    """
    times = one.get("times", 1)
    line = bytes.fromhex(one["hex"]) if "hex" in one else one["line"].encode() * times
    if "value" in one:
        value = one["value"]
        assert read(line) == ({"number": value["number"] * times} if times > 1 else value)
    elif one.get("python") == "accepts":
        read(line)
    else:
        with pytest.raises(ValueError):
            read(line)


def test_where_python_accepts_more() -> None:
    """The differences are only numbers that are none, and halves of a pair."""
    lines = [one["line"] for one in EXAMPLES if one.get("python") == "accepts"]
    assert lines
    assert all(re.search(r"NaN|Infinity|\\u[dD][89a-fA-F]", line) for line in lines)
