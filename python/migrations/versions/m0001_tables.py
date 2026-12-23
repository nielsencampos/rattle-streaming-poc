"""
The four tables of the project, as in docs/plan-1.0.md, with a comment on each table and column

Revision ID: 0001
Revises:
Create Date: 2026-12-23
"""

from typing import Final

from alembic import op

revision: Final[str] = "0001"
down_revision: Final[str | None] = None

EARTHQUAKES: Final[str] = """
CREATE TABLE earthquakes (
    event_id      text PRIMARY KEY,
    occurred_at   timestamptz NOT NULL,
    updated_at    timestamptz NOT NULL,
    latitude      numeric(8, 6) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude     numeric(9, 6) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    depth_km      numeric(7, 3) NOT NULL CHECK (depth_km BETWEEN -10 AND 1000),
    magnitude     numeric(4, 2) NOT NULL CHECK (magnitude BETWEEN -3 AND 10),
    magnitude_type text,
    event_type    text NOT NULL,
    status        text NOT NULL,
    network       text NOT NULL,
    place         text,
    superseded_by text
);

COMMENT ON TABLE earthquakes IS
    'One row per earthquake, with the latest version that the USGS published.';
COMMENT ON COLUMN earthquakes.event_id IS
    'USGS id of the event, the preferred one when it was read. Also the key of the Kafka message.';
COMMENT ON COLUMN earthquakes.occurred_at IS
    'When the earthquake happened, in UTC.';
COMMENT ON COLUMN earthquakes.updated_at IS
    'When the USGS last changed this event, in UTC. A newer version replaces an older one, never the reverse.';
COMMENT ON COLUMN earthquakes.latitude IS
    'Latitude of the epicenter in decimal degrees (WGS84). Negative is south.';
COMMENT ON COLUMN earthquakes.longitude IS
    'Longitude of the epicenter in decimal degrees (WGS84). Negative is west.';
COMMENT ON COLUMN earthquakes.depth_km IS
    'Depth of the event in kilometers. Negative is above the reference level, such as inside a volcano.';
COMMENT ON COLUMN earthquakes.magnitude IS
    'Magnitude that the USGS considers official. Very small earthquakes have a negative one.';
COMMENT ON COLUMN earthquakes.magnitude_type IS
    'Method used to calculate the magnitude, such as ml, md or mww. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.event_type IS
    'Kind of seismic event, such as earthquake, quarry blast or explosion.';
COMMENT ON COLUMN earthquakes.status IS
    'Review state given by the USGS: automatic (not checked by a person) or reviewed.';
COMMENT ON COLUMN earthquakes.network IS
    'Code of the seismic network that is the preferred source, such as us, ak or nc.';
COMMENT ON COLUMN earthquakes.place IS
    'Text that describes a place near the event. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.superseded_by IS
    'Id that replaced this one, when the USGS changed the preferred id. Null while this row is current.';
"""

EARTHQUAKE_REVISIONS: Final[str] = """
CREATE TABLE earthquake_revisions (
    event_id   text NOT NULL,
    updated_at timestamptz NOT NULL,
    magnitude  numeric(4, 2) NOT NULL,
    status     text NOT NULL,
    PRIMARY KEY (event_id, updated_at)
);

COMMENT ON TABLE earthquake_revisions IS
    'One row per version of an event that the consumer read, to show how its magnitude changed.';
COMMENT ON COLUMN earthquake_revisions.event_id IS
    'USGS id that the event had in this version.';
COMMENT ON COLUMN earthquake_revisions.updated_at IS
    'When the USGS published this version, in UTC.';
COMMENT ON COLUMN earthquake_revisions.magnitude IS
    'Magnitude in this version.';
COMMENT ON COLUMN earthquake_revisions.status IS
    'Review state in this version: automatic or reviewed.';
"""

REJECTED_EVENTS: Final[str] = """
CREATE TABLE rejected_events (
    topic         text NOT NULL,
    partition_id  integer NOT NULL,
    record_offset bigint NOT NULL,
    reason        text NOT NULL,
    payload       bytea NOT NULL,
    rejected_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (topic, partition_id, record_offset)
);

COMMENT ON TABLE rejected_events IS
    'One row per Kafka record that the validator refused, kept so that nothing disappears in silence.';
COMMENT ON COLUMN rejected_events.topic IS
    'Kafka topic of the record.';
COMMENT ON COLUMN rejected_events.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN rejected_events.record_offset IS
    'Offset of the record in the partition. With the topic and the partition, it identifies the record.';
COMMENT ON COLUMN rejected_events.reason IS
    'Why it was refused, such as a missing magnitude or a latitude out of range.';
COMMENT ON COLUMN rejected_events.payload IS
    'Value of the record, byte for byte as it came from Kafka.';
COMMENT ON COLUMN rejected_events.rejected_at IS
    'When the transaction that refused it started, in UTC.';
"""

CONSUMER_OFFSETS: Final[str] = """
CREATE TABLE consumer_offsets (
    topic        text NOT NULL,
    partition_id integer NOT NULL,
    next_offset  bigint NOT NULL,
    PRIMARY KEY (topic, partition_id)
);

COMMENT ON TABLE consumer_offsets IS
    'Where the consumer resumes in each partition. It changes in the same transaction as the events. The MCP user cannot read it.';
COMMENT ON COLUMN consumer_offsets.topic IS
    'Kafka topic.';
COMMENT ON COLUMN consumer_offsets.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN consumer_offsets.next_offset IS
    'Offset of the next record to read: every record before it is already saved or refused.';
"""

# Alembic creates this one by itself, with no comment.
ALEMBIC_VERSION: Final[str] = """
COMMENT ON TABLE alembic_version IS
    'One row, with the last migration that ran. Only Alembic uses it.';
COMMENT ON COLUMN alembic_version.version_num IS
    'Id of the migration, such as 0001.';
"""


def upgrade() -> None:
    """
    Create the tables, each one with its comments.
    """
    op.execute(EARTHQUAKES)
    op.execute(EARTHQUAKE_REVISIONS)
    op.execute(REJECTED_EVENTS)
    op.execute(CONSUMER_OFFSETS)
    op.execute(ALEMBIC_VERSION)


def downgrade() -> None:
    """
    Drop the tables, with everything in them.
    """
    op.execute("DROP TABLE earthquakes, earthquake_revisions, rejected_events, consumer_offsets")
