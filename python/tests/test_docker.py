"""
Tests of `docker/docker-compose.yml`: what is running is what the plan asks for.
"""

import json
import os
import re

import psycopg
import pytest

from conftest import Stack

BIN = "/opt/kafka/bin"


def kafka(stack: Stack, tool: str, *arguments: str) -> str:
    """
    Run one of Kafka's own tools inside its container.

    Args:
        stack (Stack): The containers.
        tool (str): The name of its file, such as `kafka-topics.sh`.
        *arguments (str): Its options, but for the address of the server.

    Returns:
        str: What it wrote.
    """
    server = f"localhost:{stack.environment['TREMOR_KAFKA_PORT']}"

    return stack.compose(
        "exec", "-T", "kafka", f"{BIN}/{tool}", "--bootstrap-server", server, *arguments
    )


def test_images_and_ports(stack: Stack) -> None:
    """
    Every image has a tag and a digest, and every port is open on this machine only.

    Args:
        stack (Stack): The containers, for the Compose file as Compose reads it.
    """
    services = json.loads(stack.compose("config", "--format", "json"))["services"]

    assert set(services) == {"kafka", "create-topic", "postgres"}

    for service in services.values():
        assert re.fullmatch(r"[\w/]+:[\w.-]+@sha256:[0-9a-f]{64}", service["image"])
        assert {port["host_ip"] for port in service.get("ports", [])} <= {"127.0.0.1"}


def test_a_kafka_that_does_not_start(stack: Stack) -> None:
    """
    The error of the tests has the words of Kafka, whose log is gone after it.

    Args:
        stack (Stack): The containers, only for their variables.
    """
    # The port of the controller, which Kafka refuses to listen on twice.
    wrong = {"COMPOSE_PROJECT_NAME": f"tremor-wrong-{os.getpid()}", "TREMOR_KAFKA_PORT": "9093"}
    broken = Stack(stack.environment | wrong)

    try:
        with pytest.raises(AssertionError) as caught:
            broken.compose("up", "--detach", "--wait", "kafka")
    finally:
        broken.compose("down", "--volumes", "--timeout", "1")

    assert "Exited (1)" in str(caught.value)
    assert "Each listener must have a different port" in str(caught.value)


def test_topic(stack: Stack) -> None:
    """
    The command creates the topic as planned, and running it again does no harm.

    Args:
        stack (Stack): The containers.
    """
    stack.compose("run", "--rm", "create-topic")
    stack.compose("run", "--rm", "create-topic")
    topic = kafka(stack, "kafka-topics.sh", "--describe", "--topic", "earthquakes")

    assert "PartitionCount: 1\t" in topic
    assert "compression.type=uncompressed" in topic
    assert "retention.ms=-1" in topic


def test_no_topic_by_itself(stack: Stack) -> None:
    """
    Kafka does not create a topic because somebody asked for it.

    Args:
        stack (Stack): The containers.
    """
    configs = kafka(
        stack, "kafka-configs.sh", "--describe", "--all", "--entity-type=brokers", "--entity-name=1"
    )

    assert "auto.create.topics.enable=false" in configs


def test_passwords(stack: Stack) -> None:
    """
    Every connection needs a password, by SCRAM-SHA-256, even inside the container.

    Args:
        stack (Stack): The containers.
    """
    rules = stack.compose(
        "exec", "-T", "postgres", "cat", "/var/lib/postgresql/19/docker/pg_hba.conf"
    )
    methods = {line.split()[-1] for line in rules.splitlines() if line and line[0] != "#"}

    assert methods == {"scram-sha-256"}

    with pytest.raises(psycopg.OperationalError, match="password authentication failed"):
        psycopg.connect(
            host="127.0.0.1",
            port=stack.environment["TREMOR_POSTGRES_PORT"],
            dbname="tremor",
            user="tremor_mcp",
            password="wrong",
        )
