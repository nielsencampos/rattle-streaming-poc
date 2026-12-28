SELECT row_to_json(answer)::text
FROM (
    -- $1 event_id, $2 limit. No row if there is none.
    -- MATERIALIZED, or PostgreSQL would read the table once for each use of the list.
    WITH found AS MATERIALIZED (
        SELECT ARRAY(
            SELECT row_to_json(one)
            FROM (
                SELECT
                    to_char(updated_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
                        AS updated_at,
                    magnitude::text AS magnitude,
                    status,
                    to_char(published_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
                        AS published_at,
                    to_char(ingested_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
                        AS ingested_at
                FROM (
                    SELECT *
                    FROM earthquake_revisions
                    WHERE event_id = $1::text
                    ORDER BY earthquake_revisions.updated_at DESC
                    LIMIT $2::int4 + 1
                ) AS raw
            ) AS one
        ) AS list
    )
    SELECT
        array_to_json(list[:$2::int4]) AS revisions,
        cardinality(list) > $2::int4 AS more
    FROM found
    WHERE cardinality(list) > 0
) AS answer
