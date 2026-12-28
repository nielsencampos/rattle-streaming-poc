"""Downloads the whole historical catalog of the USGS, once, to a file: the load of the rehearsal of
Phase 7 and of Phase 7 itself.

The USGS changes its events, so another download gives other bytes. The file stays out of Git, and
the repository has its SHA-256. It has one answer of the USGS on each line, in the order of time,
with nothing changed but the line breaks between the events. All of it is compressed with gzip.

An answer has at most 20,000 events. A period with more is refused by the USGS, and is asked again
in two halves. Each answer says how many events it has, and that is compared with what came. What
is downloaded stays if the script stops: the same command goes on from there. In `python/`:

    uv run python ../scripts/capture_catalog.py --until 2026-12-28
"""

import argparse
import gzip
import hashlib
import http.client
import json
import sys
import time
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError

from doc_files import ROOT

SOURCE = "https://earthquake.usgs.gov/fdsnws/event/1/query"
OUT = ROOT / ".cache" / "catalog"
# The oldest event of the catalog is of 1568. Without a start, the USGS gives only the last 30 days.
FIRST_YEAR = 1000
# Before this year, all the events fit in one answer.
MODERN_YEAR = 1900
TOO_MANY = b"exceeds search limit"
TIMEOUT_S = 120
# How long to wait after each error in a row. After the last one, the script stops.
WAITS_S = (5, 15, 60, 300)
# The times of the USGS have milliseconds, and it counts both ends of a period.
STEP = timedelta(milliseconds=1)

Period = tuple[datetime, datetime]


def years(until: datetime) -> list[Period]:
    """
    Splits the catalog in periods: everything before 1900, and then each year.

    Args:
        until (datetime): Where the catalog ends. This moment is already out.

    Returns:
        list[Period]: The periods, in order. Each one has its two ends, and none has a moment of
            another.
    """
    starts = [datetime(FIRST_YEAR, 1, 1, tzinfo=UTC)]
    starts += [datetime(year, 1, 1, tzinfo=UTC) for year in range(MODERN_YEAR, until.year + 1)]
    ends = [*starts[1:], until]
    return [(start, end - STEP) for start, end in zip(starts, ends, strict=True) if start < end]


def halves(period: Period) -> list[Period]:
    """
    Splits a period in two.

    Args:
        period (Period): The period.

    Returns:
        list[Period]: The two halves, in order.

    Raises:
        ValueError: If it is too short to split.
    """
    start, end = period
    middle = start + timedelta(milliseconds=(end - start) // STEP // 2)
    if middle == start:
        raise ValueError(f"too many events at {start.isoformat()}")
    return [(start, middle), (middle + STEP, end)]


def ask(source: str, period: Period) -> bytes | None:
    """
    Asks once for the events of a period.

    Args:
        source (str): The address of the service.
        period (Period): The period.

    Returns:
        bytes | None: The answer, or None if there are too many events for one.

    Raises:
        OSError: If there is no answer in time, or if it is another error.
        http.client.HTTPException: If the answer is cut short.
        ValueError: If it is not the number of events that the answer says.
    """
    start, end = (f"{one:%Y-%m-%dT%H:%M:%S}.{one.microsecond // 1000:03}" for one in period)
    address = f"{source}?format=geojson&orderby=time-asc&starttime={start}&endtime={end}"
    request = urllib.request.Request(address, headers={"Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            body: bytes = response.read()
            if response.headers["Content-Encoding"] == "gzip":
                body = gzip.decompress(body)
    except HTTPError as error:
        with error:
            if error.code == http.HTTPStatus.BAD_REQUEST and TOO_MANY in error.read():
                return None
            raise
    answer = json.loads(body)
    said, came = answer["metadata"]["count"], len(answer["features"])
    if said != came:
        raise ValueError(f"the USGS said {said} events from {start}, and {came} came")
    return body


def insist(source: str, period: Period) -> bytes | None:
    """
    Asks for the events of a period, again after an error, and each time after a longer wait.

    Args:
        source (str): The address of the service.
        period (Period): The period.

    Returns:
        bytes | None: As in `ask`.

    Raises:
        OSError: As in `ask`, after the last try.
        http.client.HTTPException: The same.
        ValueError: The same.
    """
    for wait in WAITS_S:
        try:
            return ask(source, period)
        except (OSError, http.client.HTTPException, ValueError) as error:
            print(f"trying again in {wait} s: {error}", file=sys.stderr)
            time.sleep(wait)
    return ask(source, period)


def download(source: str, until: datetime, parts: Path) -> Iterator[Path]:
    """
    Downloads what is not in the folder yet, one answer at a time.

    Args:
        source (str): The address of the service.
        until (datetime): Where the catalog ends.
        parts (Path): The folder of the answers, one file for each.

    Yields:
        Path: The file of the next answer, in the order of time.

    Raises:
        OSError: As in `insist`.
        http.client.HTTPException: As in `insist`.
        ValueError: As in `insist` and `halves`.
    """
    left = years(until)[::-1]
    while left:
        period = left.pop()
        part = parts / ("_".join(f"{one:%Y%m%dT%H%M%S%f}" for one in period) + ".gz")
        split = part.with_suffix(".split")  # an empty file, for a period with too many events
        if not part.exists():
            body = None if split.exists() else insist(source, period)
            if body is None:
                split.touch()
                left += halves(period)[::-1]
                continue
            # JSON has no line break inside a text, so this changes nothing of what it says.
            line = body.replace(b"\r", b" ").replace(b"\n", b" ") + b"\n"
            half = part.with_suffix(".half")
            half.write_bytes(gzip.compress(line, mtime=0))
            half.rename(part)
        yield part


def join(files: Iterator[Path], out: Path) -> tuple[int, int, str]:
    """
    Puts the answers together in one file. Several gzip files in a row are one gzip file.

    Args:
        files (Iterator[Path]): The answers, in order.
        out (Path): The file to write.

    Returns:
        tuple[int, int, str]: How many answers and events it has, and its SHA-256.

    Raises:
        OSError: If a file cannot be read or written, or as in `download`.
        http.client.HTTPException: As in `download`.
        ValueError: As in `download`.
    """
    answers = events = 0
    digest = hashlib.sha256()
    half = out.with_suffix(".half")
    with half.open("wb") as whole:
        for file in files:
            data = file.read_bytes()
            whole.write(data)
            digest.update(data)
            answers += 1
            events += json.loads(gzip.decompress(data))["metadata"]["count"]
            print(f"{file.name[:8]}: {events} events", flush=True)
    half.rename(out)
    return answers, events, digest.hexdigest()


def main(arguments: list[str] | None = None) -> int:
    """
    Downloads the catalog, and says what the repository has to keep about it.

    Args:
        arguments (list[str] | None): The options; None reads the command line.

    Returns:
        int: Always 0. An error ends the script with a traceback, and what came before it stays.

    Raises:
        OSError: As in `join`.
        http.client.HTTPException: As in `join`.
        ValueError: As in `join`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", type=datetime.fromisoformat, required=True, help="a day, in UTC")
    parser.add_argument("--source", default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUT)
    options = parser.parse_args(arguments)
    until = options.until.replace(tzinfo=UTC)
    parts = options.out / f"parts-{until:%Y-%m-%d}"
    parts.mkdir(parents=True, exist_ok=True)
    file = options.out / f"catalog-{until:%Y-%m-%d}.jsonl.gz"
    answers, events, digest = join(download(options.source, until, parts), file)
    print(f"{file}: {events} events in {answers} answers, {file.stat().st_size} bytes")
    print(f"SHA-256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
