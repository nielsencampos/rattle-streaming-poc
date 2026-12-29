SELECT row_to_json(answer)::text
FROM (
    -- $1 days, $2 limit.
    -- A limit is inside a SELECT so that PostgreSQL works it out once, and not for each row.
    -- MATERIALIZED, or PostgreSQL would read the table once for each use of the list.
    -- Only the ids are put in order, since a whole row for each event takes longer.
    WITH found AS MATERIALIZED (
        SELECT ARRAY(
            SELECT row_to_json(one)
            FROM (
                SELECT
                    event_id,
                    event_type,
                    to_char(occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
                        AS occurred_at,
                    to_char(updated_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
                        AS updated_at,
                    magnitude::text AS magnitude,
                    magnitude_type,
                    latitude::text AS latitude,
                    longitude::text AS longitude,
                    depth_km::text AS depth_km,
                    place,
                    status,
                    network
                FROM (
                    SELECT event_id
                    FROM current_earthquakes
                    WHERE event_type = 'earthquake'
                        AND occurred_at >= (SELECT now() - $1::int4 * interval '24 hours')
                    ORDER BY magnitude DESC, occurred_at DESC, event_id COLLATE "C"
                    LIMIT $2::int4 + 1
                ) AS chosen
                JOIN earthquakes USING (event_id)
                ORDER BY
                    earthquakes.magnitude DESC,
                    earthquakes.occurred_at DESC,
                    event_id COLLATE "C"
            ) AS one
        ) AS list
    )
    SELECT
        array_to_json(list[:$2::int4]) AS earthquakes,
        cardinality(list) > $2::int4 AS more
    FROM found
) AS answer
