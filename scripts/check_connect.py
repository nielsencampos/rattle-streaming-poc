"""Runs the client's proved `open` against a fake broker on this computer, and checks how it ends.

The proof says which system calls the client makes, and what it does with each answer. This says
that Linux answers as the specification supposes: a refused connection, one that nobody answers, one
that opens and drops, and one that Linux makes from a socket to itself. `strace` shows the calls and
gives the answers that a server can't provoke, and `gdb` changes the answer of a `connect` that was
made. Needs both, and takes less than a minute.
"""

import contextlib
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

CALLS = "socket,connect,poll,getsockopt,getsockname,setsockopt,sendto,recvfrom,close"
FEW_DESCRIPTORS = 32
HUNG_AFTER_S = 60.0
# How long a program may take to get to the step where the signal comes.
HELD_WITHIN_S = 20.0
TOPIC = "quakes"
OPEN = "open, port 9092"
START, PLACE = 1, 2


@dataclass
class Broker:
    """What the fake broker answers. A `None` in place of an answer closes the connection."""

    versions: list[tuple[int, int, int]] = field(
        default_factory=lambda: [(1, 4, 18), (2, 1, 11), (3, 0, 13), (18, 0, 5)]
    )
    versions_code: int = 0
    refusal: list[tuple[int, int, int]] | None = None
    topic: str = TOPIC
    topic_code: int = 0
    partition: int = 0
    code: int = 0
    leader: int = 1
    brokers: tuple[int, ...] = (1,)
    offsets: tuple[tuple[int, int], ...] = ((0, 7), (0, 42))
    wrong_number: int | None = None
    closes_at: int | None = None
    resets_at: int | None = None
    asked: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class Case:
    """One run of the program, the broker that it meets, and how it must end."""

    name: str
    outcome: str
    broker: Broker = field(default_factory=Broker)
    ask: int = 0
    times: int = 1
    listens: str = "yes"
    inject: str = ""
    connect_gives: int | None = None
    signal_after: float | None = None
    seconds: tuple[float, float] = (0, 2)
    requests: list[int] | None = None
    sockets: int = 1
    left_open: bool = False
    problems: list[str] = field(default_factory=list)
    # Set when the program gets to the step where the signal has to come.
    held: threading.Event = field(default_factory=threading.Event, init=False)


TWO = (1, 2)
CASES = [
    # The three ways of having no connection, each with its step.
    Case("nobody listens", "connect: lost 111", listens="no"),
    Case("nobody answers", "connect: timed out", listens="full", seconds=(9.99, 11)),
    Case("it opens and drops", "request 18: (closed|lost 104)", Broker(closes_at=0)),
    Case("closed after ApiVersions is asked", "request 18: closed", Broker(closes_at=18)),
    Case("closed after Metadata is asked", "request 3: closed", Broker(closes_at=3)),
    Case("closed after ListOffsets is asked", "request 2: closed", Broker(closes_at=2), START),
    Case("reset after ApiVersions is asked", "request 18: lost 104", Broker(resets_at=18)),
    Case("reset after Metadata is asked", "request 3: lost 104", Broker(resets_at=3)),
    Case("SIGTERM in the connect", "connect: signal", listens="full", signal_after=0.4),
    # What a `connect` that was made says: at once, in progress as usual, or interrupted.
    Case("it connects", OPEN, requests=[18, 3]),
    Case("it connects at once", OPEN, requests=[18, 3], connect_gives=0, seconds=(0, 9)),
    Case("EINTR in the connect", OPEN, requests=[18, 3], connect_gives=-4, seconds=(0, 9)),
    # What no server can provoke.
    Case("no socket", "connect: defect 24", inject="socket:error=EMFILE:when=2", sockets=0),
    Case("no file", "connect: lost 23", inject="socket:error=ENFILE:when=2", sockets=0),
    Case("no port to connect from", "connect: lost 99", inject="connect:error=EADDRNOTAVAIL"),
    Case("a connect that is not allowed", "connect: defect 13", inject="connect:error=EACCES"),
    Case("EINTR in 1,000 waits", OPEN, inject="poll:error=EINTR:when=1..1000"),
    Case("EINTR in one wait", OPEN, inject="poll:error=EINTR:when=1"),
    Case("no memory for the wait", "connect: lost 12", inject="poll:error=ENOMEM"),
    Case("no SO_ERROR", "connect: lost 105", inject="getsockopt:error=ENOBUFS"),
    Case("no name", "connect: lost 105", inject="getsockname:error=ENOBUFS"),
    # `strace` answers in the place of the `close`, so here the descriptor stays open.
    Case("a close that fails", OPEN, inject="close:error=EIO:when=2+", left_open=True),
    Case(
        "a close that fails after an error",
        "connect: lost 111",
        listens="no",
        inject="close:error=EINTR:when=2+",
        left_open=True,
    ),
    # Descriptors, with room for 32: one that is left open each time ends in error 24.
    Case("5,000 refused", "connect: lost 111", listens="no", times=5000, seconds=(0, 30)),
    Case(
        "3,000 closed after a request",
        "request 18: closed",
        Broker(closes_at=18),
        times=3000,
        seconds=(0, 30),
    ),
    Case(
        "3,000 stopped by Metadata",
        "request 3: code 3",
        Broker(topic_code=3),
        times=3000,
        seconds=(0, 30),
    ),
    Case("3,000 that open", OPEN, times=3000, seconds=(0, 30)),
    # The number of each response.
    *(
        Case(
            f"a response of API {api} to another request",
            f"request {api}: asked {number}, came {number + 7}",
            Broker(wrong_number=api),
            START,
        )
        for number, api in ((1, 18), (2, 3), (3, 2))
    ),
    # Versions.
    Case(
        "error 35 with versions",
        "api 18: wanted 3, accepted 0 to 2",
        Broker(refusal=[(18, 0, 2)]),
        requests=[18],
    ),
    Case(
        "error 35 with none", "api 18: wanted 3, none informed", Broker(refusal=[]), requests=[18]
    ),
    Case(
        "a version of Fetch that is too old",
        "api 1: wanted 4, accepted 5 to 18",
        Broker(versions=[(1, 5, 18), (2, 1, 11), (3, 0, 13), (18, 0, 5)]),
        requests=[18],
    ),
    Case(
        "no ListOffsets at all",
        "api 2: wanted 1, none informed",
        Broker(versions=[(1, 4, 18), (3, 0, 13), (18, 0, 5)]),
        requests=[18],
    ),
    Case("another error in ApiVersions", "request 18: code 41", Broker(versions_code=41)),
    # Metadata: the error codes come before the rule of the leader.
    Case(
        "a topic with error 3, and two brokers",
        "request 3: code 3",
        Broker(topic_code=3, brokers=TWO, leader=-1),
    ),
    Case(
        "a partition with error 5, and no leader",
        "request 3: code 5",
        Broker(code=5, leader=-1, brokers=TWO),
    ),
    Case("no partition 0", "no partition 0 of 1", Broker(partition=1, brokers=TWO)),
    Case("two brokers", "2 brokers", Broker(brokers=TWO)),
    Case("no broker", "0 brokers", Broker(brokers=())),
    Case("another leader", "leader 2, broker 1", Broker(leader=2)),
    Case("another topic", "request 3: something else", Broker(topic="other")),
    # ListOffsets.
    Case("the start of the log", "starts at 7", ask=START, requests=[18, 3, 2]),
    Case("a negative offset", "offset -1", Broker(offsets=((0, -1),)), START),
    Case("an error of ListOffsets", "request 2: code 6", Broker(offsets=((6, -1),)), START),
    Case("an offset that is gone", "7 to 42: 4 gone", ask=PLACE + 3, requests=[18, 3, 2, 2]),
    Case("an offset above the end", "7 to 42: above", ask=PLACE + 43, requests=[18, 3, 2, 2]),
    Case("an offset between them", "7 to 42: between", ask=PLACE + 20, requests=[18, 3, 2, 2]),
    Case(
        "no start of the log",
        "no numbers",
        Broker(offsets=((6, -1),)),
        PLACE + 3,
        requests=[18, 3, 2],
    ),
    Case(
        "no end of the log",
        "no numbers",
        Broker(offsets=((0, 7), (6, -1))),
        PLACE + 3,
        requests=[18, 3, 2, 2],
    ),
]


def text(value: str) -> bytes:
    """
    Writes a STRING of Kafka.

    Args:
        value (str): The text.

    Returns:
        bytes: Its size, in 2 bytes, and the text.
    """
    return struct.pack(">h", len(value)) + value.encode()


def versions_answer(broker: Broker) -> bytes:
    """
    Writes the body of ApiVersions: version 3, or version 0 with error 35.

    Args:
        broker (Broker): What the broker says.

    Returns:
        bytes: The body, without the header of the response.
    """
    if broker.refusal is not None:
        entries = b"".join(struct.pack(">hhh", *entry) for entry in broker.refusal)
        return struct.pack(">hi", 35, len(broker.refusal)) + entries
    entries = b"".join(struct.pack(">hhhb", *entry, 0) for entry in broker.versions)
    head = struct.pack(">hb", broker.versions_code, len(broker.versions) + 1)
    return head + entries + struct.pack(">ib", 0, 0)


def place_answer(broker: Broker) -> bytes:
    """
    Writes the body of Metadata version 4, for one topic with one partition.

    Args:
        broker (Broker): What the broker says.

    Returns:
        bytes: The body, without the header of the response.
    """
    nodes = b"".join(
        struct.pack(">i", node) + text("kafka") + struct.pack(">ih", 9092, -1)
        for node in broker.brokers
    )
    one = struct.pack(">hiiii", broker.code, broker.partition, broker.leader, 0, 0)
    topic = struct.pack(">h", broker.topic_code) + text(broker.topic) + struct.pack(">bi", 0, 1)
    return (
        struct.pack(">ii", 0, len(broker.brokers))
        + nodes
        + text("cluster")
        + struct.pack(">ii", 1, 1)
        + topic
        + one
    )


def offset_answer(broker: Broker, request: bytes) -> bytes:
    """
    Writes the body of ListOffsets version 1: the start, or the end.

    Args:
        broker (Broker): What the broker says.
        request (bytes): The request, which ends with the time that it asks for: -2 for the start.

    Returns:
        bytes: The body, without the header of the response.
    """
    (timestamp,) = struct.unpack(">q", request[-8:])
    code, offset = broker.offsets[0 if timestamp == -2 else -1]
    one = struct.pack(">iihqq", 1, broker.partition, code, -1, offset)
    return struct.pack(">i", 1) + text(broker.topic) + one


def answer(broker: Broker, api: int, request: bytes) -> bytes:
    """
    Writes the body of the answer to a request.

    Args:
        broker (Broker): What the broker says.
        api (int): The number of the request: 18 for ApiVersions, 3 for Metadata, and any other is
            ListOffsets.
        request (bytes): The request.

    Returns:
        bytes: The body, without the header of the response.
    """
    if api == 18:
        return versions_answer(broker)
    return place_answer(broker) if api == 3 else offset_answer(broker, request)


def read_exactly(client: socket.socket, size: int) -> bytes:
    """
    Reads bytes until there are enough, or until the end.

    Args:
        client (socket.socket): The connection.
        size (int): How many bytes.

    Returns:
        bytes: This many bytes, or as many as there were before the end.
    """
    data = b""
    while len(data) < size and (part := client.recv(size - len(data))):
        data += part
    return data


def talk(client: socket.socket, broker: Broker) -> None:
    """
    Answers each request until the client leaves, or until the broker has to drop it.

    Args:
        client (socket.socket): The connection.
        broker (Broker): What it answers, and at which request it closes. It keeps each request that
            came.
    """
    while header := read_exactly(client, 4):
        request = read_exactly(client, struct.unpack(">i", header)[0])
        api, version, number = struct.unpack(">hhi", request[:8])
        broker.asked.append((api, version))
        if broker.resets_at == api:
            client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        if api in (broker.closes_at, broker.resets_at):
            return
        body = answer(broker, api, request)
        shown = number + 7 if broker.wrong_number == api else number
        client.sendall(struct.pack(">ii", len(body) + 4, shown) + body)


def serve(listener: socket.socket, broker: Broker) -> None:
    """
    Takes one client after the other, until the listener closes.

    Args:
        listener (socket.socket): Where the clients come in.
        broker (Broker): What each one gets.
    """
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        with client, contextlib.suppress(OSError):
            if broker.closes_at != 0:
                talk(client, broker)


def connecting(port: int) -> set[str]:
    """
    Looks for the sockets that wait for an answer from a port.

    They are a set, and not a count: Linux may give the same row more than once.

    Args:
        port (int): The port, on 127.0.0.1.

    Returns:
        set[str]: The address of each one, as Linux writes it.
    """
    rows = [line.split() for line in Path("/proc/net/tcp").read_text().splitlines()[1:]]
    return {row[1] for row in rows if row[2:4] == [f"0100007F:{port:04X}", "02"]}


@contextlib.contextmanager
def full(port: int, came: Callable[[], None]) -> Iterator[None]:
    """
    Fills the queue of a listener, so that nobody else gets in, and tells when one more tries.

    Args:
        port (int): Where the listener is.
        came (Callable[[], None]): What to call when one more tries to get in.

    Yields:
        None: Nothing. The queue is full until the end of the block.
    """
    with contextlib.ExitStack() as stack:
        for _ in range(4):
            waiting = stack.enter_context(socket.socket())
            waiting.setblocking(False)
            waiting.connect_ex(("127.0.0.1", port))
        before, over = connecting(port), threading.Event()

        def watch() -> None:
            """Looks until one more tries, or nobody needs to know."""
            while not over.wait(0.01):
                if connecting(port) - before:
                    came()
                    return

        watcher = threading.Thread(target=watch)
        watcher.start()
        try:
            yield
        finally:
            over.set()
            watcher.join()


@contextlib.contextmanager
def place_to_connect(case: Case) -> Iterator[int]:
    """
    Gives a port where a broker answers, where nobody listens, or where nobody accepts.

    Args:
        case (Case): Says which of the three, and has the broker.

    Yields:
        int: The port.
    """
    with contextlib.ExitStack() as stack:
        if case.listens == "no":
            # The port is taken and nobody listens: no other program gets it meanwhile.
            holder = stack.enter_context(socket.socket())
            holder.bind(("127.0.0.1", 0))
            yield holder.getsockname()[1]
            return
        listener = stack.enter_context(socket.create_server(("127.0.0.1", 0), backlog=0))
        port: int = listener.getsockname()[1]
        if case.listens == "full":
            stack.enter_context(full(port, case.held.set))
        else:
            listener.listen(64)
            server = threading.Thread(target=serve, args=(listener, case.broker))
            server.start()
            stack.callback(server.join)
            stack.callback(listener.shutdown, socket.SHUT_RDWR)
        yield port


def command(program: str, port: int, case: Case, folder: Path) -> list[str]:
    """
    Writes the command: the program, below `strace` or `gdb` if the case needs one.

    Args:
        program (str): The path of the program.
        port (int): Where it connects.
        case (Case): What the program does, and what is around it.
        folder (Path): Where `strace` writes the calls, or where the commands of `gdb` go.

    Returns:
        list[str]: The words of the command.
    """
    plain = [program, str(port), str(case.ask), str(case.times)]
    if case.connect_gives is not None:
        script = folder / "gdb"
        steps = ["catch syscall connect", "run", "continue"]
        # A second `connect` would stop it here, and then it says nothing.
        steps += [f"set $rax = {case.connect_gives}", "continue"]
        script.write_text("\n".join(steps))
        return ["gdb", "-q", "-batch", "-nx", "-x", str(script), "--args", *plain]
    if case.times > 1:
        return ["prlimit", f"--nofile={FEW_DESCRIPTORS}", *plain]
    inject = [f"--inject={case.inject}"] if case.inject else []
    return ["strace", "-qq", "-o", str(folder / "calls"), "-e", f"trace={CALLS}", *inject, *plain]


def check_calls(case: Case, calls: list[str]) -> None:
    """
    Checks the calls on each socket: at most one `connect`, and one `close`, the last call.

    Args:
        case (Case): Says how many sockets there have to be. What is wrong goes in it.
        calls (list[str]): The lines of `strace`.
    """
    starts = [at for at, call in enumerate(calls) if re.match(r"socket\(.*NONBLOCK.* = \d", call)]
    if len(starts) != case.sockets:
        case.problems.append(f"it opened {len(starts)} sockets")
    for start in starts:
        number = calls[start].rsplit("= ", 1)[1].split()[0]
        # The program itself opens another socket at the end, which may get the same number.
        until = (at for at, call in enumerate(calls) if at > start and call.startswith("socket("))
        uses = [
            call
            for call in calls[start + 1 : next(until, len(calls))]
            if re.match(rf"\w+\({number}\b", call) or f"{{fd={number}," in call
        ]
        closes = [call.startswith(f"close({number})") for call in uses]
        if closes.count(True) != 1 or not closes[-1]:
            case.problems.append(f"it closed the socket {closes.count(True)} times: {uses[-2:]}")
    if sum(call.startswith("connect(") for call in calls) > len(starts):
        case.problems.append("it called connect again")
    if any(call.startswith("poll(") and re.search(r", 0\) +=", call) for call in calls):
        case.problems.append("it waited for 0 ms, which is a turn for nothing")


def ended(process: subprocess.Popen[bytes], case: Case) -> tuple[int, str]:
    """
    Waits for the end, perhaps after a signal. A program that hangs is killed.

    Args:
        process (subprocess.Popen[bytes]): The program, or the `strace` or `gdb` above it.
        case (Case): Says when the signal goes, if there is one.

    Returns:
        tuple[int, str]: The exit code, and what it said.
    """
    if case.signal_after is not None:
        # Not only after some time: a slow program would get the signal before it is ready for it.
        case.held.wait(HELD_WITHIN_S)
        time.sleep(case.signal_after)
        children = Path(f"/proc/{process.pid}/task/{process.pid}/children").read_text().split()
        for child in children[:1]:  # none, if it ended before its time
            os.kill(int(child), signal.SIGTERM)
    try:
        said = process.communicate(timeout=HUNG_AFTER_S)[1]
    except subprocess.TimeoutExpired:
        # Also the program below `strace` or `gdb`, which would keep the pipe open.
        os.killpg(process.pid, signal.SIGKILL)
        said = process.communicate()[1]
    return process.returncode, said.decode(errors="replace").strip()


def run(program: str, case: Case) -> str:
    """
    Runs one case. What is wrong goes in the case.

    Args:
        program (str): The path of the program.
        case (Case): The case.

    Returns:
        str: A line about it.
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
        code, said = ended(process, case)
        seconds = time.monotonic() - start
        log = folder / "calls"
        calls = log.read_text().splitlines() if log.exists() else None
    same = str(not case.left_open).lower()
    wanted = f"{case.outcome}; {case.times - 1} tries before, same descriptors: {same}"
    if code != 0 or not re.search(wanted, said):
        case.problems.append(f"it ended with {said!r} and exit code {code}")
    if not case.seconds[0] <= seconds <= case.seconds[1]:
        case.problems.append(f"it took {seconds:.3f} s")
    if case.requests is not None and [api for api, _ in case.broker.asked] != case.requests:
        case.problems.append(f"the broker was asked for {case.broker.asked}")
    if calls is not None:
        check_calls(case, calls)
    return f"{case.outcome}, {seconds:.3f} s"


def is_free(port: int) -> bool:
    """
    Says whether a server can take a port now, as Kafka takes its own.

    Args:
        port (int): The port, on 127.0.0.1.

    Returns:
        bool: True if it can.
    """
    try:
        socket.create_server(("127.0.0.1", port)).close()
    except OSError:
        return False
    return True


def check_itself(program: str) -> tuple[str, list[str]]:
    """
    Connects to a port where nobody listens, until Linux connects the socket to itself.

    That only happens at the ports that Linux gives to clients. Then a server must be able to take
    the port at once, which it can't for a minute after a usual `close`. The clients of other cases
    leave ports taken in the same way, so this runs before them, at a port that is free.

    Args:
        program (str): The path of the program.

    Returns:
        tuple[str, list[str]]: A line about it, and what went wrong.
    """
    low, high = map(int, Path("/proc/sys/net/ipv4/ip_local_port_range").read_text().split())
    for port in filter(is_free, range(low + low % 2, high, 1000)):
        said = subprocess.run(
            ["prlimit", f"--nofile={FEW_DESCRIPTORS}", program, str(port), "0", "60000"],
            capture_output=True,
            text=True,
            timeout=HUNG_AFTER_S,
        ).stderr
        if said.startswith("connect: itself"):
            problems = [] if is_free(port) else ["a server could not take the port"]
            if "same descriptors: true" not in said:
                problems.append("it left a descriptor open")
            return f"port {port}, {said}", problems
    return "", ["no socket was connected to itself"]


def main() -> int:
    """
    Runs every case.

    Returns:
        int: 1 if any went wrong, or 0.
    """
    program = os.path.abspath(sys.argv[1])
    failures = 0
    line, problems = check_itself(program)
    with ThreadPoolExecutor(max_workers=6) as pool:
        lines = list(pool.map(lambda case: run(program, case), CASES))
    results = [(case.name, case.problems, line) for case, line in zip(CASES, lines, strict=True)]
    results.append(("a socket that is connected to itself", problems, line))
    for name, found, about in results:
        failures += bool(found)
        print(f"{'WRONG' if found else 'ok'}: {name}: {about}")
        for problem in found:
            print(f"    {problem}")
    print(f"{len(results) - failures} of {len(results)} cases")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
