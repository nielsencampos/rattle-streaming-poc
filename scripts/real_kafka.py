"""What `check_kafka.py` needs around the client: brokers of its own, and eyes that are not ours.

The brokers are the image of `docker/docker-compose.yml`, by digest, only on 127.0.0.1, with nothing
of the project's data. What is in a log is said by `librdkafka`, a client in C, and, where its word
is not enough, by `kafka-dump-log.sh`, which reads the files of the broker. A relay keeps the bytes
that go between a client and its broker.
"""

import contextlib
import os
import re
import socket
import struct
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from confluent_kafka import Consumer, KafkaError, Message, Producer, TopicPartition
from confluent_kafka.admin import (  # type: ignore[attr-defined]
    AdminClient,
    AlterConfigOpType,
    ConfigEntry,
    ConfigResource,
)
from confluent_kafka.cimpl import TIMESTAMP_NOT_AVAILABLE, KafkaException, NewTopic

from capture_kafka import exchange, string
from check_run import crc32c, varint

COMPOSE = Path(__file__).resolve().parent.parent / "docker" / "docker-compose.yml"
BIN, DATA = "/opt/kafka/bin", "/var/lib/kafka/data"
START_LIMIT_S = 90.0
READ_LIMIT_S = 30.0
LAST_LINES = 60

# The time, the key and the value of a record. Any of them may be missing.
type Raw = tuple[int | None, bytes | None, bytes | None]


def image() -> str:
    """
    Finds the image of Kafka that the project uses.

    Returns:
        str: Its name, its tag and its digest.
    """
    found = re.search(r"apache/kafka:\S+@sha256:[0-9a-f]{64}", COMPOSE.read_text())
    assert found is not None
    return found[0]


def docker(*arguments: str) -> str:
    """
    Runs Docker.

    Args:
        *arguments (str): What to run.

    Returns:
        str: What it printed.

    Raises:
        RuntimeError: If it fails, with what it said.
    """
    done = subprocess.run(["docker", *arguments], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"docker {arguments[0]}: {done.stderr or done.stdout}")
    return done.stdout


def last_words(name: str) -> str:
    """
    Asks Docker how a container is, and for the end of its log. It never fails, since it is asked
    after another failure.

    Args:
        name (str): The name of the container.

    Returns:
        str: What Docker said, also if it is an error.
    """
    texts = []
    for command in (
        ("inspect", "--format={{json .State}}", name),
        ("logs", f"--tail={LAST_LINES}", name),
    ):
        done = subprocess.run(
            ["docker", *command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        texts.append(done.stdout)
    return "".join(texts)


def free_ports(count: int) -> list[int]:
    """
    Finds ports that nobody uses.

    Args:
        count (int): How many.

    Returns:
        list[int]: The ports, all different. Somebody else may take one before it is used.
    """
    with contextlib.ExitStack() as stack:
        listeners = [stack.enter_context(socket.socket()) for _ in range(count)]
        for listener in listeners:
            listener.bind(("127.0.0.1", 0))
        return [listener.getsockname()[1] for listener in listeners]


def line_of(message: Message) -> str:
    """
    Writes a record as the reader does, from what `librdkafka` says of it.

    Args:
        message (Message): The record, with no error.

    Returns:
        str: The offset, the time, the key, the value and the headers, with a line break.
    """

    def shown(data: bytes | str | None) -> str:
        """
        Writes some bytes in hexadecimal, or what says that there are none.

        Args:
            data (bytes | str | None): The bytes.

        Returns:
            str: The text.
        """
        return (
            "-" if data is None else f"x{(data.encode() if isinstance(data, str) else data).hex()}"
        )

    kind, time_ms = message.timestamp()
    when = "-" if kind == TIMESTAMP_NOT_AVAILABLE else str(time_ms)
    parts = [str(message.offset()), when, shown(message.key()), shown(message.value())]
    parts += [f"{shown(key)}:{shown(value)}" for key, value in list(message.headers() or [])]
    return " ".join(parts) + "\n"


def batch_of(records: list[Raw]) -> bytes:
    """
    Writes a batch with any time, key and value, which no producer would do.

    Args:
        records (list[Raw]): The records, at least one. Their offsets follow each other.

    Returns:
        bytes: The bytes, as Kafka keeps them.
    """

    def data(content: bytes | None) -> bytes:
        """
        Writes bytes that may be null.

        Args:
            content (bytes | None): The bytes, or None.

        Returns:
            bytes: Their size and them, or the size -1.
        """
        return varint(-1) if content is None else varint(len(content)) + content

    times = [-1 if time_ms is None else time_ms for time_ms, _, _ in records]
    body = b""
    for index, (_, key, value) in enumerate(records):
        inside = b"\0" + varint(times[index] - times[0]) + varint(index)
        inside += data(key) + data(value) + varint(0)
        body += varint(len(inside)) + inside
    last = len(records) - 1
    head = struct.pack(">hiqqqhii", 0, last, times[0], max(times), -1, -1, -1, len(records))
    checked = head + body
    return struct.pack(">qiibI", 0, len(checked) + 9, 0, 2, crc32c(checked)) + checked


@dataclass
class Truth:
    """What is in a partition, as somebody else read it: where it starts and ends, and each line."""

    low: int
    high: int
    lines: list[tuple[int, str]]

    def kept(self, offset: int, start: int = 0) -> str:
        """
        Writes the whole file of a reader that saved all from one offset to before another.

        Args:
            offset (int): Where the reader stopped.
            start (int): Where it started.

        Returns:
            str: The text of the file: the offset, and a line for each record.
        """
        lines = (line for at, line in self.lines if start <= at < offset)
        return f"{offset}\n" + "".join(lines)


@dataclass
class Dump:
    """What `kafka-dump-log.sh` says of the files: each batch, and the offset of each record."""

    batches: list[dict[str, str]]
    records: list[tuple[int, str]]


def address_of(port: int) -> dict[str, str | int | float | bool]:
    """
    Says where a broker of this computer is. Only in IPv4: Docker does not open the port on ::1, and
    `librdkafka` may drop a request when one address of `localhost` refuses it.

    Args:
        port (int): The port of the broker.

    Returns:
        dict[str, str | int | float | bool]: The settings for `librdkafka`.
    """
    return {
        "bootstrap.servers": f"127.0.0.1:{port}",
        "broker.address.family": "v4",
        "log_level": 0,
    }


@dataclass
class Broker:
    """One Kafka in a container."""

    name: str
    port: int
    admin: AdminClient

    @property
    def address(self) -> dict[str, str | int | float | bool]:
        """
        Says where it is, for `librdkafka`, which says nothing by itself: a broker is killed here.

        Returns:
            dict[str, str | int | float | bool]: The settings.
        """
        return address_of(self.port)

    def wait_ready(self) -> None:
        """
        Waits until it answers.

        Raises:
            KafkaException: If it does not answer in `START_LIMIT_S` seconds. The end of its log
                goes with it, since the container is deleted soon after.
        """
        late = time.monotonic() + START_LIMIT_S
        while True:
            try:
                self.admin.list_topics(timeout=2)
                return
            except KafkaException as error:
                if time.monotonic() > late:
                    error.add_note(last_words(self.name))
                    raise
                time.sleep(0.3)

    def topics(self) -> set[str]:
        """
        Lists the topics that there are. It asks for all, which creates none.

        Returns:
            set[str]: Their names.
        """
        return set(self.admin.list_topics(timeout=10).topics)

    def topic(self, name: str, **config: str) -> str:
        """
        Creates a topic that keeps all. Each case has a name of its own.

        Args:
            name (str): The name.
            **config (str): Its settings, with `_` in the place of the points. A name with points
                also works.

        Returns:
            str: The same name.
        """
        kept = {"retention.ms": "-1"} | {
            key.replace("_", "."): value for key, value in config.items()
        }
        self.admin.create_topics([NewTopic(name, 1, 1, config=kept)])[name].result(20)
        return name

    def set_config(self, topic: str, **config: str) -> None:
        """
        Changes the configuration of a topic.

        Args:
            topic (str): The topic.
            **config (str): The settings that change, with `_` in the place of the points.
        """
        entries = [
            ConfigEntry(key.replace("_", "."), value, incremental_operation=AlterConfigOpType.SET)
            for key, value in config.items()
        ]
        resource = ConfigResource(ConfigResource.Type.TOPIC, topic, incremental_configs=entries)
        self.admin.incremental_alter_configs([resource])[resource].result(20)

    def delete_before(self, topic: str, offset: int) -> None:
        """
        Deletes the records before an offset, by DeleteRecords.

        Args:
            topic (str): The topic.
            offset (int): The first one that stays.
        """
        place = TopicPartition(topic, 0, offset)
        self.admin.delete_records([place])[place].result(20)

    def producer(self, **config: str | int | Callable[[KafkaError], None]) -> Producer:
        """
        Makes a producer.

        Args:
            **config (str | int | Callable[[KafkaError], None]): Its settings, with `_` in the place
                of the points, and its callbacks.

        Returns:
            Producer: The producer, which waits for nothing before it sends, unless the settings say
                so.
        """
        # The callbacks are the only names with `_`.
        named = {
            key if callable(value) else key.replace("_", "."): value
            for key, value in config.items()
        }
        return Producer({**self.address, "linger.ms": 0, **named})

    def consumer(self, topic: str, **config: str | int) -> Consumer:
        """
        Makes a consumer of `librdkafka`, at the start of a topic.

        Args:
            topic (str): What it reads.
            **config (str | int): Its settings, with `_` in the place of the points.

        Returns:
            Consumer: The consumer, which tells when it gets to the end.
        """
        named = {key.replace("_", "."): value for key, value in config.items()}
        fixed = {"group.id": "independent", "enable.auto.commit": False}
        shown = {"enable.partition.eof": True, "isolation.level": "read_uncommitted"}
        consumer = Consumer({**self.address, **fixed, **shown, **named})
        consumer.assign([TopicPartition(topic, 0, 0)])
        return consumer

    def truth(self, topic: str, **config: str | int) -> Truth:
        """
        Reads a whole topic with `librdkafka`, also what was aborted.

        Args:
            topic (str): The topic.
            **config (str | int): Other settings for the consumer.

        Returns:
            Truth: Where the log starts and ends, and its records.

        Raises:
            RuntimeError: If it does not get to the end in time, or if there is an error.
        """
        lines: list[tuple[int, str]] = []
        consumer = self.consumer(topic, auto_offset_reset="earliest", **config)
        try:
            late = time.monotonic() + READ_LIMIT_S
            while (message := consumer.poll(READ_LIMIT_S)) is not None:
                error = message.error()
                if error and error.code() == KafkaError._PARTITION_EOF:
                    low, high = consumer.get_watermark_offsets(TopicPartition(topic, 0), 10)
                    return Truth(low, high, lines)
                if error or time.monotonic() > late:
                    break
                offset = message.offset()
                assert offset is not None
                lines.append((offset, line_of(message)))
        finally:
            consumer.close()
        raise RuntimeError(f"{topic}: librdkafka did not get to the end")

    def write(self, topic: str, batch: bytes) -> int:
        """
        Sends the bytes of a batch as they are, by Produce version 3.

        Args:
            topic (str): Where it goes.
            batch (bytes): The bytes.

        Returns:
            int: The error that Kafka gave, or 0.

        Raises:
            ConnectionError: As in `exchange`.
        """
        head = struct.pack(">hhi", 0, 3, 1) + string("check") + struct.pack(">hhi", -1, -1, 9000)
        where = struct.pack(">i", 1) + string(topic) + struct.pack(">iii", 1, 0, len(batch))
        late, code = time.monotonic() + 10, 3
        # A new topic takes a moment to have a leader: until then, errors 3 and 6.
        while code in (3, 6) and time.monotonic() < late:
            answer = exchange(self.port, head + where + batch)
            (code,) = struct.unpack_from(">h", answer, 4 + 4 + 2 + len(topic) + 4 + 4)
        return int(code)

    def together(self, topic: str, records: list[Raw]) -> None:
        """
        Writes records in one batch, always. A producer of `librdkafka` may divide them on a busy
        computer, whatever its `linger.ms`: `flush` does not wait for it.

        Args:
            topic (str): Where they go.
            records (list[Raw]): The time, the key and the value of each one.

        Raises:
            ConnectionError: As in `Broker.write`.
            RuntimeError: If Kafka refuses the batch.
        """
        if code := self.write(topic, batch_of(records)):
            raise RuntimeError(f"{topic}: Kafka refused a batch, with error {code}")

    def fill(self, topic: str, records: list[Raw]) -> None:
        """
        Writes records as they are, each one in its batch if there are few.

        Args:
            topic (str): Where they go.
            records (list[Raw]): The time, the key and the value of each one.

        Raises:
            ConnectionError: As in `Broker.together`.
            RuntimeError: If Kafka refuses a batch.
        """
        size = 1 if len(records) < 200 else 500
        for start in range(0, len(records), size):
            self.together(topic, records[start : start + size])

    def run(self, tool: str, *arguments: str) -> str:
        """
        Runs a tool of Kafka inside the container.

        Args:
            tool (str): The name of its file, such as `kafka-topics.sh`.
            *arguments (str): Its options, but for the address of the server.

        Returns:
            str: What it printed.

        Raises:
            RuntimeError: As in `docker`.
        """
        server = f"--bootstrap-server=localhost:{self.port}"
        return docker("exec", self.name, f"{BIN}/{tool}", server, *arguments)

    def quota(self, bytes_per_second: int) -> None:
        """
        Limits how much each client may read.

        Args:
            bytes_per_second (int): How many bytes.

        Raises:
            RuntimeError: As in `Broker.run`.
        """
        change = ["--alter", "--add-config", f"consumer_byte_rate={bytes_per_second}"]
        self.run("kafka-configs.sh", *change, "--entity-type=clients", "--entity-default")

    def dump(self, topic: str) -> Dump:
        """
        Reads the files of a topic, with the tool that comes with Kafka.

        Args:
            topic (str): The topic.

        Returns:
            Dump: Its batches and its records.

        Raises:
            RuntimeError: If the files could not be read, three times in a row.
        """
        files = f"$(echo {DATA}/{topic}-0/*.log | tr ' ' ,)"
        tool = f"{BIN}/kafka-dump-log.sh --print-data-log --files {files}"
        for _ in range(3):
            # The broker may delete a file between its name and its reading.
            with contextlib.suppress(RuntimeError):
                said = docker("exec", self.name, "sh", "-c", tool)
                break
        else:
            raise RuntimeError(f"{topic}: its files could not be read")
        batches = [
            dict(re.findall(r"(\w+): (\S+)", line))
            for line in said.splitlines()
            if line.startswith("baseOffset")
        ]
        records = re.findall(r"^\| offset: (\d+) .*?(?:payload: (.*))?$", said, re.MULTILINE)
        return Dump(batches, [(int(offset), payload) for offset, payload in records])

    def down(self, how: str) -> None:
        """
        Takes it down.

        Args:
            how (str): `stop`, which lets it finish, `kill`, which is `kill -9`, or `pause`.

        Raises:
            RuntimeError: As in `docker`.
        """
        docker(*(["stop", "-t", "30"] if how == "stop" else [how]), self.name)

    def up(self, how: str) -> None:
        """
        Starts it again, with the same files, or lets it go on after a `pause`.

        Args:
            how (str): How it went down.

        Raises:
            RuntimeError: As in `docker`.
        """
        docker("unpause" if how == "pause" else "start", self.name)

    def times_fenced(self) -> int:
        """
        Counts how many times Kafka marked this broker as unavailable, by its own log.

        Returns:
            int: How many times.

        Raises:
            RuntimeError: As in `docker`.
        """
        files = f"$(echo {DATA}/__cluster_metadata-0/*.log | tr ' ' ,)"
        tool = f"{BIN}/kafka-dump-log.sh --cluster-metadata-decoder --files {files}"
        return docker("exec", self.name, "sh", "-c", tool).count('"fenced":1}')


def settings(port: int, controller: int, host: bool) -> dict[str, str | int]:
    """
    Chooses the settings of a broker: as in the project, but it creates topics, and cleans soon.

    Args:
        port (int): Where the clients connect.
        controller (int): Where the controller listens.
        host (bool): Whether it has no network of its own.

    Returns:
        dict[str, str | int]: The settings, without the `KAFKA_` of their names.
    """
    here = "127.0.0.1"
    return {
        "NODE_ID": 1,
        "PROCESS_ROLES": "broker,controller",
        "CONTROLLER_QUORUM_VOTERS": f"1@{here}:{controller}",
        "CONTROLLER_LISTENER_NAMES": "CONTROLLER",
        # In a container with its own network, it has to listen on the address of the container.
        "LISTENERS": f"PLAINTEXT://{here if host else ''}:{port},CONTROLLER://{here}:{controller}",
        "ADVERTISED_LISTENERS": f"PLAINTEXT://{here}:{port}",
        "LISTENER_SECURITY_PROTOCOL_MAP": "PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT",
        "LOG_DIRS": DATA,
        "AUTO_CREATE_TOPICS_ENABLE": "true",
        "OFFSETS_TOPIC_REPLICATION_FACTOR": 1,
        "TRANSACTION_STATE_LOG_REPLICATION_FACTOR": 1,
        "TRANSACTION_STATE_LOG_MIN_ISR": 1,
        "LOG_INITIAL_TASK_DELAY_MS": 500,
        "LOG_CLEANER_BACKOFF_MS": 500,
        "LOG_RETENTION_CHECK_INTERVAL_MS": 500,
        "HEAP_OPTS": "-Xms256m -Xmx512m",
    }


@contextlib.contextmanager
def broker(name: str, host: bool = False) -> Iterator[Broker]:
    """
    Starts a broker, and takes it away at the end with its files.

    With `host` it has no network of its own, so nothing of Docker is between it and a client.

    Args:
        name (str): The end of the name of its container.
        host (bool): Whether it has no network of its own.

    Yields:
        Broker: The broker, which already answers.

    Raises:
        RuntimeError: As in `docker`.
        KafkaException: As in `Broker.wait_ready`.
    """
    port, controller = free_ports(2)
    named = f"tremor-check-kafka-{os.getpid()}-{name}"
    network = ["--network=host"] if host else ["-p", f"127.0.0.1:{port}:{port}"]
    values = settings(port, controller, host).items()
    env = [f"--env=KAFKA_{key}={value}" for key, value in values]
    try:
        docker("run", "-d", "--name", named, *network, *env, image())
        admin = AdminClient(address_of(port))
        started = Broker(named, port, admin)
        started.wait_ready()
        yield started
    finally:
        docker("rm", "-fv", named)


# ---- The bytes between a client and its broker


@dataclass
class Talk:
    """The bytes of one connection, each way."""

    sent: bytearray = field(default_factory=bytearray)
    came: bytearray = field(default_factory=bytearray)


def framed(data: bytes) -> list[bytes]:
    """
    Cuts the bytes of one side in messages. One that is not whole yet is left out.

    Args:
        data (bytes): What one side sent.

    Returns:
        list[bytes]: The messages, without their sizes.
    """
    messages, at = [], 0
    while at + 4 <= len(data):
        (size,) = struct.unpack_from(">i", data, at)
        if at + 4 + size > len(data):
            break
        messages.append(data[at + 4 : at + 4 + size])
        at += 4 + size
    return messages


def cut_at_end(response: bytes) -> bool:
    """
    Says if a response of Fetch version 4 ends in the middle of a batch.

    Args:
        response (bytes): The response, without its size.

    Returns:
        bool: True if the last batch is not whole.
    """
    (topics,) = struct.unpack_from(">i", response, 8)
    if not topics:
        return False
    (name,) = struct.unpack_from(">h", response, 12)
    # After the name: how many partitions, which one, the error, the end of the log twice, and the
    # aborted transactions, 16 bytes each.
    at = 14 + name + 4 + 4 + 2 + 8 + 8
    (aborted,) = struct.unpack_from(">i", response, at)
    data = response[at + 4 + 16 * max(aborted, 0) + 4 :]
    while len(data) >= 12:
        (size,) = struct.unpack_from(">i", data, 8)
        if 12 + size > len(data):
            break
        data = data[12 + size :]
    return bool(data)


@dataclass
class Relay:
    """Stands between a client and a broker, and keeps what goes by."""

    port: int
    talks: list[Talk] = field(default_factory=list)

    def asked(self, api: int) -> list[tuple[bytes, bytes | None]]:
        """
        Looks for the requests to an API.

        Args:
            api (int): The number of the API.

        Returns:
            list[tuple[bytes, bytes | None]]: Each request, with its response, or None if none came
                whole.
        """
        found: list[tuple[bytes, bytes | None]] = []
        for talk in self.talks:
            requests, answers = framed(bytes(talk.sent)), framed(bytes(talk.came))
            answered = [*answers, *[None] * (len(requests) - len(answers))]
            pairs = zip(requests, answered, strict=True)
            found += [(asked, came) for asked, came in pairs if asked[:2] == struct.pack(">h", api)]
        return found


def pump(
    source: socket.socket,
    target: socket.socket,
    kept: bytearray,
    old: bytes = b"",
    new: bytes = b"",
) -> None:
    """
    Move bytes from one side to the other until one of them ends.

    Args:
        source (socket.socket): Where they come from.
        target (socket.socket): Where they go.
        kept (bytearray): Gets all that goes by.
        old (bytes): What to look for in each piece, or nothing.
        new (bytes): What takes its place, with the same length.
    """
    with contextlib.suppress(OSError):
        while data := source.recv(1 << 16):
            data = data.replace(old, new) if old else data
            kept += data
            target.sendall(data)
    for side in (source, target):
        with contextlib.suppress(OSError):
            side.shutdown(socket.SHUT_RDWR)


@contextlib.contextmanager
def relay(target: int, leads: bool = False) -> Iterator[Relay]:
    """
    Give a relay to a port of this machine.

    Args:
        target (int): The port of the broker.
        leads (bool): Whether the broker says that it is at the port of the relay. `librdkafka` goes
            on to the address that the broker gives, and would leave the relay. Without it, nothing
            that goes by is changed.

    Yields:
        Relay: The relay, which already takes connections.
    """
    pumps: list[threading.Thread] = []
    with contextlib.ExitStack() as stack:
        listener = stack.enter_context(socket.create_server(("127.0.0.1", 0)))
        made = Relay(listener.getsockname()[1])
        # As it goes in a response of Metadata: the host, and then the port.
        old, new = (b"127.0.0.1" + struct.pack(">i", port) for port in (target, made.port))
        change = (old, new) if leads else ()

        def serve() -> None:
            """Joins each client to a connection of its own, until the port closes."""
            while True:
                try:
                    client, _ = listener.accept()
                except OSError:
                    return
                stack.enter_context(client)
                server = stack.enter_context(socket.create_connection(("127.0.0.1", target)))
                talk = Talk()
                made.talks.append(talk)
                for ends in ((client, server, talk.sent), (server, client, talk.came, *change)):
                    pumps.append(threading.Thread(target=pump, args=ends))
                    pumps[-1].start()

        server = threading.Thread(target=serve)
        server.start()
        yield made
        listener.shutdown(socket.SHUT_RDWR)
        server.join()
        for each in pumps:
            each.join(5)
