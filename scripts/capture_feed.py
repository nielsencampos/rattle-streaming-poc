"""Keeps the messages of a week of the USGS in a file, so that all the consumers read the same ones.

The USGS changes its events, so another day gives other messages. `testdata/feed-week.json` is
from one reading, and is only made again on purpose: `compare_consumers.py` puts it in the topic.
"""

import argparse
import json
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from doc_files import ROOT
from tremor_producer.feed import parse
from tremor_producer.source import TIMEOUT_SECONDS, USGS

OUT = ROOT / "testdata"
ABOUT = (
    "Real earthquakes, for scripts/compare_consumers.py: the messages (docs/message-format.md) of"
    " one reading of a feed of the USGS, on the day in read_on, in hexadecimal and in its order."
    " The key of each one is its event_id. The time of its record is first_time, in ms since 1970,"
    " plus its place in the list, from 0. To read the feed again, which gives other messages, in"
    " python/: uv run python ../scripts/capture_feed.py"
)


def capture(source: str, out: Path) -> tuple[int, int]:
    """
    Reads the feed and writes the file.

    Args:
        source (str): The address of the feed.
        out (Path): The folder where `feed-week.json` goes.

    Returns:
        tuple[int, int]: How many messages there are, and how many events were bad.

    Raises:
        ValueError: As in `parse`.
    """
    with urllib.request.urlopen(source, timeout=TIMEOUT_SECONDS) as response:
        records, malformed = parse(response.read())
    now = datetime.now(UTC)
    kept = {
        "about": ABOUT,
        "source": source,
        "read_on": now.date().isoformat(),
        "first_time": int(now.timestamp()) * 1000,
        "messages": [record.value.hex() for record in records],
    }
    (out / "feed-week.json").write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
    return len(records), malformed


def main(arguments: list[str] | None = None) -> int:
    """
    Writes the file, and says what is in it.

    Args:
        arguments (list[str] | None): The options; None reads the command line.

    Returns:
        int: Always 0. An error ends the script with a traceback.

    Raises:
        ValueError: As in `capture`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=f"{USGS}/all_week.geojson")
    parser.add_argument("--out", type=Path, default=OUT)
    options = parser.parse_args(arguments)
    messages, malformed = capture(options.source, options.out)
    print(f"{messages} messages, and {malformed} malformed events left out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
