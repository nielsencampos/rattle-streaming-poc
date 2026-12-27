"""
Fake Reader

A small client in Python that does what the program `reader`, in Rattle, does, with the same lines.
The real one needs the compiler of Rattle, which the CI does not have, so the tests of
`check_run.py` and of `check_kafka.py` run this one, and also copies of it with a mistake.
"""

import os
import select
import signal
import socket
import struct
import sys
import time
from collections.abc import Callable
from typing import Any

path, first_offset, plan, slow = sys.argv[2], sys.argv[3], sys.argv[6], int(sys.argv[7])
port, partition, longest = int(sys.argv[1]), int(sys.argv[4]), int(sys.argv[5])
asleep, awake = os.pipe()
os.set_blocking(awake, False)
signal.set_wakeup_fd(awake)
signal.signal(signal.SIGTERM, lambda *_: None)
CLIENT = struct.pack(">h", 6) + b"tremor"
TOPIC = struct.pack(">h", len(sys.argv[8])) + sys.argv[8].encode()
MISSING = ("request 3 code 3", "request 1 code 3", "no partition")
STOPS = ("unreadable", " not ", "below", "compressed", "leader")
type Line = tuple[int, str, bytes | None]


class Fault(Exception):
    """
    What went wrong in a connection.
    """


class Over(Exception):
    """
    Why the client stops.
    """


def say(line: str) -> None:
    """
    Writes a line.

    Args:
        line (str): What to say.
    """
    print(line, file=sys.stderr, flush=True)


def crc_table() -> list[int]:
    """
    Makes the table of CRC32C, for one byte at a time.

    Returns:
        list[int]: The table.
    """
    table = list(range(256))
    for _ in range(8):
        table = [value >> 1 ^ (0x82F63B78 if value & 1 else 0) for value in table]
    return table


TABLE = crc_table()


def crc32c(data: bytes) -> int:
    """
    Gives the CRC32C of some bytes.

    Args:
        data (bytes): The bytes.

    Returns:
        int: The CRC32C.
    """
    crc = 0xFFFFFFFF
    for byte in data:
        crc = crc >> 8 ^ TABLE[(crc ^ byte) & 0xFF]
    return crc ^ 0xFFFFFFFF


class Reader:
    """
    Reads the fields of records, one after the other.
    """

    def __init__(self, data: bytes) -> None:
        """
        Starts at the first byte.

        Args:
            data (bytes): The bytes.
        """
        self.data, self.at = data, 0

    def take(self, count: int) -> bytes:
        """
        Gives the next bytes.

        Args:
            count (int): How many.

        Returns:
            bytes: The bytes.
        """
        self.at += count
        return self.data[self.at - count : self.at]

    def varint(self) -> int:
        """
        Gives the next number, in zigzag and 7 bits a byte.

        Returns:
            int: The number.
        """
        value = shift = 0
        while True:
            (byte,) = self.take(1)
            value |= (byte & 0x7F) << shift
            shift += 7
            if byte < 0x80:
                return value >> 1 ^ -(value & 1)

    def field(self) -> bytes | None:
        """
        Gives the next bytes that say their size, or none if they are null.

        Returns:
            bytes | None: The bytes.
        """
        size = self.varint()
        return None if size < 0 else self.take(size)


def shown(data: bytes | None) -> str:
    """
    Writes bytes, or null.

    Args:
        data (bytes | None): The bytes.

    Returns:
        str: The text.
    """
    return "-" if data is None else "x" + data.hex()


def records_of(body: bytes, base: int, flags: int, last: int) -> list[Line]:
    """
    Reads the records of a batch.

    Args:
        body (bytes): The batch, from the epoch of its leader on.
        base (int): Its first offset.
        flags (int): Its attributes.
        last (int): Its last offset.

    Returns:
        list[Line]: The offset, the line and the value of each record.

    Raises:
        Fault: If an offset is out of the batch, or out of order.
    """
    first, highest = struct.unpack(">qq", body[15:31])
    found: list[Line] = []
    fields = Reader(body[49:])
    lowest = base
    for _ in range(struct.unpack(">i", body[45:49])[0]):
        fields.varint()
        fields.take(1)
        when, offset = first + fields.varint(), base + fields.varint()
        if not lowest <= offset <= last:
            raise Fault(f"record {offset} not in {lowest} to {last}")
        lowest = offset + 1
        key, value = fields.field(), fields.field()
        line = f"{offset} {highest if flags & 8 else when} {shown(key)} {shown(value)}"
        for _ in range(fields.varint()):
            line += f" {shown(fields.field())}:{shown(fields.field())}"
        found.append((offset, line + "\n", value))
    return found


def records(data: bytes, start: int) -> tuple[list[Line], int]:
    """
    Reads the batches of a response. One that is cut at the end is left out.

    Args:
        data (bytes): The batches.
        start (int): The offset that was asked for.

    Returns:
        tuple[list[Line], int]: The records from there on, and the next offset, or 0.

    Raises:
        Fault: If a batch goes back, has a wrong CRC or is compressed, or as in `records_of`.
    """
    found: list[Line] = []
    after = 0
    while len(data) >= 12:
        base, size = struct.unpack(">qi", data[:12])
        if len(data) < 12 + size:
            break
        body, data = data[12 : 12 + size], data[12 + size :]
        if base < after:
            raise Fault(f"batch {base} below {after}")
        crc, flags, last = struct.unpack(">Ihi", body[5:15])
        if crc != crc32c(body[9:]):
            raise Fault("request 1 unreadable")
        if flags & 7:
            raise Fault(f"request 1 compressed by {flags & 7}")
        after = base + last + 1
        if not flags & 32:
            found += [one for one in records_of(body, base, flags, after - 1) if one[0] >= start]
    return found, after


def receive(server: socket.socket, api: int, count: int) -> bytes:
    """
    Waits for bytes, or for a signal.

    Args:
        server (socket.socket): The connection.
        api (int): What was asked.
        count (int): How many bytes.

    Returns:
        bytes: The bytes.

    Raises:
        Fault: If a signal came, the time is over, or the connection broke.
    """
    data = b""
    while len(data) < count:
        sources: list[Any] = [asleep, server]
        ready = select.select(sources, [], [], longest / 1000 + 10)[0]
        if asleep in ready:
            raise Fault(f"request {api} signal")
        if not ready:
            raise Fault(f"request {api} timed out")
        try:
            part = server.recv(count - len(data))
        except OSError as error:
            raise Fault(f"request {api} lost {error.errno}") from error
        if not part:
            raise Fault(f"request {api} closed")
        data += part
    return data


def request(server: socket.socket, sent: int, api: int, version: int, body: bytes) -> bytes:
    """
    Sends a request, and gives its response.

    Args:
        server (socket.socket): The connection.
        sent (int): The number of the request.
        api (int): What is asked.
        version (int): Which version of it.
        body (bytes): The request, after its header.

    Returns:
        bytes: The response, after its header.

    Raises:
        Fault: If a signal came, or if the server did not answer this request, as in `receive`.
    """
    message = struct.pack(">hhi", api, version, sent) + CLIENT + body
    if select.select([asleep], [], [], 0)[0]:
        raise Fault(f"request {api} signal")
    try:
        server.sendall(struct.pack(">i", len(message)) + message)
    except OSError as error:
        raise Fault(f"request {api} lost {error.errno}") from error
    (size,) = struct.unpack(">i", receive(server, api, 4))
    response = receive(server, api, size)
    (came,) = struct.unpack(">i", response[:4])
    if came != sent:
        raise Fault(f"request {api} {sent} not {came}")
    return response[4:]


def offset(server: socket.socket, sent: int, when: int) -> int:
    """
    Asks where the log starts or ends.

    Args:
        server (socket.socket): The connection.
        sent (int): The number of the request.
        when (int): -2 for the start, -1 for the end.

    Returns:
        int: The offset.

    Raises:
        Fault: If the server gave an error, or as in `request`.
    """
    asks = struct.pack(">ii", -1, 1) + TOPIC + struct.pack(">iiq", 1, 0, when)
    answer = request(server, sent, 2, 1, asks)
    code, _, found = struct.unpack(">hqq", answer[-18:])
    if code:
        raise Fault(f"request 2 code {code}")
    return int(found)


def check_leader(leader: int, brokers: list[int]) -> None:
    """
    Accepts one broker that leads, and nothing else.

    Args:
        leader (int): The leader of the partition.
        brokers (list[int]): The numbers of the brokers.

    Raises:
        Fault: If there is none, more than one, or another one leads.
    """
    if len(brokers) != 1:
        raise Fault(f"{len(brokers)} brokers")
    if leader != brokers[0]:
        raise Fault(f"leader {leader}, broker {brokers[0]}")


def announced(answer: bytes) -> int:
    """
    Reads the port of the broker, and the errors, in a response of Metadata.

    Args:
        answer (bytes): The response.

    Returns:
        int: The port.

    Raises:
        Fault: If the topic or the partition has an error, or if no single broker leads it.
    """
    fields = Reader(answer)

    def number(kind: str) -> Any:
        """
        Take a number.

        Args:
            kind (str): Its size and its sign, as `struct` writes them.

        Returns:
            Any: The number.
        """
        return struct.unpack(">" + kind, fields.take(struct.calcsize(kind)))[0]

    def text() -> None:
        """
        Skip a text.
        """
        fields.take(max(number("h"), 0))

    number("i")
    brokers = []
    where = 0
    for _ in range(number("i")):
        brokers.append(number("i"))
        text()
        where = number("i")
        text()
    text()
    number("i")
    number("i")
    if code := number("h"):
        raise Fault(f"request 3 code {code}")
    text()
    number("b")
    if not number("i"):
        raise Fault("no partition of 0")
    if code := number("h"):
        raise Fault(f"request 3 code {code}")
    number("i")
    check_leader(number("i"), brokers)
    return where


class Client:
    """
    What the client knows between two connections.
    """

    def __init__(self) -> None:
        """
        Starts from the file, if there is one.
        """
        self.lines, start = "", first_offset
        if os.path.exists(path):
            with open(path) as file:
                start, self.lines = file.read().split("\n", 1)
        self.saved = None if start == "earliest" else int(start)
        self.asked, self.calls = self.saved, 0
        self.wait, self.number = 100, 0
        self.missing: float | None = None

    def pause(self, ms: int) -> None:
        """
        Waits, or stops at a signal.

        Args:
            ms (int): How long.

        Raises:
            Over: If a signal came.
        """
        if select.select([asleep], [], [], ms / 1000)[0]:
            raise Over("signal in a wait")

    def write(self, found: list[Line], upto: int) -> None:
        """
        Changes the file, whole.

        Args:
            found (list[Line]): The new records.
            upto (int): The next offset.
        """
        self.lines += "".join(line for _, line, _ in found)
        with open(path + ".new", "w") as file:
            file.write(f"{upto}\n" + self.lines)
        os.rename(path + ".new", path)

    def save(self, found: list[Line], start: int, after: int) -> None:
        """
        Does what the plan says with the records, until all are saved.

        Args:
            found (list[Line]): The records.
            start (int): Where they start.
            after (int): The offset after them.

        Raises:
            Over: If the plan says to stop, or if a signal came in a wait.
        """
        again = 0, 500
        while found:
            say(f"save {start} {after}: {len(found)} records")
            time.sleep(slow / 1000)
            letter = plan[self.calls % len(plan)]
            self.calls += 1
            count = len(found) if letter in "sa" else 0 if letter == "z" else len(found) // 2
            if letter == "v":
                good = [(value or b"")[:1] == b"\1" for _, _, value in found]
                count = [*good, False].index(False)
            upto = after if count == len(found) else found[count][0] if count else start
            self.write(found[:count], upto)
            progress, found, start = upto > start, found[count:], upto
            self.saved = self.asked = upto
            if letter == "x" or (letter == "v" and found):
                raise Over(f"told {ord(letter)}")
            if letter in "zta":
                again = (1, 1000) if progress else (again[0] + 1, min(30000, again[1] * 2))
                say(f"again {again[0]} in {again[1]}: saved {upto}")
                self.pause(again[1])

    def fetch(self, server: socket.socket, sent: int, start: int) -> int:
        """
        Asks for records once, and saves them.

        Args:
            server (socket.socket): The connection.
            sent (int): The number of the request.
            start (int): From which offset.

        Returns:
            int: The next offset.

        Raises:
            Fault: If the response is wrong, or has an error that passes, or as in `request`.
            Over: If the offset is out of the log, or as in `save`.
        """
        part = struct.pack(">iiiib", -1, longest, 1, 65536, 0) + struct.pack(">i", 1) + TOPIC
        body = request(server, sent, 1, 4, part + struct.pack(">iiqi", 1, 0, start, 65536))
        throttle, topics = struct.unpack(">ii", body[:8])
        if not topics:
            raise Fault(f"quota {throttle}")
        name = 8 + len(TOPIC) + 8
        (code,) = struct.unpack(">h", body[name : name + 2])
        if code == 1:
            low, high = offset(server, sent + 1, -2), offset(server, sent + 2, -1)
            gone = f", {low - start} gone" if start < low else ""
            raise Over(f"out of range {low} to {high}{gone}")
        if code:
            raise Fault(f"request 1 code {code}")
        found, after = records(body[name + 26 :], start)
        self.wait, self.number, self.missing = 100, 0, None
        if after:
            self.save(found, start, after)
        return after or start

    def serve(self, server: socket.socket) -> None:
        """
        Uses one connection until it goes wrong.

        Args:
            server (socket.socket): The connection.

        Raises:
            Fault: What went wrong, always in the end.
            Over: If the client has to stop.
        """
        server.setblocking(False)
        server.connect_ex(("127.0.0.1", port))
        signalled, _, _ = select.select([asleep], [server], [], 9)
        if signalled:
            raise Fault("connect signal")
        if error := server.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
            raise Fault(f"connect lost {error}")
        server.settimeout(9)
        request(server, 1, 18, 0, b"")
        answer = request(server, 2, 3, 4, struct.pack(">i", 1) + TOPIC + b"\0")
        say(f"connected {announced(answer)}")
        sent = 3
        if self.asked is None:
            self.asked = offset(server, sent, -2)
            sent += 1
        while True:
            self.asked = self.fetch(server, sent, self.asked)
            sent += 1

    def after(self, why: str) -> None:
        """
        Waits for the next try after a fault, or stops.

        Args:
            why (str): The fault.

        Raises:
            Over: If it has to stop: after a signal, a fault that stays, or a minute with no topic.
        """
        if why.endswith("signal"):
            raise Over(f"signal in {why}")
        if any(word in why for word in STOPS) or (why.endswith(" brokers") and why[0] != "0"):
            raise Over(f"fault {why}")
        now = time.monotonic()
        self.missing = (self.missing or now) if why.startswith(MISSING) else None
        if self.missing and now - self.missing >= 60:
            raise Over(f"missing for {int((now - self.missing) * 1000)} {why}")
        wait = self.wait
        if why.startswith("quota"):
            wait = min(30000, max(wait, int(why[6:])))
        self.number += 1
        say(f"retry {self.number} in {wait}: {why}")
        self.wait = min(5000, self.wait * 2)
        self.pause(wait)

    def forever(self) -> None:
        """
        Connects again and again.

        Raises:
            Over: Always, as in `serve` and `after`: nothing else ends it.
        """
        while True:
            with socket.socket() as server:
                try:
                    self.serve(server)
                except Fault as fault:
                    why = str(fault)
            self.after(why)


def refused(saved: int | None) -> str:
    """
    Says which setting is wrong.

    Args:
        saved (int | None): Where to start.

    Returns:
        str: Why, or nothing.
    """
    if partition < 0:
        return f"refused partition {partition}"
    if saved is not None and saved < 0:
        return f"refused offset {saved}"
    return f"refused max wait {longest}" if longest < 1 else ""


def main() -> None:
    """
    Reads until something stops it, and says why.
    """
    client = Client()
    why = refused(client.saved)
    if not why:
        try:
            client.forever()
        except Over as over:
            why = str(over)
            say("stopping: " + ("told" if why.startswith("told") else why))
    none: Callable[[int | None], object] = lambda value: "none" if value is None else value  # noqa: E731
    say(f"end saved {none(client.saved)} asked {none(client.asked)}: {why}")


main()
os._exit(0)
