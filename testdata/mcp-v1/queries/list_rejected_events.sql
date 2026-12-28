SELECT row_to_json(answer)::text
FROM (
    -- $1 limit. The payload never leaves: only its size.
    -- MATERIALIZED, or PostgreSQL would read the table once for each use of the list.
    WITH found AS MATERIALIZED (
        SELECT ARRAY(
            SELECT row_to_json(one)
            FROM (
                SELECT
                    topic,
                    partition_id AS partition,
                    record_offset AS "offset",
                    reason,
                    payload_bytes,
                    to_char(rejected_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
                        AS rejected_at
                FROM (
                    SELECT topic, partition_id, record_offset, reason, rejected_at,
                        octet_length(payload) AS payload_bytes
                    FROM rejected_events
                    ORDER BY rejected_at DESC, topic COLLATE "C", partition_id, record_offset DESC
                    LIMIT $1::int4 + 1
                ) AS raw
            ) AS one
        ) AS list
    )
    SELECT
        array_to_json(list[:$1::int4]) AS rejected_events,
        cardinality(list) > $1::int4 AS more
    FROM found
) AS answer
