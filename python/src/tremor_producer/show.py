"""
Shows the last messages of the topic, one JSON object per line. In `python/`:

    uv run --env-file ../.env show-messages --last 5
"""

import argparse
import json
import os
import sys
from collections.abc import Iterator
from dataclasses import asdict
from typing import Final

from confluent_kafka import Consumer, KafkaException, Message, TopicPartition

from tremor_producer.message import MessageError, decode
from tremor_producer.publisher import IPV4
from tremor_producer.settings import BadSettings, Kafka, read_kafka

TIMEOUT_SECONDS: Final[float] = 10


def read_last(kafka: Kafka, count: int) -> Iterator[Message]:
    """
    Read the end of the topic, without leaving anything in Kafka that says so.

    Args:
        kafka (Kafka): Where it is, and the topic.
        count (int): How many messages, at most.

    Yields:
        Message: Each one, in order.

    Raises:
        KafkaException: If Kafka does not answer.
    """
    consumer = Consumer(
        {
            "bootstrap.servers": kafka.servers,
            "broker.address.family": IPV4,
            "group.id": "show-messages",
            "enable.auto.commit": False,
        }
    )

    try:
        low, high = consumer.get_watermark_offsets(TopicPartition(kafka.topic, 0), TIMEOUT_SECONDS)
        start: int = max(low, high - count)
        consumer.assign([TopicPartition(kafka.topic, 0, start)])

        for _ in range(start, high):
            message = consumer.poll(TIMEOUT_SECONDS)

            if message is None:
                raise KafkaException("Kafka did not answer in time")

            if error := message.error():
                raise KafkaException(error)

            yield message
    finally:
        consumer.close()


def describe(message: Message) -> dict[str, object]:
    """
    Turn a message into what is shown.

    Args:
        message (Message): The message.

    Returns:
        dict[str, object]: Its offset and its fields, or why it cannot be read.
    """
    try:
        return {"offset": message.offset(), **asdict(decode(message.value() or b""))}
    except MessageError as error:
        return {"offset": message.offset(), "error": str(error)}


def main(arguments: list[str] | None = None) -> int:
    """
    Show the messages.

    Args:
        arguments (list[str] | None): The options; None reads the command line.

    Returns:
        int: 0, or 1 if a message could not be read or a setting is wrong.

    Raises:
        KafkaException: If Kafka does not answer.
    """
    parser = argparse.ArgumentParser(description="Show the last messages of the topic.")
    parser.add_argument("--last", type=int, default=10, help="how many (10)")
    options = parser.parse_args(arguments)

    try:
        kafka: Kafka = read_kafka(os.environ)
    except BadSettings as error:
        print(f"stopped: {error}", file=sys.stderr)

        return 1

    shown = [describe(message) for message in read_last(kafka, options.last)]

    for line in shown:
        print(json.dumps(line, ensure_ascii=False))

    return 1 if any("error" in line for line in shown) else 0
