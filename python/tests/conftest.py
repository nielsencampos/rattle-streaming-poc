"""
Kafka and PostgreSQL for the tests: the real `docker/docker-compose.yml`, on free ports, with empty
volumes that go away at the end. Docker must be running.
"""

import os
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config

from doc_files import ROOT
from real_kafka import free_ports

type Connect = Callable[[str], psycopg.Connection]


@dataclass(frozen=True)
class Stack:
    """
    The running containers.
    """

    environment: dict[str, str]

    def compose(self, *arguments: str) -> str:
        """
        Run Docker Compose on the project of the tests. If a container does not start, the error
        has how each one is and the end of its log, since they are deleted soon after.

        Args:
            *arguments (str): What to run.

        Returns:
            str: What it printed.
        """
        file = ROOT / "docker" / "docker-compose.yml"
        result = subprocess.run(
            ["docker", "compose", "-f", str(file), "--profile", "tools", *arguments],
            env=self.environment,
            capture_output=True,
            text=True,
        )
        if result.returncode and arguments[0] == "up":
            result.stderr += self.compose("ps", "--all") + self.compose("logs", "--tail=60")

        assert result.returncode == 0, result.stderr

        return result.stdout

    def connect(self, user: str) -> psycopg.Connection:
        """
        Connect to PostgreSQL as one of the users.

        Args:
            user (str): `owner`, `consumer` or `mcp`.

        Returns:
            psycopg.Connection: The connection.
        """
        return psycopg.connect(
            host="127.0.0.1",
            port=self.environment["TREMOR_POSTGRES_PORT"],
            dbname="tremor",
            user=f"tremor_{user}",
            password=self.environment[f"POSTGRES_{user.upper()}_PASSWORD"],
        )


@pytest.fixture(scope="session")
def stack() -> Iterator[Stack]:
    """
    Start the containers once for all the tests, with passwords full of symbols.

    Yields:
        Stack: The containers of Kafka and PostgreSQL, which already answer.
    """
    kafka_port, postgres_port = map(str, free_ports(2))
    passwords = {
        f"POSTGRES_{user}_PASSWORD": f"{user} %40 :/?#@ \"'\\ $x"
        for user in ("ADMIN", "OWNER", "CONSUMER", "MCP")
    }
    containers = Stack(
        os.environ
        | passwords
        | {
            "COMPOSE_PROJECT_NAME": f"tremor-tests-{os.getpid()}",
            "TREMOR_KAFKA_PORT": kafka_port,
            "TREMOR_POSTGRES_PORT": postgres_port,
        }
    )

    try:
        containers.compose("up", "--detach", "--wait", "kafka", "postgres")
        yield containers
    finally:
        containers.compose("down", "--volumes", "--timeout", "2")


@pytest.fixture(scope="session")
def alembic_config(stack: Stack) -> Iterator[Config]:
    """
    Point Alembic at the PostgreSQL of the tests.

    Args:
        stack (Stack): The containers, for the password of the owner and the port.

    Yields:
        Config: The settings of Alembic. The variables that it reads are there until the end.
    """
    with pytest.MonkeyPatch.context() as patch:
        for name in ("POSTGRES_OWNER_PASSWORD", "TREMOR_POSTGRES_PORT"):
            patch.setenv(name, stack.environment[name])

        yield Config(Path(__file__).parents[1] / "alembic.ini")


@pytest.fixture(scope="session")
def migrated(stack: Stack, alembic_config: Config) -> Stack:
    """
    Run the migrations, undo them and run them again, so every test depends on both ways.

    Args:
        stack (Stack): The containers.
        alembic_config (Config): Where the migrations run.

    Returns:
        Stack: The same containers, with the tables of the last migration.
    """
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")

    return stack


@pytest.fixture
def connect(migrated: Stack) -> Iterator[Connect]:
    """
    Open connections to the migrated database, and undo what each test did in them.

    Args:
        migrated (Stack): The containers, with the tables.

    Yields:
        Connect: Opens a connection as one of the users: `owner`, `consumer` or `mcp`.
    """
    connections: list[psycopg.Connection] = []

    def open_connection(user: str) -> psycopg.Connection:
        """
        Open one, as a user, and remember it.

        Args:
            user (str): The end of its name, such as `consumer`.

        Returns:
            psycopg.Connection: The connection, inside a transaction that is undone after the test.
        """
        connections.append(migrated.connect(user))

        return connections[-1]

    yield open_connection

    for connection in connections:
        connection.rollback()
        connection.close()


@pytest.fixture(params=["new", "empty, after VACUUM", "small, after ANALYZE"])
def start_of_the_table(migrated: Stack, request: pytest.FixtureRequest) -> Iterator[None]:
    """
    Give `earthquakes` as PostgreSQL may know it when it makes the plans that it keeps. Nothing
    cleans the table by itself in the meantime, so the result does not depend on the moment.

    Args:
        migrated (Stack): The containers, with the tables.
        request (pytest.FixtureRequest): Which start the test asked for: with a VACUUM, with one row
            and an ANALYZE, or neither.

    Yields:
        None: Nothing. The table is ready until the test ends, and empty after it.
    """
    with migrated.connect("owner") as owner:
        owner.autocommit = True
        owner.execute("ALTER TABLE earthquakes SET (autovacuum_enabled = off)")
        owner.execute("TRUNCATE earthquakes")  # it also forgets the size of the table
        owner.execute(
            "SELECT pg_clear_attribute_stats(schemaname, tablename, attname, inherited)"
            " FROM pg_stats WHERE tablename = 'earthquakes'"
        )

        if request.param == "empty, after VACUUM":
            owner.execute("VACUUM earthquakes")
        elif request.param == "small, after ANALYZE":
            # One row: with five, the rule of the IDs that read a whole index went unseen (ADR 58).
            owner.execute(
                "INSERT INTO earthquakes VALUES"
                " ('first', 'epoch', 'epoch', 0, 0, 0, 1, 'ml', 'earthquake', 'automatic', 'us')"
            )
            owner.execute("ANALYZE earthquakes")

        yield

        owner.execute("TRUNCATE earthquakes")
        owner.execute("ALTER TABLE earthquakes RESET (autovacuum_enabled)")
