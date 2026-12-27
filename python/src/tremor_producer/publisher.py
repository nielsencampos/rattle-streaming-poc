"""
Sends the messages to Kafka, and remembers which ones the broker confirmed.
"""

import logging
from collections import Counter
from collections.abc import Iterable
from functools import partial
from typing import Final

from confluent_kafka import KafkaError, KafkaException, Message, Producer

from tremor_producer.feed import Record

log: Final[logging.Logger] = logging.getLogger(__name__)

FLUSH_SECONDS: Final[float] = 30
# Docker opens the port on 127.0.0.1, and on many machines "localhost" is also ::1, in IPv6.
IPV4: Final[str] = "v4"

# One version of one event: its id and its `updated`.
type Version = tuple[str, int]


class Publisher:
    """
    A producer that sends each version once, for as long as the program runs.

    After a restart it starts again from nothing, and the consumer ignores what it already has.
    """

    def __init__(self, servers: str, topic: str, message_timeout_ms: int = 300_000) -> None:
        """
        Prepare the producer. It connects by itself, and again if it loses the connection.

        Args:
            servers (str): The address of Kafka.
            topic (str): Where the messages go. After the log of Kafka is made again, it needs a new
                name (ADR 41).
            message_timeout_ms (int): How long to try to deliver a message, with no answer.
        """
        self.topic: Final[str] = topic
        self.settings: Final[dict[str, str | int | bool]] = {
            "bootstrap.servers": servers,
            "broker.address.family": IPV4,
            "acks": "all",
            "enable.idempotence": True,
            "compression.type": "none",
            "message.timeout.ms": message_timeout_ms,
        }
        self.producer: Producer = Producer(self.settings)
        # Some hundreds of versions a day, so it can grow for years.
        self.confirmed: set[Version] = set()
        self.errors: Counter[str] = Counter()  # since the last time that they were logged

    def publish(self, records: Iterable[Record]) -> int:
        """
        Send what was not sent yet, and wait for the broker to confirm.

        What it does not confirm in time is given up, and goes again the next time that it is asked
        for. So Kafka may get it twice.

        Args:
            records (Iterable[Record]): The messages.

        Returns:
            int: How many were new.

        Raises:
            KafkaException: If the producer cannot go on, as in `on_delivery`.
        """
        sent: set[Version] = set()

        for record in records:
            version: Version = (record.event_id, record.updated)

            if version in self.confirmed or version in sent:
                continue

            self.producer.produce(
                self.topic,
                key=record.event_id.encode(),
                value=record.value,
                on_delivery=partial(self.on_delivery, version),
            )
            sent.add(version)

        if left := self.producer.flush(FLUSH_SECONDS):
            self.replace_producer(left)

        for error, count in self.errors.items():
            log.error("%d message(s) not delivered: %s", count, error)

        self.errors.clear()

        return len(sent)

    def replace_producer(self, left: int) -> None:
        """
        Give up the messages with no answer, and go on with a new producer.

        After Kafka stops and comes back, `librdkafka` may never connect again, and says nothing
        (docs/adr/0011-confluent-kafka-for-the-producer.md).

        Args:
            left (int): How many messages had no answer.

        Raises:
            KafkaException: If the producer cannot go on, as in `on_delivery`.
        """
        log.warning("%d message(s) with no answer from Kafka: using a new producer", left)
        # The old one makes its last calls to `on_delivery` here, and none after this.
        self.producer.purge()
        self.producer.flush(FLUSH_SECONDS)
        self.producer = Producer(self.settings)

    def has_all(self, records: Iterable[Record]) -> bool:
        """
        Tell whether the broker confirmed every one of these messages.

        Args:
            records (Iterable[Record]): The messages.

        Returns:
            bool: True when none is missing.
        """
        return all((record.event_id, record.updated) in self.confirmed for record in records)

    def on_delivery(self, version: Version, error: KafkaError | None, _: Message) -> None:
        """
        Take the answer about one message. Only a confirmed one counts as sent.

        Args:
            version (Version): Which one.
            error (KafkaError | None): Why Kafka does not have it, or None when it does.

        Raises:
            KafkaException: If the producer cannot go on, and the program has to start again.
        """
        if error is None:
            self.confirmed.add(version)

            return

        self.errors[error.str()] += 1

        if error.fatal():
            raise KafkaException(error)
