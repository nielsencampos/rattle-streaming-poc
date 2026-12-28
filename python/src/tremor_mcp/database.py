"""
Asks PostgreSQL, with one connection that stays open, and repeats a question once if it falls
(ADR 66).
"""

from typing import Final

import anyio
import psycopg
from psycopg import AsyncConnection, AsyncRawCursor

from tremor_consumer.log import Tell
from tremor_consumer.store import passes
from tremor_mcp.check import QUERIES, Question

OPEN_SECONDS: Final[float] = 5
ANSWER_SECONDS: Final[float] = 10

NO_ANSWER: Final[str] = "the database did not answer: try again in a moment"
TOO_LONG: Final[str] = (
    "the question took more than 5 seconds: ask for less, such as a shorter period"
)
AN_ERROR: Final[str] = "the database gave an error: the log of the server says which one"


class Failed(Exception):
    """
    There is no answer. Its text is for the log, and `sentence` for the assistant.
    """

    def __init__(self, why: str, sentence: str, fell: bool = False) -> None:
        """
        Keep the two texts.

        Args:
            why (str): What the log says.
            sentence (str): What the assistant gets.
            fell (bool): Whether the connection is gone, so that another one may answer.
        """
        super().__init__(why)
        self.sentence: Final[str] = sentence
        self.fell: Final[bool] = fell


def failure(error: psycopg.Error) -> Failed:
    """
    Say what an error of PostgreSQL means for the assistant.

    Args:
        error (psycopg.Error): The error.

    Returns:
        Failed: The error, with its two texts.
    """
    code: str | None = error.sqlstate
    why: str = f"PostgreSQL {code or 'connection'}: {error.diag.message_primary or error}"
    # PostgreSQL ends the connection after a FATAL. With no code, it is the connection that broke.
    fell: bool = passes(error) and (
        code is None or error.diag.severity_nonlocalized in ("FATAL", "PANIC")
    )

    if code == "57014":
        return Failed(why, TOO_LONG)

    return Failed(why, NO_ANSWER if passes(error) else AN_ERROR, fell)


class Database:
    """
    Keeps the connection of `tremor_mcp`, and asks one question at a time.
    """

    def __init__(
        self,
        port: int,
        password: str,
        tell: Tell,
        open_seconds: float = OPEN_SECONDS,
        answer_seconds: float = ANSWER_SECONDS,
    ) -> None:
        """
        Prepare it. Nothing is opened before the first question.

        Args:
            port (int): The port of PostgreSQL, on 127.0.0.1.
            password (str): The password of the user.
            tell (Tell): Where a repetition is told.
            open_seconds (float): How long a connection may take to open.
            answer_seconds (float): How long an answer may take.
        """
        self.port: Final[int] = port
        self.password: Final[str] = password
        self.tell: Final[Tell] = tell
        self.open_seconds: Final[float] = open_seconds
        self.answer_seconds: Final[float] = answer_seconds
        self.lock: Final[anyio.Lock] = anyio.Lock()
        self.connection: AsyncConnection | None = None

    async def close(self) -> None:
        """
        Close the connection, if there is one.
        """
        if self.connection is not None:
            connection, self.connection = self.connection, None
            await connection.close()

    async def answer(self, question: Question) -> str | None:
        """
        Ask, and if the connection falls, ask once more in a new one.

        Args:
            question (Question): The question.

        Returns:
            str | None: The text that PostgreSQL wrote, or None if it has no row.

        Raises:
            Failed: If there is no answer.
        """
        async with self.lock:
            try:
                return await self.ask(question)
            except Failed as error:
                # If no connection is there, it was not a question that fell: it did not open.
                if not error.fell:
                    raise

            self.tell("WARNING", "connection lost: asking again")

            return await self.ask(question)

    async def open(self) -> AsyncConnection:
        """
        Open the connection.

        Returns:
            AsyncConnection: The connection, which is also kept.

        Raises:
            Failed: If it does not open. Nobody tries again.
        """
        try:
            with anyio.fail_after(self.open_seconds):
                self.connection = await AsyncConnection.connect(
                    host="127.0.0.1",
                    port=self.port,
                    dbname="tremor",
                    user="tremor_mcp",
                    password=self.password,
                    require_auth="scram-sha-256",
                    sslmode="disable",
                    gssencmode="disable",
                    autocommit=True,  # one SELECT is a transaction by itself
                )
        except TimeoutError as error:
            why: str = f"PostgreSQL connection: it did not open in {self.open_seconds:g} s"

            raise Failed(why, NO_ANSWER) from error
        except psycopg.Error as error:
            it: Failed = failure(error)

            raise Failed(str(it), it.sentence) from error

        return self.connection

    async def ask(self, question: Question) -> str | None:
        """
        Ask once, and open the connection before it if there is none.

        Args:
            question (Question): The question.

        Returns:
            str | None: The text, or None if there is no row.

        Raises:
            Failed: If there is no answer.
        """
        connection: AsyncConnection = self.connection or await self.open()

        try:
            with anyio.fail_after(self.answer_seconds):
                cursor = AsyncRawCursor(connection)
                await cursor.execute(QUERIES[question.query], question.values)
                row = await cursor.fetchone()
        except psycopg.Error as error:
            it: Failed = failure(error)

            if it.fell:
                await self.close()

            raise it from error
        except TimeoutError as error:
            await self.close()
            why: str = f"PostgreSQL connection: no answer in {self.answer_seconds:g} s"

            raise Failed(why, NO_ANSWER, fell=True) from error
        except BaseException:
            # The assistant gave up: what is left of this answer may not reach the next question.
            await self.close()

            raise

        return None if row is None else str(row[0])
