"""
Tests of saving in a real PostgreSQL: what is saved, and what happens when it goes wrong.
"""

import base64
import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from socket import create_server, socket
from threading import Event as Signal
from time import monotonic, sleep
from typing import Any

import psycopg
import pytest
from psycopg import errors

import tremor_consumer.store as module
from conftest import Stack
from doc_files import ROOT
from test_records import EXAMPLES, RECORDS
from test_validate import to_record
from tremor_consumer.statements import LINK, MOVE_PLACE
from tremor_consumer.store import CannotSave, Checked, Place, Store, TryAgain, passes
from tremor_consumer.validate import Reason, check
from tremor_producer.message import Event

READ = [one for one in RECORDS if one["expected"] not in ("stop", "not read")]
CHECKED: list[Checked] = [(record, check(record)) for record in map(to_record, READ)]
EVENTS = [(record, event) for record, event in CHECKED if isinstance(event, Event)]
REFUSED = [one for one in CHECKED if isinstance(one[1], Reason)]

# Each table as testdata/records-v1.json writes it.
TABLES = {
    "earthquakes": """
        SELECT event_id, (extract(epoch FROM occurred_at) * 1000)::bigint AS occurred_at,
            (extract(epoch FROM updated_at) * 1000)::bigint AS updated_at, latitude::text,
            longitude::text, depth_km::text, magnitude::text, magnitude_type, event_type, status,
            network, place, superseded_by
        FROM earthquakes ORDER BY event_id COLLATE "C"
    """,
    "earthquake_revisions": """
        SELECT event_id, (extract(epoch FROM updated_at) * 1000)::bigint AS updated_at,
            magnitude::text, status,
            (extract(epoch FROM published_at) * 1000)::bigint AS published_at
        FROM earthquake_revisions ORDER BY event_id COLLATE "C", updated_at
    """,
    "rejected_events": """
        SELECT record_offset, reason, encode(payload, 'hex') AS payload
        FROM rejected_events ORDER BY record_offset
    """,
    "consumer_offsets": """
        SELECT next_offset, last_record_offset, last_record_time_ms,
            encode(last_record_key, 'hex') AS last_record_key
        FROM consumer_offsets
    """,
}


class Database:
    """
    The database of the tests, as the administrator sees it, and stores that write to it.
    """

    def __init__(self, stack: Stack) -> None:
        """
        Connect as the administrator, who can stop others and change the server.

        Args:
            stack (Stack): The containers, for the port and the passwords.
        """
        self.port = int(stack.environment["TREMOR_POSTGRES_PORT"])
        self.password = stack.environment["POSTGRES_CONSUMER_PASSWORD"]
        self.admin_password = stack.environment["POSTGRES_ADMIN_PASSWORD"]
        self.admin = self.connect()
        self.stores: list[Store] = []

    def connect(self) -> psycopg.Connection:
        """
        Open a connection of the administrator.

        Returns:
            psycopg.Connection: The connection, where each command is saved at once.
        """
        return psycopg.connect(
            host="127.0.0.1",
            port=self.port,
            dbname="tremor",
            user="postgres",
            password=self.admin_password,
            autocommit=True,
        )

    def reconnect(self) -> None:
        """
        Connect again, after PostgreSQL started again.
        """
        self.admin.close()
        self.admin = self.connect()

    def store(self, save_seconds: float = 8) -> Store:
        """
        Start a consumer: its store, which already read where to start.

        Args:
            save_seconds (float): How long a save may take.

        Returns:
            Store: The store. It is closed at the end of the test.
        """
        self.stores.append(Store(self.port, self.password, "earthquakes", save_seconds))
        self.stores[-1].start()

        return self.stores[-1]

    def tables(self) -> dict[str, list[dict[str, Any]]]:
        """
        Read the four tables.

        Returns:
            dict[str, list[dict[str, Any]]]: The rows of each table, by its name, as
                testdata/records-v1.json writes them.
        """
        found = {}

        for name, statement in TABLES.items():
            cursor = self.admin.execute(statement)
            names = [column.name for column in cursor.description or ()]
            found[name] = [dict(zip(names, row, strict=True)) for row in cursor]

        return found

    def next_offset(self) -> int | None:
        """
        Read the offset.

        Returns:
            int | None: The offset, or None if nothing was saved.
        """
        row = self.admin.execute("SELECT next_offset FROM consumer_offsets").fetchone()

        return None if row is None else row[0]

    def move_to(self, offset: int) -> None:
        """
        Move the offset by hand, with the last record right before it, as the table asks (ADR 60).

        Args:
            offset (int): The new one.
        """
        self.admin.execute(
            "UPDATE consumer_offsets SET next_offset = %s, last_record_offset = %s",
            [offset, offset - 1],
        )

    def wait_for(self, condition: str, user: str = "tremor_consumer") -> None:
        """
        Wait for a connection of a user to be in a state.

        Args:
            condition (str): The state, in SQL. It is a text of the tests, and never comes from
                outside.
            user (str): Whose connection it is.

        Raises:
            AssertionError: If none is in that state in 20 seconds.
        """
        limit = monotonic() + 20

        while not self.admin.execute(
            "SELECT FROM pg_stat_activity WHERE usename = %s AND " + condition, [user]
        ).fetchall():
            assert monotonic() < limit, condition
            sleep(0.01)

    @contextmanager
    def no_commit_ends(self) -> Iterator[None]:
        """
        Make each COMMIT wait for a second server, which does not exist.

        Yields:
            None: Nothing. Each COMMIT waits until the end of the block.
        """
        is_ready = Signal()

        def commit_until_one_waits() -> None:
            """
            PostgreSQL only starts to wait some time after it reads the setting.
            """
            with self.connect() as probe:
                while not is_ready.is_set():
                    probe.execute("SELECT pg_logical_emit_message(true, 'probe', '')")

        with ThreadPoolExecutor() as pool:
            try:
                self.admin.execute("ALTER SYSTEM SET synchronous_standby_names = 'ghost'")
                self.admin.execute("SELECT pg_reload_conf()")
                pool.submit(commit_until_one_waits)
                self.wait_for("wait_event = 'SyncRep'", user="postgres")
                is_ready.set()

                yield
            finally:
                is_ready.set()
                self.admin.execute("ALTER SYSTEM RESET synchronous_standby_names")
                self.admin.execute("SELECT pg_reload_conf()")


@pytest.fixture
def database(migrated: Stack) -> Iterator[Database]:
    """
    Give the empty tables, and empty them again at the end.

    Args:
        migrated (Stack): The containers, with the tables.

    Yields:
        Database: The database, with no row.
    """
    one = Database(migrated)

    yield one

    for store in one.stores:
        store.close()

    one.admin.execute(
        "TRUNCATE earthquakes, earthquake_revisions, rejected_events, consumer_offsets"
    )
    one.admin.close()


@pytest.mark.parametrize("size", [1, 7, 1_000])
def test_the_examples(database: Database, size: int) -> None:
    """
    The tables are the expected ones, whatever the size of the parts, and the first row of the
    offset is there from the first part.

    Args:
        database (Database): The empty tables.
        size (int): How many records go in each part.
    """
    store = database.store()

    for start in range(0, len(CHECKED), size):
        store.save(CHECKED[start : start + size])

    assert database.tables() == EXAMPLES["tables"]
    assert store.place == database.store().place


def test_a_full_part(database: Database) -> None:
    """
    The largest part fits in the time, with the place read by the next run.

    Args:
        database (Database): The empty tables.
    """
    record, event = EVENTS[0]
    part: list[Checked] = [
        (replace(record, offset=offset), replace(event, event_id=f"id{offset}", other_ids=()))
        for offset in range(module.MAX_PART)
    ]
    database.store().save(part)

    assert database.store().place == Place(module.MAX_PART, 999, record.time, record.key)


def rows_read(database: Database) -> int:
    """
    Count the rows of `earthquakes` that were read, by an index or not, after the connection of the
    consumer ended and told its numbers.

    Args:
        database (Database): Asks PostgreSQL for its numbers.

    Returns:
        int: How many rows, since the numbers started.
    """
    database.admin.execute(
        "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
        " WHERE usename = 'tremor_consumer'"
    )
    row = database.admin.execute(
        "SELECT seq_tup_read + (SELECT sum(idx_tup_read) FROM pg_stat_user_indexes AS one"
        " WHERE one.relid = pg_stat_user_tables.relid)"
        " FROM pg_stat_user_tables WHERE relname = 'earthquakes'"
    ).fetchone()
    assert row is not None

    return int(row[0])


def test_no_table_or_index_is_read_whole_for_each_event(
    start_of_the_table: None, database: Database
) -> None:
    """
    PostgreSQL keeps the plan of a command, and one made for an empty or small table may read all of
    it, or a whole index, for each event, also after it grows. So this counts the rows, and not the
    time.

    Args:
        start_of_the_table (None): Leaves the table as PostgreSQL may know it when it makes its
            plans.
        database (Database): The empty tables, and the count of the rows.
    """
    count = 2_000
    record, event = EVENTS[0]
    events: list[Checked] = [
        (
            replace(record, offset=offset),
            # One in ten takes the place of another one.
            replace(
                event,
                event_id=f"id{offset}",
                updated=event.updated + offset,
                other_ids=() if offset % 10 else (f"id{offset - 7}",),
            ),
        )
        for offset in range(count)
    ]
    before = rows_read(database)
    store = database.store()

    for start in range(0, count, module.MAX_PART):
        store.save(events[start : start + module.MAX_PART])

    store.close()
    read = rows_read(database) - before

    # About 3 for each event. With a whole table or index, it would be hundreds.
    assert read < 5 * count, f"{read} rows for {count} events"


def test_the_rule_of_the_ids_is_the_one_of_rattle() -> None:
    """
    The same command in both, but for the spaces, the form of the parameter and `::text[]` (ADR 58).
    """
    source = (ROOT / "rattle" / "consumer" / "src" / "statements.rt").read_text(encoding="utf-8")
    found = re.search(r'const IDS_SQL: &\[u8\] = b"((?:[^"\\]|\\.)*)";', source, re.DOTALL)
    assert found is not None
    rattle = re.sub(r"\\\n\s*", "", found[1]).replace('\\"', '"')

    def words(sql: str) -> list[str]:
        """
        Cut a command in its words and signs.

        Args:
            sql (str): The command.

        Returns:
            list[str]: Its words and signs, with no spaces and no cast of the arrays.
        """
        return re.findall(r"\w+|[^\w\s]", sql.replace("::text[]", ""))

    assert words(LINK.replace("%(ids)s", "$1")) == words(rattle)


@pytest.mark.parametrize("part", [EVENTS[:3], REFUSED[:3]], ids=["events", "refusals"])
@pytest.mark.parametrize("is_first", [True, False])
def test_a_commit_that_nobody_heard(
    database: Database, part: list[Checked], is_first: bool
) -> None:
    """
    The answer to COMMIT is lost, and the transaction ends only while the next try is there. The
    rows are already there then, and that is not an error 23505 (ADR 47), nor saves them twice.

    Args:
        database (Database): The empty tables, and the COMMIT that waits.
        part (list[Checked]): The records of the part: only events, or only refused ones.
        is_first (bool): Whether nothing was saved before it.
    """
    store = database.store(save_seconds=1)

    if not is_first:
        store.save([(replace(part[0][0], offset=0), Reason.MALFORMED)])
        part = [(replace(one, offset=one.offset + 1_000), outcome) for one, outcome in part]

    with ThreadPoolExecutor() as pool:
        with database.no_commit_ends():
            with pytest.raises(TryAgain):
                store.save(part)

            store.save_seconds = 20
            second = pool.submit(store.save, part)
            database.wait_for("wait_event_type = 'Lock'")

        with pytest.raises(TryAgain, match="already saved"):
            second.result()

    expected = database.tables()
    store.save(part)

    assert database.tables() == expected
    assert database.next_offset() == part[-1][0].offset + 1
    assert len(expected["rejected_events"]) == (not is_first) + 3 * (part[0][1] in Reason)


def test_the_offset_comes_only_from_the_one_that_was_read(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Two consumers have the same offset, and the slow one does not take it back. Without the
    condition of the SQL, this same test sees it go back.

    Args:
        database (Database): The empty tables, for two consumers.
        monkeypatch (pytest.MonkeyPatch): Takes the condition out of the SQL, at the end.
    """
    first, second = EVENTS[:1], EVENTS[:3]
    slow, fast = database.store(), database.store()
    slow.save(first)
    fast.start()
    fast.save(second)

    with pytest.raises(TryAgain):
        slow.save(EVENTS[1:2])

    assert database.next_offset() == second[-1][0].offset + 1

    slow.start()
    fast.save(EVENTS[3:5])
    without = MOVE_PLACE.replace(" AND next_offset = %(before)s", "")
    assert without != MOVE_PLACE
    monkeypatch.setattr(module, "MOVE_PLACE", without)
    slow.save(EVENTS[3:4])

    assert database.next_offset() == EVENTS[3][0].offset + 1


def test_the_offset_is_inside_the_part(database: Database) -> None:
    """
    After a failure, the consumer goes on from the place it finds, and refuses nothing twice. A slow
    try after that is not a sign of another log.

    Args:
        database (Database): The empty tables, for two consumers.
    """
    slow, fast = database.store(save_seconds=0.5), database.store()
    fast.save(CHECKED[:30])

    with pytest.raises(TryAgain, match="already saved"):
        slow.save(CHECKED)

    with database.admin.transaction():
        database.admin.execute("LOCK TABLE rejected_events IN SHARE MODE")

        with pytest.raises(TryAgain, match="connection"):
            slow.save(CHECKED)

    slow.save_seconds = 8
    slow.save(CHECKED)

    assert database.tables() == EXAMPLES["tables"]


@pytest.mark.parametrize("offset", [1_000, 3, None])
def test_somebody_else_moves_the_offset(database: Database, offset: int | None) -> None:
    """
    After a failure, an offset beyond the part, before it, or gone stops the consumer.

    Args:
        database (Database): The empty tables, and who moves the offset.
        offset (int | None): Where it is moved to, or None to delete its row.
    """
    store = database.store()
    store.save(CHECKED[:10])
    store.close()

    if offset is None:
        database.admin.execute("DELETE FROM consumer_offsets")
    else:
        database.move_to(offset)

    with pytest.raises(CannotSave, match="somebody else"):
        store.save(CHECKED[10:20])


FIRST, AFTER = CHECKED[10][0].offset, CHECKED[39][0].offset + 1


@pytest.mark.parametrize("offset", [FIRST - 1, FIRST, AFTER + 1])
def test_the_first_part_and_an_offset_that_was_not_there(database: Database, offset: int) -> None:
    """
    Nothing was saved, the first try fails, and then the database has an offset. At the first record
    of the part, all of it is still to be saved. Before it, or beyond the part, somebody else moves
    it.

    Args:
        database (Database): The empty tables, and who writes the offset.
        offset (int): The one that is there after the first try.
    """
    part, store = CHECKED[10:40], database.store(save_seconds=0.5)

    with database.admin.transaction():
        database.admin.execute("LOCK TABLE consumer_offsets IN SHARE MODE")

        with pytest.raises(TryAgain, match="connection"):
            store.save(part)

    database.admin.execute(
        "INSERT INTO consumer_offsets VALUES ('earthquakes', 0, %s, %s)", [offset, offset - 1]
    )
    store.save_seconds = 8

    if offset != FIRST:
        with pytest.raises(CannotSave, match=f"the offset is {offset}, and not from {FIRST} to"):
            store.save(part)

        assert not database.tables()["rejected_events"]
        return

    store.save(part)
    tables = database.tables()

    assert database.next_offset() == AFTER
    assert [one["record_offset"] for one in tables["rejected_events"]] == [
        record.offset for record, outcome in part if isinstance(outcome, Reason)
    ]
    assert {(one["event_id"], one["updated_at"]) for one in tables["earthquake_revisions"]} == {
        (outcome.event_id, outcome.updated) for _, outcome in part if isinstance(outcome, Event)
    }


def test_the_first_part_and_a_refusal_of_another_log(database: Database) -> None:
    """
    The offset is at the first record of the part, and one of its refusals is already there. It
    stops, and does not try without end.

    Args:
        database (Database): The empty tables, and who moves the offset.
    """
    database.store().save(REFUSED[:1])
    offset = REFUSED[0][0].offset
    store = database.store()
    store.place = None
    store.close()
    database.move_to(offset)

    with pytest.raises(TryAgain, match="already saved"):
        store.save(REFUSED[:3])

    with pytest.raises(CannotSave, match="another log"):
        store.save(REFUSED[:3])


def test_the_same_offset_with_another_last_record(database: Database) -> None:
    """
    Only the offset decides after a failure: the part is saved, once, and the last record is then
    the one of the part.

    Args:
        database (Database): The empty tables, and who changes the last record.
    """
    store = database.store()
    store.save(CHECKED[:10])
    store.close()
    database.admin.execute(
        "UPDATE consumer_offsets SET last_record_time_ms = 1, last_record_key = 'x'"
    )
    store.save(CHECKED[10:])

    assert database.tables() == EXAMPLES["tables"]


def test_another_log_with_the_same_name(database: Database) -> None:
    """
    A refusal is there and the offset is not after it: the second try stops, and saves nothing.

    Args:
        database (Database): The empty tables, and who deletes the offset.
    """
    database.store().save(REFUSED)
    database.admin.execute("DELETE FROM consumer_offsets")
    before = database.tables()
    store = database.store()

    with pytest.raises(TryAgain, match="already saved"):
        store.save(CHECKED)

    with pytest.raises(CannotSave, match="another log"):
        store.save(CHECKED)

    assert database.tables() == before


def test_an_error_in_the_middle_saves_nothing(database: Database) -> None:
    """
    The database refuses what the checks should have refused. It would do it again, so it stops.

    Args:
        database (Database): The empty tables, which stay empty.
    """
    record, event = EVENTS[1]
    wrong: list[Checked] = [EVENTS[0], (record, replace(event, latitude=90_000_001)), *EVENTS[2:]]

    with pytest.raises(CannotSave, match="23514") as caught:
        database.store().save(wrong)

    assert "row contains" not in str(caught.value)  # nor the text of the message

    assert not any(database.tables().values())


def test_too_slow(database: Database) -> None:
    """
    A save ends in its time, although PostgreSQL says nothing, and the same part is saved later.

    Args:
        database (Database): The empty tables, and the lock that holds the save.
    """
    store = database.store(save_seconds=0.5)

    with database.admin.transaction():
        database.admin.execute("LOCK TABLE consumer_offsets")
        start = monotonic()

        with pytest.raises(TryAgain):
            store.save(CHECKED)

        assert 0.5 <= monotonic() - start < 4

    store.save_seconds = 8
    store.save(CHECKED)

    assert database.tables() == EXAMPLES["tables"]


def test_a_connection_that_was_ended(database: Database) -> None:
    """
    The administrator ends the connection between two parts. The next try saves.

    Args:
        database (Database): The empty tables, and who ends the connection.
    """
    store = database.store()
    store.save(CHECKED[:5])
    database.admin.execute(
        "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
        " WHERE usename = 'tremor_consumer'"
    )

    with pytest.raises(TryAgain):
        store.save(CHECKED[5:])

    store.save(CHECKED[5:])

    assert database.tables() == EXAMPLES["tables"]


def test_the_wrong_password(database: Database, migrated: Stack) -> None:
    """
    It stops, and tries only once: PostgreSQL writes one refusal.

    Args:
        database (Database): Says at which port PostgreSQL is.
        migrated (Stack): The containers, for the log of PostgreSQL.
    """

    def refusals() -> int:
        """
        Count them in the log.

        Returns:
            int: How many times PostgreSQL refused the consumer.
        """
        log = migrated.compose("logs", "postgres")

        return log.count('password authentication failed for user "tremor_consumer"')

    before = refusals()

    with pytest.raises(CannotSave, match="password authentication failed"):
        Store(database.port, "wrong", "earthquakes").start()

    assert refusals() == before + 1


def test_too_many_connections(database: Database) -> None:
    """
    A connection that is refused for now has no code in Python, only a text. It passes.

    Args:
        database (Database): The administrator, who gives the consumer no connection.
    """
    database.admin.execute("ALTER ROLE tremor_consumer CONNECTION LIMIT 0")

    try:
        with pytest.raises(TryAgain, match="too many connections"):
            database.store()
    finally:
        database.admin.execute("ALTER ROLE tremor_consumer CONNECTION LIMIT -1")


def test_nobody_answers() -> None:
    """
    PostgreSQL is not there, or closes at once. Both pass.
    """
    with create_server(("127.0.0.1", 0)) as server, ThreadPoolExecutor() as pool:
        store = Store(server.getsockname()[1], "secret", "earthquakes")
        pool.submit(lambda: server.accept()[0].close())

        with pytest.raises(TryAgain):
            store.start()

    with pytest.raises(TryAgain, match="refused"):
        store.start()


def message(kind: bytes, body: bytes) -> bytes:
    """
    Write a message of PostgreSQL.

    Args:
        kind (bytes): The letter that says what it is.
        body (bytes): What it has.

    Returns:
        bytes: The bytes, with the size after the letter.
    """
    return kind + (len(body) + 4).to_bytes(4) + body


def trust(line: socket) -> None:
    """
    Accept the consumer without asking for its password.

    Args:
        line (socket): The connection with the consumer.
    """
    line.recv(4096)
    line.sendall(message(b"R", bytes(4)) + message(b"Z", b"I"))


def sign_wrong(line: socket) -> None:
    """
    Ask for the password, and answer without knowing it.

    Args:
        line (socket): The connection with the consumer.
    """
    line.recv(4096)
    line.sendall(message(b"R", (10).to_bytes(4) + b"SCRAM-SHA-256\0\0"))
    nonce = line.recv(4096).split(b"r=")[1]
    salt = base64.b64encode(b"0123456789abcdef")
    line.sendall(message(b"R", (11).to_bytes(4) + b"r=" + nonce + b"x,s=" + salt + b",i=4096"))
    line.recv(4096)
    line.sendall(message(b"R", (12).to_bytes(4) + b"v=" + base64.b64encode(bytes(32))))
    line.recv(4096)


@pytest.mark.parametrize("answer", [trust, sign_wrong])
def test_a_server_that_does_not_know_the_password(answer: Any) -> None:
    """
    It is not our PostgreSQL, so the consumer stops (ADR 36).

    Args:
        answer (Any): What the server does with the connection.
    """

    def serve() -> None:
        """
        Answer one connection.
        """
        with server.accept()[0] as line:
            answer(line)

    with create_server(("127.0.0.1", 0)) as server, ThreadPoolExecutor() as pool:
        pool.submit(serve)

        with pytest.raises(CannotSave) as caught:
            Store(server.getsockname()[1], "secret", "earthquakes").start()

    assert "secret" not in str(caught.value)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (errors.AdminShutdown, True),
        (errors.DiskFull, True),
        (errors.SerializationFailure, True),
        (errors.QueryCanceled, True),
        (errors.UniqueViolation, False),
        (errors.InsufficientPrivilege, False),
        (errors.UndefinedTable, False),
    ],
)
def test_which_errors_pass(error: type[psycopg.Error], expected: bool) -> None:
    """
    The list is that of ADR 30.

    Args:
        error (type[psycopg.Error]): The class of the error.
        expected (bool): Whether it is worth trying again.
    """
    assert passes(error()) is expected
