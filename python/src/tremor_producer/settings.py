"""
The settings that say which Kafka and which topic, for the producer, `show-messages` and the
consumer, and what they and the MCP server do with the ones of PostgreSQL. docs/consumer.md has
their rules and the sentence of each wrong one.
"""

import re
from collections.abc import Mapping, MutableMapping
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


def password_of(environment: Mapping[str, str], name: str) -> str:
    """
    Read a password of PostgreSQL.

    Args:
        environment (Mapping[str, str]): The variables.
        name (str): Which one.

    Returns:
        str: The password.

    Raises:
        BadSettings: If it is missing, or not in printable ASCII.
    """
    password: str = environment.get(name, "")

    if not password:
        raise BadSettings(f"{name} is missing or empty")

    if not re.fullmatch("[ -~]+", password):
        raise BadSettings(f"{name} has a character that is not printable ASCII")

    return password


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


def forget_postgres(environment: MutableMapping[str, str]) -> None:
    """
    Take out the variables of PostgreSQL itself, such as PGHOSTADDR and PGSERVICE: `libpq` would
    read them, and only the settings of the program may change the connection.

    Args:
        environment (MutableMapping[str, str]): The variables, which lose every name that starts
            with `PG`.
    """
    for name in [name for name in environment if name.startswith("PG")]:
        del environment[name]
