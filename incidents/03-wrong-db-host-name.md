# Incident 3: wrong database host name

- **Date and time:** 23 Dec 2026, 20:09:48 to 20:12:17, Tbilisi time (UTC+4). Times inside the application log are UTC.
- **How it was caused:** in `docker-compose.yml` the app's `DB_HOST` was changed from `db` to `database`, and the app container was recreated. The database itself was not touched. One request per second went to the home page the whole time, to stand in for ordinary visitors.

  ```bash
  sed -i 's/DB_HOST: db$/DB_HOST: database/' docker-compose.yml
  docker compose up -d app
  ```

- **Expected before the drill:** HTTP 500 on the home page, the same kind of log line as in incident 2 but with the name `database`, and `docker compose ps -a` showing `db` as running. All three held.
- **Impact:** from the moment the recreated app container was up, at 20:09:59, the home page returned HTTP 500 ("Internal Server Error"). It did so until the corrected container was up at 20:11:23. In those 84 seconds 83 requests failed and no visit was stored. `/metrics` kept answering.
- **Detection:** the smoke test reported 4 of 5 at 20:10:03, four seconds after the change took effect. The alert `HighErrorRate` went to pending at 20:10:05 and to firing at 20:10:35, 36 seconds after the change took effect. On the dashboard the 200 line fell and the 500 line rose to about one per second. `AppDown` stayed inactive and "App reachable by Prometheus" stayed at 1.

  ![Dashboard at 20:11:05](screenshots/03-wrong-db-host-name-dashboard.png)

  ![Prometheus alerts page at 20:11:03](screenshots/03-wrong-db-host-name-alerts.png)

- **Investigation:**

  ```text
  $ curl -i http://localhost:5000/
  HTTP/1.1 500 INTERNAL SERVER ERROR

  $ docker compose ps -a
  SERVICE      STATE     STATUS
  app          running   Up 4 seconds
  db           running   Up 49 minutes (healthy)
  grafana      running   Up About an hour
  prometheus   running   Up About an hour

  $ python3 scripts/smoke_test.py
  FAIL  App home page: expected HTTP 200, got 500
  PASS  App metrics endpoint: HTTP 200
  PASS  Prometheus: HTTP 200
  PASS  Prometheus target 'flask_app': up
  PASS  Grafana: HTTP 200
  4 of 5 checks passed

  $ docker compose exec -T app sh -c 'env | grep DB_HOST'
  DB_HOST=database

  $ docker compose exec -T app getent hosts database
  (no output, exit code 2)

  $ docker compose exec -T app getent hosts db
  172.27.0.2      db

  $ docker compose logs --since 1m app | grep "OperationalError" | tail -1
  psycopg2.OperationalError: could not translate host name "database" to address: Temporary failure in name resolution
  ```

  Users saw the same symptom as in incident 2, and the log line is almost the same. The command that tells the two apart fastest is `docker compose ps -a`: here `db` is running and healthy, there it was exited. `getent hosts db` still answers from inside the app container, which rules out a general failure of Docker's name resolution. Only the name the app was given is wrong.

- **Root cause:** a wrong host name in the app's settings. `DB_HOST` said `database`, and no host of that name exists on the Compose network.
- **Fix:** the name was put back and the app container recreated at 20:11:13. `git status` showed no difference left in `docker-compose.yml`. The home page answered HTTP 200 again at 20:11:27 ("Total visits recorded in PostgreSQL: 2987"), the smoke test passed 5 of 5, and `HighErrorRate` was back to inactive by 20:12:17.

  ```bash
  sed -i 's/DB_HOST: database$/DB_HOST: db/' docker-compose.yml
  docker compose up -d app
  ```

- **Prevention:** run `scripts/smoke_test.py` right after every change to the configuration. It showed the fault four seconds after the change took effect, half a minute before the alert fired, and it does not depend on visitors hitting the page.

The complete output of the drill is in [`raw/03-wrong-db-host-name.txt`](raw/03-wrong-db-host-name.txt). The commands were run by an AI assistant on my instruction, and it helped with this write-up.
