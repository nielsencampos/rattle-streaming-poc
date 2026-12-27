"""
Does what `rattle/consumer/keeper` does, in Python: tries once each part that comes in its input.
The tests of `check_sql.py` and `check_try.py` run it in the place of the real one, which needs the
compiler of Rattle.

Its SQL is the one of `rattle/consumer/src/statements.rt`, read from there. So the CI, which has no
compiler, runs that SQL in a real PostgreSQL too. The tests break this file, or the SQL.
"""

import io
import json
import os
import re
import signal
import struct
import sys
from datetime import UTC, datetime, timedelta
from types import FrameType
from typing import Any, BinaryIO, LiteralString, cast

import psycopg

from doc_files import ROOT
from tremor_producer.message import decode

type Command = tuple[str, list[Any], int | None]
SOURCE = (ROOT / "rattle" / "consumer" / "src" / "statements.rt").read_text(encoding="utf-8")
CONSTANT = r'^const (\w+)_SQL: (?:&\[u8\] = |\[u8; \d+\] = \*)b"((?:[^"\\]|\\.|\\\n)*)";'
SQL = {
    name.lower(): sql.replace("\\\n", "").replace('\\"', '"')
    for name, sql in re.findall(CONSTANT, SOURCE, re.MULTILINE)
}
RECORDS = json.loads((ROOT / "testdata" / "records-v1.json").read_text(encoding="utf-8"))["records"]
REASONS = {(one["key"], one["value"], one["time"]): one["expected"] for one in RECORDS}


TRY_S = 8.0
PASSES = r"53...|40...|57P0[123]|55P03|57014|25P03"


class Ended(Exception):  # noqa: N818 (a signal is not an error)
    """
    What stopped a step: the time or a signal.
    """


def instant(time_ms: int) -> datetime:
    """
    Read a time in ms since 1970.

    Args:
        time_ms (int): The time.

    Returns:
        datetime: The same time, in UTC.
    """
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=time_ms)


def number(part: BinaryIO) -> int | None:
    """
    Read a number that may be missing.

    Args:
        part (BinaryIO): The part, at a byte that says whether the number is there.

    Returns:
        int | None: The number, or None. The 9 bytes are read in both cases.
    """
    there, value = struct.unpack(">Bq", part.read(9))
    return value if there else None


def text(part: BinaryIO) -> bytes | None:
    """
    Read bytes that may be missing.

    Args:
        part (BinaryIO): The part, at the size of the text.

    Returns:
        bytes | None: The bytes, or None if the size is negative.
    """
    size = struct.unpack(">i", part.read(4))[0]
    return None if size < 0 else part.read(size)


def expected(time_ms: int | None, key: bytes | None, value: bytes | None) -> str:
    """
    Say what the validator does with a record: the examples say it, and the others are good.

    Args:
        time_ms (int | None): The time of the record, or None.
        key (bytes | None): Its key, or None.
        value (bytes | None): Its value, or None.

    Returns:
        str: The reason to refuse it, `saved`, or what the examples expect of it.
    """
    if value is None:
        return "no value"
    return str(REASONS.get((None if key is None else key.hex(), value.hex(), time_ms), "saved"))


def of_the_event(time_ms: int, value: bytes) -> list[Command]:
    """
    Make the commands of an event.

    Args:
        time_ms (int): The time of the record.
        value (bytes): The message, which is good.

    Returns:
        list[Command]: The event, its version and the rule of the IDs, in this order.

    Raises:
        MessageError: If the message is not good.
    """
    event = decode(value)
    updated = instant(event.updated)
    row = [event.event_id, instant(event.time), updated, event.latitude, event.longitude]
    row += [event.depth, event.magnitude, event.magnitude_type, event.event_type]
    row += [event.status, event.network, event.place]
    version = [event.event_id, updated, event.magnitude, event.status, instant(time_ms)]
    ids = [event.event_id, *event.other_ids]
    return [("earthquake", row, None), ("revision", version, None), ("ids", [ids], None)]


def commands(part: BinaryIO, size: int) -> tuple[int | None, list[Command], list[int], int | None]:
    """
    Read a part.

    Args:
        part (BinaryIO): The bytes of the part.
        size (int): How many they are.

    Returns:
        tuple[int | None, list[Command], list[int], int | None]: The offset before it, all its
            commands, its offsets, and the version that ended it, or None.

    Raises:
        MessageError: If a message that has to be good is not.
    """
    here = [os.environ["TREMOR_TOPIC"], 0]
    before, made, offsets, last, version = number(part), [], [], None, None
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
        offsets.append(offset)
    if last is not None:
        first = before is None
        name = "first_offset" if first else "next_offset"
        made.append((name, last if first else [*last, before], 1))
    return before, made, offsets, version


def settle(before: int | None, offsets: list[int], there: bool, found: int | None) -> str:
    """
    Say how the offset that is there ends the try, or nothing if the part has to be saved.

    Args:
        before (int | None): The offset that the database should have, or None if nothing was saved.
        offsets (list[int]): The ones of the part.
        there (bool): Whether a refused record of this part was already there in the last try.
        found (int | None): The offset that the database has, or None.

    Returns:
        str: What the program says.
    """
    if found == before:
        return "another log" if there else ""
    if found == offsets[-1] + 1:
        return "saved"
    low = offsets[0] if before is None else before
    if found is None or not low <= found <= offsets[-1]:
        return f"moved: {'missing' if found is None else found}"
    return f"inside: {sum(offset < found for offset in offsets)} saved, next {found}"


def told(error: psycopg.Error) -> str:
    """
    Say an error of PostgreSQL, or that the connection broke.

    Args:
        error (psycopg.Error): What `psycopg` raised.

    Returns:
        str: The severity and the code, or what happened to the connection.
    """
    if error.sqlstate:
        return f"{getattr(error.diag, 'severity', None) or 'FATAL'} {error.sqlstate}"
    for words, said in (("password authentication", "FATAL 28P01"), ("refused", "lost 111")):
        if words in str(error):
            return said
    return "closed"


class Program:
    """
    The connection, if there is one, and what the last try left.
    """

    def __init__(self) -> None:
        """
        Listen to SIGTERM and to the clock.
        """
        self.database: psycopg.Connection | None = None
        self.there = self.asked = self.hears = False
        signal.signal(signal.SIGTERM, self.on_term)
        signal.signal(signal.SIGALRM, self.on_time)

    def on_term(self, _number: int, _frame: FrameType | None) -> None:
        """
        Remember the signal, and stop what may be stopped.

        Args:
            _number (int): Not used.
            _frame (FrameType | None): Not used.

        Raises:
            Ended: If the program is in something that may be stopped.
        """
        self.asked = True
        if self.hears:
            raise Ended("signal")

    def on_time(self, _number: int, _frame: FrameType | None) -> None:
        """
        Stop, since the time ended.

        Args:
            _number (int): Not used.
            _frame (FrameType | None): Not used.

        Raises:
            Ended: Always.
        """
        raise Ended("timed out")

    def close(self) -> None:
        """
        Close the connection, if there is one.
        """
        if self.database is not None:
            self.database.close()
        self.database = None

    def look(self) -> tuple[Any, ...] | None:
        """
        Open a connection and read the row of the offset. A signal stops this.

        Returns:
            tuple[Any, ...] | None: The two offsets, the time and the key, or None if there is no
                row.

        Raises:
            Ended: If a signal came, or if the time is over.
            ValueError: If the row is not one that this program writes.
            psycopg.Error: If PostgreSQL refused something, or the connection broke.
        """
        self.hears = True
        if self.asked:
            raise Ended("signal")
        self.database = psycopg.connect(
            host="127.0.0.1",
            port=sys.argv[1],
            dbname="tremor",
            user="tremor_consumer",
            password=os.environ["POSTGRES_CONSUMER_PASSWORD"],
            application_name="tremor_consumer",
            options="-c enable_seqscan=off",
            autocommit=True,
        )
        asked = psycopg.RawCursor(self.database)
        asked.execute(cast(LiteralString, SQL["place"]), [os.environ["TREMOR_TOPIC"], 0])
        # A number of 4 bytes is not the one of the table.
        sizes = [column.internal_size for column in asked.description or []][:2]
        row: tuple[Any, ...] | None = asked.fetchone()
        self.hears = False
        if row is not None and (sizes != [8, 8] or row[0] != row[1] + 1):
            raise ValueError("unexpected")
        return row

    def begin(self) -> str:
        """
        Start again with another connection, and say where the last part ended.

        Returns:
            str: What the program says.
        """
        self.close()
        self.there = False
        try:
            row = self.look()
        except (Ended, ValueError) as error:
            self.close()
            return f"not started: {error}"
        except psycopg.Error as error:
            self.close()
            return f"not started: {told(error)}"
        if row is None:
            return "started: nothing"
        time_ms = "missing" if row[2] is None else row[2]
        key = "missing" if row[3] is None else " ".join(["bytes", *map(str, row[3])])
        return f"started: next {row[0]}, last {row[1]}, time {time_ms}, key {key}"

    def run(self, made: list[Command]) -> str:
        """
        Run the commands up to COMMIT, unless one changes another number of rows.

        Args:
            made (list[Command]): The commands, in order. Each one says how many rows it changes, or
                None for any number.

        Returns:
            str: What went wrong, or nothing.

        Raises:
            psycopg.Error: If PostgreSQL refused a command, or the connection broke.
            Ended: If the time is over.
        """
        assert self.database is not None
        self.database.execute("BEGIN")
        for place, (name, values, rows) in enumerate(made):
            done = psycopg.RawCursor(self.database).execute(cast(LiteralString, SQL[name]), values)
            if rows is not None and done.rowcount != rows:
                self.there = name == "refused"
                return f"unsure: command {place} changed {done.rowcount} rows"
        return ""

    def save(self, made: list[Command]) -> str:
        """
        Save the part with the connection that is there. After any error there is none.

        Args:
            made (list[Command]): The commands of the part.

        Returns:
            str: What the program says: `unsure` if the COMMIT may have arrived.
        """
        assert self.database is not None
        unknown = False
        try:
            if said := self.run(made):
                self.close()
                return said
            unknown = True
            self.database.execute("COMMIT")
        except Ended as error:
            self.close()
            return f"{'unsure' if unknown else 'again'}: {error}"
        except psycopg.Error as error:
            self.close()
            if unknown:
                return f"unsure: {told(error)}"
            return f"{after(error)}: {told(error)}"
        return "saved"

    def keep(self, before: int | None, made: list[Command], offsets: list[int]) -> str:
        """
        Try the part once: without a connection, the offset is read first.

        Args:
            before (int | None): The offset that the database should have, or None if nothing was
                saved.
            made (list[Command]): The commands of the part.
            offsets (list[int]): Its offsets.

        Returns:
            str: What the program says.
        """
        signal.setitimer(signal.ITIMER_REAL, TRY_S)
        there, self.there = self.there, False
        try:
            if self.database is None:
                row = self.look()
                said = settle(before, offsets, there, None if row is None else row[0])
                if said:
                    if not said.startswith(("saved", "inside")):
                        self.close()
                    return said
            return self.save(made)
        except (Ended, ValueError, psycopg.Error) as error:
            self.close()
            self.there = there
            if isinstance(error, psycopg.Error):
                return f"{after(error)}: {told(error)}"
            return f"{'again' if isinstance(error, Ended) else 'stopped'}: {error}"
        finally:
            self.hears = False
            signal.setitimer(signal.ITIMER_REAL, 0)


def after(error: psycopg.Error) -> str:
    """
    Say what comes after an error: another try, or nothing.

    Args:
        error (psycopg.Error): What `psycopg` raised.

    Returns:
        str: `again` or `stopped`.
    """
    said = told(error)
    passes = said.startswith(("closed", "lost")) or re.fullmatch(PASSES, said.split()[-1])
    return "again" if passes else "stopped"


def main() -> None:
    """
    Do what each message says, until the input ends.
    """
    program = Program()
    while size := sys.stdin.buffer.read(4):
        body = sys.stdin.buffer.read(struct.unpack(">I", size)[0])
        if not body:
            print(program.begin(), flush=True)
            continue
        before, made, offsets, version = commands(io.BytesIO(body), len(body))
        said = program.keep(before, made, offsets) if offsets else "nothing"
        print(said if version is None else f"{said}; version {version}", flush=True)
    program.close()


if __name__ == "__main__":
    main()
