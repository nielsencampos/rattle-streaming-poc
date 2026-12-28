"""
Checks the values that the assistant sends, and turns them into one of the questions that are
written in `contract/`. Nothing else ever goes to PostgreSQL.

The files of `contract/` are the ones of `testdata/mcp-v1/`, and a test compares them.
"""

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

CONTRACT: Final[Path] = Path(__file__).parent / "contract"
ANNOUNCED: Final[dict[str, Any]] = json.loads((CONTRACT / "tools.json").read_bytes())
TOOLS: Final[dict[str, dict[str, Any]]] = {one["name"]: one for one in ANNOUNCED["tools"]}
QUERIES: Final[dict[str, bytes]] = {
    path.stem: path.read_bytes() for path in (CONTRACT / "queries").glob("*.sql")
}
LONGEST_BY_DAY: Final[timedelta] = timedelta(days=366)

type Value = str | int | None


class Refused(Exception):
    """
    A value is wrong. Its text is the sentence for the assistant, and never has the value.
    """


@dataclass(frozen=True)
class Question:
    """
    One of the queries of `contract/`, and its values, from $1 on.
    """

    query: str
    values: list[Value]


def moment(value: object) -> str | None:
    """
    Read a time in UTC, which may be only a day.

    Args:
        value (object): What came.

    Returns:
        str | None: The time, with its hour, or None if it is not one.
    """
    if not isinstance(value, str):
        return None

    text: str = f"{value}T00:00:00Z" if len(value) == len("2026-12-28") else value

    # strptime also takes numbers with one digit, and digits that are not ASCII.
    if not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", text):
        return None

    try:
        datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return None

    return text


def number(lowest: int, highest: int, places: int) -> Callable[[object], str | None]:
    """
    Make the reader of a text with a decimal number.

    Args:
        lowest (int): The smallest one that is good.
        highest (int): The largest one that is good.
        places (int): How many decimal places it may have.

    Returns:
        Callable[[object], str | None]: Gives the text back, or None if it is not good.
    """
    rule: str = rf"-?(0|[1-9][0-9]{{0,2}})(\.[0-9]{{1,{places}}})?"

    def read(value: object) -> str | None:
        """
        Read one.

        Args:
            value (object): What came.

        Returns:
            str | None: The same text, or None if it is not good.
        """
        good: bool = (
            isinstance(value, str)
            and re.fullmatch(rule, value) is not None
            and lowest <= Decimal(value) <= highest
        )

        return str(value) if good else None

    return read


def whole(highest: int) -> Callable[[object], int | None]:
    """
    Make the reader of a JSON number written only with digits, from 1 on.

    Args:
        highest (int): The largest one that is good.

    Returns:
        Callable[[object], int | None]: Gives the number back, or None if it is not good.
    """
    # `type`, since True is an int too. 20.0 and 2e1 come as float.
    return lambda value: value if type(value) is int and 1 <= value <= highest else None


def identifier(value: object) -> str | None:
    """
    Read the ID of an event.

    Args:
        value (object): What came.

    Returns:
        str | None: The ID, or None if it is not one.
    """
    if isinstance(value, str) and 1 <= len(value.encode()) <= 255 and "\0" not in value:
        return value

    return None


A_TIME: Final[str] = "a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z"
LATITUDE: Final[str] = (
    'a text with a number from -90 to 90, with at most 6 decimal places, such as "-23.5"'
)
LONGITUDE: Final[str] = (
    'a text with a number from -180 to 180, with at most 6 decimal places, such as "-122.5"'
)
MAGNITUDE: Final[str] = (
    'a text with a number from -3 to 10, with at most 2 decimal places, such as "4.5"'
)

# How each argument is read, and what it must be.
RULES: Final[dict[str, tuple[Callable[[object], Value], str]]] = {
    "start": (moment, A_TIME),
    "end": (moment, A_TIME),
    "min_latitude": (number(-90, 90, 6), LATITUDE),
    "max_latitude": (number(-90, 90, 6), LATITUDE),
    "min_longitude": (number(-180, 180, 6), LONGITUDE),
    "max_longitude": (number(-180, 180, 6), LONGITUDE),
    "min_magnitude": (number(-3, 10, 2), MAGNITUDE),
    "max_magnitude": (number(-3, 10, 2), MAGNITUDE),
    "days": (whole(150_000), "a whole number from 1 to 150000"),
    "event_id": (identifier, "a text from 1 to 255 bytes, with no character zero"),
    "by": (lambda value: str(value) if value in ("day", "magnitude") else None, "day or magnitude"),
    "limit": (whole(100), "a whole number from 1 to 100"),
}


def read_values(tool: str, arguments: Mapping[str, object]) -> dict[str, Value]:
    """
    Check the names, and then each value by itself, in the order of `tools.json`.

    Args:
        tool (str): The name of a tool that exists.
        arguments (Mapping[str, object]): What the assistant sent.

    Returns:
        dict[str, Value]: Every argument of the tool, with its default, or None if it has none.

    Raises:
        Refused: At the first thing that is wrong.
    """
    schema: dict[str, Any] = TOOLS[tool]["inputSchema"]
    names: list[str] = list(schema["properties"])

    if not arguments.keys() <= set(names):
        allowed: str = f"only {' and '.join(filter(None, (', '.join(names[:-1]), *names[-1:])))}"

        raise Refused(f"unknown argument: {tool} takes {allowed if names else 'none'}")

    values: dict[str, Value] = {}

    for name in names:
        read, rule = RULES[name]

        if (came := arguments.get(name)) is None:
            if name in schema.get("required", ()):
                raise Refused(f"{name} is missing")

            values[name] = schema["properties"][name].get("default")
        elif (value := read(came)) is None:
            raise Refused(f"{name} must be {rule}")
        else:
            values[name] = value

    return values


def check_period(values: Mapping[str, Value]) -> None:
    """
    Check the two ends of a period, if the tool has one.

    Args:
        values (Mapping[str, Value]): Its values, each one good by itself.

    Raises:
        Refused: If they do not agree.
    """
    by_day: bool = values.get("by") == "day"
    start, end = values.get("start"), values.get("end")

    if start is None or end is None:
        if by_day:
            raise Refused("start and end are needed to count by day")

        return

    period: timedelta = datetime.fromisoformat(str(end)) - datetime.fromisoformat(str(start))

    if period <= timedelta(0):
        raise Refused("start must be before end")

    if by_day and period > LONGEST_BY_DAY:
        raise Refused("start and end must have at most 366 days between them to count by day")


def check_ranges(values: Mapping[str, Value]) -> None:
    """
    Check the sides of the box and the magnitudes, if the tool has them.

    Args:
        values (Mapping[str, Value]): Its values, each one good by itself.

    Raises:
        Refused: If two of them are the other way round.
    """
    for name in ("latitude", "longitude", "magnitude"):
        low, high = values.get(f"min_{name}"), values.get(f"max_{name}")

        if low is not None and high is not None and Decimal(low) > Decimal(high):
            hint: str = ": for a box that crosses 180 degrees, search twice"

            raise Refused(
                f"min_{name} must not be above max_{name}{hint if name == 'longitude' else ''}"
            )


def ask(tool: str, arguments: Mapping[str, object]) -> Question:
    """
    Turn what the assistant sent into a question.

    Args:
        tool (str): The name of a tool that exists.
        arguments (Mapping[str, object]): Its arguments, as they came.

    Returns:
        Question: The query of the tool, with good values.

    Raises:
        Refused: If something is wrong.
    """
    values: dict[str, Value] = read_values(tool, arguments)
    check_period(values)
    check_ranges(values)

    if tool == "earthquake_counts":
        return Question(f"{tool}_by_{values['by']}", [values["start"], values["end"]])

    # The values of the others are in the order of `tools.json`.
    return Question(tool, list(values.values()))
