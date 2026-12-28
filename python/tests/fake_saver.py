"""
Does what `rattle/tremor_pg/client/saver` does, in Python: reads the offset, saves a batch and reads
the offset again, or goes on batch after batch. The tests of the checks run it in the place of the
real one, which needs the compiler of Rattle, and break it to see that the checks notice.
"""

import base64
import os
import re
import select
import signal
import socket
import struct
import sys
import time

from capture_scram import answer
from capture_session import BEGIN, COMMIT, SYNC, message, run
from check_save import EVENT, MOVES, QUESTION, prepared, requests

LIMIT = 65_536
GOODBYE = b"X\0\0\0\4"
PASSWORD = os.environ.get("SAVER_PASSWORD")
USER = os.environ.get("SAVER_USER", "postgres")


class Ended(Exception):  # noqa: N818 (it is how a step ends, and not always an error)
    """
    Why a step ended before its time.
    """


class Line:
    """
    A connection where every wait ends, by the time or by a signal.
    """

    def __init__(self, port: int, asleep: int) -> None:
        """
        Make the socket, with nothing on the other side yet.

        Args:
            port (int): Where the server is, on 127.0.0.1.
            asleep (int): The descriptor that has something to read after a signal.
        """
        self.port, self.signals = port, [asleep]
        self.socket = socket.socket()
        self.socket.setblocking(False)
        self.deadline = 0.0

    def limit(self, milliseconds: int) -> None:
        """
        Start to count the time.

        Args:
            milliseconds (int): How long everything may take, from now on.
        """
        self.deadline = time.monotonic() + milliseconds / 1000

    def wait(self, to_write: bool = False) -> None:
        """
        Wait for the socket.

        Args:
            to_write (bool): For room to write, and not for bytes to read.

        Raises:
            Ended: If a signal came, or if the time is over.
        """
        left = max(0, self.deadline - time.monotonic())
        waiting = [] if to_write else [self.socket.fileno()]
        writing = [self.socket.fileno()] if to_write else []
        read, written, _ = select.select([*self.signals, *waiting], writing, [], left)
        if set(self.signals) & set(read):
            raise Ended("signal")
        if not read and not written:
            raise Ended("timed out")

    def connect(self) -> None:
        """
        Reach the server.

        Raises:
            Ended: If nobody is there, a signal came, or the time is over.
        """
        self.socket.connect_ex(("127.0.0.1", self.port))
        self.wait(to_write=True)
        if error := self.socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
            raise Ended(f"lost {error}")

    def say(self, request: bytes) -> None:
        """
        Send all of a request.

        Args:
            request (bytes): What to send.

        Raises:
            Ended: If a signal came, or if the time is over.
        """
        while request:
            self.wait(to_write=True)
            request = request[self.socket.send(request) :]

    def read(self, count: int) -> bytes:
        """
        Read exactly this many bytes.

        Args:
            count (int): How many.

        Returns:
            bytes: What came.

        Raises:
            Ended: If the connection was closed, a signal came, or the time is over.
        """
        read = b""
        while len(read) < count:
            self.wait()
            part = self.socket.recv(count - len(read))
            if not part:
                raise Ended("closed")
            read += part
        return read

    def hear(self) -> tuple[bytes, bytes]:
        """
        Read one message that is neither a notice nor a setting.

        Returns:
            tuple[bytes, bytes]: Its letter, and what it says.

        Raises:
            Ended: If the message is an error of PostgreSQL, is not one that may come or has a wrong
                size, or as in `read`.
        """
        while True:
            header = self.read(5)
            kind, size = header[:1], int.from_bytes(header[1:])
            if size < 4 or size > LIMIT:
                raise Ended(f"size {size} of {LIMIT} in {kind[0]}")
            body = self.read(size - 4)
            if kind not in b"RKZ12DCENS":
                raise Ended("unreadable")
            if kind == b"E":
                severity, code = (
                    body.split(letter)[1].split(b"\0")[0] for letter in (b"S", b"\0C")
                )
                raise Ended(f"{severity.decode()} {code.decode()}")
            if kind not in b"NS":
                return kind, body

    def hears(self, *wanted: bytes) -> None:
        """
        Read messages, which have to be these.

        Args:
            *wanted (bytes): The letter of each, with what it says.

        Raises:
            Ended: If another one came, or as in `hear`.
        """
        for one in wanted:
            kind, body = self.hear()
            if kind + body != one:
                raise Ended("unexpected")


def prove(line: Line, password: str, nonce: bytes) -> None:
    """
    Enter with a password, and check the signature of the server.

    Args:
        line (Line): The connection.
        password (str): The password.
        nonce (bytes): The random text of this connection.

    Raises:
        Ended: If the server asks for something else, says something that is not good or does not
            know the password, or as in `say` and `hear`.
    """
    code, offer = authentication(line)
    if code != 10 or b"SCRAM-SHA-256" not in offer.split(b"\0"):
        raise Ended(f"password {code}" if code else "unproven")
    bare = b"n=,r=" + nonce
    line.say(message(b"p", b"SCRAM-SHA-256\0" + struct.pack(">i", 32) + b"n,," + bare))
    code, given = authentication(line)
    if code != 11:
        raise Ended("unproven")
    check_given(given, nonce)
    proof, signature = answer(password, bare, given)
    line.say(message(b"p", proof))
    if authentication(line) != (12, signature) or authentication(line)[0]:
        raise Ended("unproven")


def authentication(line: Line) -> tuple[int, bytes]:
    """
    Read one message about the entry.

    Args:
        line (Line): The connection.

    Returns:
        tuple[int, bytes]: Its number, and what comes after it.

    Raises:
        Ended: If the message is about something else, or as in `hear`.
    """
    kind, body = line.hear()
    if kind != b"R":
        raise Ended("unexpected")
    return int.from_bytes(body[:4]), body[4:]


def check_given(given: bytes, nonce: bytes) -> None:
    """
    Refuse a first text of the server that is not good.

    Args:
        given (bytes): The text.
        nonce (bytes): The random text of this connection.

    Raises:
        Ended: If its shape, its random text, its salt or its count is wrong.
    """
    parts = re.fullmatch(rb"r=([^,]+),s=([^,]*),i=([1-9][0-9]*)", given)
    if not parts:
        raise Ended("exchange: shape")
    if not parts[1].startswith(nonce) or parts[1] == nonce:
        raise Ended("exchange: nonce")
    if not parts[2]:
        raise Ended("exchange: salt")
    if not 4096 <= int(parts[3]) <= 100_000:
        raise Ended(f"exchange: {int(parts[3])} iterations")


def startup() -> bytes:
    """
    Write the first message, with the user of the variable, and what `SAVER_BY_INDEX` asks.

    Returns:
        bytes: The message.
    """
    body = requests(0, 0)[0][4:].replace(b"user\0postgres", b"user\0" + USER.encode())
    if "SAVER_BY_INDEX" in os.environ:
        body = body.replace(
            b"application_name", b"options\0-c enable_seqscan=off\0application_name"
        )
    return message(b"", body)


def questions() -> list[str]:
    """
    List the names of the questions that the connection has.

    Returns:
        list[str]: The usual one, and the one of the arguments, if there is one.
    """
    return ["question", *sys.argv[11:]]


def enter(line: Line, sent: list[bytes], nonce: bytes) -> None:
    """
    Enter and prepare the commands.

    Args:
        line (Line): The connection.
        sent (list[bytes]): What to send in each step.
        nonce (bytes): The random text of this connection.

    Raises:
        Ended: If the server did not let it in, or did not take the commands, or as in `connect`,
            `say` and `hear`.
    """
    line.connect()
    line.say(sent[0])
    if PASSWORD is not None:
        prove(line, PASSWORD, nonce)
    while (heard := line.hear())[0] != b"Z":
        code = int.from_bytes(heard[1][:4])
        if heard[0] == b"R" and code:
            raise Ended(f"password {code}")
    line.say(sent[1])
    line.hears(b"1", b"1", *[b"1"] * len(questions()), b"ZI")


def ask(line: Line, request: bytes) -> str:
    """
    Ask for the offset.

    Args:
        line (Line): The connection.
        request (bytes): The question.

    Returns:
        str: What came.

    Raises:
        Ended: If the answer is not one of a question, or as in `say` and `hear`.
    """
    line.say(request)
    line.hears(b"2")
    rows = []
    while (message := line.hear())[0] == b"D":
        rows.append(message[1])
    if message != (b"C", b"SELECT %d\0" % len(rows)):
        raise Ended("unexpected")
    line.hears(b"ZI")
    if len(rows) != 1:
        return f"{len(rows)} rows"
    size = struct.unpack(">i", rows[0][2:6])[0]
    return "null" if size < 0 else f"offset {struct.unpack('>q', rows[0][6:])[0]}"


def store(line: Line, first: int, count: int) -> None:
    """
    Send BEGIN and the commands.

    Args:
        line (Line): The connection.
        first (int): The number of the first event.
        count (int): How many there are.

    Raises:
        Ended: If a command did not change one row, or the answer is not one of a command, or as in
            `say` and `hear`.
    """
    line.say(BEGIN)
    line.hears(b"1", b"2", b"CBEGIN\0", b"ZT")
    line.say(requests(first, count)[4])
    for at in range(count + 1):
        line.hears(b"2")
        kind, body = line.hear()
        tag = body[:-1].decode()
        if kind != b"C":
            raise Ended("unexpected")
        if not tag.endswith(" 1"):
            raise Ended(f"command {at} changed {tag.split()[-1]} rows")
    line.hears(b"ZT")


def commit(line: Line) -> str:
    """
    Send COMMIT, and say how it ended.

    Args:
        line (Line): The connection.

    Returns:
        str: How it ended.
    """
    told = False
    try:
        line.say(COMMIT)
        line.hears(b"1", b"2")
        _, body = line.hear()
        if body == b"ROLLBACK\0":
            return "not saved: rolled back"
        if body != b"COMMIT\0":
            return "not known: unexpected"
        told = True
        line.hears(b"ZI")
    except (Ended, OSError) as error:
        why = reason(error)
        if told:
            return "saved, and closed"
        return f"not saved: {why}" if why.startswith("ERROR") else f"not known: {why}"
    return "saved"


def reason(error: Exception) -> str:
    """
    Say why something broke.

    Args:
        error (Exception): What was raised.

    Returns:
        str: The reason.
    """
    return f"lost {error.errno}" if isinstance(error, OSError) else str(error)


def save(line: Line, first: int, count: int, limit: int) -> str:
    """
    Save the batch, with no signal that stops it.

    Args:
        line (Line): The connection.
        first (int): The number of the first event.
        count (int): How many there are.
        limit (int): How long it may take, in milliseconds.

    Returns:
        str: How it ended.
    """
    signals, line.signals = line.signals, []
    line.limit(limit)
    try:
        store(line, first, count)
    except (Ended, OSError) as error:
        return f"not saved: {reason(error)}"
    said = commit(line)
    line.signals = signals
    return said


def start(asleep: int) -> tuple[Line | None, str]:
    """
    Open a connection with the commands of the arguments.

    Args:
        asleep (int): The descriptor of the signals.

    Returns:
        tuple[Line | None, str]: The connection, or why there is none.
    """
    others = [*sys.argv[7:], "", "", ""]
    event, question, moves = (
        other.encode() or usual
        for other, usual in zip(others, (EVENT, QUESTION, MOVES), strict=False)
    )
    if not question.lower().startswith(b"select"):
        return None, "not open: not a question"
    if "" in questions():
        return None, "not open: not prepared"
    if not event.lower().startswith(b"insert"):
        return None, "not open: not prepared"
    if PASSWORD is not None and not re.fullmatch(r"[ -~]+", PASSWORD):
        return None, "not open: bad password"
    nonce = base64.b64encode(os.getrandom(18))
    line = Line(int(sys.argv[1]), asleep)
    line.limit(int(sys.argv[2]))
    try:
        enter(line, [startup(), prepared(event, question, moves, *sys.argv[11:])], nonce)
    except (Ended, OSError) as error:
        line.socket.close()
        return None, f"not open: {reason(error)}"
    return line, ""


def leave(line: Line) -> None:
    """
    Say goodbye, also after a signal.

    Args:
        line (Line): The connection.

    Raises:
        Ended: If the time is over. No signal stops this.
    """
    line.signals = []
    line.say(GOODBYE)


def offset_now(line: Line, name: str = "question") -> str:
    """
    Ask one of the questions, with a new time limit.

    Args:
        line (Line): The connection.
        name (str): The name of the question.

    Returns:
        str: What came.

    Raises:
        Ended: If no question has the name, or as in `ask`.
    """
    if name not in questions():
        raise Ended("no question")
    line.limit(int(sys.argv[2]))
    return ask(line, run(name.encode(), b"quakes") + SYNC)


def once(asleep: int) -> str:
    """
    Go through all the steps.

    Args:
        asleep (int): The descriptor of the signals.

    Returns:
        str: How each step ended.
    """
    save_ms, first, count = map(int, sys.argv[3:6])
    line, said = start(asleep)
    if line is None:
        return said
    try:
        for name in ("".join(sys.argv[10:11]) or "question").split(" "):
            said += "; " if said else ""
            said += offset_now(line, name)
        if count:
            said += f"; {save(line, first, count, save_ms)}"
            if not said.endswith("; saved"):
                return said
            said += "; "
            said += offset_now(line)
        leave(line)
    except (Ended, OSError) as error:
        said += reason(error)
    finally:
        line.socket.close()
    return said


def go_on(asleep: int) -> str:
    """
    Save batches from the offset that is there up to the one of the arguments, and say each one.

    Args:
        asleep (int): The descriptor of the signals.

    Returns:
        str: How it ended.
    """
    save_ms, end, count = map(int, sys.argv[3:6])
    line, said = start(asleep)
    if line is None:
        return said
    try:
        while (first := int((said := offset_now(line)).split()[1])) < end:
            how = save(line, first, count, save_ms)
            if how.startswith("saved"):
                sys.stderr.write(f"saved {first + count}\n")
                sys.stderr.flush()
            if how != "saved":
                return "closed" if how.startswith("saved") else f"from {first}: {how}"
        leave(line)
    except (Ended, OSError) as error:
        return reason(error)
    finally:
        line.socket.close()
    return said


def main() -> None:
    """
    Go through the steps as many times as the arguments say, or go on if they say 0, and tell how
    the last one ended.
    """
    asleep, awake = os.pipe()
    os.set_blocking(awake, False)
    signal.set_wakeup_fd(awake)
    signal.signal(signal.SIGTERM, lambda *_: None)
    before = os.dup(0)
    os.close(before)
    times = int(sys.argv[6])
    said = "" if times else go_on(asleep)
    for _ in range(times):
        said = once(asleep)
    after = os.dup(0)
    sys.stderr.write(f"{said}; same descriptors: {str(before == after).lower()}")
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
