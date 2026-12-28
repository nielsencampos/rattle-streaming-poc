"""
Tests of the whole consumer, with a real Kafka and a real PostgreSQL, and with both going away.
"""

import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from dataclasses import asdict, replace
from itertools import count
from types import SimpleNamespace
from typing import Any, cast

import pytest
from confluent_kafka import Consumer, KafkaError, KafkaException
from confluent_kafka.admin import AdminClient

import tremor_consumer.reader as reader_module
from check_consumer import until
from conftest import Stack
from doc_files import ENGLISH, ROOT, TRANSLATIONS, translate
from real_kafka import Broker, address_of
from test_records import EXAMPLES, RECORDS, SETTINGS
from test_store import Database, database
from test_validate import to_record
from tremor_consumer.log import Log
from tremor_consumer.main import Program, Settings, main, read_settings
from tremor_consumer.reader import CannotRead, Reader
from tremor_consumer.signals import Leave, Signals
from tremor_consumer.store import Place, TryAgain
from tremor_consumer.validate import Record
from tremor_producer.message import Event, encode
from tremor_producer.settings import BadSettings

__all__ = ["database"]

LIMIT_S = 60.0
# The sentences of docs/consumer.md: the log, and then what comes after "stopped: ".
PAGE = (ROOT / "docs" / "consumer.md").read_text(encoding="utf-8")
SENTENCES = [
    *re.findall(r"^\| `([A-Z]+)` \| `(.+?)` \|", PAGE, re.MULTILINE),
    *(
        ("ERROR", f"stopped: {why}")
        for why in re.findall(
            r"^\| `(.+?)` \|", PAGE.split("\n## Why it stopped\n")[1], re.MULTILINE
        )
    ),
]
NAMES = (f"consumer-{number}" for number in count())
EVENT = Event(
    updated=1_797_980_000_000,
    time=1_797_979_940_000,
    latitude=1_500_000,
    longitude=-2_500_000,
    depth=10_000,
    magnitude=250,
    event_id="one",
    other_ids=(),
    place="1 km N of Nowhere",
    magnitude_type="ml",
    event_type="earthquake",
    status="automatic",
    network="us",
)


def is_in_the_page(line: str) -> bool:
    """
    Tell whether the page of the consumer has a line, with something in place of its capitals.

    Args:
        line (str): The level and the text of a line of the log.

    Returns:
        bool: True if one of the sentences has the same shape.
    """
    for level, sentence in SENTENCES:
        if sentence == "stopped: WHY":
            continue  # the page says each one

        words = [
            ".+" if word in ("WHY", "REASON") else re.sub("^[A-Z]{2,}", r"\\S+", re.escape(word))
            for word in sentence.split(" ")
        ]
        shape = f"{level} {' '.join(words)}"

        if re.fullmatch(shape, line):
            return True

    return False


@pytest.mark.parametrize("language", (ENGLISH, *TRANSLATIONS))
def test_the_page_of_the_consumer(language: str) -> None:
    """
    The variables and the sentences are the same in the three languages, and so in `.env.example`.

    Args:
        language (str): The language of the page.
    """
    page = translate(ROOT / "docs" / "consumer.md", language).read_text(encoding="utf-8")
    first = re.compile(r"^\| (`.+?`) \|(?: (`.+?`) \|)?", re.MULTILINE)
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    variables = re.findall(r"^\| `([A-Z_]{8,})` \|", page, re.MULTILINE)

    assert first.findall(page) == first.findall(PAGE)
    assert len(variables) == 4
    assert all(f"{name}=" in example for name in variables)
    assert is_in_the_page("ERROR stopped: offset 90: version 2 is unknown")
    assert not is_in_the_page("INFO batch saved: 3 records, next offset 3")


def good(number: int) -> Record:
    """
    Make a record with an event of its own. It is long, since Kafka waits for 1 MiB or 5 seconds.

    Args:
        number (int): Its offset, which is also in the ID of the event.

    Returns:
        Record: A record that the consumer saves.
    """
    event = replace(EVENT, event_id=f"id{number}", place="1 km N of Nowhere " * 30)

    return Record(number, EVENT.updated + number, event.event_id.encode(), encode(event))


@pytest.fixture
def kafka(migrated: Stack) -> Broker:
    """
    Give the Kafka of the tests, in a form that also writes raw batches, stops and starts.

    Args:
        migrated (Stack): The containers. The tables are not used here.

    Returns:
        Broker: The Kafka, with its container and its port.
    """
    port = int(migrated.environment["TREMOR_KAFKA_PORT"])
    name = migrated.compose("ps", "--quiet", "kafka").strip()

    return Broker(name, port, AdminClient(address_of(port)))


@pytest.fixture
def topic(kafka: Broker) -> str:
    """
    Make a topic of its own, which takes any time.

    Args:
        kafka (Broker): Where to make it.

    Returns:
        str: The name of the topic, which no other test has.
    """
    return kafka.topic(next(NAMES), **{"message.timestamp.after.max.ms": str(2**63 - 1)})


def fill(kafka: Broker, topic: str, records: list[Record]) -> None:
    """
    Write the records, each one in its batch if there are few.

    Args:
        kafka (Broker): Where the topic is.
        topic (str): Its name.
        records (list[Record]): What to write. Kafka gives the offsets, and the ones of the records
            are not used.
    """
    kafka.fill(topic, [(one.time, one.key, one.value) for one in records])


class Running:
    """
    A consumer in a process of its own, and its log.
    """

    def __init__(self, stack: Stack, topic: str, **more: str) -> None:
        """
        Start it.

        Args:
            stack (Stack): The containers, for the ports and the passwords.
            topic (str): What it reads.
            **more (str): Other variables, which take the place of the ones of the containers.
        """
        self.lines: list[str] = []
        self.process = subprocess.Popen(
            [sys.executable, "-m", "tremor_consumer.main"],
            env=stack.environment | {"TREMOR_TOPIC": topic} | more,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.follower = threading.Thread(target=self.follow)
        self.follower.start()

    def follow(self) -> None:
        """
        Keep its log as it comes.
        """
        assert self.process.stderr is not None

        with self.process.stderr as log:
            for line in log:
                self.lines.append(line)

    def wait_for(self, text: str) -> None:
        """
        Wait for a line that has a text.

        Args:
            text (str): Any part of the line.

        Raises:
            AssertionError: If it did not come in `LIMIT_S` seconds.
        """
        wait_until(lambda: any(text in line for line in self.lines), lambda: "".join(self.lines))

    def leave(self, number: int | None = signal.SIGTERM) -> list[str]:
        """
        Send a signal, or none, wait for the end and give its whole log, with no time. Each line has
        to be one of the page.

        Args:
            number (int | None): The signal. With None, it has to end by itself.

        Returns:
            list[str]: The lines, each one with its level and its text.

        Raises:
            AssertionError: If a line does not have the right form, or is not in the page.
            subprocess.TimeoutExpired: If it did not end in `LIMIT_S` seconds.
        """
        if number is not None:
            self.process.send_signal(number)

        try:
            self.process.wait(LIMIT_S)
        finally:
            self.process.kill()
            self.follower.join()

        for line in self.lines:
            assert re.fullmatch(r"[0-9T:.-]{23}Z (INFO|WARNING|ERROR) [ -~]*\n", line), line

        lines = [line[25:-1] for line in self.lines]

        for line in lines:
            assert is_in_the_page(line), line

        return lines


def wait_until(condition: Callable[[], bool], what: Callable[[], object] = lambda: "") -> None:
    """
    Wait for something to be true.

    Args:
        condition (Callable[[], bool]): Says whether it is true already.
        what (Callable[[], object]): Gives what to show if it never is.

    Raises:
        AssertionError: If it was not true in `LIMIT_S` seconds.
    """
    late = time.monotonic() + LIMIT_S

    while not condition():
        assert time.monotonic() < late, what()
        time.sleep(0.02)


@pytest.fixture
def run(database: Database, migrated: Stack) -> Iterator[Callable[..., Running]]:
    """
    Start consumers, and leave none behind.

    Args:
        database (Database): The tables, which have to be empty at the start.
        migrated (Stack): The containers where the consumers work.

    Yields:
        Callable[..., Running]: Starts a consumer of a topic, with other variables if there are any.
    """
    started: list[Running] = []

    def start(topic: str, **more: str) -> Running:
        """
        Start one.

        Args:
            topic (str): What it reads.
            **more (str): Other variables for it.

        Returns:
            Running: The consumer, which has just started.
        """
        started.append(Running(migrated, topic, **more))

        return started[-1]

    yield start

    for one in started:
        one.process.kill()
        one.process.wait()
        one.follower.join()


def without_time(lines: list[str]) -> list[str]:
    """
    Take the duration out of the lines of the batches, after checking that it is there.

    Args:
        lines (list[str]): The log.

    Returns:
        list[str]: The same lines, and the ones of the batches end at the next offset.
    """
    return [re.sub(r"(batch saved: .*), \d+ ms$", r"\1", line) for line in lines]


def test_the_examples(
    database: Database, kafka: Broker, topic: str, run: Callable[..., Running]
) -> None:
    """
    The whole path: the tables are the expected ones, each refusal has its line, and it stops at the
    unknown version, also when it starts again.

    Args:
        database (Database): The tables, which are compared with the expected ones.
        kafka (Broker): Where the examples are written.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts the consumer, twice.
    """
    fill(kafka, topic, [to_record(one) for one in RECORDS])
    lines = run(topic).leave(None)
    stop = next(one["offset"] for one in RECORDS if one["expected"] == "stop")

    assert database.tables() == EXAMPLES["tables"]
    assert lines[0] == f"INFO started: topic {topic}, from the start"
    assert [line for line in lines if "refused" in line] == [
        f"WARNING refused: offset {one['offset']}, {one['expected']}"
        for one in RECORDS[:stop]
        if one["expected"] != "saved"
    ]
    # How many come at once is up to Kafka.
    assert sum(int(line.split()[3]) for line in lines if "batch saved" in line) == stop
    assert f", next offset {stop}, " in lines[-2]
    assert lines[-1] == f"ERROR stopped: offset {stop}: version 2 is unknown"

    again = run(topic)
    lines = again.leave(None)

    assert again.process.returncode == 0
    assert lines == [
        f"INFO started: topic {topic}, from offset {stop}",
        f"ERROR stopped: offset {stop}: version 2 is unknown",
    ]
    assert database.tables() == EXAMPLES["tables"]


def test_records_of_a_transaction_that_was_cancelled(
    database: Database, kafka: Broker, topic: str, run: Callable[..., Running]
) -> None:
    """
    They are saved as any other, as in Rattle (ADR 27), and not hidden as `librdkafka` does.

    Args:
        database (Database): The tables, where the three records have to be.
        kafka (Broker): Where the two transactions happen.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts the consumer.
    """
    producer = kafka.producer(transactional_id=topic)
    producer.init_transactions(30)

    for number, end in ((0, producer.commit_transaction), (1, producer.abort_transaction)):
        producer.begin_transaction()
        one = good(number)
        producer.produce(topic, key=one.key, value=one.value, timestamp=EVENT.updated)
        producer.flush(30)
        end(30)

    fill(kafka, topic, [good(2)])
    consumer = run(topic)
    wait_until(lambda: len(database.tables()["earthquakes"]) == 3, lambda: consumer.lines)

    assert consumer.leave()[-1] == "INFO stopped: a signal asked for it"
    # The mark of a transaction has an offset too, and Kafka may write the last one later.
    assert database.next_offset() in (4, 5)


def test_kills(database: Database, kafka: Broker, topic: str, run: Callable[..., Running]) -> None:
    """
    Killed again and again while it saves, it loses nothing and repeats nothing.

    Args:
        database (Database): The tables, which say how far it got.
        kafka (Broker): Where the records are written.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts a consumer after each death.
    """
    records = [
        one if one.offset % 3 else replace(one, value=b"") for one in map(good, range(8_000))
    ]
    fill(kafka, topic, records)
    kills = 0

    while (database.next_offset() or 0) < len(records):
        consumer = run(topic)
        consumer.wait_for("batch saved")
        # At another point of the next part each time.
        time.sleep(0.03 * (kills % 7))
        consumer.process.kill()
        consumer.process.wait()
        kills += 1

    # A transaction may still be ending when the program is gone.
    database.admin.execute(
        "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
        " WHERE usename = 'tremor_consumer'"
    )
    tables = database.tables()

    assert kills > 3
    assert database.next_offset() == len(records)
    assert [one["record_offset"] for one in tables["rejected_events"]] == list(range(0, 8_000, 3))
    assert {one["event_id"] for one in tables["earthquake_revisions"]} == {
        f"id{number}" for number in range(8_000) if number % 3
    }
    assert len(tables["earthquakes"]) == len(tables["earthquake_revisions"]) == 5_333


@pytest.mark.parametrize("how", ["stop", "kill"])
@pytest.mark.parametrize("service", ["kafka", "postgres"])
def test_outages(
    database: Database,
    migrated: Stack,
    kafka: Broker,
    topic: str,
    run: Callable[..., Running],
    service: str,
    how: str,
) -> None:
    """
    Kafka or PostgreSQL goes away in the middle of the work, and comes back. Nobody has to help.

    Args:
        database (Database): The tables. Its connection is opened again after the outage.
        migrated (Stack): The containers, one of which goes away.
        kafka (Broker): Where the records are written, before and after.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts the consumer.
        service (str): Who goes away: `kafka` or `postgres`.
        how (str): The command of Compose that takes it away.
    """
    fill(kafka, topic, [good(number) for number in range(6_000)])
    consumer = run(topic)
    consumer.wait_for("batch saved")
    migrated.compose(how, service)

    if service == "postgres":
        consumer.wait_for("trying again")

    # Docker may list it as running for a moment after its end, and Compose would not start it.
    assert until(lambda: not migrated.compose("ps", "--quiet", "--status", "running", service))
    migrated.compose("up", "--detach", "--wait", service)
    kafka.wait_ready()
    fill(kafka, topic, [good(number) for number in range(6_000, 6_010)])
    consumer.wait_for("next offset 6010")
    lines = consumer.leave()
    database.reconnect()

    assert database.next_offset() == 6_010
    assert len(database.tables()["earthquakes"]) == 6_010
    assert not any("ERROR" in line for line in lines), lines
    # An outage does not fill the log: a line for each kind of error, and not for each try.
    assert len([line for line in lines if "WARNING" in line]) < 12, lines


@pytest.mark.parametrize("service", ["kafka", "postgres"])
def test_a_signal_during_an_outage(
    migrated: Stack, kafka: Broker, topic: str, run: Callable[..., Running], service: str
) -> None:
    """
    It does not wait for who is not there, and leaves far below the 10 seconds of Docker.

    Args:
        migrated (Stack): The containers. Neither of them goes away: the consumer gets a port where
            nobody is.
        kafka (Broker): Not used here, but for the topic.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts the consumer, with the wrong port.
        service (str): Who is not there: `kafka` or `postgres`.
    """
    nowhere = {f"TREMOR_{service.upper()}_PORT": "1"}
    consumer = run(topic, **nowhere)
    consumer.wait_for("WARNING")
    start = time.monotonic()
    lines = consumer.leave(signal.SIGINT)

    assert time.monotonic() - start < 6
    assert consumer.process.returncode == 0
    assert lines[-1] == "INFO stopped: a signal asked for it"


def test_a_signal_during_a_save(
    database: Database, kafka: Broker, topic: str, run: Callable[..., Running]
) -> None:
    """
    The save ends first (ADR 35).

    Args:
        database (Database): Holds the save with a lock, and has the offset at the end.
        kafka (Broker): Where the record is written.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts the consumer.
    """
    fill(kafka, topic, [good(0)])

    with database.admin.transaction():
        database.admin.execute("LOCK TABLE earthquakes IN SHARE MODE")
        consumer = run(topic)
        waiting = "SELECT FROM pg_locks WHERE NOT granted"
        wait_until(lambda: bool(database.admin.execute(waiting).fetchall()))
        consumer.process.send_signal(signal.SIGTERM)

    assert without_time(consumer.leave(None))[-2:] == [
        "INFO batch saved: 1 records, next offset 1",
        "INFO stopped: a signal asked for it",
    ]
    assert database.next_offset() == 1


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"last_record_time_ms": 1}, "the record at offset 2 is not the one that was saved"),
        ({"last_record_key": b"x"}, "the record at offset 2 is not the one that was saved"),
        ({"last_record_offset": 9, "next_offset": 10}, "offset 9 is not in the log, which goes"),
    ],
)
def test_another_log(
    database: Database,
    kafka: Broker,
    topic: str,
    run: Callable[..., Running],
    change: dict[str, Any],
    expected: str,
) -> None:
    """
    The log is not the one of the saved offset, so the consumer stops and saves nothing (ADR 41).

    Args:
        database (Database): The tables, where the last record is changed.
        kafka (Broker): Where the records are written.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts the consumer, before and after the change.
        change (dict[str, Any]): The columns of the offset that change, and their new values.
        expected (str): A part of the last line.
    """
    records = [good(number) for number in range(3)]
    fill(kafka, topic, records)
    first = run(topic)
    first.wait_for("next offset 3")
    first.leave()
    fill(kafka, topic, [good(3)])

    # Together, since the two offsets have to follow each other (ADR 60).
    columns = ", ".join(f"{column} = %s" for column in change)
    database.admin.execute(f"UPDATE consumer_offsets SET {columns}", list(change.values()))

    before = database.tables()
    second = run(topic)

    assert expected in second.leave(None)[-1]
    assert second.process.returncode == 0
    assert database.tables() == before


def test_a_topic_that_comes_late(kafka: Broker) -> None:
    """
    It waits for the topic, and reads it from its start.

    Args:
        kafka (Broker): Where the topic is made, once the reader misses it.
    """
    name = next(NAMES)
    reader = Reader(f"127.0.0.1:{kafka.port}", name, None, lambda *_: None)
    late = time.monotonic() + LIMIT_S

    while reader.missing_since is None and time.monotonic() < late:
        assert reader.read() == []

    kafka.topic(name)
    fill(kafka, name, [good(0)])
    records: list[Record] = []

    while not records and time.monotonic() < late:
        records = reader.read()

    reader.close()

    assert records == [good(0)]
    assert reader.missing_since is None


def test_a_topic_that_never_comes(kafka: Broker, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    It warns once, and after its time it stops. `check_stops.py` sees the second warning.

    Args:
        kafka (Broker): A Kafka without the topic.
        monkeypatch (pytest.MonkeyPatch): Makes the time of a missing topic shorter.
    """
    told: list[tuple[str, str]] = []
    monkeypatch.setattr(reader_module, "MISSING_SECONDS", 3)
    reader = Reader(f"127.0.0.1:{kafka.port}", next(NAMES), None, lambda *line: told.append(line))
    late = time.monotonic() + LIMIT_S

    with pytest.raises(CannotRead, match="there is no partition 0"):
        while time.monotonic() < late:
            assert reader.read() == []

    reader.close()

    assert [(level, text[:7]) for level, text in told] == [("WARNING", "Kafka: ")]


def test_a_reading_that_stands_still(
    kafka: Broker, topic: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    If Kafka has records and none comes, a new consumer reads them.

    Args:
        kafka (Broker): Where the records are written.
        topic (str): The topic of this test.
        monkeypatch (pytest.MonkeyPatch): Makes the time with nothing new shorter.
    """
    told: list[str] = []
    monkeypatch.setattr(reader_module, "QUIET_SECONDS", 7)
    fill(kafka, topic, [good(0), good(1)])
    first = good(0)
    place = Place(1, 0, first.time, first.key)
    reader = Reader(f"127.0.0.1:{kafka.port}", topic, place, lambda _, text: told.append(text))
    reader.consumer.unassign()
    records: list[Record] = []
    late = time.monotonic() + LIMIT_S

    while not records and time.monotonic() < late:
        records = reader.read()

    reader.close()

    assert records == [good(1)]
    assert told == ["Kafka: it has records up to 2 and none came, so reading again"]


def test_a_question_that_loses_its_broker(
    kafka: Broker, topic: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    `librdkafka` may leave a broker with a question in flight, when Kafka is killed (issue 70). The
    consumer tells it, and goes on reading.

    Args:
        kafka (Broker): Where the record is written.
        topic (str): The topic of this test.
        monkeypatch (pytest.MonkeyPatch): Puts the question that fails in the place of the real one.
    """
    told: list[str] = []
    lost = KafkaException(KafkaError(KafkaError._DESTROY_BROKER))
    questions: list[KafkaException] = [lost]
    ask_limits = Reader.ask_limits

    def lose_the_first(reader: Reader) -> tuple[int, int]:
        """
        Fail once as `librdkafka` does, and then really ask.

        Args:
            reader (Reader): The reader that asks.

        Returns:
            tuple[int, int]: What Kafka said: the first offset, and the one after the last.

        Raises:
            KafkaException: The first time.
        """
        if questions:
            raise questions.pop()

        return ask_limits(reader)

    monkeypatch.setattr(Reader, "ask_limits", lose_the_first)
    reader = Reader(f"127.0.0.1:{kafka.port}", topic, None, lambda _, text: told.append(text))

    try:
        # The first reading with nothing asks why.
        assert reader.read() == []
        assert questions == []

        fill(kafka, topic, [good(0)])
        records: list[Record] = []
        late = time.monotonic() + LIMIT_S

        while not records and time.monotonic() < late:
            records = reader.read()
    finally:
        reader.close()

    assert records == [good(0)]
    assert told == ["Kafka: Local: Broker handle destroyed without termination"]


def test_an_error_in_the_middle(kafka: Broker, topic: str) -> None:
    """
    What came before an error is saved first, and the next reading starts after it. The same error
    goes to the log once in an outage.

    Args:
        kafka (Broker): Where the records are written, for the reading after the error.
        topic (str): The topic of this test.
    """

    class Answer:
        """
        A message of `librdkafka`, good or not.
        """

        def __init__(self, record: Record, code: int | None = None) -> None:
            """
            Keep what it says.

            Args:
                record (Record): What it has, if it is good.
                code (int | None): The error, or None if it is good.
            """
            self.error = lambda: None if code is None else KafkaError(code)
            self.offset = lambda: record.offset
            self.timestamp = lambda: (1, record.time)
            self.key = lambda: record.key
            self.value = lambda: record.value

    told: list[str] = []
    fill(kafka, topic, [good(0), good(1), good(2)])
    reader = Reader(f"127.0.0.1:{kafka.port}", topic, None, lambda _, text: told.append(text))
    answers = [Answer(good(0)), Answer(good(1), KafkaError._BAD_MSG), Answer(good(2))]
    first = reader.consumer
    first.close()
    reader.consumer = cast("Consumer", SimpleNamespace(consume=lambda *_: answers, close=list))

    assert reader.read() == [good(0)]
    records: list[Record] = []
    late = time.monotonic() + LIMIT_S

    while len(records) < 2 and time.monotonic() < late:
        records += reader.read()

    for _ in range(3):
        reader.judge(KafkaError(KafkaError._TRANSPORT))

    reader.close()

    assert records == [good(1), good(2)]
    assert len(told) == 1


def codes(what: str) -> list[int]:
    """
    Read in ADR 21 which errors of Kafka get this answer.

    Args:
        what (str): The first cell of the row of the table, such as `Stop`.

    Returns:
        list[int]: The numbers of the errors in that row.
    """
    (page,) = (ROOT / "docs" / "adr").glob("0021-*stop.md")
    (row,) = re.findall(rf"^\| {what} \| (.+) \|$", page.read_text(encoding="utf-8"), re.MULTILINE)

    return [int(number) for number in re.findall(r"-?\d+", row)]


def test_what_each_error_of_kafka_means() -> None:
    """
    The errors of ADR 21 that pass have a warning, and so has a missing topic, whose time also
    starts to count. The others stop the consumer. No server is needed.
    """
    told: list[tuple[str, str]] = []
    reader = Reader("127.0.0.1:1", "nothing", None, lambda *line: told.append(line))
    passing, missing = codes("Try again"), codes("Try again for up to 60 seconds, then stop")
    # The two of `librdkafka` itself, for what it knows without asking.
    missing += [KafkaError._UNKNOWN_TOPIC, KafkaError._UNKNOWN_PARTITION]

    assert (len(passing), len(missing)) == (8, 3)

    for code in passing + missing:
        told.clear()
        reader.told.clear()
        reader.missing_since = None
        reader.judge(KafkaError(code))

        assert told == [("WARNING", f"Kafka: {KafkaError(code).str()}")], code
        assert (reader.missing_since is not None) == (code in missing), code

    # The topic is there again, but Kafka has another problem.
    reader.judge(KafkaError(passing[0]))

    assert reader.missing_since is None

    for error in (*map(KafkaError, codes("Stop")), KafkaError(passing[0], "made up", fatal=True)):
        with pytest.raises(CannotRead):
            reader.judge(error)

    # Before the first record there is no offset to tell.
    with pytest.raises(CannotRead, match="^offset of the start is not in the log, and Kafka did"):
        reader.judge(KafkaError(KafkaError._AUTO_OFFSET_RESET))

    reader.close()


@pytest.mark.parametrize("comes", [True, False], ids=["a signal", "no signal"])
def test_a_signal_during_a_try_that_fails(comes: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    There is no line of another try, since there is none. Without the signal, there is one.

    Args:
        comes (bool): Whether there is a signal.
        monkeypatch (pytest.MonkeyPatch): Takes the wait away, and puts a store that fails in the
            place of the real one.
    """
    handlers = {one: signal.getsignal(one) for one in (signal.SIGINT, signal.SIGTERM)}
    lines: list[tuple[str, str]] = []
    tries: list[None] = []

    def save(_: object) -> None:
        """
        Fail the first time, in the middle of which the signal may come.

        Raises:
            TryAgain: The first time.
        """
        tries.append(None)

        if len(tries) == 1:
            if comes:
                signal.raise_signal(signal.SIGTERM)

            raise TryAgain("PostgreSQL connection: gone")

    monkeypatch.setattr("tremor_consumer.main.FIRST_WAIT_SECONDS", 0)
    log = cast("Log", SimpleNamespace(write=lambda *line: lines.append(line)))

    try:
        program = Program(Settings("a password", "nothing", 1, 1), log, Signals())
        store = SimpleNamespace(connection="open", save=save)
        monkeypatch.setattr(program, "store", store)

        with pytest.raises(Leave) if comes else nullcontext():
            program.save([(good(0), EVENT)])
    finally:
        for number, handler in handlers.items():
            signal.signal(number, handler)

    assert len(tries) == (1 if comes else 2)
    assert ["trying again" in text for _, text in lines] == ([] if comes else [True, False])


def test_an_offset_that_goes_back(kafka: Broker, topic: str) -> None:
    """
    Kafka never does it, and nothing is saved twice if it does.

    Args:
        kafka (Broker): What the reader connects to. Nothing is written.
        topic (str): The topic of this test.
    """
    reader = Reader(f"127.0.0.1:{kafka.port}", topic, None, lambda *_: None)
    reader.accept(good(5))

    with pytest.raises(CannotRead, match="offset 5 came after 5"):
        reader.accept(good(5))

    with pytest.raises(CannotRead, match="_BAD_MSG"):
        reader.judge(KafkaError(KafkaError._BAD_MSG))

    reader.close()


def test_a_wrong_password(
    migrated: Stack, database: Database, topic: str, run: Callable[..., Running]
) -> None:
    """
    It leaves with code 0, so Docker does not start it again, after a single connection.

    Args:
        migrated (Stack): The containers, for the log of PostgreSQL.
        database (Database): Not used here, but the tables are empty for the next test.
        topic (str): The topic of this test.
        run (Callable[..., Running]): Starts the consumer, with the wrong password.
    """
    refused = 'password authentication failed for user "tremor_consumer"'
    before = migrated.compose("logs", "postgres").count(refused)
    consumer = run(topic, POSTGRES_CONSUMER_PASSWORD="not this one")
    lines = consumer.leave(None)

    assert consumer.process.returncode == 0
    assert len(lines) == 1
    assert lines[0].startswith("ERROR stopped: PostgreSQL connection: ")
    assert "not this one" not in lines[0]
    assert migrated.compose("logs", "postgres").count(refused) == before + 1


@pytest.mark.parametrize("case", SETTINGS, ids=lambda case: case["name"])
def test_the_shared_settings(case: dict[str, Any]) -> None:
    """
    Each value of testdata/settings-v1.json is accepted or refused, with the same sentence as in Go.

    Args:
        case (dict[str, Any]): One case of the shared file, with its variables and its settings or
            its error.
    """
    if "error" in case:
        with pytest.raises(BadSettings) as caught:
            read_settings(case["variables"])

        assert str(caught.value) == case["error"]
    else:
        settings = read_settings(case["variables"])

        assert asdict(settings) == case["settings"]
        assert "made-up" not in repr(settings)


@pytest.mark.parametrize("language", (ENGLISH, *TRANSLATIONS))
def test_the_sentences_of_the_settings(language: str) -> None:
    """
    The page has each sentence of the shared file, and no other. So none of them has a value.

    Args:
        language (str): The language of the page.
    """
    page = translate(ROOT / "docs" / "consumer.md", language).read_text(encoding="utf-8")
    sentences = re.findall(r"^\| `((?:POSTGRES|TREMOR)_[A-Z_]+ .+?)` \|", page, re.MULTILINE)

    assert sentences == list(dict.fromkeys(case["error"] for case in SETTINGS if "error" in case))


def test_the_program_in_this_process(
    database: Database,
    migrated: Stack,
    kafka: Broker,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """
    The same program with nothing between, for the coverage: a refusal, an outage and a signal.

    Args:
        database (Database): The administrator, who refuses the consumer at first and ends its
            connection later.
        migrated (Stack): The containers, for the ports and the password.
        kafka (Broker): Where the records are written.
        monkeypatch (pytest.MonkeyPatch): Sets the variables, and takes back what the program does
            with the errors.
        capfd (pytest.CaptureFixture[str]): Reads the log.
    """
    for name in ("excepthook", "unraisablehook"):
        monkeypatch.setattr(sys, name, getattr(sys, name))

    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    topic = kafka.topic(next(NAMES))
    fill(kafka, topic, [good(0), replace(good(1), value=b""), good(2)])
    monkeypatch.setenv("TREMOR_TOPIC", topic)

    for name in ("POSTGRES_CONSUMER_PASSWORD", "TREMOR_KAFKA_PORT", "TREMOR_POSTGRES_PORT"):
        monkeypatch.setenv(name, migrated.environment[name])

    # Each of them alone would stop or change the connection.
    monkeypatch.setenv("PGHOSTADDR", "127.0.0.2")
    monkeypatch.setenv("PGSERVICE", "nobody")

    handlers = {one: signal.getsignal(one) for one in (signal.SIGINT, signal.SIGTERM)}
    alter = "ALTER ROLE tremor_consumer CONNECTION LIMIT "
    ended = (
        "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
        " WHERE usename = 'tremor_consumer'"
    )

    def outside() -> None:
        """
        What happens to it. The signal goes also after a failure, or the program would never end.
        """
        try:
            time.sleep(0.5)
            database.admin.execute(alter + "-1")
            wait_until(lambda: database.next_offset() == 3)
            database.admin.execute(ended)
            fill(kafka, topic, [good(3)])
            wait_until(lambda: database.next_offset() == 4)
        finally:
            os.kill(os.getpid(), signal.SIGTERM)

    database.admin.execute(alter + "0")
    helper = threading.Thread(target=outside)
    helper.start()

    try:
        assert main() == 0
    finally:
        helper.join()
        database.admin.execute(alter + "-1")

        for number, handler in handlers.items():
            signal.signal(number, handler)

    lines = [line[25:] for line in capfd.readouterr().err.splitlines()]

    assert lines[0].startswith("WARNING trying again in 1 s: PostgreSQL connection: ")
    assert "too many connections" in lines[0]
    assert without_time(lines)[1:4] == [
        f"INFO started: topic {topic}, from the start",
        "WARNING refused: offset 1, empty message",
        "INFO batch saved: 3 records, next offset 3",
    ]
    assert lines[4].startswith("WARNING trying again in 1 s: PostgreSQL ")
    assert without_time(lines)[5:] == [
        "INFO batch saved: 1 records, next offset 4",
        "INFO stopped: a signal asked for it",
    ]
