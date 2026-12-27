"""
Tests of the migrations: what the database accepts, describes and allows to each user.
"""

from random import Random
from typing import LiteralString

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors
from sqlalchemy.exc import IntegrityError

from compare_consumers import current_ids
from conftest import Connect, Stack
from tremor_consumer.statements import LINK

VERSION = """
INSERT INTO earthquakes
VALUES (%s, '2026-12-23', %s, %s, %s, %s, %s, 'ml', 'earthquake', 'automatic', 'us', NULL, NULL)
"""
UPSERT = (
    VERSION
    + """
ON CONFLICT (event_id) DO UPDATE
SET updated_at = excluded.updated_at, magnitude = excluded.magnitude
WHERE excluded.updated_at > earthquakes.updated_at
"""
)


def test_postgresql_19(connect: Connect) -> None:
    """
    The tests run on the version of the plan.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    assert connect("owner").info.server_version // 10000 == 19


def test_everything_has_a_description(connect: Connect) -> None:
    """
    No table, view or column is without its comment, not even the table of Alembic.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    missing = (
        connect("owner")
        .execute("""
            SELECT relname, attname
            FROM pg_class
            LEFT JOIN pg_attribute ON attrelid = pg_class.oid AND attnum > 0 AND NOT attisdropped
            WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p', 'v', 'm')
                AND (obj_description(pg_class.oid, 'pg_class') IS NULL
                    OR col_description(pg_class.oid, attnum) IS NULL)
            """)
        .fetchall()
    )

    assert missing == []


def test_view(connect: Connect) -> None:
    """
    The view has the columns and the descriptions of the table, and leaves out a replaced id.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    owner = connect("owner")
    described = """
        SELECT attname, format_type(atttypid, atttypmod), col_description(attrelid, attnum)
        FROM pg_attribute WHERE attrelid = %s::regclass AND attnum > 0 ORDER BY attnum
    """
    table = owner.execute(described, ["earthquakes"]).fetchall()

    assert table.pop()[0] == "superseded_by"
    assert owner.execute(described, ["current_earthquakes"]).fetchall() == table

    owner.execute(VERSION, ["old", "2026-12-23", 1, 1, 1, 1])
    owner.execute(VERSION, ["new", "2026-12-24", 1, 1, 1, 1])
    owner.execute("UPDATE earthquakes SET superseded_by = 'new' WHERE event_id = 'old'")

    assert owner.execute("SELECT event_id FROM current_earthquakes").fetchall() == [("new",)]


@pytest.mark.parametrize(
    "numbers",
    [(-90, -180, -10, -3), (90, 180, 1000, 10), ("12.345678", "-123.456789", "662.493", "-1.33")],
)
def test_values_within_the_limits(connect: Connect, numbers: tuple[object, ...]) -> None:
    """
    The limits themselves are accepted, and so are all the decimal places of the message.

    Args:
        connect (Connect): Opens a connection as a user.
        numbers (tuple[object, ...]): The latitude, the longitude, the depth and the magnitude.
    """
    connect("consumer").execute(VERSION, ["id", "2026-12-23", *numbers])


@pytest.mark.parametrize(
    "numbers",
    [
        ("90.000001", 0, 0, 0),
        ("-90.000001", 0, 0, 0),
        (0, "180.000001", 0, 0),
        (0, "-180.000001", 0, 0),
        (0, 0, "1000.001", 0),
        (0, 0, "-10.001", 0),
        (0, 0, 0, "10.01"),
        (0, 0, 0, "-3.01"),
    ],
)
def test_values_out_of_the_limits(connect: Connect, numbers: tuple[object, ...]) -> None:
    """
    One step beyond a limit is refused.

    Args:
        connect (Connect): Opens a connection as a user.
        numbers (tuple[object, ...]): The latitude, the longitude, the depth and the magnitude. One
            of them is out.
    """
    with pytest.raises(errors.CheckViolation):
        connect("consumer").execute(VERSION, ["id", "2026-12-23", *numbers])


def test_consumer_can_do_its_job(connect: Connect) -> None:
    """
    A whole batch, as the plan describes it: the events, a refused one and the offset.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    consumer = connect("consumer")

    for updated_at, magnitude in (("2026-12-24", 5), ("2026-12-25", 6), ("2026-12-23", 4)):
        consumer.execute(UPSERT, ["id", updated_at, 0, 0, 0, magnitude])

    assert consumer.execute("SELECT magnitude FROM earthquakes").fetchall() == [(6,)]

    for _ in range(2):  # the producer may send the same version again
        consumer.execute("""
            INSERT INTO earthquake_revisions
            VALUES ('id', '2026-12-24', 5, 'automatic', '2026-12-24 00:01')
            ON CONFLICT (event_id, updated_at) DO NOTHING
            """)

    consumer.execute("INSERT INTO rejected_events VALUES ('earthquakes', 0, 1, 'no magnitude', '')")
    consumer.execute("INSERT INTO consumer_offsets VALUES ('earthquakes', 0, 1, 0, 0, 'id')")
    move = """
        UPDATE consumer_offsets
        SET next_offset = 2, last_record_offset = 1, last_record_time_ms = 1, last_record_key = 'id'
        WHERE next_offset = 1
    """

    assert consumer.execute(move).rowcount == 1
    assert consumer.execute(move).rowcount == 0


def test_times_of_arrival(connect: Connect) -> None:
    """
    PostgreSQL fills when a version was saved, and the first arrival is the one that stays.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    consumer = connect("consumer")

    for minute in (1, 2):
        consumer.execute(
            """
            INSERT INTO earthquake_revisions (event_id, updated_at, magnitude, status, published_at)
            VALUES ('id', '2026-12-24', 5, 'automatic', make_timestamptz(2026, 12, 24, 0, %s, 0))
            ON CONFLICT (event_id, updated_at) DO NOTHING
            """,
            [minute],
        )

    assert consumer.execute("""
        SELECT extract(minute FROM published_at), ingested_at = now() FROM earthquake_revisions
        """).fetchall() == [(1, True)]


@pytest.mark.parametrize(
    "statement",
    [
        """
        INSERT INTO earthquake_revisions (event_id, updated_at, magnitude, status)
        VALUES ('id', '2026-12-24', 5, 'automatic')
        """,
        "INSERT INTO consumer_offsets (topic, partition_id, next_offset) VALUES ('t', 0, 1)",
    ],
)
def test_what_cannot_be_forgotten(connect: Connect, statement: str) -> None:
    """
    A version without the time of its record is refused, and so is an offset without its record.

    Args:
        connect (Connect): Opens a connection as a user.
        statement (str): The command that leaves a column out.
    """
    with pytest.raises(errors.NotNullViolation):
        connect("consumer").execute(statement)


@pytest.mark.parametrize(
    ("time_ms", "key"),
    [(None, None), (2**63 - 1, b""), (-(2**63), b"\x00\xff")],
)
def test_last_record_may_be_a_refused_one(
    connect: Connect, time_ms: int | None, key: bytes | None
) -> None:
    """
    Any time and any key that Kafka may give come back equal, and none is not the same as empty.

    Args:
        connect (Connect): Opens a connection as a user.
        time_ms (int | None): The time of the record, or None if it has none.
        key (bytes | None): Its key, or None if it has none.
    """
    consumer = connect("consumer")
    consumer.execute("INSERT INTO consumer_offsets VALUES ('t', 0, 1, 0, %s, %s)", [time_ms, key])

    assert consumer.execute(
        "SELECT last_record_time_ms, last_record_key FROM consumer_offsets"
    ).fetchall() == [(time_ms, key)]


@pytest.mark.parametrize(
    "change",
    [
        "next_offset = 9",
        "last_record_offset = 1",
        "next_offset = 4",
        "next_offset = 9, last_record_offset = 7",
    ],
)
def test_the_two_offsets_follow(connect: Connect, change: LiteralString) -> None:
    """
    The next offset is the one after the last record (ADR 60). With 9 and 4, a consumer would leave
    out the records from 5 to 8, and say nothing.

    Args:
        connect (Connect): Opens a connection as a user.
        change (LiteralString): What the command sets, so that the two do not follow.
    """
    consumer = connect("consumer")
    consumer.execute("INSERT INTO consumer_offsets VALUES ('t', 0, 5, 4)")
    consumer.execute("UPDATE consumer_offsets SET next_offset = 6, last_record_offset = 5")
    consumer.execute("UPDATE consumer_offsets SET next_offset = 5, last_record_offset = 4")

    with pytest.raises(errors.CheckViolation, match="consumer_offsets_follow"):
        consumer.execute("UPDATE consumer_offsets SET " + change)


def test_a_new_row_with_offsets_that_do_not_follow(connect: Connect) -> None:
    """
    It is refused from the first row.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    with pytest.raises(errors.CheckViolation, match="consumer_offsets_follow"):
        connect("consumer").execute("INSERT INTO consumer_offsets VALUES ('t', 0, 9, 4)")


def test_the_migration_stops_at_a_wrong_row(migrated: Stack, alembic_config: Config) -> None:
    """
    A row that was already wrong is not hidden: the migration fails, and the row stays.

    Args:
        migrated (Stack): The containers, with the tables.
        alembic_config (Config): Where the last migration is undone and tried again.
    """
    command.downgrade(alembic_config, "0004")

    try:
        with migrated.connect("owner") as owner:
            owner.execute("INSERT INTO consumer_offsets VALUES ('t', 0, 9, 4)")

        with pytest.raises(IntegrityError, match="consumer_offsets_follow"):
            command.upgrade(alembic_config, "head")

        with migrated.connect("owner") as owner:
            assert owner.execute(
                "DELETE FROM consumer_offsets RETURNING next_offset, last_record_offset"
            ).fetchall() == [(9, 4)]
            assert owner.execute("SELECT version_num FROM alembic_version").fetchall() == [
                ("0004",)
            ]
    finally:
        command.upgrade(alembic_config, "head")


@pytest.mark.parametrize("seed", range(150))
def test_ids_that_change(connect: Connect, seed: int) -> None:
    """
    After each message of a random history, the rows are those of the model.

    Args:
        connect (Connect): Opens a connection as a user.
        seed (int): Chooses the history. The same seed gives the same one.
    """
    random = Random(seed)
    consumer = connect("consumer")
    ids = ["a1", "B1", "a-2", "a10", "Z", "é"]  # their order changes with the language
    messages: list[tuple[str, int, list[str]]] = []

    for _ in range(12):
        event_id, day = random.choice(ids), random.randint(1, 6)
        others = random.sample(ids, random.choice([0, 0, 1, 2]))
        messages.append((event_id, day, others))
        consumer.execute(UPSERT, [event_id, f"2026-12-{day}", 0, 0, 0, 1])
        consumer.execute(LINK, {"ids": [event_id, *others]})
        rows = consumer.execute(
            "SELECT event_id, extract(day FROM updated_at)::integer, superseded_by FROM earthquakes"
        )

        assert {one: (day, head) for one, day, head in rows} == current_ids(messages), messages


def test_the_rule_of_the_ids_uses_the_index(start_of_the_table: None, connect: Connect) -> None:
    """
    The condition of the index does not stop PostgreSQL from using it in the rule.

    Args:
        start_of_the_table (None): Leaves the table as PostgreSQL may know it when it makes its
            plans.
        connect (Connect): Opens a connection as a user.
    """
    owner = connect("owner")
    owner.execute("SET LOCAL enable_seqscan = off")  # as in the session of the consumer
    plan = owner.execute("EXPLAIN " + LINK, {"ids": ["id"]}).fetchall()

    assert "earthquakes_superseded_by_idx" in str(plan)


@pytest.mark.parametrize(
    ("user", "statement"),
    [
        ("consumer", "DELETE FROM earthquakes"),
        ("consumer", "TRUNCATE earthquakes"),
        ("consumer", "UPDATE earthquake_revisions SET magnitude = 1"),
        ("consumer", "SELECT * FROM rejected_events"),
        ("consumer", "SELECT * FROM alembic_version"),
        ("consumer", "CREATE TABLE mine (id integer)"),
        ("consumer", "CREATE TEMPORARY TABLE mine (id integer)"),
        ("mcp", "SELECT * FROM consumer_offsets"),
        ("mcp", "SELECT * FROM alembic_version"),
        ("mcp", "INSERT INTO earthquake_revisions VALUES ('id', now(), 1, 'automatic')"),
        ("mcp", "UPDATE earthquakes SET magnitude = 1"),
        ("mcp", "DELETE FROM rejected_events"),
        ("mcp", "CREATE TABLE mine (id integer)"),
        ("mcp", "CREATE TEMPORARY TABLE mine (id integer)"),
    ],
)
def test_what_a_user_may_not_do(connect: Connect, user: str, statement: str) -> None:
    """
    The permission is missing, and not only the read-only mode, which a user may turn off.

    Args:
        connect (Connect): Opens a connection as a user.
        user (str): Who tries.
        statement (str): What it tries.
    """
    connection = connect(user)
    connection.execute("SET TRANSACTION READ WRITE")

    with pytest.raises(errors.InsufficientPrivilege):
        connection.execute(statement.encode())


def test_mcp_user(connect: Connect) -> None:
    """
    The MCP user reads its four relations, in read-only mode and with a time limit.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    mcp = connect("mcp")

    for name in ("earthquakes", "current_earthquakes", "earthquake_revisions", "rejected_events"):
        mcp.execute(psycopg.sql.SQL("SELECT * FROM {}").format(psycopg.sql.Identifier(name)))

    assert mcp.execute("SHOW statement_timeout").fetchone() == ("5s",)
    assert mcp.execute("SHOW transaction_read_only").fetchone() == ("on",)


def test_only_the_consumer_keeps_its_plans(connect: Connect) -> None:
    """
    PostgreSQL uses general plans for the consumer, and chooses by itself for the other two.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    modes = {
        user: connect(user).execute("SHOW plan_cache_mode").fetchone()
        for user in ("owner", "consumer", "mcp")
    }

    assert modes == {"owner": ("auto",), "consumer": ("force_generic_plan",), "mcp": ("auto",)}


def test_users_have_no_special_power(connect: Connect) -> None:
    """
    None of the three users is a superuser, nor creates users or databases.

    Args:
        connect (Connect): Opens a connection as a user.
    """
    users = (
        connect("owner")
        .execute("""
            SELECT rolname,
                rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls OR rolreplication
            FROM pg_roles WHERE rolname LIKE 'tremor%' ORDER BY rolname
            """)
        .fetchall()
    )

    assert users == [("tremor_consumer", False), ("tremor_mcp", False), ("tremor_owner", False)]


def test_no_offline_mode(alembic_config: Config) -> None:
    """
    `--sql` promises not to touch the database, so it is refused and not ignored.

    Args:
        alembic_config (Config): Where the migrations would run.
    """
    with pytest.raises(RuntimeError, match="--sql is not supported"):
        command.upgrade(alembic_config, "head", sql=True)
