SELECT row_to_json(answer)::text
FROM (
    -- $1 start, $2 end, $3 and $4 latitudes, $5 and $6 longitudes, $7 and $8 magnitudes, $9 limit.
    -- Each one but the last may be null, which is no limit.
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
                    WHERE occurred_at >= (SELECT coalesce($1::text::timestamptz, '-infinity'))
                        AND occurred_at < (SELECT coalesce($2::text::timestamptz, 'infinity'))
                        AND latitude BETWEEN (SELECT coalesce($3::text::numeric, -90))
                            AND (SELECT coalesce($4::text::numeric, 90))
                        AND longitude BETWEEN (SELECT coalesce($5::text::numeric, -180))
                            AND (SELECT coalesce($6::text::numeric, 180))
                        AND magnitude BETWEEN (SELECT coalesce($7::text::numeric, -3))
                            AND (SELECT coalesce($8::text::numeric, 10))
                    ORDER BY occurred_at DESC, event_id COLLATE "C"
                    LIMIT $9::int4 + 1
                ) AS chosen
                JOIN earthquakes USING (event_id)
                ORDER BY earthquakes.occurred_at DESC, event_id COLLATE "C"
            ) AS one
        ) AS list
    )
    SELECT
        array_to_json(list[:$9::int4]) AS earthquakes,
        cardinality(list) > $9::int4 AS more
    FROM found
) AS answer
