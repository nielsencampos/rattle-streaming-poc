"""
The times of arrival, the last record of each partition (ADR 41) and the index of the replaced
ids (ADR 43)

`published_at` and `last_record_offset` have no default, so this fails if there is already a row:
nothing here knows the right value. The consumer writes the first one after this migration.

Nothing to grant: the permissions of 0003 are on whole tables, and take in the new columns.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-25
"""

from typing import Final

from alembic import op

revision: Final[str] = "0004"
down_revision: Final[str | None] = "0003"

TIMES_OF_ARRIVAL: Final[str] = """
ALTER TABLE earthquake_revisions
    ADD COLUMN published_at timestamptz NOT NULL,
    ADD COLUMN ingested_at  timestamptz NOT NULL DEFAULT now();

COMMENT ON COLUMN earthquake_revisions.published_at IS
    'When the producer sent this version to Kafka, in UTC. It is the time that the record carries.';
COMMENT ON COLUMN earthquake_revisions.ingested_at IS
    'When the transaction that saved this version started, in UTC.';
"""

# A refused record is also a last record, and its time and its key may be anything. A timestamptz
# does not take every time of 64 bits, and a text takes neither the character zero nor bytes that
# are not UTF-8.
LAST_RECORD: Final[str] = """
ALTER TABLE consumer_offsets
    ADD COLUMN last_record_offset  bigint NOT NULL,
    ADD COLUMN last_record_time_ms bigint,
    ADD COLUMN last_record_key     bytea;

COMMENT ON COLUMN consumer_offsets.last_record_offset IS
    'Offset of the last record before next_offset, saved or refused. When the consumer starts, it reads that record again, to know that the log is the same.';
COMMENT ON COLUMN consumer_offsets.last_record_time_ms IS
    'Time of the last record, in milliseconds since 1970, as it came from Kafka. Null when the record has none.';
COMMENT ON COLUMN consumer_offsets.last_record_key IS
    'Key of the last record, byte for byte as it came from Kafka. Null when the record has none.';
"""

SUPERSEDED: Final[str] = """
CREATE INDEX earthquakes_superseded_by_idx ON earthquakes (superseded_by)
    WHERE superseded_by IS NOT NULL;
"""


def upgrade() -> None:
    """
    Add the columns, with their comments, and the index.
    """
    op.execute(TIMES_OF_ARRIVAL)
    op.execute(LAST_RECORD)
    op.execute(SUPERSEDED)


def downgrade() -> None:
    """
    Drop the index and the columns, with what is in them.
    """
    op.execute("DROP INDEX earthquakes_superseded_by_idx")
    op.execute("""
        ALTER TABLE consumer_offsets
            DROP COLUMN last_record_offset,
            DROP COLUMN last_record_time_ms,
            DROP COLUMN last_record_key
        """)
    op.execute("""
        ALTER TABLE earthquake_revisions DROP COLUMN published_at, DROP COLUMN ingested_at
        """)
