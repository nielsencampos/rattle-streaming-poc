"""
Tests of the producer: a small server in the place of the USGS, and the real Kafka or, for
what it cannot be asked to do, a fake one.
"""

import json
import os
import re
import signal
import subprocess
import sys
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event as Flag
from threading import Thread
from time import sleep
from typing import Any

import pytest
from confluent_kafka import Consumer, KafkaError, KafkaException, Message, Producer, TopicPartition
from confluent_kafka.admin import AdminClient
from confluent_kafka.cimpl import NewTopic

from conftest import Stack
from fake_broker import FakeBroker
from test_records import SETTINGS
from tremor_producer import main, show, source
from tremor_producer.feed import parse
from tremor_producer.publisher import IPV4, Publisher
from tremor_producer.settings import Kafka, read_kafka
from tremor_producer.source import Source

FEED = (Path(__file__).parent / "fixtures" / "feed.geojson").read_bytes()
RECORDS = parse(FEED)[0]
TOPIC = "earthquakes"  # as in docker-compose.yml
MODIFIED = "Wed, 23 Dec 2026 17:50:17 GMT"


class FakeUsgs(ThreadingHTTPServer):
    """
    Answers with a feed that a test may change, and keeps what it was asked.
    """

    def __init__(self) -> None:
        """
        Listen on a free port.
        """
        super().__init__(("127.0.0.1", 0), FakeUsgsHandler)
        self.status = 200
        self.text = FEED
        self.asked: list[str | None] = []
        self.release = Flag()

    @property
    def url(self) -> str:
        """
        Give the address of the feed.

        Returns:
            str: Its address, on the port that this server got.
        """
        return f"http://127.0.0.1:{self.server_port}/feed"


class FakeUsgsHandler(BaseHTTPRequestHandler):
    """
    Answers one request, like the server of the USGS.
    """

    server: FakeUsgs

    def do_GET(self) -> None:
        """
        Answer with the feed, with 304 if it did not change, or not at all.
        """
        since = self.headers["If-Modified-Since"]
        self.server.asked.append(since)

        if self.server.status == 0:
            self.server.release.wait(10)

            return

        self.send_response(304 if since == MODIFIED else self.server.status)
        self.send_header("Cache-Control", "public, max-age=90")
        self.send_header("Last-Modified", MODIFIED)
        self.end_headers()

        if since != MODIFIED:
            self.wfile.write(self.server.text)

    def log_message(self, format: str, *args: Any) -> None:
        """
        Keep the output of the tests clean: nothing is written.

        Args:
            format (str): What the server would write.
            *args (Any): The values for it.
        """


@pytest.fixture
def usgs() -> Iterator[FakeUsgs]:
    """
    Start the server, and stop it after the test.

    Yields:
        FakeUsgs: The server, which already answers with the feed.
    """
    with FakeUsgs() as server:
        Thread(target=server.serve_forever).start()
        yield server
        server.release.set()
        server.shutdown()


@pytest.fixture
def broker() -> Iterator[FakeBroker]:
    """
    Start a broker that does what a test asks, and stop it after the test.

    Yields:
        FakeBroker: The broker, which already takes connections.
    """
    with FakeBroker(TOPIC) as server:
        Thread(target=server.serve_forever).start()
        yield server
        server.shutdown()


@pytest.fixture
def topic(stack: Stack, monkeypatch: pytest.MonkeyPatch) -> Iterator[Stack]:
    """
    Give an empty topic, made by the command of the project, and delete it at the end.

    Args:
        stack (Stack): The containers.
        monkeypatch (pytest.MonkeyPatch): Sets the port of Kafka, for the programs.

    Yields:
        Stack: The same containers, with the topic.
    """
    stack.compose("run", "--rm", "create-topic")
    monkeypatch.setenv("TREMOR_KAFKA_PORT", stack.environment["TREMOR_KAFKA_PORT"])
    yield stack
    admin = AdminClient(
        {"bootstrap.servers": read_kafka(os.environ).servers, "broker.address.family": IPV4}
    )
    admin.delete_topics([TOPIC])[TOPIC].result(10)


def shown(capsys: pytest.CaptureFixture[str], count: int = 100) -> list[dict[str, Any]]:
    """
    Read the topic with the command that shows it.

    Args:
        capsys (pytest.CaptureFixture[str]): Reads what the command writes. What was there before is
            thrown away.
        count (int): How many messages, at most.

    Returns:
        list[dict[str, Any]]: The messages, from the oldest to the newest.
    """
    capsys.readouterr()
    show.main(["--last", str(count)])

    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_only_what_changed_is_asked_again(usgs: FakeUsgs) -> None:
    """
    The first request asks for everything, and the next one only if the feed changed.

    Args:
        usgs (FakeUsgs): The server, which keeps what each request asked.
    """
    feed = Source("feed", usgs.url, interval=60)

    assert feed.fetch() == (FEED, MODIFIED)

    feed.last_modified = MODIFIED

    assert feed.fetch() is None
    assert usgs.asked == [None, MODIFIED]
    assert feed.max_age == 90


def test_schedule() -> None:
    """
    The wait is never shorter than the cache asks, and after errors it doubles up to 15 minutes.
    """
    feed = Source("feed", "", interval=60, max_age=90)
    waits = []

    for failed in (False, *[True] * 7, False):
        feed.schedule(1000, failed=failed)
        waits.append(feed.due - 1000)

    assert waits == [90, 60, 120, 240, 480, 900, 900, 900, 90]

    feed.failures = 100_000
    feed.schedule(0, failed=True)

    assert feed.due == 900


@pytest.mark.parametrize(
    ("status", "text", "why"),
    [
        (500, FEED, "HTTPError: HTTP Error 500: Internal Server Error"),
        (200, b"<html>", "JSONDecodeError: Expecting value: line 1 column 1 (char 0)"),
        (0, b"", "TimeoutError: timed out"),
        (
            200,
            b'{"type": "made up\\nin two lines", "features": "made up"}',
            "type: Input should be 'FeatureCollection'; features: Input should be a valid list",
        ),
        (200, b'["made up"]', "Input should be a valid dictionary or instance of Feed"),
    ],
)
def test_a_feed_that_cannot_be_read(
    usgs: FakeUsgs,
    status: int,
    text: bytes,
    why: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """
    An error, a page that is not a feed and no answer at all are failures, and not crashes. The log
    says why in one line, with nothing of the feed.

    Args:
        usgs (FakeUsgs): The server, which answers wrong.
        status (int): The code of its answer, or 0 for none at all.
        text (bytes): What it answers.
        why (str): The end of the line of the log.
        monkeypatch (pytest.MonkeyPatch): Makes the wait for an answer shorter.
        caplog (pytest.LogCaptureFixture): Has the log.
    """
    monkeypatch.setattr(source, "TIMEOUT_SECONDS", 0.2)
    usgs.status, usgs.text = status, text
    feed = Source("feed", usgs.url, interval=60)

    assert not main.read_once(feed, Publisher("127.0.0.1:1", TOPIC))
    assert feed.last_modified is None
    assert [one.getMessage() for one in caplog.records] == [f"feed: could not be read: {why}"]


def test_the_same_version_goes_once(
    usgs: FakeUsgs, topic: Stack, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A feed read twice is sent once, and a new version of an event goes too.

    Args:
        usgs (FakeUsgs): The server. Its feed gets a new version of one event.
        topic (Stack): The containers, with an empty topic.
        capsys (pytest.CaptureFixture[str]): Reads the messages of the topic.
    """
    publisher = Publisher(read_kafka(os.environ).servers, TOPIC)
    feed = Source("feed", usgs.url, interval=60)

    assert main.read_once(feed, publisher)
    assert main.read_once(feed, publisher)
    assert usgs.asked == [None, MODIFIED]

    feed.last_modified = None
    usgs.text = FEED.replace(b'"updated":1798048217279', b'"updated":1798048217280')

    assert main.read_once(feed, publisher)

    messages = shown(capsys)

    assert [one["event_id"] for one in messages] == [
        *(record.event_id for record in RECORDS),
        "us7000u7xj",
    ]
    assert messages[-1]["updated"] == 1798048217280


def test_batches_are_not_compressed(topic: Stack) -> None:
    """
    What is in the disk of Kafka is what the plan asks for: no compression, and idempotence.

    Args:
        topic (Stack): The containers, where the file of the topic is read.
    """
    publisher = Publisher(read_kafka(os.environ).servers, TOPIC)
    publisher.publish(RECORDS)
    log_file = f"/var/lib/kafka/data/{TOPIC}-0/00000000000000000000.log"
    dump = topic.compose(
        "exec", "-T", "kafka", "/opt/kafka/bin/kafka-dump-log.sh", "--files", log_file
    )
    batches = [line for line in dump.splitlines() if line.startswith("baseOffset")]

    assert batches
    assert publisher.has_all(RECORDS)

    for batch in batches:
        assert "compresscodec: none" in batch
        assert "magic: 2" in batch
        assert "producerId: -1" not in batch


def test_nothing_counts_as_sent_without_kafka(
    usgs: FakeUsgs, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    With Kafka out of reach, the events stay as not sent, and the feed is asked for in full again.

    Args:
        usgs (FakeUsgs): The server, which keeps what each request asked.
        caplog (pytest.LogCaptureFixture): Has the log.
        monkeypatch (pytest.MonkeyPatch): Makes the wait for Kafka shorter.
    """
    monkeypatch.setattr("tremor_producer.publisher.FLUSH_SECONDS", 5)
    publisher = Publisher("127.0.0.1:1", TOPIC, message_timeout_ms=300)
    feed = Source("feed", usgs.url, interval=60)

    assert not main.read_once(feed, publisher)
    assert not main.read_once(feed, publisher)
    assert publisher.confirmed == set()
    assert usgs.asked == [None, None]
    assert "6 message(s) not delivered" in caplog.text


def values_in(batches: list[bytes]) -> list[int]:
    """
    Count how many times each message of the feed is in what a broker got.

    Args:
        batches (list[bytes]): The bytes of each batch.

    Returns:
        list[int]: One count for each message, in the order of the feed.
    """
    return [b"".join(batches).count(record.value) for record in RECORDS]


def test_a_producer_that_went_mute_is_replaced(
    broker: FakeBroker, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    After Kafka says that it has no brokers, the producer may never connect again, so another one
    takes its place. That it goes mute is a race, so here the broker refuses all until there is
    another producer.

    Args:
        broker (FakeBroker): The broker, which refuses all until the second producer.
        caplog (pytest.LogCaptureFixture): Has the log.
        monkeypatch (pytest.MonkeyPatch): Counts the producers, and changes the wait for Kafka.
    """
    made: list[tuple[bool, dict[str, Any]]] = []

    def make(settings: dict[str, Any]) -> Producer:
        """
        Make a producer. The broker comes back with the second one.

        Args:
            settings (dict[str, Any]): The settings of the producer, which are kept to be compared.

        Returns:
            Producer: A real one.
        """
        made.append((broker.is_open.is_set(), dict(settings)))

        if len(made) == 2:
            broker.is_open.set()

        return Producer(settings)

    monkeypatch.setattr("tremor_producer.publisher.Producer", make)
    monkeypatch.setattr("tremor_producer.publisher.FLUSH_SECONDS", 3)
    broker.stopping = True
    publisher = Publisher(broker.address, TOPIC)

    assert publisher.publish(RECORDS) == 6
    assert publisher.confirmed == set()
    assert broker.batches == []

    monkeypatch.setattr("tremor_producer.publisher.FLUSH_SECONDS", 30)

    # Twice the same message in a feed goes once.
    assert publisher.publish([*RECORDS, RECORDS[0]]) == 6
    assert publisher.has_all(RECORDS)
    assert values_in(broker.batches) == [1] * 6
    (was_open, first), (is_open, second) = made
    assert (was_open, is_open) == (True, False)
    assert first == second
    assert "6 message(s) with no answer from Kafka: using a new producer" in caplog.text


def test_an_answer_to_the_old_producer_changes_nothing(
    broker: FakeBroker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A confirmation that comes after the producer was replaced does not count, and the messages go
    again: twice in Kafka is fine, since the consumer ignores the second.

    Args:
        broker (FakeBroker): The broker, which holds its answers.
        monkeypatch (pytest.MonkeyPatch): Changes the wait for Kafka.
    """
    monkeypatch.setattr("tremor_producer.publisher.FLUSH_SECONDS", 3)
    publisher = Publisher(broker.address, TOPIC)
    broker.answers.clear()

    assert publisher.publish(RECORDS) == 6
    assert values_in(broker.batches) == [1] * 6

    broker.answers.set()
    sleep(0.5)
    publisher.producer.poll(0)

    assert publisher.confirmed == set()

    monkeypatch.setattr("tremor_producer.publisher.FLUSH_SECONDS", 30)

    assert publisher.publish(RECORDS) == 6
    assert publisher.has_all(RECORDS)
    assert values_in(broker.batches) == [2] * 6
    assert publisher.publish(RECORDS) == 0


def test_a_fatal_error_stops_the_program() -> None:
    """
    After one, this producer would never send anything again, so it does not go on in silence.
    """
    publisher = Publisher("127.0.0.1:1", TOPIC)
    fatal = KafkaError(KafkaError._FATAL, "made up", fatal=True)

    with pytest.raises(KafkaException):
        publisher.on_delivery(("id", 1), fatal, None)  # type: ignore[arg-type]

    assert publisher.confirmed == set()


def test_once_and_again(
    usgs: FakeUsgs,
    topic: Stack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Two runs in a row have no error. The second one sends everything again, and the consumer knows.

    Args:
        usgs (FakeUsgs): The server, which fails in the last run.
        topic (Stack): The containers, with an empty topic.
        capsys (pytest.CaptureFixture[str]): Reads the messages of the topic.
        monkeypatch (pytest.MonkeyPatch): Puts this server in the place of the USGS.
    """
    monkeypatch.setattr(main, "usgs_sources", lambda: [Source("feed", usgs.url, interval=60)])

    assert main.main(["--once"]) == 0
    assert main.main(["--once"]) == 0
    assert len(shown(capsys)) == 12
    assert [one["offset"] for one in shown(capsys, 2)] == [10, 11]

    usgs.status = 500

    assert main.main(["--once"]) == 1


def test_another_topic(
    usgs: FakeUsgs,
    topic: Stack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    With another name in the settings, a real Kafka gets and gives the messages there, and nothing
    goes to the usual topic, which is there too.

    Args:
        usgs (FakeUsgs): The server.
        topic (Stack): The containers, with the usual topic, which has to stay empty.
        capsys (pytest.CaptureFixture[str]): Reads the messages of the other topic.
        monkeypatch (pytest.MonkeyPatch): Sets the name of the topic, and puts this server in the
            place of the USGS.
    """
    kafka: dict[str, str | int | float | bool] = {
        "bootstrap.servers": read_kafka(os.environ).servers,
        "broker.address.family": IPV4,
    }
    admin = AdminClient(kafka)
    admin.create_topics([NewTopic("another", 1, 1)])["another"].result(10)
    monkeypatch.setenv("TREMOR_TOPIC", "another")
    monkeypatch.setattr(main, "usgs_sources", lambda: [Source("feed", usgs.url, interval=60)])

    try:
        assert main.main(["--once"]) == 0

        seen = shown(capsys)
        reader = Consumer(kafka | {"group.id": "test"})
        ends = {
            name: reader.get_watermark_offsets(TopicPartition(name, 0), 10)
            for name in (TOPIC, "another")
        }
        reader.close()
    finally:
        admin.delete_topics(["another"])["another"].result(10)

    assert ends == {TOPIC: (0, 0), "another": (0, 6)}
    assert [one["event_id"] for one in seen] == [record.event_id for record in RECORDS]


def test_it_runs_until_a_signal(
    usgs: FakeUsgs, topic: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    It reads each feed when its time comes, and SIGTERM stops it in the middle of a wait.

    Args:
        usgs (FakeUsgs): The server, which counts the requests.
        topic (Stack): The containers, with an empty topic.
        monkeypatch (pytest.MonkeyPatch): Puts this server in the place of the USGS, and leaves out
            how long an answer is good.
    """
    handlers = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    feeds = [Source("slow", usgs.url, interval=3600), Source("fast", usgs.url, interval=0.05)]
    monkeypatch.setattr(main, "usgs_sources", lambda: feeds)
    monkeypatch.setattr(Source, "remember_max_age", lambda *_: None)

    def stop_after_five_requests() -> None:
        """
        Wait for some readings, and send the signal.
        """
        while len(usgs.asked) < 5:
            sleep(0.01)

        os.kill(os.getpid(), signal.SIGTERM)

    watcher = Thread(target=stop_after_five_requests)
    watcher.start()

    try:
        assert main.main([]) == 0
    finally:
        watcher.join()

        for number, handler in handlers.items():
            signal.signal(number, handler)

    assert feeds[0].due > feeds[1].due


def test_show_a_message_that_is_not_ours(topic: Stack, capsys: pytest.CaptureFixture[str]) -> None:
    """
    Bytes that cannot be read are shown as an error, and do not hide the next message.

    Args:
        topic (Stack): The containers, with an empty topic.
        capsys (pytest.CaptureFixture[str]): Reads what the command writes.
    """
    producer = Producer(
        {"bootstrap.servers": read_kafka(os.environ).servers, "broker.address.family": IPV4}
    )
    producer.produce(TOPIC, value=b"\x02")
    producer.produce(TOPIC, value=RECORDS[0].value)
    producer.flush(10)

    assert show.main([]) == 1

    first, second = capsys.readouterr().out.splitlines()

    assert json.loads(first) == {"offset": 0, "error": "version 2 is unknown"}
    assert json.loads(second)["event_id"] == RECORDS[0].event_id


MINE = ("TREMOR_TOPIC", "TREMOR_KAFKA_PORT")
WRONG = [case for case in SETTINGS if case.get("error", "").startswith(MINE)]
RIGHT = [case for case in SETTINGS if "settings" in case]
# Only the password or the port of PostgreSQL is wrong, and the producer uses neither.
NOT_MINE = [
    case
    for case in SETTINGS
    if case not in WRONG + RIGHT and not set(MINE) & set(case["variables"])
]


@pytest.mark.parametrize("case", RIGHT + NOT_MINE, ids=lambda case: case["name"])
def test_the_shared_settings_that_are_right(case: dict[str, Any]) -> None:
    """
    The topic and the port are those of testdata/settings-v1.json, as in the consumers. What is only
    of the consumers does not stop the producer.

    Args:
        case (dict[str, Any]): One case of the shared file. Its variables are good for the producer.
    """
    wanted = case.get("settings", {"topic": TOPIC, "kafka_port": 9092})

    assert read_kafka(case["variables"]) == Kafka(wanted["topic"], wanted["kafka_port"])


@pytest.mark.parametrize("case", WRONG, ids=lambda case: case["name"])
def test_the_shared_settings_that_are_wrong(
    case: dict[str, Any],
    usgs: FakeUsgs,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    Both programs say the sentence of the consumers and leave, before the feed and before Kafka.

    Args:
        case (dict[str, Any]): One case of the shared file, with a wrong topic or a wrong port of
            Kafka.
        usgs (FakeUsgs): The server, which nobody may ask.
        monkeypatch (pytest.MonkeyPatch): Sets the variables, and refuses any client of Kafka.
        caplog (pytest.LogCaptureFixture): Has the log of the producer.
        capsys (pytest.CaptureFixture[str]): Reads what `show-messages` writes.
    """

    def never(*_: object) -> None:
        """
        Take the place of a client of Kafka.

        Raises:
            AssertionError: Always.
        """
        raise AssertionError("it went to Kafka")

    for name in MINE:
        monkeypatch.delenv(name, raising=False)

    for name, value in case["variables"].items():
        monkeypatch.setenv(name, value)

    monkeypatch.setattr(main, "usgs_sources", lambda: [Source("day", usgs.url, 0)])
    monkeypatch.setattr(main, "Publisher", never)
    monkeypatch.setattr(show, "Consumer", never)

    assert (main.main([]), main.main(["--once"]), show.main([])) == (0, 1, 1)
    assert [one.getMessage() for one in caplog.records] == [f"stopped: {case['error']}"] * 2
    assert capsys.readouterr().err.splitlines()[-1] == f"stopped: {case['error']}"
    assert usgs.asked == []


@pytest.mark.parametrize(
    ("command", "code", "start"),
    [
        (["produce"], 0, r"\S+ \S+ ERROR "),
        (["produce", "--once"], 1, r"\S+ \S+ ERROR "),
        (["show-messages"], 1, ""),
    ],
)
def test_a_wrong_setting_is_one_line(command: list[str], code: int, start: str) -> None:
    """
    The real commands: no traceback, and not the value. If both are wrong, the topic comes first, as
    in the consumers.

    Args:
        command (list[str]): The command and its options.
        code (int): The exit code.
        start (str): What comes before the sentence, as a regular expression: the time and the
            level, or nothing.
    """
    done = subprocess.run(
        [Path(sys.executable).parent / command[0], *command[1:]],
        env=os.environ | {"TREMOR_TOPIC": "a wrong one", "TREMOR_KAFKA_PORT": "0"},
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert (done.returncode, done.stdout) == (code, "")
    assert re.fullmatch(f"{start}stopped: TREMOR_TOPIC is not a name of a topic\n", done.stderr)


def test_the_topic_of_the_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    The name is read when the program starts, and not when it is imported.

    Args:
        monkeypatch (pytest.MonkeyPatch): Sets the variables, and keeps what the programs get.
    """
    seen: list[object] = []

    def read_last(kafka: Kafka, _: int) -> list[Message]:
        """
        Keep where it had to read.

        Args:
            kafka (Kafka): The address and the topic, which are kept.

        Returns:
            list[Message]: No message.
        """
        seen.append(kafka)

        return []

    monkeypatch.setenv("TREMOR_TOPIC", "another")
    monkeypatch.setenv("TREMOR_KAFKA_PORT", "19092")
    monkeypatch.setattr(main, "usgs_sources", list)
    monkeypatch.setattr(main, "Publisher", lambda *given: seen.append(given))
    monkeypatch.setattr(show, "read_last", read_last)

    assert (main.main(["--once"]), show.main([])) == (0, 0)
    assert seen == [("localhost:19092", "another"), Kafka("another", 19092)]


def test_show_without_kafka(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    With no Kafka, the command says so and does not wait forever.

    Args:
        monkeypatch (pytest.MonkeyPatch): Sets a port where nobody is, and makes the wait shorter.
    """
    monkeypatch.setattr(show, "TIMEOUT_SECONDS", 0.2)
    monkeypatch.setenv("TREMOR_KAFKA_PORT", "1")

    with pytest.raises(KafkaException):
        show.main([])


def test_feeds_of_the_usgs() -> None:
    """
    The week is read each hour and the day each minute, and the week goes first.
    """
    assert [(one.name, one.interval) for one in source.usgs_sources()] == [
        ("all_week", 3600),
        ("all_day", 60),
    ]
