SELECT row_to_json(answer)::text
FROM (
    -- $1 start, $2 end. The days are of UTC, and one with no earthquake is not there.
    -- A limit is inside a SELECT so that PostgreSQL works it out once, and not for each row.
    -- MATERIALIZED, or PostgreSQL would read the table once for each use of the list.
    WITH grouped AS MATERIALIZED (
        SELECT date_trunc('day', occurred_at AT TIME ZONE 'UTC') AS part, count(*) AS count
        FROM current_earthquakes
        WHERE event_type = 'earthquake'
            AND occurred_at >= (SELECT coalesce($1::text::timestamptz, '-infinity'))
            AND occurred_at < (SELECT coalesce($2::text::timestamptz, 'infinity'))
        GROUP BY 1
    )
    SELECT
        array_to_json(ARRAY(
            SELECT row_to_json(one)
            FROM (
                SELECT to_char(part, 'YYYY-MM-DD') AS day, count
                FROM grouped
                ORDER BY part
            ) AS one
        )) AS counts,
        (SELECT coalesce(sum(count), 0) FROM grouped) AS total
) AS answer
