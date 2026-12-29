"""Asks the MCP servers the same things, and compares all that they answer and write in their logs.

Each server gets a PostgreSQL of its own, with the rows of `testdata/mcp-v1/rows.sql`, and all of
them run at the same time. It asks every question of `cases.json` in the two versions of the
protocol, sends requests that are wrong, and cuts, closes and silences the connection to PostgreSQL.
What comes back is compared with `docs/mcp.md` and its examples, and then with the first server. It
does not measure speed. Needs Docker. In `python/`:

    uv run python ../scripts/compare_mcp.py --server python='uv run mcp-server'

`--server` may come many times. The command runs with no shell, in this folder, and gets its
settings from the variables of `docs/mcp.md`. It leaves with 1 if anything is different.
"""

import argparse
import contextlib
import json
import os
import queue
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import zip_longest
from typing import Any

import psycopg

from compare_consumers import SHOWN, postgres
from doc_files import ROOT

FOLDER = ROOT / "testdata" / "mcp-v1"
ANNOUNCED: dict[str, Any] = json.loads((FOLDER / "tools.json").read_bytes())
CASES: list[dict[str, Any]] = json.loads((FOLDER / "cases.json").read_bytes())["cases"]
NEW, OLD = "2026-07-28", "2025-11-25"
PORT = "TREMOR_POSTGRES_PORT"
PASSWORD = "POSTGRES_MCP_PASSWORD"
# An answer may take 30 seconds: twice, 5 for a connection and 10 for the answer. No step here takes
# more than 25, since the slowest one has a connection open.
LONGEST_LINE = 400
ANSWER_LIMIT_S, LEAVE_LIMIT_S = 30.0, 10.0
NO_ANSWER = "the database did not answer: try again in a moment"
TOO_LONG = "the question took more than 5 seconds: ask for less, such as a shorter period"
TOO_LARGE = "the answer is too large: ask for fewer with limit"
AN_ERROR = "the database gave an error: the log of the server says which one"
NO_EVENT = "there is no event with this event_id"
STARTED = "INFO started: waiting for questions"
ENDED = "INFO stopped: the input ended"
AGAIN = "WARNING connection lost: asking again"
FELL = "ERROR failed: get_earthquake, PostgreSQL connection: WHY"
ANSWERED = "INFO answered: get_earthquake, MS ms"

# What a server did, by the name of each step.
type Outcomes = dict[str, object]


class Failed(Exception):
    """A server did not answer, or did not leave."""


# ---- Between the server and PostgreSQL


class Relay:
    """Carries the bytes between a server and PostgreSQL, until somebody asks it not to."""

    def __init__(self, port: int) -> None:
        """
        Listens on a port of its own.

        Args:
            port (int): Where PostgreSQL is.
        """
        self.postgres = port
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = int(self.listener.getsockname()[1])
        self.open = True  # if not, a new connection ends at once
        self.falls = 0  # how many of the next questions end their connection
        self.silent = False  # nothing goes on any more, and no connection ends
        self.pairs: list[tuple[socket.socket, socket.socket]] = []
        self.threads = [threading.Thread(target=self.serve)]
        self.threads[0].start()

    def serve(self) -> None:
        """Takes one connection after the other, until the port closes."""
        with contextlib.suppress(OSError):
            while True:
                client, _ = self.listener.accept()
                if not self.open:
                    client.close()
                    continue
                server = socket.create_connection(("127.0.0.1", self.postgres))
                self.pairs.append((client, server))
                for one, other in ((client, server), (server, client)):
                    self.threads.append(threading.Thread(target=self.carry, args=(one, other)))
                    self.threads[-1].start()

    def carry(self, source: socket.socket, target: socket.socket) -> None:
        """
        Carries the bytes of one side to the other.

        Args:
            source (socket.socket): Where they come from.
            target (socket.socket): Where they go.
        """
        with contextlib.suppress(OSError):
            while data := source.recv(65_536):
                # Parse, Bind or Query: a question. The password goes in other messages.
                if self.falls and data[:1] in b"PBQ" and source.getpeername()[1] != self.postgres:
                    self.falls -= 1
                    break
                if not self.silent:
                    target.sendall(data)
        for one in (source, target):
            with contextlib.suppress(OSError):
                one.shutdown(socket.SHUT_RDWR)

    def cut(self) -> None:
        """Ends the connections that are open now."""
        for pair in self.pairs:
            for one in pair:
                with contextlib.suppress(OSError):
                    one.shutdown(socket.SHUT_RDWR)

    def close(self) -> None:
        """Ends everything."""
        self.listener.shutdown(socket.SHUT_RDWR)
        self.threads[0].join()  # after it, there is no new connection
        self.cut()
        for thread in self.threads:
            thread.join()
        for one in (self.listener, *(one for pair in self.pairs for one in pair)):
            one.close()


# ---- Talking to a server


@dataclass
class Server:
    """A server that runs, and what it wrote."""

    process: subprocess.Popen[bytes]
    answers: queue.Queue[bytes | None] = field(default_factory=queue.Queue)  # None at the end
    lines: list[str] = field(default_factory=list)
    number: int = 0

    def listen(self) -> None:
        """Keeps each line of the standard output as it comes."""
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.answers.put(line)
        self.answers.put(None)

    def follow(self) -> None:
        """Keeps each line of the log as it comes."""
        assert self.process.stderr is not None
        self.lines.extend(line.decode(errors="replace") for line in self.process.stderr)

    def write(self, line: bytes) -> None:
        """
        Sends a line. If the server is gone, the wait for the answer says so.

        Args:
            line (bytes): The line, with no line break.
        """
        assert self.process.stdin is not None
        with contextlib.suppress(BrokenPipeError):
            self.process.stdin.write(line + b"\n")
            self.process.stdin.flush()

    def wait(self, number: int | str) -> dict[str, Any]:
        """
        Waits for the answer of a request. The ones of others are left out.

        Args:
            number (int | str): Its `id`.

        Returns:
            dict[str, Any]: The answer.

        Raises:
            Failed: If the server leaves, takes too long, or writes a line that is not an answer.
        """
        late = time.monotonic() + ANSWER_LIMIT_S
        while True:
            try:
                line = self.answers.get(timeout=max(0, late - time.monotonic()))
            except queue.Empty:
                raise Failed(f"no answer in {ANSWER_LIMIT_S:g} s") from None
            if line is None:
                raise Failed("it left before it answered")
            try:
                answer = json.loads(line)
            except ValueError:
                raise Failed("a line of its standard output is not JSON") from None
            if isinstance(answer, dict) and answer.get("id") == number:
                return answer

    def ask(self, version: str, method: str, params: str = "{}") -> dict[str, Any]:
        """
        Sends a request and waits for its answer.

        Args:
            version (str): The version of the protocol. The new one says itself in each request.
            method (str): The method.
            params (str): The parameters, as JSON, an object.

        Returns:
            dict[str, Any]: The answer.

        Raises:
            Failed: As in `wait`.
        """
        self.number += 1
        if version != OLD:
            prefix = "io.modelcontextprotocol/"
            meta = {
                f"{prefix}protocolVersion": version,
                f"{prefix}clientInfo": {"name": "compare", "version": "1"},
                f"{prefix}clientCapabilities": {},
            }
            rest = params.removeprefix("{")
            params = f'{{"_meta":{json.dumps(meta)}{"" if rest == "}" else ","}{rest}'
        self.write(
            f'{{"jsonrpc":"2.0","id":{self.number},"method":"{method}","params":{params}}}'.encode()
        )
        return self.wait(self.number)

    def greet(self) -> dict[str, Any]:
        """
        Opens the conversation, as the old version of the protocol does.

        Returns:
            dict[str, Any]: The answer to `initialize`.

        Raises:
            Failed: As in `wait`.
        """
        info = {"name": "compare", "version": "1"}
        hello = {"protocolVersion": OLD, "capabilities": {}, "clientInfo": info}
        answer = self.ask(OLD, "initialize", json.dumps(hello))
        self.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}')
        return answer

    def call(self, version: str, tool: str, arguments: str = "{}") -> object:
        """
        Calls a tool.

        Args:
            version (str): The version of the protocol.
            tool (str): The name of the tool.
            arguments (str): Its arguments, as JSON.

        Returns:
            object: Its text, after `error: ` if it is an error of the tool, or the code of an error
                of the protocol.

        Raises:
            Failed: As in `wait`.
        """
        params = f'{{"name":{json.dumps(tool)},"arguments":{arguments}}}'
        answer = self.ask(version, "tools/call", params)
        if "error" in answer:
            return answer["error"]["code"]
        found = answer["result"]
        if [one.get("type") for one in found["content"]] != ["text"]:
            return found
        text = found["content"][0]["text"]
        return f"error: {text}" if found.get("isError") else text

    def leave(self, how: str) -> int | str:
        """
        Ends the server.

        Args:
            how (str): `input`, which closes its standard input, or `signal`, which sends SIGTERM.

        Returns:
            int | str: Its code, or that it still runs.
        """
        assert self.process.stdin is not None
        if how == "input":
            with contextlib.suppress(BrokenPipeError):
                self.process.stdin.close()
        else:
            self.process.send_signal(signal.SIGTERM)
        try:
            return self.process.wait(LEAVE_LIMIT_S)
        except subprocess.TimeoutExpired:
            return f"it still runs after {LEAVE_LIMIT_S:g} s"


@contextlib.contextmanager
def started(command: str, variables: dict[str, str]) -> Iterator[Server]:
    """
    Starts a server in a group of its own, and leaves nothing of the group behind. After it, the log
    of the server is whole.

    Args:
        command (str): The command, as in a shell.
        variables (dict[str, str]): Its settings.

    Yields:
        Server: The server.

    Raises:
        Failed: If the command does not start.
    """
    pipe = subprocess.PIPE
    try:
        process = subprocess.Popen(
            shlex.split(command),
            env=os.environ | variables,
            stdin=pipe,
            stdout=pipe,
            stderr=pipe,
            start_new_session=True,
        )
    except OSError as error:
        raise Failed(f"it did not start: {error}") from error
    server = Server(process)
    threads = [threading.Thread(target=one) for one in (server.listen, server.follow)]
    for thread in threads:
        thread.start()
    try:
        yield server
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        for thread in threads:
            thread.join()
        for stream in (process.stdin, process.stdout, process.stderr):
            assert stream is not None
            with contextlib.suppress(BrokenPipeError):
                stream.close()


def log_of(server: Server, password: str) -> list[str]:
    """
    Gives the lines of a log as they are compared: with no time, and with the capital words of
    `docs/mcp.md` in the place of what changes.

    Args:
        server (Server): A server that ended.
        password (str): What no line may have.

    Returns:
        list[str]: The lines. One that is not in the format of ADR 45 comes whole.
    """
    found = []
    for line in server.lines:
        text = re.sub(r"^[0-9T:.-]{23}Z (.*)\n$", r"\1", line)
        text = re.sub(r"^(INFO answered: .*, )\d+ ms$", r"\1MS ms", text)
        text = re.sub(r"^(ERROR failed: .*?, PostgreSQL \w+: ).+$", r"\1WHY", text)
        found.append("a line with the password" if password in line else text)
    return found


# ---- The steps


def arguments_of(case: dict[str, Any], version: str) -> str:
    """
    Writes the arguments of a case. Each version has them in one of the two ways of JSON: with the
    characters outside ASCII as they are, or escaped.

    Args:
        case (dict[str, Any]): The case.
        version (str): The version of the protocol.

    Returns:
        str: The JSON.
    """
    return str(
        case.get("arguments_text") or json.dumps(case.get("arguments"), ensure_ascii=version == OLD)
    )


def end_of(case: dict[str, Any]) -> tuple[str, str]:
    """
    Says how a case has to end.

    Args:
        case (dict[str, Any]): The case.

    Returns:
        tuple[str, str]: What goes back, and the line of the log.
    """
    if "query" in case:
        back = case["answer"] if "answer" in case else f"error: {case['error']}"
        return back, f"INFO answered: {case['tool']}, MS ms"
    return f"error: {case['error']}", f"WARNING refused: {case['tool']}, {case['error']}"


def questions(command: str, variables: dict[str, str], version: str) -> tuple[Outcomes, Outcomes]:
    """
    Asks every case in one version of the protocol, and what is wrong with a request.

    Args:
        command (str): The command of the server.
        variables (dict[str, str]): Its settings.
        version (str): The version of the protocol.

    Returns:
        tuple[Outcomes, Outcomes]: What came, and what had to come.

    Raises:
        Failed: If the server does not answer.
    """
    found: Outcomes = {}
    wanted: Outcomes = {}
    log = [STARTED]
    with started(command, variables) as server:
        hello = server.greet() if version == OLD else server.ask(version, "server/discover")
        found["instructions"] = hello.get("result", {}).get("instructions")
        wanted["instructions"] = ANNOUNCED["instructions"]
        tools = server.ask(version, "tools/list").get("result", {})
        found["the tools"] = tools.get("tools"), tools.get("nextCursor")
        wanted["the tools"] = ANNOUNCED["tools"], None
        for case in CASES:
            came = server.call(version, case["tool"], arguments_of(case, version))
            found[case["name"]] = re.sub(r'"now":"[0-9T:.-]{23}Z"', '"now":"NOW"', str(came))
            wanted[case["name"]], line = end_of(case)
            log.append(line)
        found["no such tool"] = server.call(version, "delete_earthquakes")
        found["arguments that are a list"] = server.call(version, "data_freshness", "[]")
        wanted |= {"no such tool": -32602, "arguments that are a list": -32602}
        strange = {"no such method": ("tools/drop", version, -32601)}
        if version == OLD:
            found["ping"] = server.ask(version, "ping").get("result")
            wanted["ping"] = {}
        else:
            strange["no such version"] = ("tools/list", "2020-01-01", -32022)
            only_version = f'{{"_meta":{{"io.modelcontextprotocol/protocolVersion":"{version}"}}}}'
            # `ask` adds nothing to a request of the old version, so this one goes as it is.
            came = server.ask(OLD, "tools/list", only_version)
            found["no capabilities of the client"] = came.get("error", {}).get("code")
            wanted["no capabilities of the client"] = -32602
        for name, (method, spoken, code) in strange.items():
            found[name] = server.ask(spoken, method).get("error", {}).get("code")
            wanted[name] = code
        found["the code"] = server.leave("input")
    found["the log"], wanted["the log"] = log_of(server, variables[PASSWORD]), [*log, ENDED]
    wanted["the code"] = 0
    return found, wanted


def outages(
    command: str, variables: dict[str, str], owner: psycopg.Connection
) -> tuple[Outcomes, Outcomes]:
    """
    Asks the same question while the connection to PostgreSQL goes wrong in each way.

    Args:
        command (str): The command of the server.
        variables (dict[str, str]): Its settings.
        owner (psycopg.Connection): The owner of the tables.

    Returns:
        tuple[Outcomes, Outcomes]: What came, and what had to come.

    Raises:
        Failed: If the server does not answer.
    """
    found: Outcomes = {}
    good = next(one for one in CASES if one["tool"] == "get_earthquake" and "answer" in one)
    relay = Relay(int(variables[PORT]))

    def ask(name: str) -> None:
        """
        Asks the question, and keeps the answer.

        Args:
            name (str): The name of the step.
        """
        found[name] = server.call(NEW, good["tool"], arguments_of(good, NEW))

    try:
        with started(command, variables | {PORT: str(relay.port)}) as server:
            relay.open = False
            ask("it does not open")
            relay.open = True
            ask("it opens")
            relay.cut()
            ask("it fell between two questions")
            relay.falls = 1
            ask("it falls in a question")
            relay.falls = 2
            ask("it falls twice")
            ask("it is there again")
            relay.cut()
            relay.open = False
            ask("it fell, and does not open")
            relay.open = True
            # A server may prepare all its questions when it connects, and the lock would stop that.
            ask("it opens before the lock")
            with owner.transaction():
                owner.execute("LOCK TABLE earthquakes")
                ask("a question of more than 5 seconds")
            owner.execute("ALTER TABLE earthquakes RENAME TO gone")
            ask("a table is missing")
            owner.execute("ALTER TABLE gone RENAME TO earthquakes")
            owner.execute("CREATE TEMPORARY TABLE before AS TABLE earthquakes")
            owner.execute("UPDATE earthquakes SET place = repeat('x', 1048576)")
            ask("an answer of more than 1 MiB")
            owner.execute(
                "UPDATE earthquakes SET place = before.place FROM before"
                " WHERE earthquakes.event_id = before.event_id"
            )
            ask("the same connection still answers")
            relay.silent = True
            ask("it says nothing more")
            found["the code"] = server.leave("signal")
    finally:
        relay.close()
    found["the log"] = log_of(server, variables[PASSWORD])
    answer, _ = end_of(good)
    failed = "ERROR failed: get_earthquake, PostgreSQL"
    ends: list[tuple[str, str, list[str]]] = [
        ("it does not open", f"error: {NO_ANSWER}", [FELL]),
        ("it opens", answer, [ANSWERED]),
        ("it fell between two questions", answer, [AGAIN, ANSWERED]),
        ("it falls in a question", answer, [AGAIN, ANSWERED]),
        ("it falls twice", f"error: {NO_ANSWER}", [AGAIN, FELL]),
        ("it is there again", answer, [ANSWERED]),
        ("it fell, and does not open", f"error: {NO_ANSWER}", [AGAIN, FELL]),
        ("it opens before the lock", answer, [ANSWERED]),
        ("a question of more than 5 seconds", f"error: {TOO_LONG}", [f"{failed} 57014: WHY"]),
        ("a table is missing", f"error: {AN_ERROR}", [f"{failed} 42P01: WHY"]),
        (
            "an answer of more than 1 MiB",
            f"error: {TOO_LARGE}",
            [f"WARNING refused: get_earthquake, {TOO_LARGE}"],
        ),
        ("the same connection still answers", answer, [ANSWERED]),
        ("it says nothing more", f"error: {NO_ANSWER}", [AGAIN, FELL]),
    ]
    log = [STARTED, *(line for *_, lines in ends for line in lines)]
    wanted: Outcomes = {name: back for name, back, _ in ends}
    wanted |= {"the code": 0, "the log": [*log, "INFO stopped: a signal asked for it"]}
    return found, wanted


# A good question. In a line that is not a good request, it may not get to PostgreSQL.
QUESTION = (
    b'{"jsonrpc":"2.0","id":"x","method":"tools/call","params":'
    b'{"name":"get_earthquake","arguments":{"event_id":"x"}}}'
)
# Lines that each library treats in its own way.
STRANGE_LINES: dict[str, bytes] = {
    "a line that is not JSON": b"this is not JSON",
    "a line with NaN, which is not JSON": QUESTION.replace(
        b'"params":{', b'"params":{"_meta":{"a":NaN},'
    ),
    "a line that is not UTF-8": QUESTION.replace(b'"event_id":"x"', b'"event_id":"\xff"'),
    "two requests in a line": b"[" + QUESTION + b"," + QUESTION.replace(b'"x"', b'"y"', 1) + b"]",
    "two requests in a line, with no list": QUESTION + QUESTION,
    "a line of more than 64 KiB": QUESTION + b" " * (65_536 - len(QUESTION)),  # and a line break
    "an empty line": b"",
}


def strange_line(command: str, variables: dict[str, str], line: bytes, is_first: bool) -> str:
    """
    Sends a line that is not a good request, and then a good one.

    Args:
        command (str): The command of the server.
        variables (dict[str, str]): Its settings.
        line (bytes): The line.
        is_first (bool): Whether it goes before `initialize`.

    Returns:
        str: `good` if the server goes on, or leaves with code 0, and if PostgreSQL got only the
            good one. If not, what it did.
    """
    with started(command, variables) as server:
        if is_first:
            server.write(line)
        try:
            server.greet()
            if not is_first:
                server.write(line)
            back = str(server.call(OLD, "get_earthquake", '{"event_id":"nothing"}'))
        except Failed as error:
            code = server.leave("input")
            if code != 0 or "it left" not in str(error):
                return f"{error}, code {code}"
            wanted = [STARTED, ENDED]
        else:
            if back != f"error: {NO_EVENT}":
                return back
            server.leave("input")
            wanted = [STARTED, ANSWERED, ENDED]
    log = log_of(server, variables[PASSWORD])
    return "good" if log == wanted else f"its log is {log}"


def ends(command: str, variables: dict[str, str]) -> tuple[Outcomes, Outcomes]:
    """
    Sends the strange lines, starts with wrong settings, and leaves in the middle of a question.

    Args:
        command (str): The command of the server.
        variables (dict[str, str]): Its settings.

    Returns:
        tuple[Outcomes, Outcomes]: What came, and what had to come.

    Raises:
        Failed: If the server does not answer.
    """
    found: Outcomes = {
        name: strange_line(command, variables, line, False) for name, line in STRANGE_LINES.items()
    }
    first = "a question before the start"
    found[first] = strange_line(command, variables, QUESTION, True)
    wanted: Outcomes = dict.fromkeys(found, "good")
    wrong = {
        "no password": ({PASSWORD: "", PORT: "x"}, f"{PASSWORD} is missing or empty"),
        "a password that is not ASCII": (
            {PASSWORD: "é"},
            f"{PASSWORD} has a character that is not printable ASCII",
        ),
        "a wrong port": ({PORT: "65536"}, f"{PORT} is not a port"),
    }
    for name, (changed, why) in wrong.items():
        with started(command, variables | changed) as server:
            code = server.process.wait(LEAVE_LIMIT_S)
        found[name] = code, log_of(server, variables[PASSWORD])
        wanted[name] = 1, [f"ERROR stopped: {why}"]
    with started(command, variables | {PASSWORD: "wrong"}) as server:
        found["a wrong password"] = server.call(NEW, "data_freshness")
        wanted["a wrong password"] = f"error: {AN_ERROR}"
        server.leave("input")
    relay = Relay(int(variables[PORT]))
    relay.silent = True
    try:
        for how, line in (("input", ENDED), ("signal", "INFO stopped: a signal asked for it")):
            with started(command, variables | {PORT: str(relay.port)}) as server:
                server.greet()
                before = len(relay.pairs)
                server.write(
                    b'{"jsonrpc":"2.0","id":"x","method":"tools/call","params":'
                    b'{"name":"data_freshness","arguments":{}}}'
                )
                late = time.monotonic() + LEAVE_LIMIT_S
                while len(relay.pairs) == before and time.monotonic() < late:
                    time.sleep(0.01)
                begin = time.monotonic()
                code_now = server.leave(how)
                is_soon = time.monotonic() - begin < 3
            log = log_of(server, variables[PASSWORD])
            found[f"it leaves in a question, {how}"] = code_now, is_soon, log[:1], log[-1:]
            wanted[f"it leaves in a question, {how}"] = 0, True, [STARTED], [line]
    finally:
        relay.close()
    return found, wanted


# ---- The comparison


def outcomes(name: str, command: str) -> tuple[Outcomes, Outcomes]:
    """
    Takes a server through every step, with a PostgreSQL of its own.

    Args:
        name (str): Its name.
        command (str): Its command.

    Returns:
        tuple[Outcomes, Outcomes]: What came, and what had to come.

    Raises:
        Failed: If the server does not answer.
        RuntimeError: As in `postgres`.
        psycopg.OperationalError: As in `postgres`.
    """
    found: Outcomes = {}
    wanted: Outcomes = {}
    with postgres(f"mcp-{name}", user="MCP") as (variables, owner):
        owner.execute((FOLDER / "rows.sql").read_bytes())
        # At the same time: they only read, and the outages, which lock a table, come after.
        with ThreadPoolExecutor() as pool:
            groups = {
                NEW: pool.submit(questions, command, variables, NEW),
                OLD: pool.submit(questions, command, variables, OLD),
                "ends": pool.submit(ends, command, variables),
            }
        results = {about: group.result() for about, group in groups.items()}
        results["outages"] = outages(command, variables, owner)
    for about, (came, had) in results.items():
        found |= {f"{about}: {step}": value for step, value in came.items()}
        wanted |= {f"{about}: {step}": value for step, value in had.items()}
    return found, wanted


def differences(one: Outcomes, other: Outcomes) -> list[str]:
    """
    Compares two servers, or a server and what is expected.

    Args:
        one (Outcomes): The first.
        other (Outcomes): The second.

    Returns:
        list[str]: Each step that is different, with both values.
    """
    found = []
    for step in [*one, *(other.keys() - one.keys())]:
        left, right = one.get(step, "nothing"), other.get(step, "nothing")
        if isinstance(left, list) and isinstance(right, list):
            lines = zip_longest(left, right, fillvalue="nothing")
            found += [f"{step}: {a!r}, and not {b!r}" for a, b in lines if a != b]
        elif left != right:
            found.append(f"{step}: {left!r}, and not {right!r}")
    return found


def named(text: str) -> tuple[str, str]:
    """
    Reads a server of the command line.

    Args:
        text (str): `NAME=COMMAND`.

    Returns:
        tuple[str, str]: The name and the command.

    Raises:
        argparse.ArgumentTypeError: If it is not so.
    """
    name, _, command = text.partition("=")
    if not re.fullmatch("[a-z]+", name) or not command:
        raise argparse.ArgumentTypeError(f"not NAME=COMMAND, with a name in small letters: {text}")
    return name, command


def main() -> int:
    """
    Compares the servers of the command line.

    Returns:
        int: 0 if all is equal, or 1.

    Raises:
        RuntimeError: As in `postgres`.
        psycopg.OperationalError: As in `postgres`.
    """
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--server", action="append", required=True, type=named, metavar="NAME=CMD")
    pairs = parser.parse_args().server
    servers = dict(pairs)
    if len(servers) < len(pairs):
        parser.error("two servers have the same name")
    good = True
    whole: dict[str, Outcomes] = {}
    with ThreadPoolExecutor() as pool:
        running = {name: pool.submit(outcomes, name, one) for name, one in servers.items()}
    for name, future in running.items():
        try:
            whole[name], wanted = future.result()
        except Failed as error:
            print(f"{name}: {error}")
            good = False
            continue
        others = [("what is expected", wanted), *list(whole.items())[:1]]
        for other, theirs in others:
            if other == name:
                continue
            wrong = differences(whole[name], theirs)
            print(f"{name} and {other}: {f'{len(wrong)} different' if wrong else 'equal'}")
            for line in wrong[:SHOWN]:
                print(f"  {line[:LONGEST_LINE]}")
            good &= not wrong
    return 0 if good else 1


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
