"""Runs the proved PostgreSQL client with a password against a fake server on this computer.

The proof says that with a password no command goes before the right signature of the server,
whatever it answers and wherever the connection breaks. This says that Linux answers as the
specification supposes, and that the bytes are those of a second program: the server's side of
SCRAM is in Python, from `capture_scram.py`. The server cuts its answers after each byte, one run
for each, and lies in each step. In every run it counts the connections, since the client never
tries again by itself. `strace` shows the calls and gives the answers that a server can't provoke.
Needs it, and takes less than a minute. The passwords are made up.
"""

import base64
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
import check_save
from capture_scram import answer
from capture_session import message
from check_postgres import environment
from check_save import BROKE, READY, SETTING, answers, refusal, requests

PASSWORD = "made up, ~ and long"
OFFER = b"SCRAM-SHA-256\0\0"
SALT = base64.b64encode(b"sixteen bytes ok")
MORE = b"0123456789abcdefghijklmn"  # what this server adds to the random text of the client
NONCE = re.compile(rb"[A-Za-z0-9+/]{24}")
STEPS = ("offer", "first", "last")


def asks(code: int, extra: bytes = b"") -> bytes:
    """
    Writes an Authentication, the message with which the server asks for a login or accepts it.

    Args:
        code (int): What it asks for: 0 is nothing more, and 10 to 12 are the steps of SCRAM.
        extra (bytes): What comes after the code.

    Returns:
        bytes: The message.
    """
    return message(b"R", struct.pack(">i", code) + extra)


LET_IN = asks(0) + SETTING + READY


@dataclass
class Case(check_connect.Case):
    """One run of the program, the server that it meets, and how it must end.

    In the texts of the server, `NONCE` is the random text of the client, and `SIGNATURE` is the
    right last text of the server.
    """

    password: str | None = PASSWORD
    says: dict[str, bytes] = field(default_factory=dict)  # in place of the right answers
    cut: int | None = None  # after so many bytes, the server leaves
    silent: str = ""  # the step that gets no answer
    limit_ms: int = 5000
    randoms: int = 1  # how many times it asks Linux for random bytes
    steps: int | None = None  # how many messages the server must get
    connections: int = 0
    nonces: list[bytes] = field(default_factory=list)
    got: list[bytes] = field(default_factory=list)


def first_text(count: int | bytes = 4096, nonce: bytes = b"NONCE" + MORE) -> bytes:
    """
    Writes the first text of the server, in its message.

    Args:
        count (int | bytes): The number of iterations, or the bytes to put in its place.
        nonce (bytes): The random text.

    Returns:
        bytes: The message.
    """
    number = count if isinstance(count, bytes) else str(count).encode()
    return asks(11, b"r=" + nonce + b",s=" + SALT + b",i=" + number)


RIGHT = {
    "offer": asks(10, OFFER),
    "first": first_text(),
    "last": asks(12, b"SIGNATURE") + LET_IN,
}


def cases() -> list[Case]:
    """
    Lists every run.

    Returns:
        list[Case]: The cases, with one for each byte of the right answers.
    """
    shape, nonce, salt = (f"not open: exchange: {one}" for one in ("shape", "nonce", "salt"))
    no_salt = asks(11, b"r=NONCE" + MORE + b",s=,i=4096")
    wrong = refusal("FATAL", "28P01")
    # The sizes with a text of 24 bytes for `NONCE` and of 46 for `SIGNATURE`.
    total = sum(len(filled(one, b"n" * 24, b"s" * 46)) for one in RIGHT.values())
    return [
        Case("all goes well", "offset 0", steps=6),
        Case("100,000 iterations", "offset 0", says={"first": first_text(100_000)}, steps=6),
        Case("every printable byte", "offset 0", password="".join(map(chr, range(32, 127)))),
        # Before there is a connection.
        Case("an empty password", "not open: bad password", password="", sockets=0, randoms=0),
        Case("a password with an accent", "not open: bad password", password="senhá", sockets=0,
             randoms=0),
        Case("a password with a tab", "not open: bad password", password="a\tb", sockets=0,
             randoms=0),
        Case("a password with a DEL", "not open: bad password", password="a\x7f", sockets=0,
             randoms=0),
        Case("no random bytes", "not open: no random bytes", sockets=0,
             inject="getrandom:error=EAGAIN"),
        Case("17 random bytes", "not open: no random bytes", sockets=0,
             inject="getrandom:retval=17"),
        # Without a password.
        Case("a password that is not there", "not open: password 10", password=None, randoms=0,
             steps=1),
        # What the server asks for.
        Case("it asks for nothing", "not open: unproven", says={"offer": LET_IN}, steps=1),
        Case("a password in clear text", "not open: password 3", says={"offer": asks(3)}, steps=1),
        Case("a password in MD5", "not open: password 5", says={"offer": asks(5, b"salt")},
             steps=1),
        Case("only the way that needs TLS", "not open: password 10", steps=1,
             says={"offer": asks(10, b"SCRAM-SHA-256-PLUS\0\0")}),
        Case("both ways", "offset 0", says={"offer": asks(10, b"SCRAM-SHA-256-PLUS\0" + OFFER)}),
        # The first text of the server: no proof of the password goes.
        Case("another random text", nonce, says={"first": first_text(nonce=MORE)}, steps=2),
        Case("nothing added", nonce, says={"first": first_text(nonce=b"NONCE")}, steps=2),
        Case("no salt", salt, says={"first": no_salt}, steps=2),
        Case("one more part", shape, says={"first": first_text(b"4096,x=y")}, steps=2),
        Case("too few iterations", "not open: exchange: 4095 iterations", steps=2,
             says={"first": first_text(4095)}),
        Case("too many iterations", "not open: exchange: 100001 iterations", steps=2,
             says={"first": first_text(100_001)}),
        Case("let in before the proof", "not open: unproven", says={"first": LET_IN}, steps=2),
        # After the proof: no command goes.
        Case("a wrong password", "not open: FATAL 28P01", says={"last": wrong}, steps=3),
        Case("let in with no signature", "not open: unproven", says={"last": LET_IN}, steps=3),
        Case("ready with no signature", "not open: unexpected", says={"last": READY}, steps=3),
        Case("another signature", "not open: unproven", steps=3,
             says={"last": asks(12, b"v=" + base64.b64encode(bytes(32))) + LET_IN}),
        Case("more after the signature", "not open: unproven", steps=3,
             says={"last": asks(12, b"SIGNATURE=") + LET_IN}),
        Case("signed, and ready too early", "not open: unexpected", steps=3,
             says={"last": asks(12, b"SIGNATURE") + READY}),
        # Time and signals.
        *(Case(f"no answer to the step {step}", "not open: timed out", silent=step, limit_ms=400,
               seconds=(0.4, 1.5)) for step in STEPS),
        Case("no time for 100,000 iterations", "not open: timed out", limit_ms=20,
             says={"first": first_text(100_000)}),
        Case("SIGTERM in the exchange", "not open: signal", silent="last", signal_after=0.4),
        # Many times: the random text is always another, and no descriptor stays open.
        Case("200 logins", "offset 0", times=200, seconds=(0, 30)),
        Case("200 wrong passwords", "not open: FATAL 28P01", says={"last": wrong}, times=200,
             seconds=(0, 30)),
        *(Case(f"cut after {cut} bytes", f"not open: {BROKE}", cut=cut) for cut in range(total)),
    ]  # fmt: skip


def filled(text: bytes, nonce: bytes, signature: bytes) -> bytes:
    """
    Puts the two texts in a message, and corrects its size.

    Args:
        text (bytes): What the server says in a step, with `NONCE` or `SIGNATURE` in its first
            message, or with none.
        nonce (bytes): The random text of the client.
        signature (bytes): The right last text of the server.

    Returns:
        bytes: The same messages, with the texts in their places.
    """
    if b"NONCE" not in text and b"SIGNATURE" not in text:
        return text
    size = struct.unpack(">I", text[1:5])[0]
    body, rest = text[5 : size + 1], text[size + 1 :]
    body = body.replace(b"NONCE", nonce).replace(b"SIGNATURE", signature)
    return message(text[:1], body) + rest


def read_message(client: socket.socket, is_first: bool = False) -> bytes:
    """
    Reads one message.

    Args:
        client (socket.socket): The connection.
        is_first (bool): Whether it is the first message, which has no letter before its size.

    Returns:
        bytes: The bytes, or fewer if the client left.
    """
    header = check_connect.read_exactly(client, 4 if is_first else 5)
    if len(header) < 4:
        return header
    return header + check_connect.read_exactly(client, struct.unpack(">I", header[-4:])[0] - 4)


def check_start(case: Case, request: bytes) -> bytes:
    """
    Checks the first text of the client.

    Args:
        case (Case): The run. It gets the random text, and what is wrong.
        request (bytes): The message of the client.

    Returns:
        bytes: The random text of the client.
    """
    nonce = request[-24:]
    case.nonces.append(nonce)
    started = message(b"p", b"SCRAM-SHA-256\0" + struct.pack(">i", 32) + b"n,,n=,r=" + nonce)
    if request != started or not NONCE.fullmatch(nonce):
        case.problems.append(f"it began with {request!r}")
    return nonce


def check_proof(case: Case, nonce: bytes, given: bytes, proof: bytes) -> bytes:
    """
    Checks the last text of the client.

    Args:
        case (Case): The run. It gets what is wrong.
        nonce (bytes): The random text of the client.
        given (bytes): The first text of the server.
        proof (bytes): The message of the client.

    Returns:
        bytes: The right signature of the server.
    """
    wanted, signature = answer(case.password or "", b"n=,r=" + nonce, given)
    if proof != message(b"p", wanted):
        case.problems.append(f"it proved with {proof!r}")
    return signature


def enter(client: socket.socket, case: Case) -> bool:
    """
    Plays the three steps of the login.

    Args:
        client (socket.socket): The connection.
        case (Case): The run. It keeps each message, and gets what is wrong.

    Returns:
        bool: True if every step had its whole answer, so the client may go on.
    """
    said = RIGHT | case.says
    left = case.cut if case.cut is not None else sys.maxsize
    nonce = signature = given = b""
    for step in STEPS:
        request = read_message(client, step == "offer")
        if not request or left == 0:
            return False
        case.got.append(request)
        if step == "first":
            nonce = check_start(case, request)
        if step == "last":
            signature = check_proof(case, nonce, given, request)
        if step == case.silent:
            case.held.set()
            client.recv(1)
            return False
        whole = filled(said[step], nonce, signature)
        given = whole[9:]
        client.sendall(whole[:left])
        left -= len(whole[:left])
        if left == 0:
            return False
    return True


def talk(client: socket.socket, case: Case) -> None:
    """
    Lets the client in, answers its commands and its question, and hears its goodbye.

    Args:
        client (socket.socket): The connection.
        case (Case): The run. It keeps the messages of this connection only.
    """
    case.got.clear()
    if not enter(client, case):
        return
    right = answers(0, 0)
    for step in ("prepare", "question"):
        request = check_save.read_request(client, False)
        if not request:
            return
        case.got.append(request)
        client.sendall(right[step])
    if last := check_save.read_request(client, False):
        case.got.append(last)


def serve(listener: socket.socket, case: Case) -> None:
    """
    Takes one client after the other, and counts them, until the listener closes.

    Args:
        listener (socket.socket): What takes the connections.
        case (Case): The run.
    """
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        case.connections += 1
        with client, contextlib.suppress(OSError):
            talk(client, case)


@contextlib.contextmanager
def place_to_connect(case: Case) -> Iterator[int]:
    """
    Opens the fake server, and closes it at the end.

    Args:
        case (Case): The run.

    Yields:
        int: The port to connect to.
    """
    with socket.create_server(("127.0.0.1", 0), backlog=64) as listener:
        server = threading.Thread(target=serve, args=(listener, case))
        server.start()
        try:
            yield listener.getsockname()[1]
        finally:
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
    numbers = (port, case.limit_ms, 5000, 0, 0, case.times)
    plain = [program, *map(str, numbers)]
    if case.times > 1:
        return ["prlimit", f"--nofile={check_connect.FEW_DESCRIPTORS}", *plain]
    inject = [f"--inject={case.inject}"] if case.inject else []
    trace = f"trace={check_connect.CALLS},getrandom"
    return ["strace", "-qq", "-o", str(folder / "calls"), "-e", trace, *inject, *plain]


def check_sent(case: Case, said: str) -> None:
    """
    Checks the messages of the client, the random texts, how many times it connected, and that the
    program said no secret.

    Args:
        case (Case): The run. It gets what is wrong.
        said (str): What the program said.
    """
    startup, commands, question, *_, goodbye = requests(0, 0)
    if case.got and case.got[0] != startup:
        case.problems.append(f"it started with {case.got[0]!r}")
    let_in = case.outcome == "offset 0"
    if case.got[3:] != ([commands, question, goodbye] if let_in else []):
        case.problems.append(f"after the login it sent {case.got[3:]}")
    if case.steps is not None and len(case.got) != case.steps:
        case.problems.append(f"the server got {len(case.got)} messages")
    if len(set(case.nonces)) != len(case.nonces):
        case.problems.append("it used a random text twice")
    if case.connections != case.sockets * case.times:
        case.problems.append(f"it connected {case.connections} times")
    secrets = [case.password or "none", *(nonce.decode() for nonce in case.nonces)]
    if any(secret in said for secret in secrets if secret):
        case.problems.append("it said a secret")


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
            env=environment("postgres", case.password),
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
    check_sent(case, said)
    if calls is not None:
        check_connect.check_calls(case, calls)
        asked = sum(call.startswith("getrandom(") for call in calls)
        if asked != case.randoms:
            case.problems.append(f"it asked for random bytes {asked} times")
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
