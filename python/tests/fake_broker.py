"""
A broker with one topic of one partition, which says of itself what a test asks it to say.

It speaks just enough of the protocol of Kafka for the producer of `librdkafka`.
"""

import struct
from socketserver import BaseRequestHandler, ThreadingTCPServer
from threading import Event as Flag

from check_connect import read_exactly, text

PRODUCE, FETCH, METADATA, VERSIONS, INIT_PRODUCER = 0, 1, 3, 18, 22
# The one version of each request that it takes: all of them older than the compact formats.
TAKEN = {PRODUCE: 3, FETCH: 4, METADATA: 4, VERSIONS: 0, INIT_PRODUCER: 0}


class FakeBroker(ThreadingTCPServer):
    """
    Listens on a free port, and keeps the batches that it got.
    """

    daemon_threads = True

    def __init__(self, topic: str) -> None:
        """
        Start as a broker that is well.

        Args:
            topic (str): The only topic.
        """
        super().__init__(("127.0.0.1", 0), FakeBrokerHandler)
        self.topic = topic
        self.batches: list[bytes] = []
        self.stopping = False  # it leaves at the next question about the topic
        self.is_open = Flag()  # while it is not set, every connection is dropped
        self.is_open.set()
        self.answers = Flag()  # while it is not set, a batch gets no answer
        self.answers.set()

    @property
    def address(self) -> str:
        """
        Give its address.

        Returns:
            str: The host and the port, as `librdkafka` asks for them.
        """
        return f"127.0.0.1:{self.server_address[1]}"

    def metadata(self, about_topic: bool) -> bytes:
        """
        Say which brokers there are and who leads the topic.

        A Kafka that is stopping may say that there is no broker, and that nobody leads the topic.

        Args:
            about_topic (bool): Whether the request names the topic.

        Returns:
            bytes: The response, version 4.
        """
        leaves = self.stopping and about_topic
        host, port = "127.0.0.1", self.server_address[1]
        broker = struct.pack(">i", 1) + text(host) + struct.pack(">ih", port, -1)
        error, leader = (5, -1) if leaves else (0, 1)
        partition = struct.pack(">hiiiiii", error, 0, leader, 1, 1, 1, 1)
        topic = struct.pack(">h", error) + text(self.topic) + struct.pack(">?i", False, 1)

        if leaves:
            self.stopping = False
            self.is_open.clear()

        return b"".join(
            (
                struct.pack(">ii", 0, 0 if leaves else 1),
                b"" if leaves else broker,
                text("fake"),
                struct.pack(">i", -1 if leaves else 1),
                struct.pack(">i", 1) + topic + partition if about_topic else struct.pack(">i", 0),
            )
        )

    def produce(self, body: bytes) -> bytes:
        """
        Keep a batch, and say that it is in the log.

        Args:
            body (bytes): The request, version 3, after its header.

        Returns:
            bytes: The response.
        """
        self.batches.append(body)
        self.answers.wait()
        where = struct.pack(">i", 1) + text(self.topic) + struct.pack(">ii", 1, 0)

        return where + struct.pack(">hqqi", 0, len(self.batches), -1, 0)


class FakeBrokerHandler(BaseRequestHandler):
    """
    Answers one connection.
    """

    server: FakeBroker

    def handle(self) -> None:
        """
        Answer each request, until the client leaves or the broker drops it.
        """
        try:
            while self.server.is_open.is_set() and (size := read_exactly(self.request, 4)):
                request = read_exactly(self.request, *struct.unpack(">i", size))

                if not self.server.is_open.is_set():
                    return

                answer = request[4:8] + self.answer(request)
                self.request.sendall(struct.pack(">i", len(answer)) + answer)
        except ConnectionError:
            return

    def answer(self, request: bytes) -> bytes:
        """
        Give the response to a request, without its header.

        Args:
            request (bytes): The request, without its size.

        Returns:
            bytes: The response, after the number that repeats the one of the request.
        """
        api, version, _, client = struct.unpack_from(">hhih", request)
        body = request[10 + client :]

        if api == VERSIONS:
            ranges = [struct.pack(">hhh", key, only, only) for key, only in TAKEN.items()]
            error = 0 if version == TAKEN[VERSIONS] else 35

            return struct.pack(">hi", error, len(ranges)) + b"".join(ranges)

        if api == METADATA:
            return self.server.metadata(about_topic=struct.unpack_from(">i", body) == (1,))

        if api == INIT_PRODUCER:
            return struct.pack(">ihqh", 0, 0, 1, 0)

        return self.server.produce(body)
