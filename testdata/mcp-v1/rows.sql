-- The rows of cases.json, in empty tables. The events are made up. Three have the same time and the
-- same magnitude, so that the limit cuts between them. One is an explosion, one was replaced, and
-- some texts are hard to write in JSON.
INSERT INTO earthquakes (
    event_id, occurred_at, updated_at, latitude, longitude, depth_km, magnitude, magnitude_type,
    event_type, status, network, place, superseded_by
)
VALUES
    ('us_quotes', '2026-01-09T23:59:59.999Z', '2026-01-12T08:00:00Z', -90, -180, 10, 7.4, 'mww',
        'earthquake', 'reviewed', 'us', E'5 km N of "Here", \\ and\tthere\nand there', NULL),
    ('us_unicode', '2026-01-10T00:00:00Z', '2026-01-10T00:10:00Z', 0, 180, 35.125, 5, 'mb',
        'earthquake', 'reviewed', 'us', U&'Bogot\00E1 \2028 \65E5\672C \+01F30B <a> & /', NULL),
    ('us_nulls', '2026-01-10T12:00:00.5Z', '2026-01-10T12:05:00Z', 60.006167, -153.094333, -1.5,
        -0.99, NULL, 'earthquake', 'automatic', 'av', NULL, NULL),
    ('us_old', '2026-01-10T12:30:00Z', '2026-01-10T12:31:00Z', 38.5, -122.5, 2, 2.4, 'md',
        'earthquake', 'automatic', 'nc', 'the first id of an event', 'us_new'),
    ('us_new', '2026-01-10T12:30:00Z', '2026-01-10T13:00:00Z', 38.500001, -122.5, 2.001, 2.5, 'ml',
        'earthquake', 'reviewed', 'nc', 'the current id of an event', NULL),
    ('us_blast', '2026-01-11T00:00:00Z', '2026-01-11T00:01:00Z', 40, -110, 0, 8, 'ml',
        'explosion', 'reviewed', 'uu', 'larger than every earthquake here', NULL),
    ('us_tie_b', '2026-01-11T00:00:00Z', '2026-01-11T00:02:00Z', 1, 1, 1, 5, 'mb',
        'earthquake', 'reviewed', 'us', 'the same time and magnitude as us_tie_a', NULL),
    ('us_tie_a', '2026-01-11T00:00:00Z', '2026-01-11T00:03:00Z', 1, 1, 1, 5, 'mb',
        'earthquake', 'reviewed', 'us', 'the same time and magnitude as us_tie_b', NULL),
    ('us_tie_c', '2026-01-11T00:00:00Z', '2026-01-11T00:01:30Z', 1, 1, 1, 5, 'mb',
        'earthquake', 'reviewed', 'us', 'the same time and magnitude as us_tie_a', NULL),
    ('us_tie_old', '2025-06-01T00:00:00Z', '2025-06-01T00:01:00Z', 1, 1, 1, 5, 'mb',
        'earthquake', 'reviewed', 'us', 'the same magnitude as us_tie_a, and an older time', NULL),
    ('us_control', '2024-02-29T06:00:00Z', '2024-02-29T07:00:00Z', 90, 0, 1000, 10, 'mw',
        'earthquake', 'reviewed', 'us', E'\x01\b\f\r\x1f\x7f', NULL),
    ('us_ancient', '0001-01-01T00:00:00Z', '2020-01-01T00:00:00Z', 10, 10, 0, -3, 'ml',
        'earthquake', 'reviewed', 'us', 'the first moment that the consumer takes', NULL);

INSERT INTO earthquake_revisions (
    event_id, updated_at, magnitude, status, published_at, ingested_at
)
VALUES
    ('us_quotes', '2026-01-10T00:05:00Z', 7.1, 'automatic',
        '2026-01-10T00:06:00.25Z', '2026-01-10T00:06:01.123456Z'),
    ('us_quotes', '2026-01-12T08:00:00Z', 7.4, 'reviewed',
        '2026-01-12T08:01:00Z', '2026-01-12T08:01:00.9999Z'),
    ('us_old', '2026-01-10T12:31:00Z', 2.4, 'automatic',
        '2026-01-10T12:32:00Z', '2026-01-10T12:32:01Z');

INSERT INTO rejected_events (
    topic, partition_id, record_offset, reason, payload, rejected_at
)
VALUES
    ('earthquakes', 0, 7, 'no magnitude', '\x0102ff', '2026-01-10T00:00:00Z'),
    ('earthquakes', 0, 9, 'no value', '', '2026-01-10T00:00:00Z'),
    ('earthquakes', 0, 9007199254740993, 'malformed message', '\x01', '2026-01-09T00:00:00Z');
