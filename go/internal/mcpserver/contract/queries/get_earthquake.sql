SELECT row_to_json(answer)::text
FROM (
    -- $1 event_id. No row if there is none.
    SELECT
        event_id,
        event_type,
        to_char(occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS occurred_at,
        to_char(updated_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS updated_at,
        magnitude::text AS magnitude,
        magnitude_type,
        latitude::text AS latitude,
        longitude::text AS longitude,
        depth_km::text AS depth_km,
        place,
        status,
        network,
        superseded_by
    FROM earthquakes
    WHERE event_id = $1::text
) AS answer
