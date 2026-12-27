"""
The SQL of the consumer. It is fixed text: the values go apart, and never inside it.

The three consumers save by the same rules, which are in the decisions.
"""

from typing import Final, LiteralString

READ_PLACE: Final[LiteralString] = """
SELECT next_offset, last_record_offset, last_record_time_ms, last_record_key
FROM consumer_offsets
WHERE topic = %(topic)s AND partition_id = %(partition)s
"""

# A version replaces the one that is there only if it is newer.
SAVE_EVENT: Final[LiteralString] = """
INSERT INTO earthquakes (
    event_id, occurred_at, updated_at, latitude, longitude, depth_km, magnitude, magnitude_type,
    event_type, status, network, place
)
VALUES (
    %(event_id)s, %(occurred_at)s, %(updated_at)s, %(latitude)s, %(longitude)s, %(depth_km)s,
    %(magnitude)s, %(magnitude_type)s, %(event_type)s, %(status)s, %(network)s, %(place)s
)
ON CONFLICT (event_id) DO UPDATE
SET occurred_at = excluded.occurred_at,
    updated_at = excluded.updated_at,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    depth_km = excluded.depth_km,
    magnitude = excluded.magnitude,
    magnitude_type = excluded.magnitude_type,
    event_type = excluded.event_type,
    status = excluded.status,
    network = excluded.network,
    place = excluded.place
WHERE excluded.updated_at > earthquakes.updated_at
"""

# The first arrival of a version is the one that stays.
SAVE_REVISION: Final[LiteralString] = """
INSERT INTO earthquake_revisions (event_id, updated_at, magnitude, status, published_at)
VALUES (%(event_id)s, %(updated_at)s, %(magnitude)s, %(status)s, %(published_at)s)
ON CONFLICT (event_id, updated_at) DO NOTHING
"""

# The rule of ADR 43, after the event is saved. `ids` has its id and the other ones. It is the
# command of the consumer in Rattle, and a test compares them (ADR 58). `named` has also the ids
# that their rows point to, and `family` the rows that point to any of them.
LINK: Final[LiteralString] = """
WITH named AS MATERIALIZED (
    SELECT %(ids)s::text[] || ARRAY(
        SELECT superseded_by FROM earthquakes WHERE event_id = ANY (%(ids)s::text[])
    ) AS ids
), family AS MATERIALIZED (
    SELECT ids || ARRAY(SELECT event_id FROM earthquakes WHERE superseded_by = ANY (ids)) AS ids
    FROM named
), latest AS MATERIALIZED (
    SELECT event_id FROM earthquakes WHERE event_id = ANY ((SELECT ids FROM family)::text[])
    ORDER BY updated_at DESC, event_id COLLATE "C" LIMIT 1
)
UPDATE earthquakes
SET superseded_by = nullif((SELECT event_id FROM latest), event_id)
WHERE event_id = ANY ((SELECT ids FROM family)::text[])
    AND superseded_by IS DISTINCT FROM nullif((SELECT event_id FROM latest), event_id)
"""

# With no columns after ON CONFLICT: to name them, the user would need to read the table (ADR 47).
REFUSE: Final[LiteralString] = """
INSERT INTO rejected_events (topic, partition_id, record_offset, reason, payload)
VALUES (%(topic)s, %(partition)s, %(offset)s, %(reason)s, %(payload)s)
ON CONFLICT DO NOTHING
"""

# The offset, the last command of a part. The first one of all makes the row, and the others move
# it, only from the value that was read (ADR 5 and ADR 47).
FIRST_PLACE: Final[LiteralString] = """
INSERT INTO consumer_offsets (
    topic, partition_id, next_offset, last_record_offset, last_record_time_ms, last_record_key
)
VALUES (
    %(topic)s, %(partition)s, %(next_offset)s, %(last_offset)s, %(last_time)s, %(last_key)s
)
ON CONFLICT (topic, partition_id) DO NOTHING
"""
MOVE_PLACE: Final[LiteralString] = """
UPDATE consumer_offsets
SET next_offset = %(next_offset)s,
    last_record_offset = %(last_offset)s,
    last_record_time_ms = %(last_time)s,
    last_record_key = %(last_key)s
WHERE topic = %(topic)s AND partition_id = %(partition)s AND next_offset = %(before)s
"""
