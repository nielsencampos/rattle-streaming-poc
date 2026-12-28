SELECT row_to_json(answer)::text
FROM (
    -- Nothing goes in. The times are null while the tables are empty.
    SELECT
        to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS now,
        to_char(max(occurred_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
            AS last_occurred_at,
        to_char(max(updated_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
            AS last_updated_at,
        (
            SELECT to_char(max(ingested_at) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
            FROM earthquake_revisions
        ) AS last_ingested_at
    FROM earthquakes
) AS answer
