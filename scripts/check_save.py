"""Runs the proved PostgreSQL client against a fake server on this computer, and checks its ends.

The proof says what "saved", "not saved" and "not known" mean, whatever the server answers and
wherever the connection breaks. This says that Linux answers as the specification supposes, and that
the bytes are those of a second program: the messages come from `capture_session.py`, which shares
nothing with the Rattle code. The server cuts its answers after each byte, one run for each. It also
says nothing, says it slowly, or says what it should not. `strace` shows the calls and gives the
answers that a server can't provoke. Needs it, and takes a few seconds.
"""

import contextlib
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import check_connect
from capture_session import BEGIN, COMMIT, SYNC, message, parse, run

BROKE = r"(closed|lost 104|lost 32)"
LIMIT = 65_536
TEXT, BIGINT = 25, 20
STEPS = ("enter", "prepare", "question", "begin", "group", "commit", "again")
EVENT = b"INSERT INTO event VALUES ($1, $2)"
QUESTION = b"select next from progress where topic = $1"
FURTHER = b"select next + 1000 from progress where topic = $1"
MOVES = b"update progress set next = $1 where topic = $2 and next = $3"
READY, OPEN, FAILED = (message(b"Z", one) for one in (b"I", b"T", b"E"))
PARSED, BOUND = message(b"1", b""), message(b"2", b"")
NOTICE = message(b"N", b"SNOTICE\0VNOTICE\0C00000\0Mhello\0\0")
SETTING = message(b"S", b"TimeZone\0UTC\0")


def done(tag: str) -> bytes:
    """
    Writes the end of a command.

    Args:
        tag (str): What PostgreSQL says that the command did, such as `INSERT 0 1`.

    Returns:
        bytes: The message.
    """
    return message(b"C", tag.encode() + b"\0")


def row(value: int | None) -> bytes:
    """
    Writes a row of one number, or of one NULL.

    Args:
        value (int | None): The number, or None for NULL.

    Returns:
        bytes: The message.
    """
    if value is None:
        return message(b"D", struct.pack(">hi", 1, -1))
    return message(b"D", struct.pack(">hiq", 1, 8, value))


def refusal(severity: str, code: str) -> bytes:
    """
    Writes an error.

    Args:
        severity (str): How bad it is, such as `ERROR` or `FATAL`.
        code (str): The five characters of its SQLSTATE.

    Returns:
        bytes: The message.
    """
    fields = f"S{severity}\0V{severity}\0C{code}\0Mno\0\0"
    return message(b"E", fields.encode())


def prepared(
    event: bytes = EVENT,
    question: bytes = QUESTION,
    moves: bytes = MOVES,
    other: str | None = None,
) -> bytes:
    """
    Writes the messages that prepare the two commands and the questions.

    Args:
        event (bytes): The SQL that inserts an event.
        question (bytes): The SQL that asks for the offset.
        moves (bytes): The SQL that moves the offset.
        other (str | None): The name of the other question, or None if there is none.

    Returns:
        bytes: The messages and a Sync, one after the other.
    """
    return (
        parse(b"event", event, (TEXT, BIGINT))
        + parse(b"offset", moves, (BIGINT, TEXT, BIGINT))
        + parse(b"question", question, (TEXT,))
        + (b"" if other is None else parse(other.encode(), FURTHER, (TEXT,)))
        + SYNC
    )


def requests(first: int, count: int) -> list[bytes]:
    """
    Writes what the client has to send in each step, and its goodbye.

    Args:
        first (int): The offset where the batch starts.
        count (int): How many events it has.

    Returns:
        list[bytes]: The bytes of each step, in order.
    """
    names = (
        b"user\0postgres\0database\0postgres\0application_name\0saver\0client_encoding\0UTF8\0\0"
    )
    events = b"".join(run(b"event", str(at).encode(), at) for at in range(first, first + count))
    group = events + run(b"offset", first + count, b"quakes", first) + SYNC
    question = run(b"question", b"quakes") + SYNC
    enter = message(b"", struct.pack(">i", 3 << 16) + names)
    return [enter, prepared(), question, BEGIN, group, COMMIT, question, message(b"X", b"")]


def answers(first: int, count: int) -> dict[str, bytes]:
    """
    Writes what a server that is well answers in each step.

    Args:
        first (int): The offset where the batch starts.
        count (int): How many events it has.

    Returns:
        dict[str, bytes]: The bytes of each answer, by the name of its step.
    """
    key = message(b"K", struct.pack(">ii", 7, 9))
    return {
        "enter": message(b"R", struct.pack(">i", 0)) + SETTING + key + READY,
        "prepare": PARSED * 3 + READY,
        "question": BOUND + row(first) + done("SELECT 1") + READY,
        "begin": PARSED + BOUND + done("BEGIN") + OPEN,
        "group": (BOUND + done("INSERT 0 1")) * count + BOUND + done("UPDATE 1") + OPEN,
        "commit": PARSED + BOUND + done("COMMIT") + READY,
        "again": BOUND + row(first + count) + done("SELECT 1") + READY,
    }


@dataclass
class Case(check_connect.Case):
    """One run of the program, the server that it meets, and how it must end."""

    says: dict[str, bytes] = field(default_factory=dict)  # in place of the right answers
    cut: int | None = None  # after so many bytes, the server leaves
    silent: str = ""  # the step that gets no answer
    late: dict[str, float] = field(default_factory=dict)  # seconds before an answer
    slow: float = 0  # seconds after each byte of the answer to COMMIT
    limits: tuple[int, int] = (5000, 5000)
    count: int = 2
    other: str | None = None  # the name of a second question
    asks: tuple[str, ...] = ()  # the names to ask, in place of the usual steps
    commands: tuple[str, ...] = ()
    steps: int | None = None  # how many requests the server must get
    header_only: bool = False  # nothing after a wrong size may be asked for
    got: list[bytes] = field(default_factory=list)


def steps_of(case: Case) -> tuple[str, ...]:
    """
    Lists the steps that the server answers.

    Args:
        case (Case): The run.

    Returns:
        tuple[str, ...]: Their names, in order.
    """
    return (*STEPS[:2], *case.asks) if case.asks else STEPS


def stages(says: dict[str, bytes]) -> Iterator[tuple[int, str]]:
    """
    Says, for each cut of the answers, how the program must end.

    Args:
        says (dict[str, bytes]): The answers, by the name of their step.

    Yields:
        tuple[int, str]: After how many bytes the server leaves, and what the program must say, as a
            regular expression.
    """
    ends, total = {}, 0
    for step in STEPS:
        total += len(says[step])
        ends[step] = total
    told = ends["group"] + len(PARSED + BOUND + done("COMMIT"))
    for cut in range(ends["again"]):
        if cut < ends["prepare"]:
            yield cut, f"not open: {BROKE}"
        elif cut < ends["question"]:
            yield cut, BROKE
        elif cut < ends["group"]:
            yield cut, f"offset 0; not saved: {BROKE}"
        elif cut < told:
            yield cut, f"offset 0; not known: {BROKE}"
        elif cut < ends["commit"]:
            yield cut, "offset 0; saved, and closed"
        else:
            yield cut, f"offset 0; saved; {BROKE}"


def cases() -> list[Case]:
    """
    Lists every run.

    Returns:
        list[Case]: The cases, with one for each byte of the right answers.
    """
    right = answers(0, 2)
    whole = "offset 0; saved; offset 2"
    group = (BOUND + done("INSERT 0 1")) * 2 + BOUND
    commit = PARSED + BOUND
    noisy = {name: NOTICE + SETTING + said for name, said in right.items()}
    huge = b"D" + struct.pack(">I", LIMIT + 1)
    return [
        Case("all goes well", whole, steps=8),
        Case("notices and settings before each answer", whole, says=noisy, steps=8),
        Case("EINTR in one wait", whole, inject="poll:error=EINTR:when=1"),
        Case("no events", "offset 0", count=0, steps=4),
        # Before there is a connection.
        Case("nobody listens", "not open: lost 111", listens="no"),
        Case("nobody answers", "not open: timed out", listens="full", limits=(400, 400)),
        Case("a question that writes", "not open: not a question", sockets=0, steps=0,
             commands=("INSERT INTO event VALUES ($1, $2)", "delete from progress")),
        Case("a command that is not allowed", "not open: not prepared", sockets=0, steps=0,
             commands=("COMMIT",)),
        Case("a password", "not open: password 10",
             says={"enter": message(b"R", struct.pack(">i", 10) + b"SCRAM-SHA-256\0\0")}, steps=1),
        Case("an error at the start", "not open: FATAL 57P03",
             says={"enter": refusal("FATAL", "57P03")}, steps=1),
        Case("a command that PostgreSQL refuses", "not open: ERROR 42P01",
             says={"prepare": refusal("ERROR", "42P01") + READY}, steps=2),
        # The answer to the question.
        Case("no row", "0 rows", says={"question": BOUND + done("SELECT 0") + READY}, count=0),
        Case("a row with NULL", "null",
             says={"question": BOUND + row(None) + done("SELECT 1") + READY}, count=0),
        Case("fewer rows than it says", "unexpected",
             says={"question": BOUND + row(0) + done("SELECT 2") + READY}, steps=3),
        # Which question: only the ones of the list, by their names.
        Case("two questions, in any order", "offset 1000; offset 0; offset 0; offset 1000",
             asks=("second", "question", "question", "second"), other="second", count=0, steps=7),
        Case("a name that no question has", "offset 0; no question", asks=("question", "nobody"),
             count=0, steps=3),
        Case("the name of a command", "no question", asks=("event",), count=0, steps=2),
        Case("the start of a name", "no question", asks=("quest",), count=0, steps=2),
        Case("a question with an empty name", "not open: not prepared", other="", sockets=0,
             steps=0),
        # Messages that are none.
        Case("a size below 4", "size 3 of 65536 in 90", header_only=True,
             says={"question": b"Z" + struct.pack(">i", 3) + right["question"]}),
        Case("a size above the limit", "size 65537 of 65536 in 68", header_only=True,
             says={"question": huge + bytes(100)}),
        Case("the largest size, in COMMIT", "offset 0; not known: size 4294967295 of 65536 in 67",
             says={"commit": commit + b"C" + b"\xff" * 4 + bytes(100)}, header_only=True),
        Case("a kind that nobody knows", "offset 0; not saved: unreadable",
             says={"begin": message(b"G", b"\0\0\0") + right["begin"]}),
        # The transaction: what PostgreSQL may say.
        Case("no transaction after BEGIN", "offset 0; not saved: unexpected",
             says={"begin": PARSED + BOUND + done("BEGIN") + READY}, steps=4),
        Case("an event that is there already", "offset 0; not saved: ERROR 23505",
             says={"group": BOUND + refusal("ERROR", "23505") + FAILED}, steps=5),
        Case("an offset that somebody moved", "offset 0; not saved: command 2 changed 0 rows",
             says={"group": group + done("UPDATE 0") + OPEN}, steps=5),
        Case("one answer fewer", "offset 0; not saved: unexpected",
             says={"group": BOUND + done("INSERT 0 1") + OPEN}, steps=5),
        Case("ROLLBACK for COMMIT", "offset 0; not saved: rolled back",
             says={"commit": commit + done("ROLLBACK") + READY}, steps=6),
        Case("an ERROR for COMMIT", "offset 0; not saved: ERROR 23505",
             says={"commit": commit + refusal("ERROR", "23505") + READY}, steps=6),
        Case("a FATAL for COMMIT", "offset 0; not known: FATAL 57P01",
             says={"commit": refusal("FATAL", "57P01")}, steps=6),
        Case("something else for COMMIT", "offset 0; not known: unexpected",
             says={"commit": commit + done("SELECT 1") + READY}, steps=6),
        # COMMIT that does not go out, or only in part.
        Case("COMMIT is refused by Linux", "offset 0; not known: lost 32", steps=5,
             inject="sendto:error=EPIPE:when=6"),
        # Linux says that it took 10 bytes, and it took none: the server gets the last 35.
        Case("a part of COMMIT", f"offset 0; not known: ({BROKE}|timed out)", limits=(5000, 400),
             inject="sendto:retval=10:when=6"),
        Case("BEGIN is refused by Linux", "offset 0; not saved: lost 32", steps=3,
             inject="sendto:error=EPIPE:when=4"),
        # Time: one limit for everything, which nothing renews.
        Case("no answer to the commands", "offset 0; not saved: timed out", silent="group",
             limits=(5000, 400), seconds=(0.4, 1.5)),
        Case("no answer to COMMIT", "offset 0; not known: timed out", silent="commit",
             limits=(5000, 400), seconds=(0.4, 1.5)),
        Case("COMMIT answered a byte at a time", "offset 0; not known: timed out", slow=0.05,
             limits=(5000, 400), seconds=(0.4, 1.5)),
        Case("two halves of the opening, both late", "not open: timed out", limits=(500, 500),
             late={"enter": 0.35, "prepare": 0.35}, seconds=(0.5, 1.2)),
        Case("two halves of a transaction, both late", "offset 0; not saved: timed out",
             limits=(5000, 500), late={"begin": 0.35, "group": 0.35}, seconds=(0.5, 1.2)),
        # SIGTERM: it stops the opening and the question at once, and a transaction ends first.
        Case("SIGTERM in the opening", "not open: signal", silent="enter", signal_after=0.4),
        Case("SIGTERM in the question", "signal", silent="question", signal_after=0.4),
        Case("SIGTERM in the commands", "offset 0; saved; signal", late={"group": 0.8},
             signal_after=0.4, steps=6),
        Case("SIGTERM in COMMIT", "offset 0; saved; signal", late={"commit": 0.8},
             signal_after=0.4, steps=6),
        # Descriptors, with room for 32: one that is left open each time ends in error 24.
        Case("2,000 refused", "not open: lost 111", listens="no", times=2000, seconds=(0, 30)),
        Case("500 cut in COMMIT", f"offset 0; not known: {BROKE}", times=500, seconds=(0, 30),
             says={"commit": b""}),
        Case("500 that save", whole, times=500, seconds=(0, 30)),
        *(Case(f"cut after {cut} bytes", outcome, cut=cut) for cut, outcome in stages(right)),
    ]  # fmt: skip


def read_request(client: socket.socket, is_first: bool) -> bytes:
    """
    Reads the messages of one step: the first one alone, or until a Sync or a goodbye.

    Args:
        client (socket.socket): The connection.
        is_first (bool): Whether it is the first message, which has no letter before its size.

    Returns:
        bytes: The bytes, or fewer if the client left.
    """
    request = b""
    while True:
        header = check_connect.read_exactly(client, 4 if is_first else 5)
        if len(header) < 4:
            return request
        body = check_connect.read_exactly(client, struct.unpack(">I", header[-4:])[0] - 4)
        request += header + body
        if is_first or header[:1] in b"SX":
            return request


def hold(case: Case, step: str) -> None:
    """
    Waits before the answer to a step, and says so to who sends the signal.

    Args:
        case (Case): The run.
        step (str): The name of the step.
    """
    if step == case.silent or step in case.late:
        case.held.set()
    time.sleep(case.late.get(step, 0))


def answers_of(case: Case) -> dict[str, bytes]:
    """
    Writes what the server answers in each step of a case.

    Args:
        case (Case): The run.

    Returns:
        dict[str, bytes]: The bytes, by the name of their step.
    """
    said = answers(0, case.count)
    if case.other:
        said["prepare"] = PARSED + said["prepare"]
        said[case.other] = BOUND + row(1000) + done("SELECT 1") + READY
    return said | case.says


def talk(client: socket.socket, case: Case) -> None:
    """
    Answers each step, until the client leaves or the server has to.

    Args:
        client (socket.socket): The connection.
        case (Case): The run. It keeps each request.
    """
    said = answers_of(case)
    left = case.cut if case.cut is not None else sys.maxsize
    for step in steps_of(case):
        request = read_request(client, step == "enter")
        if not request or left == 0:
            return
        case.got.append(request)
        if request[:1] == b"X" and step != "enter":
            return
        hold(case, step)
        if step == case.silent:
            client.recv(1)
            return
        answer = said.get(step, b"")[:left]
        left -= len(answer)
        size = 1 if case.slow and step == "commit" else len(answer) or 1
        for at in range(0, len(answer), size):
            client.sendall(answer[at : at + size])
            time.sleep(case.slow)
        if left == 0 or not answer:
            return
    if last := read_request(client, False):
        case.got.append(last)


def serve(listener: socket.socket, case: Case) -> None:
    """
    Takes one client after the other, until the listener closes.

    Args:
        listener (socket.socket): What takes the connections.
        case (Case): The run.
    """
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        with client, contextlib.suppress(OSError):
            talk(client, case)


@contextlib.contextmanager
def place_to_connect(case: Case) -> Iterator[int]:
    """
    Opens the fake server, or a place where nobody answers, and closes it at the end.

    Args:
        case (Case): The run.

    Yields:
        int: The port to connect to.
    """
    if case.listens != "yes":
        with check_connect.place_to_connect(case) as port:
            yield port
        return
    with socket.create_server(("127.0.0.1", 0), backlog=64) as listener:
        server = threading.Thread(target=serve, args=(listener, case))
        server.start()
        yield listener.getsockname()[1]
        listener.shutdown(socket.SHUT_RDWR)
        server.join()


def command(program: str, port: int, case: Case, folder: Path) -> list[str]:
    """
    Writes the command: the program, below `strace` if it runs only once.

    Args:
        program (str): The path of the program.
        port (int): Where it connects.
        case (Case): The run.
        folder (Path): Where `strace` writes the calls.

    Returns:
        list[str]: The words of the command.
    """
    numbers = (port, *case.limits, 0, case.count, case.times)
    questions = ["", "", "", " ".join(case.asks)] if case.asks or case.other is not None else []
    if case.other is not None:
        questions.append(case.other)
    plain = [program, *map(str, numbers), *case.commands, *questions]
    if case.times > 1:
        return ["prlimit", f"--nofile={check_connect.FEW_DESCRIPTORS}", *plain]
    inject = [f"--inject={case.inject}"] if case.inject else []
    trace = f"trace={check_connect.CALLS}"
    return ["strace", "-qq", "-o", str(folder / "calls"), "-e", trace, *inject, *plain]


def check_waits(case: Case, calls: list[str]) -> None:
    """
    Checks who hears the signals: `open` and `read` do, and `save` and the goodbye do not.

    Args:
        case (Case): The run. It gets what is wrong.
        calls (list[str]): The lines of `strace`.
    """
    deaf, sent = False, 0
    for call in calls:
        if call.startswith("poll("):
            deaf = "{fd=-1}" in call
        elif call.startswith("sendto("):
            sent += 1
            # BEGIN, the commands and COMMIT are the fourth, the fifth and the sixth. Then comes the
            # question again, and the goodbye.
            should = (not case.asks and 4 <= sent <= 6) or '"X\\0\\0\\0\\4"' in call
            if deaf != should:
                case.problems.append(f"it waited for the wrong descriptors before {call[:40]}")


def check_sent(case: Case) -> None:
    """
    Checks that the requests are those of the other program, each byte, in the same order.

    Args:
        case (Case): The run. It gets what is wrong.
    """
    wanted = requests(0, case.count)
    if case.count == 0:
        wanted = [*wanted[:3], wanted[-1]]
    if case.asks:
        asked = [run(name.encode(), b"quakes") + SYNC for name in case.asks]
        wanted = [wanted[0], prepared(other=case.other), *asked, wanted[-1]]
    if case.times == 1 and case.got != wanted[: len(case.got)]:
        case.problems.append(f"it sent {case.got}")
    if case.steps is not None and len(case.got) != case.steps:
        case.problems.append(f"the server got {len(case.got)} requests")


def check(program: str, case: Case) -> str:
    """
    Runs one case. What is wrong goes to the case.

    Args:
        program (str): The path of the program.
        case (Case): The run.

    Returns:
        str: What the program said, and how long it took.
    """
    with place_to_connect(case) as port, tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        start = time.monotonic()
        process = subprocess.Popen(
            command(program, port, case, folder),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        code, said = check_connect.ended(process, case)
        seconds = time.monotonic() - start
        log = folder / "calls"
        calls = log.read_text().splitlines() if log.exists() else None
    if code != 0 or not re.fullmatch(f"{case.outcome}; same descriptors: true", said):
        case.problems.append(f"it ended with {said!r} and exit code {code}")
    if not case.seconds[0] <= seconds <= case.seconds[1]:
        case.problems.append(f"it took {seconds:.3f} s")
    if "retval" not in case.inject:
        check_sent(case)
    if calls is not None:
        check_connect.check_calls(case, calls)
        if not case.inject:
            check_waits(case, calls)
        last = "".join([call for call in calls if call.startswith("recvfrom(")][-1:])
        if case.header_only and not re.search(r", 5, .* = 5$", last):
            case.problems.append(f"it asked for more after a wrong size: {last}")
    return f"{said}, {seconds:.3f} s"


def main() -> int:
    """
    Runs every case, and shows each one, but of the cuts only the wrong ones.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.
    """
    program = os.path.abspath(sys.argv[1])
    every = cases()
    with ThreadPoolExecutor(max_workers=6) as pool:
        lines = list(pool.map(lambda case: check(program, case), every))
    failures = [case for case in every if case.problems]
    for case, line in zip(every, lines, strict=True):
        if case.problems or case.cut is None:
            print(f"{'WRONG' if case.problems else 'ok'}: {case.name}: {line}")
        for problem in case.problems:
            print(f"    {problem}")
    cuts = sum(case.cut is not None for case in every)
    print(f"{len(every) - len(failures)} of {len(every)} cases, {cuts} of them cuts")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
