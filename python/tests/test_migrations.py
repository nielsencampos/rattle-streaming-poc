"""
Tests of the migrations: what the database accepts, describes and allows to each user.
"""

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors

from conftest import Connect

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
    """
    assert connect("owner").info.server_version // 10000 == 19


def test_everything_has_a_description(connect: Connect) -> None:
    """
    No table, view or column is without its comment, not even the table of Alembic.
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
    """
    with pytest.raises(errors.CheckViolation):
        connect("consumer").execute(VERSION, ["id", "2026-12-23", *numbers])


def test_consumer_can_do_its_job(connect: Connect) -> None:
    """
    A whole batch, as the plan describes it: the events, a refused one and the offset.
    """
    consumer = connect("consumer")

    for updated_at, magnitude in (("2026-12-24", 5), ("2026-12-25", 6), ("2026-12-23", 4)):
        consumer.execute(UPSERT, ["id", updated_at, 0, 0, 0, magnitude])

    assert consumer.execute("SELECT magnitude FROM earthquakes").fetchall() == [(6,)]

    for _ in range(2):  # the producer may send the same version again
        consumer.execute("""
            INSERT INTO earthquake_revisions VALUES ('id', '2026-12-24', 5, 'automatic')
            ON CONFLICT (event_id, updated_at) DO NOTHING
            """)

    consumer.execute("INSERT INTO rejected_events VALUES ('earthquakes', 0, 1, 'no magnitude', '')")
    consumer.execute("INSERT INTO consumer_offsets VALUES ('earthquakes', 0, 0)")
    move = "UPDATE consumer_offsets SET next_offset = 2 WHERE next_offset = 0"

    assert consumer.execute(move).rowcount == 1
    assert consumer.execute(move).rowcount == 0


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
    """
    connection = connect(user)
    connection.execute("SET TRANSACTION READ WRITE")

    with pytest.raises(errors.InsufficientPrivilege):
        connection.execute(statement.encode())


def test_mcp_user(connect: Connect) -> None:
    """
    The MCP user reads its four relations, in read-only mode and with a time limit.
    """
    mcp = connect("mcp")

    for name in ("earthquakes", "current_earthquakes", "earthquake_revisions", "rejected_events"):
        mcp.execute(psycopg.sql.SQL("SELECT * FROM {}").format(psycopg.sql.Identifier(name)))

    assert mcp.execute("SHOW statement_timeout").fetchone() == ("5s",)
    assert mcp.execute("SHOW transaction_read_only").fetchone() == ("on",)


def test_users_have_no_special_power(connect: Connect) -> None:
    """
    None of the three users is a superuser, nor creates users or databases.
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
    """
    with pytest.raises(RuntimeError, match="--sql is not supported"):
        command.upgrade(alembic_config, "head", sql=True)
