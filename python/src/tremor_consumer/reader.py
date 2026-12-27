"""
Reads the partition from Kafka, in order, with the offset that PostgreSQL has.

`librdkafka` connects again by itself. This decides what stops the consumer, by the rules of
docs/adr/0021-how-long-to-wait-and-when-to-stop.md, and tells the rest.
"""

import time
from typing import Final

from confluent_kafka import OFFSET_BEGINNING, Consumer, KafkaError, KafkaException, TopicPartition
from confluent_kafka import Message as KafkaMessage

from tremor_consumer.log import Tell
from tremor_consumer.store import MAX_PART, PARTITION, Place
from tremor_consumer.validate import Record
from tremor_producer.publisher import IPV4

READ_SECONDS: Final[float] = 1  # to gather a part, and so for a signal to be seen
ASK_SECONDS: Final[float] = 2
# With nothing new, before asking whether there is something. It has to be longer than the 5 seconds
# that Kafka may take to answer, and than what it makes a client wait for a quota, or the reading
# would start again without end.
QUIET_SECONDS: Final[float] = 30
REPEAT_SECONDS: Final[float] = 30  # `librdkafka` may repeat an error dozens of times in a second
MISSING_SECONDS: Final[float] = 60  # a topic may still be being created
MIB: Final[int] = 1_048_576

SETTINGS: Final[dict[str, str | int | bool]] = {
    "broker.address.family": IPV4,
    "group.id": "tremor-consumer",  # `librdkafka` asks for one, and nothing is saved in it
    "enable.auto.commit": False,
    "enable.auto.offset.store": False,
    "auto.offset.reset": "error",  # never jump to another place in silence
    "isolation.level": "read_uncommitted",  # ADR 27: `librdkafka` hides them by default
    "check.crcs": True,
    "fetch.wait.max.ms": 5_000,  # ADR 19
    "fetch.min.bytes": MIB,
    "fetch.max.bytes": 4 * MIB,
    "max.partition.fetch.bytes": 4 * MIB,
    "receive.message.max.bytes": 100 * MIB + 1_024,  # ADR 20
    "socket.timeout.ms": 15_000,  # ADR 21, and the two below
    "reconnect.backoff.ms": 100,
    "reconnect.backoff.max.ms": 5_000,
    "log_level": 0,  # it would write on the standard error lines that are not ours
}

# Both the codes of Kafka and those of `librdkafka` itself, which are negative.
MISSING: Final[frozenset[int]] = frozenset(
    (
        KafkaError.UNKNOWN_TOPIC_OR_PART,
        KafkaError._UNKNOWN_TOPIC,
        KafkaError._UNKNOWN_PARTITION,
    )
)
PASSING: Final[frozenset[int]] = frozenset(
    (
        *(-1, 5, 6, 9, 56, 74, 75, 78),
        KafkaError._ALL_BROKERS_DOWN,
        # Kafka is only down: `librdkafka` left the broker with a question in flight. It does not
        # ask again by itself, as it does after `_TRANSPORT` (issue 70).
        KafkaError._DESTROY_BROKER,
        KafkaError._RESOLVE,
        KafkaError._TIMED_OUT,
        KafkaError._TIMED_OUT_QUEUE,
        KafkaError._TRANSPORT,
    )
)


class CannotRead(Exception):
    """
    What Kafka has cannot be read, or is not what was there before. The consumer has to stop.
    """


def record_of(message: KafkaMessage) -> Record:
    """
    Take from a message of `librdkafka` what the consumer uses.

    Args:
        message (KafkaMessage): The message, with no error.

    Returns:
        Record: The record. With no time, Kafka says -1.
    """
    offset, (_, time_ms) = message.offset(), message.timestamp()
    key, value = message.key(), message.value()
    assert offset is not None

    return Record(
        offset,
        None if time_ms == -1 else time_ms,
        key.encode() if isinstance(key, str) else key,
        value.encode() if isinstance(value, str) else value,
    )


class Reader:
    """
    Reads from a place on, and never gives a record twice or out of order.
    """

    def __init__(self, servers: str, topic: str, place: Place | None, tell: Tell) -> None:
        """
        Start to read. With a place, the first record has to be the last one that was saved.

        Args:
            servers (str): The address of Kafka.
            topic (str): The topic.
            place (Place | None): Where the last run stopped, or None to read all.
            tell (Tell): Receives what happens.
        """
        self.servers: Final[str] = servers
        self.topic: Final[str] = topic
        self.tell: Final[Tell] = tell
        self.expected: Place | None = place  # until its record comes (ADR 41)
        self.position: int | None = None if place is None else place.last_offset
        self.errors: list[KafkaError] = []
        self.told: dict[int, float] = {}  # when each kind of error went to the log
        self.missing_since: float | None = None
        self.was_asked: bool = False
        self.quiet_since: float = time.monotonic()
        self.consumer: Consumer = self.open()

    def open(self) -> Consumer:
        """
        Make a consumer at the position. It connects by itself.

        Returns:
            Consumer: The consumer.
        """
        consumer = Consumer(
            {**SETTINGS, "bootstrap.servers": self.servers, "error_cb": self.errors.append}
        )
        start: int = OFFSET_BEGINNING if self.position is None else self.position
        consumer.assign([TopicPartition(self.topic, PARTITION, start)])

        return consumer

    def close(self) -> None:
        """
        Close the connections.
        """
        self.consumer.close()

    def read(self) -> list[Record]:
        """
        Wait for records, for a short time.

        Returns:
            list[Record]: The next ones, in order. None at all is normal.

        Raises:
            CannotRead: If the consumer has to stop.
        """
        messages: list[KafkaMessage] = self.consumer.consume(MAX_PART, READ_SECONDS)
        records: list[Record] = []

        for message in messages:
            if error := message.error():
                # What came before the error is good. It comes to the error again after them.
                if records:
                    self.start_again()

                    break

                self.judge(error)
            else:
                records.append(self.accept(record_of(message)))

        while self.errors:
            self.judge(self.errors.pop(0))

        if records:
            self.missing_since = None
            self.told.clear()
            self.quiet_since = time.monotonic()
        elif self.missing_since or not self.was_asked or self.is_quiet():
            self.ask()

        return self.leave_out_the_known(records)

    def accept(self, record: Record) -> Record:
        """
        Check the offset of a record, and move past it.

        Args:
            record (Record): The record.

        Returns:
            Record: The same one.

        Raises:
            CannotRead: If it is before the position.
        """
        if self.position is not None and record.offset < self.position:
            raise CannotRead(f"Kafka: offset {record.offset} came after {self.position - 1}")

        self.position = record.offset + 1

        return record

    def leave_out_the_known(self, records: list[Record]) -> list[Record]:
        """
        Compare the first record of all with the last one that was saved (ADR 41).

        Args:
            records (list[Record]): What came.

        Returns:
            list[Record]: The same, without that one.

        Raises:
            CannotRead: If it is another record, so another log.
        """
        if self.expected is None or not records:
            return records

        first, place = records[0], self.expected

        if (first.offset, first.time, first.key) != (
            place.last_offset,
            place.last_time,
            place.last_key,
        ):
            raise CannotRead(
                f"the record at offset {place.last_offset} is not the one that was saved: the topic"
                " was made again, or lost its end"
            )

        self.expected = None

        return records[1:]

    def judge(self, error: KafkaError) -> None:
        """
        Tell an error that passes, or stop.

        Args:
            error (KafkaError): What Kafka or `librdkafka` said.

        Raises:
            CannotRead: If it does not pass.
        """
        code: int = error.code()

        if code in MISSING:
            self.missing_since = self.missing_since or time.monotonic()
            self.warn(error)
        elif code in PASSING and not error.fatal():
            self.missing_since = None
            self.warn(error)
        elif code == KafkaError._AUTO_OFFSET_RESET:
            # With no position it asked for the start, which moved before the first reading.
            asked: int | str = "of the start" if self.position is None else self.position
            raise CannotRead(f"offset {asked} is not in the log, {self.limits()}")
        else:
            raise CannotRead(f"Kafka: {error.name()}: {error.str()}")

    def warn(self, error: KafkaError) -> None:
        """
        Tell an error once in an outage, and again from time to time while it lasts.

        Args:
            error (KafkaError): What Kafka or `librdkafka` said.
        """
        # Reading and asking give different codes for the same missing topic.
        kind: int = KafkaError._UNKNOWN_TOPIC if error.code() in MISSING else error.code()
        now: float = time.monotonic()

        if kind not in self.told or now - self.told[kind] > REPEAT_SECONDS:
            self.told[kind] = now
            self.tell("WARNING", f"Kafka: {error.str()}")

    def limits(self) -> str:
        """
        Say where the log starts and ends, for the error of an offset that is not there.

        Returns:
            str: Both numbers, or that Kafka did not say them.
        """
        try:
            low, high = self.ask_limits()
        except KafkaException:
            return "and Kafka did not say where it starts and ends"

        return f"which goes from {low} to before {high}"

    def ask_limits(self) -> tuple[int, int]:
        """
        Ask Kafka where the log starts and ends, by a connection of its own. In the one that reads,
        the question would wait behind a reading that Kafka holds for 5 seconds.

        Returns:
            tuple[int, int]: The first offset, and the one after the last.

        Raises:
            KafkaException: If it did not answer.
        """
        other = Consumer({**SETTINGS, "bootstrap.servers": self.servers})

        try:
            limits = other.get_watermark_offsets(TopicPartition(self.topic, PARTITION), ASK_SECONDS)
        finally:
            other.close()

        if limits is None:
            raise KafkaException(KafkaError(KafkaError._TIMED_OUT))

        return limits

    def is_quiet(self) -> bool:
        """
        Tell whether nothing came for a long time.

        Returns:
            bool: True after `QUIET_SECONDS`.
        """
        return time.monotonic() - self.quiet_since > QUIET_SECONDS

    def ask(self) -> None:
        """
        Find out why nothing comes: no topic, no Kafka, nothing new, or a reading that stood still.
        It also asks once at the start, since `librdkafka` takes 30 seconds to say that a topic is
        missing.

        Raises:
            CannotRead: If the topic is missing for too long, or for an error that does not pass.
        """
        was_quiet: bool = self.is_quiet()
        self.was_asked = True

        if was_quiet:
            self.quiet_since = time.monotonic()

        try:
            low, high = self.ask_limits()
        except KafkaException as error:
            self.judge(error.args[0])
            self.wait_for_the_topic()

            return

        was_missing: bool = self.missing_since is not None
        self.missing_since = None

        if was_missing:
            self.start_again()
        elif was_quiet and high > (low if self.position is None else self.position):
            self.tell(
                "WARNING", f"Kafka: it has records up to {high} and none came, so reading again"
            )
            self.start_again()

    def wait_for_the_topic(self) -> None:
        """
        Give a missing topic some time to be created.

        Raises:
            CannotRead: If the time is over.
        """
        if self.missing_since is None:
            return

        if time.monotonic() - self.missing_since > MISSING_SECONDS:
            raise CannotRead(f"there is no partition {PARTITION} of a topic {self.topic}")

    def start_again(self) -> None:
        """
        Change the consumer for a new one, at the same position.
        """
        self.consumer.close()
        self.consumer = self.open()
        self.quiet_since = time.monotonic()
