"""
Does what `rattle/consumer/keeper` does, in Python: saves the parts that come in its input. The
tests of `check_sql.py` run it in the place of the real one, which needs the compiler of Rattle.

Its SQL is the one of `rattle/consumer/src/statements.rt`, read from there. So the CI, which has no
compiler, runs that SQL in a real PostgreSQL too. The tests break this file, or the SQL.
"""

import io
import json
import os
import re
import struct
import sys
from datetime import UTC, datetime, timedelta
from typing import Any, BinaryIO, LiteralString, cast

import psycopg

from doc_files import ROOT
from tremor_producer.message import decode

type Command = tuple[str, list[Any], int | None]
SOURCE = (ROOT / "rattle" / "consumer" / "src" / "statements.rt").read_text(encoding="utf-8")
CONSTANT = r'^const (\w+)_SQL: &\[u8\] = b"((?:[^"\\]|\\.|\\\n)*)";'
SQL = {
    name.lower(): sql.replace("\\\n", "").replace('\\"', '"')
    for name, sql in re.findall(CONSTANT, SOURCE, re.MULTILINE)
}
RECORDS = json.loads((ROOT / "testdata" / "records-v1.json").read_text(encoding="utf-8"))["records"]
REASONS = {(one["key"], one["value"], one["time"]): one["expected"] for one in RECORDS}


def instant(time_ms: int) -> datetime:
    """
    Read a time in ms since 1970.
    """
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=time_ms)


def number(part: BinaryIO) -> int | None:
    """
    Read a number that may be missing.
    """
    there, value = struct.unpack(">Bq", part.read(9))
    return value if there else None


def text(part: BinaryIO) -> bytes | None:
    """
    Read bytes that may be missing.
    """
    size = struct.unpack(">i", part.read(4))[0]
    return None if size < 0 else part.read(size)


def expected(time_ms: int | None, key: bytes | None, value: bytes | None) -> str:
    """
    Say what the validator does with a record: the examples say it, and the others are good.
    """
    if value is None:
        return "no value"
    return str(REASONS.get((None if key is None else key.hex(), value.hex(), time_ms), "saved"))


def of_the_event(time_ms: int, value: bytes) -> list[Command]:
    """
    Make the commands of an event.
    """
    event = decode(value)
    updated = instant(event.updated)
    row = [event.event_id, instant(event.time), updated, event.latitude, event.longitude]
    row += [event.depth, event.magnitude, event.magnitude_type, event.event_type]
    row += [event.status, event.network, event.place]
    version = [event.event_id, updated, event.magnitude, event.status, instant(time_ms)]
    ids = [event.event_id, *event.other_ids]
    return [("earthquake", row, None), ("revision", version, None), ("ids", [ids], None)]


def commands(part: BinaryIO, size: int) -> tuple[list[Command], int | None]:
    """
    Read a part, and make all its commands, up to a version that nobody knows.
    """
    here = [os.environ["TREMOR_TOPIC"], 0]
    before, made, last, version = number(part), [], None, None
    while part.tell() < size:
        offset = struct.unpack(">q", part.read(8))[0]
        time_ms, key, value = number(part), text(part), text(part)
        answer = expected(time_ms, key, value)
        if value and value[0] == 2:
            version = value[0]
            break
        if answer == "saved":
            made += of_the_event(time_ms or 0, value or b"")
        else:
            made.append(("refused", [*here, offset, answer, value or b""], 1))
        last = [*here, offset + 1, offset, time_ms, key]
    if last is not None:
        first = before is None
        name = "first_offset" if first else "next_offset"
        made.append((name, last if first else [*last, before], 1))
    return made, version


def save(database: psycopg.Connection, made: list[Command]) -> str:
    """
    Run the commands in one transaction, and undo it if one changes another number of rows.
    """
    with database.transaction() as whole:
        for place, (name, values, rows) in enumerate(made):
            run = psycopg.RawCursor(database).execute(cast(LiteralString, SQL[name]), values)
            if rows is not None and run.rowcount != rows:
                said = f"not saved: command {place} changed {run.rowcount} rows"
                raise psycopg.Rollback(whole)
        said = "saved"
    return said


def main() -> None:
    """
    Save each part that comes, until the input ends.
    """
    with psycopg.connect(
        host="127.0.0.1",
        port=sys.argv[1],
        dbname="tremor",
        user="tremor_consumer",
        password=os.environ["POSTGRES_CONSUMER_PASSWORD"],
        application_name="keeper",
        options="-c enable_seqscan=off",
        autocommit=True,
    ) as database:
        while size := sys.stdin.buffer.read(4):
            body = sys.stdin.buffer.read(struct.unpack(">I", size)[0])
            made, version = commands(io.BytesIO(body), len(body))
            try:
                said = save(database, made)
            except psycopg.Error as error:
                said = f"not saved: ERROR {error.sqlstate}"
            print(said if version is None else f"{said}; version {version}", flush=True)


if __name__ == "__main__":
    main()
