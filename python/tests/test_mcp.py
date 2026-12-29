"""
Tests of the MCP server in Python, by parts. test_compare_mcp.py runs the whole program.
"""

import io
import json
import logging
import os
import signal
import subprocess
import sys
from collections.abc import Awaitable, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from socket import create_server
from typing import Any, NoReturn

import anyio
import psycopg
import pytest
from mcp import types
from mcp.shared.exceptions import MCPError

import tremor_mcp.main as module
import tremor_mcp.output as writing
from conftest import Stack
from doc_files import ENGLISH, ROOT, TRANSLATIONS, translate
from test_mcp_contract import CASES, FOLDER
from tremor_consumer.log import Log
from tremor_mcp.check import CONTRACT, Question, Refused, ask
from tremor_mcp.database import NO_ANSWER, TOO_LONG, Database, Failed
from tremor_mcp.main import LONGEST_LINE, NO_EVENT, TOO_LARGE, GoodLines, Tools, main
from tremor_mcp.output import LAST_WAITS, Output

GOOD = next(one for one in CASES if one["tool"] == "get_earthquake" and "answer" in one)
FRESH = Question("data_freshness", [])
# More answers than a pipe has room for.
LISTS = b"".join(
    b'{"jsonrpc":"2.0","id":%d,"method":"tools/list","params":{"_meta":{'
    b'"io.modelcontextprotocol/protocolVersion":"2026-07-28",'
    b'"io.modelcontextprotocol/clientInfo":{"name":"test","version":"1"},'
    b'"io.modelcontextprotocol/clientCapabilities":{}}}}\n' % number
    for number in range(40)
)

type Lines = list[tuple[str, str]]


class Kept(Log):
    """
    A log that keeps its lines, and writes none.
    """

    def __init__(self) -> None:
        """Start with no line."""
        self.lines: Lines = []

    def write(self, level: str, text: str) -> None:
        """
        Keep a line.

        Args:
            level (str): How serious it is.
            text (str): What happened.
        """
        self.lines.append((level, text))


@pytest.fixture
def tables(migrated: Stack) -> Iterator[psycopg.Connection]:
    """
    Put the rows of the examples in the tables, and empty them at the end.

    Args:
        migrated (Stack): The containers, with the tables.

    Yields:
        psycopg.Connection: The administrator, where each command is saved at once.
    """
    with psycopg.connect(
        host="127.0.0.1",
        port=migrated.environment["TREMOR_POSTGRES_PORT"],
        dbname="tremor",
        user="postgres",
        password=migrated.environment["POSTGRES_ADMIN_PASSWORD"],
        autocommit=True,
    ) as admin:
        empty = "TRUNCATE earthquakes, earthquake_revisions, rejected_events"
        admin.execute(empty)
        admin.execute((FOLDER / "rows.sql").read_bytes())

        yield admin

        admin.execute(empty)


@pytest.fixture
def run(migrated: Stack) -> Callable[..., Any]:
    """
    Give what runs a test with a server that is ready.

    Args:
        migrated (Stack): The containers, with the tables.

    Returns:
        Callable[..., Any]: Takes an `async` function, which gets the tools, and other settings of
            the database. Gives what the function gives, and the lines of the log.
    """

    def start(test: Callable[[Tools], Awaitable[Any]], **settings: Any) -> tuple[Any, Lines]:
        """
        Run a test.

        Args:
            test (Callable[[Tools], Awaitable[Any]]): The test.
            **settings (Any): What changes in the database.

        Returns:
            tuple[Any, Lines]: What the test gives, and the log.
        """
        log = Kept()
        usual: dict[str, Any] = {
            "port": int(migrated.environment["TREMOR_POSTGRES_PORT"]),
            "password": migrated.environment["POSTGRES_MCP_PASSWORD"],
        }
        tools = Tools(Database(**(usual | settings), tell=log.write), log)

        async def whole() -> Any:
            """
            Run it, and close the connection.

            Returns:
                Any: What the test gives.
            """
            try:
                return await test(tools)
            finally:
                await tools.database.close()

        return anyio.run(whole), log.lines

    return start


async def call(tools: Tools, name: str, arguments: dict[str, Any] | None) -> tuple[str, bool]:
    """
    Call a tool, as the library does.

    Args:
        tools (Tools): The tools.
        name (str): The name of the tool.
        arguments (dict[str, Any] | None): Its arguments, or None if the request had none.

    Returns:
        tuple[str, bool]: The text, and whether it is an error.
    """
    params = types.CallToolRequestParams(name=name, arguments=arguments)
    result = await tools.call(None, params)
    (content,) = result.content
    assert isinstance(content, types.TextContent)

    return content.text, bool(result.is_error)


def test_the_contract_is_the_same() -> None:
    """The files of the program are the ones of `testdata/mcp-v1/`: copy them after a change."""
    names = ["tools.json", *(f"queries/{one.name}" for one in (FOLDER / "queries").iterdir())]

    assert {str(one.relative_to(CONTRACT)) for one in CONTRACT.rglob("*.*")} == set(names)

    for name in names:
        assert (CONTRACT / name).read_bytes() == (FOLDER / name).read_bytes(), name


@pytest.mark.parametrize("case", CASES, ids=lambda one: one["name"])
def test_each_value(case: dict[str, Any]) -> None:
    """
    A good case asks its query with its values, and a wrong one asks nothing.

    Args:
        case (dict[str, Any]): A case of the contract.
    """
    arguments = json.loads(case.get("arguments_text") or json.dumps(case.get("arguments")))

    if "query" in case:
        assert ask(case["tool"], arguments) == Question(case["query"], case["values"])
    else:
        with pytest.raises(Refused) as caught:
            ask(case["tool"], arguments)

        assert str(caught.value) == case["error"]


def test_equal_limits_and_the_first_wrong_range() -> None:
    """One magnitude is a good range. With two wrong ranges, the latitude is the one told."""
    equal = {"min_magnitude": "5", "max_magnitude": "5.00"}
    assert ask("search_earthquakes", equal).values[6:8] == ["5", "5.00"]

    box = {name: "0" for name in ("max_latitude", "max_longitude")}
    box |= {name: "1" for name in ("min_latitude", "min_longitude")}
    with pytest.raises(Refused, match="^min_latitude must not be above max_latitude$"):
        ask("search_earthquakes", box)


@pytest.mark.parametrize("value", [True, "20", 0, 101, 10**400, [], {}])
def test_a_limit_that_is_not_a_number(value: object) -> None:
    """
    Python would take some of these as a number.

    Args:
        value (object): The limit.
    """
    with pytest.raises(Refused, match="^limit must be a whole number from 1 to 100$"):
        ask("list_rejected_events", {"limit": value})


@pytest.mark.parametrize(
    "value", ["2026-1-2", "2026-1-2  ", "٢٠٢٦-12-28", "2026-12-28T24:00:00Z", "2026-12-28\n"]
)
def test_a_time_that_python_would_take(value: str) -> None:
    """
    The rules are the ones of the page, and not the ones of `datetime`.

    Args:
        value (str): The time.
    """
    with pytest.raises(Refused, match="^start must be a time in UTC"):
        ask("search_earthquakes", {"start": value})


def test_the_answers(tables: psycopg.Connection, run: Callable[..., Any]) -> None:
    """
    An answer, an event that does not exist, no arguments and a wrong value, with their lines.

    Args:
        tables (psycopg.Connection): The administrator, with the rows of the examples.
        run (Callable[..., Any]): What runs it.
    """

    async def test(tools: Tools) -> list[tuple[str, bool]]:
        """
        Call the tools.

        Args:
            tools (Tools): The tools.

        Returns:
            list[tuple[str, bool]]: What came.
        """
        return [
            await call(tools, "get_earthquake", GOOD["arguments"]),
            await call(tools, "get_earthquake", {"event_id": "nothing"}),
            await call(tools, "data_freshness", None),
            await call(tools, "get_earthquake", {}),
        ]

    (good, nothing, fresh, wrong), lines = run(test)

    assert good == (GOOD["answer"], False)
    assert nothing == (NO_EVENT, True)
    assert fresh[0].startswith('{"now":') and not fresh[1]
    assert wrong == ("event_id is missing", True)
    assert [level for level, _ in lines] == ["INFO", "INFO", "INFO", "WARNING"]
    assert lines[-1][1] == "refused: get_earthquake, event_id is missing"


def test_too_large(
    tables: psycopg.Connection, run: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    An answer over the limit does not go out, and one at the limit does.

    Args:
        tables (psycopg.Connection): The administrator, with the rows of the examples.
        run (Callable[..., Any]): What runs it.
        monkeypatch (pytest.MonkeyPatch): Makes the limit smaller.
    """
    size = len(GOOD["answer"].encode())

    for limit, end in ((size, (GOOD["answer"], False)), (size - 1, (TOO_LARGE, True))):
        monkeypatch.setattr(module, "LARGEST_ANSWER", limit)
        found, _ = run(lambda tools: call(tools, "get_earthquake", GOOD["arguments"]))

        assert found == end


def test_one_question_at_a_time_and_one_that_is_cancelled(
    tables: psycopg.Connection, run: Callable[..., Any]
) -> None:
    """
    Of two questions at once, the first is cancelled while it waits for a lock. The second still
    gets its own answer, in a new connection.

    Args:
        tables (psycopg.Connection): The administrator, with the rows of the examples.
        run (Callable[..., Any]): What runs it.
    """
    waits = "SELECT count(*) FROM pg_locks WHERE NOT granted"

    async def test(tools: Tools) -> tuple[str, bool]:
        """
        Ask both.

        Args:
            tools (Tools): The tools.

        Returns:
            tuple[str, bool]: The answer to the second.
        """
        async with anyio.create_task_group() as group:
            with tables.transaction():
                tables.execute("LOCK TABLE earthquakes")
                group.start_soon(call, tools, "search_earthquakes", {})

                with anyio.fail_after(4):
                    while tables.execute(waits).fetchone() == (0,):
                        await anyio.sleep(0.01)

                group.cancel_scope.cancel()

        assert tools.database.connection is None

        return await call(tools, "get_earthquake", GOOD["arguments"])

    found, lines = run(test)

    assert found == (GOOD["answer"], False)
    assert len(lines) == 1


def test_postgres_that_is_stopped(tables: psycopg.Connection, run: Callable[..., Any]) -> None:
    """
    PostgreSQL ends the connection by itself, as when it stops, and another one answers. A question
    that it stops by its limit is not repeated, and the connection stays.

    Args:
        tables (psycopg.Connection): The administrator, with the rows of the examples.
        run (Callable[..., Any]): What runs it.
    """
    end = (
        "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity WHERE usename = 'tremor_mcp'"
    )

    async def test(tools: Tools) -> bool:
        """
        Ask before and after each end.

        Args:
            tools (Tools): The tools.

        Returns:
            bool: Whether the last connection is still the same one.
        """
        await tools.database.answer(FRESH)
        tables.execute(end)
        await tools.database.answer(FRESH)
        before = tools.database.connection
        assert before is not None
        await before.execute("SET statement_timeout = '50ms'")

        with tables.transaction():
            tables.execute("LOCK TABLE earthquakes")

            with pytest.raises(Failed) as caught:
                await tools.database.answer(FRESH)

        assert caught.value.sentence == TOO_LONG
        await tools.database.answer(FRESH)

        return tools.database.connection is before

    assert run(test) == (True, [("WARNING", "connection lost: asking again")])


def test_a_server_that_says_nothing(run: Callable[..., Any]) -> None:
    """
    The time to open a connection ends, and nobody tries again.

    Args:
        run (Callable[..., Any]): What runs it.
    """
    with create_server(("127.0.0.1", 0)) as silent:
        found, lines = run(
            lambda tools: call(tools, "data_freshness", {}),
            port=silent.getsockname()[1],
            open_seconds=0.2,
        )

    assert found == (NO_ANSWER, True)
    assert lines == [
        ("ERROR", "failed: data_freshness, PostgreSQL connection: it did not open in 0.2 s")
    ]


def test_an_answer_that_never_comes(tables: psycopg.Connection, run: Callable[..., Any]) -> None:
    """
    The time of the answer ends twice, and the assistant gets an error.

    Args:
        tables (psycopg.Connection): The administrator, with the rows of the examples.
        run (Callable[..., Any]): What runs it.
    """
    with tables.transaction():
        tables.execute("LOCK TABLE earthquakes")
        found, lines = run(lambda tools: call(tools, "data_freshness", {}), answer_seconds=0.2)

    assert found == (NO_ANSWER, True)
    assert lines == [
        ("WARNING", "connection lost: asking again"),
        ("ERROR", "failed: data_freshness, PostgreSQL connection: no answer in 0.2 s"),
    ]


def test_what_nobody_expected(run: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """
    An unknown tool is an error of the protocol. So is a mistake of the program, and what it says
    goes nowhere.

    Args:
        run (Callable[..., Any]): What runs it.
        monkeypatch (pytest.MonkeyPatch): Makes the mistake.
    """

    def broken(*_: object) -> Question:
        """
        Fail.

        Returns:
            Question: Never.

        Raises:
            ZeroDivisionError: Always.
        """
        raise ZeroDivisionError("a secret")

    async def test(tools: Tools) -> list[tuple[int, str]]:
        """
        Call both.

        Args:
            tools (Tools): The tools.

        Returns:
            list[tuple[int, str]]: The code and the words of each error.
        """
        found = []

        for name in ("no_such_tool", "data_freshness"):
            with pytest.raises(MCPError) as caught:
                await call(tools, name, {})

            found.append((caught.value.error.code, caught.value.error.message))

        return found

    monkeypatch.setattr(module, "ask", broken)
    found, ((level, text),) = run(test)

    assert found == [(-32602, "there is no such tool"), (-32603, "the server broke")]
    assert level == "ERROR"
    assert text.startswith("broke: ZeroDivisionError at test_mcp.py:")


@pytest.mark.parametrize("end", [b"\n", b""])
def test_the_lines(end: bytes) -> None:
    """
    Only the lines in UTF-8, with no number that is not JSON, and that are not too long come out,
    whole and in order.

    Args:
        end (bytes): The end of the last line, which may have no line break.
    """
    longest = b"x" * (LONGEST_LINE - 1)
    given = [b"one", b"\xff", longest, longest + b"x", longest * 3, b"", "é".encode(), b"last"]
    given[1:1] = [b'{"a":[NaN]}', b"Infinity", b"-Infinity", b'"NaN"', b"9" * 5000, b"[" * 60_000]
    lines = GoodLines(io.BytesIO(b"\n".join(given) + end))
    found = list(iter(lines.readline, ""))

    good = ['"NaN"\n', "9" * 5000 + "\n", "[" * 60_000 + "\n"]
    assert found == ["one\n", *good, f"{longest.decode()}\n", "\n", "é\n", f"last{end.decode()}"]


class Left(Exception):
    """The program would have left."""


def leave() -> NoReturn:
    """
    Take the place of the end of the program.

    Returns:
        NoReturn: Never.

    Raises:
        Left: Always.
    """
    raise Left


def test_an_answer_larger_than_the_pipe() -> None:
    """It goes out whole when somebody reads slowly, also after the end of the input."""
    reader, writer = os.pipe()
    text = "é" * 100_000 + "\n"

    with ThreadPoolExecutor() as pool, open(reader, encoding="utf-8") as file:
        done = pool.submit(Output(writer, lambda: True, leave).write, text)
        assert file.readline() == text
        done.result()

    os.close(writer)


def test_nobody_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    With a full pipe it waits while the input is open, and only a few times after its end.

    Args:
        monkeypatch (pytest.MonkeyPatch): Makes each wait short.
    """
    monkeypatch.setattr(writing, "WAIT_MS", 1)
    reader, writer = os.pipe()
    asked = iter([False] * 20 + [True] * LAST_WAITS)

    with pytest.raises(Left):
        Output(writer, lambda: next(asked), leave).write("x" * 100_000)

    assert list(asked) == []
    os.close(reader)

    with pytest.raises(Left):
        Output(writer, lambda: False, leave).write("x")

    os.close(writer)


def test_the_end_that_nobody_read_yet() -> None:
    """The end of the input is seen with lines still in the pipe, and when it was read."""
    reader, writer = os.pipe()

    with open(reader, "rb") as source:
        lines = GoodLines(source)
        os.write(writer, b"one\n")
        assert not lines.is_over()
        os.close(writer)
        assert lines.is_over()

    with open(os.devnull, "rb") as source:
        lines = GoodLines(source)
        assert not lines.is_over()
        assert lines.readline() == ""
        assert lines.is_over()


@pytest.mark.parametrize("is_reader_gone", [True, False])
def test_the_program_leaves_when_nobody_reads(is_reader_gone: bool) -> None:
    """
    It leaves by itself, with 0, if its reader is gone and the input is open, or if its output is
    full when the input ends.

    Args:
        is_reader_gone (bool): Which of the two.
    """
    reader, writer = os.pipe()
    command = [sys.executable, "-c", "from tremor_mcp.main import main; raise SystemExit(main())"]
    variables = os.environ | {"POSTGRES_MCP_PASSWORD": "x"}

    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=writer, stderr=subprocess.PIPE, env=variables
    ) as program:
        assert program.stdin and program.stderr
        os.close(writer)
        program.stdin.write(LISTS)
        program.stdin.flush()
        os.read(reader, 1)  # it is writing

        if is_reader_gone:
            os.close(reader)
        else:
            program.stdin.close()

        try:
            assert program.wait(20) == 0
        finally:
            program.kill()

        assert program.stderr.read().endswith(b"INFO stopped: the input ended\n")

    if not is_reader_gone:
        os.close(reader)


@pytest.mark.parametrize("password", ["", "x"])
def test_the_program(
    password: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """
    With no password it leaves with 1. With one it lists the tools with no PostgreSQL, and leaves
    with 0 when its input ends.

    Args:
        password (str): The password.
        tmp_path (Path): Where the input and the output are.
        monkeypatch (pytest.MonkeyPatch): Gives the settings and the input.
        capfd (pytest.CaptureFixture[str]): What it writes.
    """
    given, written = tmp_path / "input", tmp_path / "output"
    given.write_bytes(LISTS.splitlines(keepends=True)[0])
    monkeypatch.setenv("POSTGRES_MCP_PASSWORD", password)
    monkeypatch.setenv("TREMOR_POSTGRES_PORT", "1")
    monkeypatch.setattr(logging, "disable", lambda _: None)
    monkeypatch.setattr(Log, "catch_the_rest", lambda _: None)
    monkeypatch.setattr(signal, "signal", lambda *_: None)

    with given.open() as source, written.open("w") as target:
        monkeypatch.setattr(sys, "stdin", source)
        monkeypatch.setattr(sys, "stdout", target)
        assert main() == (0 if password else 1)

    lines = [line.split(" ", 1)[1] for line in capfd.readouterr().err.splitlines()]

    if not password:
        assert lines == ["ERROR stopped: POSTGRES_MCP_PASSWORD is missing or empty"]
        return

    answer = json.loads(written.read_bytes())
    announced = json.loads((FOLDER / "tools.json").read_bytes())
    assert answer["result"]["tools"] == announced["tools"]
    assert lines == ["INFO started: waiting for questions", "INFO stopped: the input ended"]


@pytest.mark.parametrize("language", (ENGLISH, *TRANSLATIONS))
def test_the_sentences_of_the_page(language: str) -> None:
    """
    docs/mcp.md has the sentences that the examples do not have.

    Args:
        language (str): The language of the page.
    """
    page = translate(ROOT / "docs" / "mcp.md", language).read_text(encoding="utf-8")

    for sentence in (NO_ANSWER, TOO_LONG, TOO_LARGE, NO_EVENT, "broke: KIND at PLACE"):
        assert f"`{sentence}`" in page, sentence
