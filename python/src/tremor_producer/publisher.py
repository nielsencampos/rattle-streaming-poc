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

TOPIC: Final[str] = "earthquakes"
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

    def __init__(self, servers: str, message_timeout_ms: int = 300_000) -> None:
        """
        Prepare the producer. It connects by itself, and again if it loses the connection.

        Args:
            servers (str): The address of Kafka.
            message_timeout_ms (int): How long to try to deliver a message, with no answer.
        """
        self.producer: Producer = Producer(
            {
                "bootstrap.servers": servers,
                "broker.address.family": IPV4,
                "acks": "all",
                "enable.idempotence": True,
                "compression.type": "none",
                "message.timeout.ms": message_timeout_ms,
            }
        )
        # Some hundreds of versions a day, so it can grow for years.
        self.confirmed: set[Version] = set()
        self.pending: set[Version] = set()
        self.errors: Counter[str] = Counter()  # since the last time that they were logged

    def publish(self, records: Iterable[Record]) -> int:
        """
        Send what was not sent yet, and wait for the broker to confirm.

        Args:
            records (Iterable[Record]): The messages.

        Returns:
            int: How many were new.
        """
        new: int = 0

        for record in records:
            version: Version = (record.event_id, record.updated)

            if version in self.confirmed or version in self.pending:
                continue

            self.producer.produce(
                TOPIC,
                key=record.event_id.encode(),
                value=record.value,
                on_delivery=partial(self.on_delivery, version),
            )
            self.pending.add(version)
            new += 1

        self.producer.flush(FLUSH_SECONDS)

        for error, count in self.errors.items():
            log.error("%d message(s) not delivered: %s", count, error)

        self.errors.clear()

        return new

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
        self.pending.discard(version)

        if error is None:
            self.confirmed.add(version)

            return

        self.errors[error.str()] += 1

        if error.fatal():
            raise KafkaException(error)
