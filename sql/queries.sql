-- Queries used while investigating the failure drills.
--
-- Run the whole file (Linux, macOS, WSL, Git Bash):
--   docker compose exec -T db psql -U appuser -d appdb < sql/queries.sql
-- In PowerShell:
--   Get-Content sql/queries.sql | docker compose exec -T db psql -U appuser -d appdb
-- (use the user and database names from your .env file)

-- 1. How many visits are stored, and when were the first and the last one?
SELECT count(*)        AS visits,
       min(visited_at) AS first_visit,
       max(visited_at) AS last_visit
FROM visits;

-- 2. Visits per minute, newest first (aggregation).
SELECT date_trunc('minute', visited_at) AS minute,
       count(*)                         AS visits
FROM visits
GROUP BY date_trunc('minute', visited_at)
ORDER BY minute DESC
LIMIT 30;

-- 3. Minutes of the last hour in which no visit was stored (LEFT JOIN against a generated list of minutes).
--    While the database is stopped nothing can be written, so that drill shows up here as a gap.
SELECT m.minute
FROM generate_series(date_trunc('minute', localtimestamp) - interval '59 minutes',
                     date_trunc('minute', localtimestamp),
                     interval '1 minute') AS m(minute)
LEFT JOIN visits v ON date_trunc('minute', v.visited_at) = m.minute
WHERE v.id IS NULL
ORDER BY m.minute;

-- 4. The five longest pauses between two consecutive visits (window function).
SELECT visited_at,
       visited_at - lag(visited_at) OVER (ORDER BY visited_at) AS pause_before_this_visit
FROM visits
ORDER BY pause_before_this_visit DESC NULLS LAST
LIMIT 5;
