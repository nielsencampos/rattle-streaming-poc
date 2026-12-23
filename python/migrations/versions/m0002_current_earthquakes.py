"""
The view current_earthquakes, which leaves out the ids that were replaced (ADR 6)

A comment does not pass from a table to a view, so each column has its own again.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-23
"""

from typing import Final

from alembic import op

revision: Final[str] = "0002"
down_revision: Final[str | None] = "0001"

CURRENT_EARTHQUAKES: Final[str] = """
CREATE VIEW current_earthquakes WITH (security_invoker = true) AS
SELECT
    event_id,
    occurred_at,
    updated_at,
    latitude,
    longitude,
    depth_km,
    magnitude,
    magnitude_type,
    event_type,
    status,
    network,
    place
FROM earthquakes
WHERE superseded_by IS NULL;

COMMENT ON VIEW current_earthquakes IS
    'The earthquakes without the rows whose id was replaced: one row per event. Questions start here.';
COMMENT ON COLUMN current_earthquakes.event_id IS
    'USGS id of the event, the preferred one when it was read. Also the key of the Kafka message.';
COMMENT ON COLUMN current_earthquakes.occurred_at IS
    'When the earthquake happened, in UTC.';
COMMENT ON COLUMN current_earthquakes.updated_at IS
    'When the USGS last changed this event, in UTC. A newer version replaces an older one, never the reverse.';
COMMENT ON COLUMN current_earthquakes.latitude IS
    'Latitude of the epicenter in decimal degrees (WGS84). Negative is south.';
COMMENT ON COLUMN current_earthquakes.longitude IS
    'Longitude of the epicenter in decimal degrees (WGS84). Negative is west.';
COMMENT ON COLUMN current_earthquakes.depth_km IS
    'Depth of the event in kilometers. Negative is above the reference level, such as inside a volcano.';
COMMENT ON COLUMN current_earthquakes.magnitude IS
    'Magnitude that the USGS considers official. Very small earthquakes have a negative one.';
COMMENT ON COLUMN current_earthquakes.magnitude_type IS
    'Method used to calculate the magnitude, such as ml, md or mww. Null when the USGS gives none.';
COMMENT ON COLUMN current_earthquakes.event_type IS
    'Kind of seismic event, such as earthquake, quarry blast or explosion.';
COMMENT ON COLUMN current_earthquakes.status IS
    'Review state given by the USGS: automatic (not checked by a person) or reviewed.';
COMMENT ON COLUMN current_earthquakes.network IS
    'Code of the seismic network that is the preferred source, such as us, ak or nc.';
COMMENT ON COLUMN current_earthquakes.place IS
    'Text that describes a place near the event. Null when the USGS gives none.';
"""


def upgrade() -> None:
    """
    Create the view, with its comments.
    """
    op.execute(CURRENT_EARTHQUAKES)


def downgrade() -> None:
    """
    Drop the view.
    """
    op.execute("DROP VIEW current_earthquakes")
