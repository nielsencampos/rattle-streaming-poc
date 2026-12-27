"""
The settings that say which Kafka and which topic, for the producer, `show-messages` and the
consumer. docs/consumer.md has their rules and the sentence of each wrong one.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass


class BadSettings(Exception):
    """
    The program cannot start with these environment variables. Its text never has a value.
    """


@dataclass(frozen=True)
class Kafka:
    """
    The topic, and the port of Kafka on this computer.
    """

    topic: str
    port: int

    @property
    def servers(self) -> str:
        """
        Give the address of the Kafka of `docker/docker-compose.yml`.

        Returns:
            str: The host and the port, as `librdkafka` asks for them.
        """
        return f"localhost:{self.port}"


def port_of(environment: Mapping[str, str], name: str, default: int) -> int:
    """
    Read a port.

    Args:
        environment (Mapping[str, str]): The variables.
        name (str): Which one.
        default (int): The port if it is missing or empty.

    Returns:
        int: The port.

    Raises:
        BadSettings: If it is not one.
    """
    text: str = environment.get(name) or str(default)

    if not re.fullmatch("[0-9]{1,5}", text) or not 1 <= int(text) <= 65_535:
        raise BadSettings(f"{name} is not a port")

    return int(text)


def read_kafka(environment: Mapping[str, str]) -> Kafka:
    """
    Read and check the topic, and then the port.

    Args:
        environment (Mapping[str, str]): The variables.

    Returns:
        Kafka: Both of them.

    Raises:
        BadSettings: If one of them is wrong.
    """
    topic: str = environment.get("TREMOR_TOPIC") or "earthquakes"

    if not re.fullmatch("[a-zA-Z0-9._-]{1,249}", topic) or topic in (".", ".."):
        raise BadSettings("TREMOR_TOPIC is not a name of a topic")

    return Kafka(topic, port_of(environment, "TREMOR_KAFKA_PORT", 9092))
