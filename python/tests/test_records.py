"""
Tests of testdata/records-v1.json, the topic that the three consumers read, against the texts.
"""

import json
import re
from typing import Any

import pytest

from doc_files import ENGLISH, ROOT, TRANSLATIONS, translate

EXAMPLES: dict[str, Any] = json.loads(
    (ROOT / "testdata" / "records-v1.json").read_text(encoding="utf-8")
)
RECORDS: list[dict[str, Any]] = EXAMPLES["records"]
SETTINGS: list[dict[str, Any]] = json.loads(
    (ROOT / "testdata" / "settings-v1.json").read_text(encoding="utf-8")
)["cases"]


@pytest.mark.parametrize("language", (ENGLISH, *TRANSLATIONS))
def test_reasons_of_the_page(language: str) -> None:
    """
    The list of docs/message-format.md has the reasons of the records, in the order of the first
    record of each one.

    Args:
        language (str): The language of the page.
    """
    page = translate(ROOT / "docs" / "message-format.md", language).read_text(encoding="utf-8")
    reasons = [one["expected"] for one in RECORDS]
    others = {"saved", "stop", "not read"}

    assert re.findall(r"^\| \d+ \| `([a-z ]+)` \| [^`]", page, re.MULTILINE) == [
        reason for reason in dict.fromkeys(reasons) if reason not in others
    ]


def test_the_tables_come_from_the_records() -> None:
    """
    Each record before the stop is refused or gives a revision, and the offset is that of the stop.
    """
    stop = next(one["offset"] for one in RECORDS if one["expected"] == "stop")
    read, tables = RECORDS[:stop], EXAMPLES["tables"]
    last = read[-1]

    assert [one["offset"] for one in RECORDS] == list(range(len(RECORDS)))
    assert tables["rejected_events"] == [
        {
            "record_offset": one["offset"],
            "reason": one["expected"],
            "payload": one["value"] or "",
        }
        for one in read
        if one["expected"] != "saved"
    ]
    assert {one["published_at"] for one in tables["earthquake_revisions"]} <= {
        one["time"] for one in read if one["expected"] == "saved"
    }
    assert tables["consumer_offsets"] == [
        {
            "next_offset": stop,
            "last_record_offset": last["offset"],
            "last_record_time_ms": last["time"],
            "last_record_key": last["key"],
        }
    ]
