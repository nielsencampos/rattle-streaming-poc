"""
The consumer: saves the earthquakes of the topic in PostgreSQL, for as long as it runs. In
`python/`, until Ctrl+C:

    uv run --env-file ../.env consume

It leaves with code 0 whenever it chooses to, and the last line of its log says why (ADR 44).
"""

import logging
import os
import re
import time
from collections.abc import Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field
from typing import Final

from tremor_consumer.log import Log
from tremor_consumer.reader import CannotRead, Reader
from tremor_consumer.signals import Leave, Signals
from tremor_consumer.store import CannotSave, Checked, Place, Store, TryAgain
from tremor_consumer.validate import Reason, Record, UnknownVersion, check
from tremor_producer.settings import BadSettings, Kafka, port_of, read_kafka

FIRST_WAIT_SECONDS: Final[float] = 1
LONGEST_WAIT_SECONDS: Final[float] = 30


@dataclass(frozen=True)
class Settings:
    """
    What the environment says.
    """

    password: str = field(repr=False)
    topic: str
    kafka_port: int
    postgres_port: int


def read_settings(environment: Mapping[str, str]) -> Settings:
    """
    Read and check the settings, in the order of docs/consumer.md. No error has a value in it.

    Args:
        environment (Mapping[str, str]): The variables.

    Returns:
        Settings: The settings.

    Raises:
        BadSettings: If one of them is missing or wrong.
    """
    password: str = environment.get("POSTGRES_CONSUMER_PASSWORD", "")

    if not password:
        raise BadSettings("POSTGRES_CONSUMER_PASSWORD is missing or empty")

    if not re.fullmatch("[ -~]+", password):
        raise BadSettings("POSTGRES_CONSUMER_PASSWORD has a character that is not printable ASCII")

    kafka: Kafka = read_kafka(environment)

    return Settings(
        password, kafka.topic, kafka.port, port_of(environment, "TREMOR_POSTGRES_PORT", 5432)
    )


def check_until_unknown(records: Sequence[Record]) -> tuple[list[Checked], UnknownVersion | None]:
    """
    Check the records in order, up to one that has to stop the consumer.

    Args:
        records (Sequence[Record]): The records.

    Returns:
        tuple[list[Checked], UnknownVersion | None]: The ones to save, and why to stop after them.
    """
    checked: list[Checked] = []

    for record in records:
        try:
            checked.append((record, check(record)))
        except UnknownVersion as error:
            return checked, error

    return checked, None


class Program:
    """
    Puts together Kafka, PostgreSQL, the log and the signals.
    """

    def __init__(self, settings: Settings, log: Log, signals: Signals) -> None:
        """
        Prepare the program. Nothing is opened yet.

        Args:
            settings (Settings): What the environment says.
            log (Log): Where the lines go.
            signals (Signals): When to leave.
        """
        self.settings: Final[Settings] = settings
        self.log: Final[Log] = log
        self.signals: Final[Signals] = signals
        self.store: Final[Store] = Store(settings.postgres_port, settings.password, settings.topic)

    def run(self) -> None:
        """
        Read and save, until something stops the consumer.

        Raises:
            Leave: After a signal.
            CannotRead: If Kafka does not have what it should.
            CannotSave: If PostgreSQL would never take it.
            UnknownVersion: At a message of another version, with all before it saved.
        """
        place: Place | None = self.start()
        reader = Reader(
            f"127.0.0.1:{self.settings.kafka_port}", self.settings.topic, place, self.log.write
        )

        try:
            while True:
                self.signals.check()
                checked, unknown = check_until_unknown(reader.read())

                if checked:
                    self.save(checked)

                if unknown is not None:
                    raise unknown
        finally:
            reader.close()
            self.store.close()

    def start(self) -> Place | None:
        """
        Read in PostgreSQL where to start, for as many tries as it takes.

        Returns:
            Place | None: The place, or None if nothing was ever saved.

        Raises:
            Leave: If a signal came.
            CannotSave: If PostgreSQL refuses the consumer.
        """
        wait: float = FIRST_WAIT_SECONDS

        while True:
            try:
                with self.signals.interrupting():
                    place = self.store.start()
            except TryAgain as error:
                wait = self.wait(wait, error)
            else:
                following = "the start" if place is None else f"offset {place.next_offset}"
                self.log.write("INFO", f"started: topic {self.settings.topic}, from {following}")

                return place

    def save(self, checked: Sequence[Checked]) -> None:
        """
        Save one part, for as many tries as it takes, and tell what was refused. The time in the
        line is that of the last try, whole.

        Args:
            checked (Sequence[Checked]): The records, in order.

        Raises:
            Leave: If a signal came, but never in the middle of a save.
            CannotSave: If the consumer has to stop.
        """
        wait: float = FIRST_WAIT_SECONDS

        while True:
            start: int = time.monotonic_ns()

            try:
                if self.store.connection is None:
                    # Only to open and to read: a signal does not stop a save (ADR 35).
                    with self.signals.interrupting():
                        self.store.find_place(checked)

                self.store.save(checked)

                break
            except TryAgain as error:
                wait = self.wait(wait, error)

        duration: int = (time.monotonic_ns() - start) // 1_000_000

        for record, outcome in checked:
            if isinstance(outcome, Reason):
                self.log.write("WARNING", f"refused: offset {record.offset}, {outcome}")

        following: int = checked[-1][0].offset + 1
        self.log.write(
            "INFO",
            f"batch saved: {len(checked)} records, next offset {following}, {duration} ms",
        )

    def wait(self, seconds: float, error: TryAgain) -> float:
        """
        Tell why it was not saved, and wait before the next try. After a signal there is no other
        try, so there is no line either.

        Args:
            seconds (float): How long.
            error (TryAgain): Why. Only its own text goes out, and not the error that caused it.

        Returns:
            float: How long to wait the next time.

        Raises:
            Leave: If a signal came, before or during the wait.
        """
        self.signals.check()
        self.log.write("WARNING", f"trying again in {seconds:g} s: {error}")
        self.signals.sleep(seconds)

        return min(2 * seconds, LONGEST_WAIT_SECONDS)


def forget_postgres(environment: MutableMapping[str, str]) -> None:
    """
    Take out the variables of PostgreSQL itself, such as PGHOSTADDR and PGSERVICE: `libpq` would
    read them, and only the settings of docs/consumer.md may change the connection.

    Args:
        environment (MutableMapping[str, str]): The variables, which lose every name that starts
            with `PG`.
    """
    for name in [name for name in environment if name.startswith("PG")]:
        del environment[name]


def main() -> int:
    """
    Run the consumer.

    Returns:
        int: Always 0. An error that nobody expected leaves with 1, and Docker starts it again.
    """
    log: Log = Log()  # before anything else is opened
    log.catch_the_rest()
    # It would write its warnings on the standard error, in another format.
    logging.getLogger("psycopg").setLevel(logging.CRITICAL + 1)
    forget_postgres(os.environ)

    try:
        Program(read_settings(os.environ), log, Signals()).run()
    except Leave:
        log.write("INFO", "stopped: a signal asked for it")
    except (BadSettings, CannotRead, CannotSave, UnknownVersion) as error:
        # Never the traceback: the error that caused this one may have the whole row.
        log.write("ERROR", f"stopped: {error}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
