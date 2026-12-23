# Incident 2: database stopped

- **Date and time:** 23 Dec 2026, 19:19:15 to 19:20:56, Tbilisi time (UTC+4). Times inside the application log and in the SQL output are UTC.
- **How it was caused:** the database container was stopped while one request per second went to the home page, to stand in for ordinary visitors.

  ```bash
  docker compose stop db
  ```

- **Expected before the drill:** HTTP 500 on the home page, the app still reachable for Prometheus, and only the alert `HighErrorRate` firing. All three held.
- **Impact:** the home page returned HTTP 500 ("Internal Server Error") from 19:19:15 until the database was started again at 19:20:05. In those 50 seconds 52 requests failed and no visit was stored. `/metrics` kept answering.
- **Detection:** the alert `HighErrorRate` went to pending at 19:19:20, five seconds after the stop, and to firing at 19:19:50, 35 seconds after it. On the dashboard the 200 line fell and the 500 line rose to about 0.93 per second. The smoke test reported 4 of 5. The alert `AppDown` stayed inactive and "App reachable by Prometheus" stayed at 1: Prometheus scrapes the app's `/metrics` page, which needs no database, so the app still counted as up.

  ![Dashboard at 19:20:29](screenshots/02-database-stopped-dashboard.png)

  ![Prometheus alerts page at 19:20:33](screenshots/02-database-stopped-alerts.png)

  Both pictures were taken about 25 seconds after the database was started again. The panels and the alert work on one-minute averages, so they still show the outage.

- **Investigation:**

  ```text
  $ curl -i http://localhost:5000/
  HTTP/1.1 500 INTERNAL SERVER ERROR

  $ docker compose ps -a
  SERVICE      STATE     STATUS
  app          running   Up 18 minutes
  db           exited    Exited (0) Less than a second ago
  grafana      running   Up 18 minutes
  prometheus   running   Up 18 minutes

  $ python3 scripts/smoke_test.py
  FAIL  App home page: expected HTTP 200, got 500
  PASS  App metrics endpoint: HTTP 200
  PASS  Prometheus: HTTP 200
  PASS  Prometheus target 'flask_app': up
  PASS  Grafana: HTTP 200
  4 of 5 checks passed

  $ docker compose exec -T app getent hosts db
  (no output, exit code 2)

  $ docker compose exec -T app sh -c 'env | grep DB_HOST'
  DB_HOST=db

  $ docker compose logs --since 1m app | grep "OperationalError" | tail -1
  psycopg2.OperationalError: could not translate host name "db" to address: Temporary failure in name resolution
  ```

  The log line alone does not settle it: a wrong host name in the configuration would produce the same kind of line. What settles it is `docker compose ps -a`, which shows `db` as exited, together with `DB_HOST`, which is still `db`. The name is right; the container behind it is not running.

- **Root cause:** the database container was stopped. With it stopped, the name `db` no longer resolved inside the app container, so the app could not open a connection and every request to the home page failed.
- **Fix:** `docker compose start db` at 19:20:05. The database reported healthy at 19:20:10, the home page answered HTTP 200 again ("Total visits recorded in PostgreSQL: 1065"), the smoke test passed 5 of 5, and `HighErrorRate` was back to inactive by 19:20:56.
- **What the stored data shows:** query 4 of `sql/queries.sql` lists the longest pauses between two stored visits. The longest is 50.5 seconds and ends at 15:20:05 UTC, the moment the database came back; every other pause is about one second. That pause is the outage as the data shows it. Query 3 (minutes without any visit) shows nothing for it, because the outage was shorter than a whole clock minute.

  ```text
           visited_at         | pause_before_this_visit
  ----------------------------+-------------------------
   2026-12-23 15:20:05.444729 | 00:00:50.478534
   2026-12-23 15:01:21.027772 | 00:00:08.218131
   2026-12-23 15:09:46.434376 | 00:00:01.022408
  ```

- **Prevention:** `HighErrorRate` noticed this only because visitors were hitting the page; with nobody on the site there would have been no failed requests to count, and `AppDown` cannot see it at all. A check that opens the home page itself on a schedule would notice either way. The lab's optional Zabbix web scenario is such a check; it was not running during this drill.

The complete output of the drill is in [`raw/02-database-stopped.txt`](raw/02-database-stopped.txt). The commands were run by an AI assistant on my instruction, and it helped with this write-up.
