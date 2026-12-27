"""
Saves the records in PostgreSQL, in parts: each one is a transaction with its events, its refusals
and the offset after them.

Any failure closes the connection. The next try opens another one and reads the offset before
anything else, so it does not matter whether the last COMMIT was heard (ADR 42).
"""

import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from socket import SHUT_RDWR, socket
from threading import Timer
from typing import Final

import psycopg
from psycopg import Connection, Cursor

from tremor_consumer.statements import (
    FIRST_PLACE,
    LINK,
    MOVE_PLACE,
    READ_PLACE,
    REFUSE,
    SAVE_EVENT,
    SAVE_REVISION,
)
from tremor_consumer.validate import Reason, Record
from tremor_producer.message import Event

PARTITION: Final[int] = 0
MAX_PART: Final[int] = 1_000  # records in one transaction (ADR 40)
SAVE_SECONDS: Final[float] = 8  # below the 10 of `docker stop`
OPEN_SECONDS: Final[int] = 10
EPOCH: Final[datetime] = datetime(1970, 1, 1, tzinfo=UTC)

# The errors that pass if the consumer waits (ADR 30): whole codes, and the classes 40 and 53.
PASSING_CODES: Final[frozenset[str]] = frozenset(
    ("57P01", "57P02", "57P03", "55P03", "57014", "25P03")
)
PASSING_CLASSES: Final[tuple[str, ...]] = ("40", "53")
# libpq gives no code when a connection does not open, only the text of the server, which our image
# writes in English. These are the ones of 57P01, 57P02, 57P03 and 53300.
PASSING_REFUSALS: Final[tuple[str, ...]] = (
    "the database system is ",
    "terminating connection ",
    "too many clients already",
    "too many connections for ",
    "remaining connection slots are reserved",
)
# What libpq itself says of a server that does not prove that it knows the password (ADR 36).
UNTRUSTED: Final[tuple[str, ...]] = ("authentication", "SCRAM", "server signature")

# A record that was checked: its event, or the reason to refuse it.
type Checked = tuple[Record, Event | Reason]


class TryAgain(Exception):
    """
    It was not saved, or nobody knows. It may pass: wait, and save the same part again.
    """


class CannotSave(Exception):
    """
    It would fail in the same way each time, so the consumer has to stop.
    """


@dataclass(frozen=True)
class Place:
    """
    A row of `consumer_offsets`: where to go on, and the last record before it (ADR 41).
    """

    next_offset: int
    last_offset: int
    last_time: int | None
    last_key: bytes | None


def moment(ms: int | None) -> datetime | None:
    """
    Turn a time of the message into one of PostgreSQL. `validate.py` keeps both in range.

    Args:
        ms (int | None): Milliseconds since 1970, in UTC.

    Returns:
        datetime | None: The same time, or None if there is none.
    """
    return None if ms is None else EPOCH + timedelta(milliseconds=ms)


def scaled(number: int | None, places: int) -> Decimal | None:
    """
    Turn an integer of the message into a number with decimal places.

    Args:
        number (int | None): The integer, such as 234 hundredths.
        places (int): How many of its digits are decimal places.

    Returns:
        Decimal | None: The number, such as 2.34, or None if there is none.
    """
    return None if number is None else Decimal(number).scaleb(-places)


def event_values(record: Record, event: Event) -> dict[str, object]:
    """
    Give the values of the three commands that save an event.

    Args:
        record (Record): Its record.
        event (Event): The event.

    Returns:
        dict[str, object]: Each value, by its name in the SQL.
    """
    return {
        "event_id": event.event_id,
        "occurred_at": moment(event.time),
        "updated_at": moment(event.updated),
        "latitude": scaled(event.latitude, 6),
        "longitude": scaled(event.longitude, 6),
        "depth_km": scaled(event.depth, 3),
        "magnitude": scaled(event.magnitude, 2),
        "magnitude_type": event.magnitude_type,
        "event_type": event.event_type,
        "status": event.status,
        "network": event.network,
        "place": event.place,
        "published_at": moment(record.time),
        "ids": [event.event_id, *event.other_ids],
    }


def passes(error: psycopg.Error) -> bool:
    """
    Tell whether an error passes by itself (ADR 30).

    Args:
        error (psycopg.Error): The error.

    Returns:
        bool: True if it is worth trying again.
    """
    if code := error.sqlstate:
        return code in PASSING_CODES or code.startswith(PASSING_CLASSES)

    text: str = str(error)

    if "FATAL: " in text:
        return any(one in text for one in PASSING_REFUSALS)

    # With no code and no answer of the server, it is the connection that broke.
    return isinstance(error, psycopg.OperationalError) and not any(one in text for one in UNTRUSTED)


@contextmanager
def time_limit(connection: Connection, seconds: float) -> Iterator[None]:
    """
    Break a connection that takes too long, even if the server says nothing.

    Args:
        connection (Connection): The connection.
        seconds (float): How long everything inside may take.

    Yields:
        None: While the time runs.
    """
    # A descriptor of its own: the connection may close its one, and Linux give the number away.
    with socket(fileno=os.dup(connection.fileno())) as line:

        def shut_down() -> None:
            """
            End the connection, if PostgreSQL did not do it before.
            """
            with suppress(OSError):
                line.shutdown(SHUT_RDWR)

        timer: Timer = Timer(seconds, shut_down)
        timer.start()

        try:
            yield
        finally:
            timer.cancel()
            timer.join()


class Store:
    """
    Keeps one connection to PostgreSQL and the place where the consumer is.
    """

    def __init__(
        self,
        port: int,
        password: str,
        topic: str,
        save_seconds: float = SAVE_SECONDS,
    ) -> None:
        """
        Prepare the store. Nothing is opened yet.

        Args:
            port (int): The port of PostgreSQL, on 127.0.0.1.
            password (str): The password of the consumer.
            topic (str): The topic that is read.
            save_seconds (float): How long a transaction may take.
        """
        self.port: Final[int] = port
        self.password: Final[str] = password
        self.names: Final[dict[str, object]] = {"topic": topic, "partition": PARTITION}
        self.save_seconds: float = save_seconds
        self.connection: Connection | None = None
        self.place: Place | None = None
        self.was_refused: bool = False  # a refusal of the last try was already there

    def close(self) -> None:
        """
        Close the connection. PostgreSQL undoes what has no COMMIT.
        """
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    @contextmanager
    def failures(self) -> Iterator[None]:
        """
        Close the connection after any failure, and tell the errors that pass from the others.

        Yields:
            None: While the work is done.

        Raises:
            TryAgain: If it may pass.
            CannotSave: If it would fail again.
        """
        try:
            yield
        except psycopg.Error as error:
            self.close()
            # Not the detail of the error, which has the whole row, with the text of the message.
            what: str = error.diag.message_primary or str(error)
            text: str = f"PostgreSQL {error.sqlstate or 'connection'}: {what}"

            raise (TryAgain if passes(error) else CannotSave)(text) from error
        except BaseException:
            self.close()

            raise

    def open(self) -> Place | None:
        """
        Open a connection and read the place.

        Returns:
            Place | None: The place in the database, or None if nothing was ever saved.

        Raises:
            TryAgain: If PostgreSQL is not there now.
            CannotSave: If it refuses the consumer, or does not prove that it knows the password.
        """
        self.close()

        with self.failures():
            self.connection = psycopg.connect(
                host="127.0.0.1",
                port=self.port,
                dbname="tremor",
                user="tremor_consumer",
                password=self.password,
                require_auth="scram-sha-256",
                sslmode="disable",
                gssencmode="disable",
                connect_timeout=OPEN_SECONDS,
                # A plan made for a small table would read all of it, also after it grows (ADR 48).
                options="-c enable_seqscan=off",
                autocommit=True,  # BEGIN and COMMIT are written here, and nowhere else
            )

            with time_limit(self.connection, OPEN_SECONDS):
                row = self.connection.execute(READ_PLACE, self.names).fetchone()

        return None if row is None else Place(*row)

    def start(self) -> Place | None:
        """
        Read the place for the first time, before anything is saved.

        Returns:
            Place | None: Where the last run stopped, or None if there was none.

        Raises:
            TryAgain: If PostgreSQL is not there now.
            CannotSave: If it refuses the consumer, or does not prove that it knows the password.
        """
        self.place = self.open()

        return self.place

    def save(self, checked: Sequence[Checked]) -> None:
        """
        Save one part. When it returns, PostgreSQL has all of it, and the place is after it.

        After a failure, call it again with the same part. It finds out what is already saved.

        Args:
            checked (Sequence[Checked]): From 1 to `MAX_PART` records, in order.

        Raises:
            TryAgain: If it may pass.
            CannotSave: If the consumer has to stop.
        """
        if self.connection is None:
            self.find_place(checked)

        left: list[Checked] = [
            one for one in checked if self.place is None or one[0].offset >= self.place.next_offset
        ]

        if left:
            self.write(left)

    def find_place(self, checked: Sequence[Checked]) -> None:
        """
        Read the place again, after a failure, and see what it says of the part (ADR 42).

        Args:
            checked (Sequence[Checked]): The part.

        Raises:
            TryAgain: If PostgreSQL is not there now.
            CannotSave: If somebody else moves the offset, if a refusal of this part is from another
                log (ADR 47), or as in `open`.
        """
        found: Place | None = self.open()
        first, last = checked[0][0].offset, checked[-1][0].offset
        before: int = first if self.place is None else self.place.next_offset
        # Only the offset decides. The last record is compared when the program starts (ADR 41).
        now: int | None = None if found is None else found.next_offset

        if now == (None if self.place is None else self.place.next_offset):
            if self.was_refused:
                self.close()

                raise CannotSave(
                    f"a refused record from {first} to {last} is already there, and the offset is"
                    " not: is it another log with the same name?"
                )
        elif now is None or not before <= now <= last + 1:
            self.close()

            raise CannotSave(
                f"the offset is {'missing' if now is None else now}, and not from {before} to"
                f" {last + 1}: somebody else moves it"
            )

        self.place = found
        self.was_refused = False

    def write(self, checked: Sequence[Checked]) -> None:
        """
        Save the records and the offset, in one transaction.

        Args:
            checked (Sequence[Checked]): The records, all after the place.

        Raises:
            TryAgain: If it may pass, also when a row that had to be new was already there.
            CannotSave: If it would fail again.
        """
        assert self.connection is not None
        last: Record = checked[-1][0]
        after: Place = Place(last.offset + 1, last.offset, last.time, last.key)

        with self.failures(), time_limit(self.connection, self.save_seconds):
            self.connection.execute("BEGIN")

            # It reads the answers while it sends, so neither side waits for the other (ADR 29).
            with self.connection.pipeline():
                refusals: list[Cursor] = [
                    cursor for one in checked if (cursor := self.send(*one)) is not None
                ]
                moved: Cursor = self.move(after)

            self.was_refused = any(one.rowcount != 1 for one in refusals)

            if self.was_refused or moved.rowcount != 1:
                raise TryAgain("another transaction has already saved a part of this")

            # Alone, after every answer: a COMMIT of a transaction that failed says ROLLBACK, and
            # that is not an error (ADR 28).
            if (said := self.connection.execute("COMMIT").statusmessage) != "COMMIT":
                raise TryAgain(f"PostgreSQL answered {said} to COMMIT")

        self.place = after

    def send(self, record: Record, outcome: Event | Reason) -> Cursor | None:
        """
        Send the commands of a record.

        Args:
            record (Record): The record.
            outcome (Event | Reason): Its event, or why it is refused.

        Returns:
            Cursor | None: The answer to the refusal, which has to change 1 row. An event has none
                to check: a version that comes again changes nothing.
        """
        assert self.connection is not None

        if isinstance(outcome, Reason):
            return self.connection.execute(
                REFUSE,
                self.names
                | {
                    "offset": record.offset,
                    "reason": outcome.value,
                    "payload": record.value or b"",
                },
            )

        values: dict[str, object] = event_values(record, outcome)

        for statement in (SAVE_EVENT, SAVE_REVISION, LINK):
            self.connection.execute(statement, values)

        return None

    def move(self, after: Place) -> Cursor:
        """
        Send the command of the offset, the last one of a part.

        Args:
            after (Place): The new place.

        Returns:
            Cursor: Its answer, which has to change 1 row.
        """
        assert self.connection is not None
        values: dict[str, object] = self.names | {
            "next_offset": after.next_offset,
            "last_offset": after.last_offset,
            "last_time": after.last_time,
            "last_key": after.last_key,
        }

        if self.place is None:
            return self.connection.execute(FIRST_PLACE, values)

        return self.connection.execute(MOVE_PLACE, values | {"before": self.place.next_offset})
