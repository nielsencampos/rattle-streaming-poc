"""
The MCP server: answers an assistant from PostgreSQL, and never changes anything. The assistant
starts it, and talks to it through its standard input and output. In `python/`:

    uv run --env-file ../.env mcp-server
"""

import json
import logging
import os
import select
import signal
import sys
import time
from collections.abc import Callable
from contextlib import suppress
from typing import IO, BinaryIO, Final, NoReturn, cast

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import MCPError

from tremor_consumer.log import Log
from tremor_mcp.check import ANNOUNCED, TOOLS, Refused, ask
from tremor_mcp.database import Database, Failed
from tremor_mcp.output import Output
from tremor_producer.settings import BadSettings, forget_postgres, password_of, port_of

LARGEST_ANSWER: Final[int] = 1 << 20  # bytes
LONGEST_LINE: Final[int] = 64 << 10  # bytes, with the line break
TOO_LARGE: Final[str] = "the answer is too large: ask for fewer with limit"
NO_EVENT: Final[str] = "there is no event with this event_id"


def result(text: str, is_error: bool = False) -> types.CallToolResult:
    """
    Make the answer of a tool.

    Args:
        text (str): Its only text.
        is_error (bool): Whether it is an error.

    Returns:
        types.CallToolResult: The answer.
    """
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)], is_error=is_error
    )


class Tools:
    """
    Answers what the library hands over: the list of the tools, and each call.
    """

    def __init__(self, database: Database, log: Log) -> None:
        """
        Prepare the tools.

        Args:
            database (Database): Who answers.
            log (Log): Where the lines go.
        """
        self.database: Final[Database] = database
        self.log: Final[Log] = log

    async def list(self, *_: object) -> types.ListToolsResult:
        """
        List the tools, as the contract writes them.

        Returns:
            types.ListToolsResult: All of them, in one page.
        """
        return types.ListToolsResult(
            tools=[types.Tool.model_validate(one) for one in TOOLS.values()]
        )

    async def call(self, _: object, params: types.CallToolRequestParams) -> types.CallToolResult:
        """
        Answer a call.

        Args:
            params (types.CallToolRequestParams): The name of the tool, and what came for it.

        Returns:
            types.CallToolResult: The answer, or an error of the tool.

        Raises:
            MCPError: If there is no such tool, or after an error that nobody expected. The text of
                that one stays here.
        """
        if params.name not in TOOLS:
            raise MCPError(code=types.INVALID_PARAMS, message="there is no such tool")

        try:
            return await self.answer(params.name, params.arguments or {})
        except Exception as error:
            self.log.broke(type(error), error, error.__traceback__)

            raise MCPError(code=types.INTERNAL_ERROR, message="the server broke") from None

    async def answer(self, tool: str, arguments: dict[str, object]) -> types.CallToolResult:
        """
        Check the arguments, ask PostgreSQL, and tell the log.

        Args:
            tool (str): The name of a tool that exists.
            arguments (dict[str, object]): What came for it.

        Returns:
            types.CallToolResult: The answer, or an error of the tool.
        """
        start: int = time.monotonic_ns()

        try:
            text: str | None = await self.database.answer(ask(tool, arguments))
        except Refused as error:
            return self.refuse(tool, str(error))
        except Failed as error:
            self.log.write("ERROR", f"failed: {tool}, {error}")

            return result(error.sentence, is_error=True)

        if text is not None and len(text.encode()) > LARGEST_ANSWER:
            return self.refuse(tool, TOO_LARGE)

        duration: int = (time.monotonic_ns() - start) // 1_000_000
        self.log.write("INFO", f"answered: {tool}, {duration} ms")

        return result(NO_EVENT, is_error=True) if text is None else result(text)

    def refuse(self, tool: str, sentence: str) -> types.CallToolResult:
        """
        Refuse a call, and tell the log.

        Args:
            tool (str): The name of the tool.
            sentence (str): Why.

        Returns:
            types.CallToolResult: The error of the tool.
        """
        self.log.write("WARNING", f"refused: {tool}, {sentence}")

        return result(sentence, is_error=True)


def server_of(tools: Tools) -> Server:
    """
    Make the server.

    Args:
        tools (Tools): What it answers.

    Returns:
        Server: The server, which nobody talks to yet.
    """
    return Server(
        "tremor-python",
        version="1",  # of the contract, testdata/mcp-v1/
        instructions=ANNOUNCED["instructions"],
        on_list_tools=tools.list,
        on_call_tool=tools.call,
    )


def refuse_constant(name: str) -> None:
    """
    Refuse `NaN`, `Infinity` and `-Infinity`, which Python and the library read, but are not JSON.

    Args:
        name (str): Which one came.

    Raises:
        ValueError: Always.
    """
    raise ValueError(f"{name} is not JSON")


class GoodLines:
    """
    The standard input without the lines that no question may come from: the ones that are not
    UTF-8, where the library would put another character, the ones with a number that is not JSON,
    and the ones that are too long. The library itself refuses what else is not one request.
    """

    def __init__(self, source: BinaryIO) -> None:
        """
        Prepare it.

        Args:
            source (BinaryIO): Where the bytes come from.
        """
        self.source: Final[BinaryIO] = source
        self.ended: bool = False

    def is_over(self) -> bool:
        """
        Say whether the input ended, also if nobody read up to its end yet.

        Returns:
            bool: True if it was read to the end, or if nobody can write in it any more.
        """
        watched: select.poll = select.poll()
        watched.register(self.source, select.POLLRDHUP)

        return self.ended or bool(watched.poll(0))

    def readline(self) -> str:
        """
        Wait for the next line that is good, and skip the others in silence.

        Returns:
            str: The line, or an empty text at the end of the input.
        """
        while line := self.source.readline(LONGEST_LINE + 1):
            if len(line) <= LONGEST_LINE:
                try:
                    text = line.decode()

                    # What is wrong in another way, or too deep, the library refuses by itself.
                    with suppress(json.JSONDecodeError, RecursionError):
                        json.loads(text, parse_constant=refuse_constant, parse_int=str)
                except ValueError:
                    continue

                return text

            while line and not line.endswith(b"\n"):
                line = self.source.readline(LONGEST_LINE)

        self.ended = True

        return ""


async def serve(database: Database, log: Log, leave: Callable[[], NoReturn]) -> None:
    """
    Answer until the standard input ends.

    Args:
        database (Database): Who answers.
        log (Log): Where the lines go.
        leave (Callable[[], NoReturn]): Ends the program, when nobody reads the answers.
    """
    server: Server = server_of(Tools(database, log))
    lines: GoodLines = GoodLines(sys.stdin.buffer)
    output: Output = Output(sys.stdout.fileno(), lines.is_over, leave)
    # `readline`, `write` and `flush` are all that the library asks of them.
    streams = (anyio.wrap_file(cast(IO[str], one)) for one in (lines, output))

    try:
        async with stdio_server(*streams) as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options())
    finally:
        await database.close()


def main() -> int:
    """
    Run the server.

    Returns:
        int: 0 if the assistant closed it, or 1 if a setting is wrong. After a signal, or if nobody
            reads the answers, it leaves with 0 from inside.
    """
    log: Log = Log()  # before anything else is opened
    log.catch_the_rest()
    # The libraries would write on the standard error, in another format, with what came.
    logging.disable(logging.CRITICAL)
    forget_postgres(os.environ)

    try:
        database: Database = Database(
            password=password_of(os.environ, "POSTGRES_MCP_PASSWORD"),
            port=port_of(os.environ, "TREMOR_POSTGRES_PORT", 5432),
            tell=log.write,
        )
    except BadSettings as error:
        log.write("ERROR", f"stopped: {error}")

        return 1

    def leave(why: str) -> NoReturn:
        """
        Leave at once. Nothing is lost: the server only reads.

        Args:
            why (str): What the log says.

        Returns:
            NoReturn: Never.
        """
        log.write("INFO", f"stopped: {why}")
        # The library waits for a line in a thread, and a normal end would wait for it too.
        os._exit(0)

    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: leave("a signal asked for it"))

    log.write("INFO", "started: waiting for questions")

    anyio.run(serve, database, log, lambda: leave("the input ended"))
    log.write("INFO", "stopped: the input ended")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
