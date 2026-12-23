# Web app monitoring lab

A small web application with a database, watched by Prometheus and Grafana. I use it to practise what application support is about: noticing that something is wrong, finding the cause, fixing it and writing it down.

I built it in December 2026 as a learning project and extended it with an AI assistant, which wrote the Grafana provisioning, the alert rules, the tests, the CI workflow, the smoke test, the SQL queries, the Zabbix setup and this README. The three failure drills were run with the assistant at the terminal: it executed the commands and wrote the reports from the output and from my answers to its questions about each one.

## What runs

| Service | Image | Port | Purpose |
|---|---|---|---|
| `app` | built from `app/` (Python 3.11, Flask) | 5000 | `/` stores a visit in PostgreSQL and shows the total, `/error` returns HTTP 500 on purpose, `/metrics` exposes Prometheus metrics |
| `db` | `postgres:16-alpine` | internal only | Stores the visits; the data survives restarts in a named volume |
| `prometheus` | `prom/prometheus` | 9090 | Scrapes `app:5000/metrics` every 5 seconds and evaluates two alert rules |
| `grafana` | `grafana/grafana` | 3000 | Dashboard, loaded from files in this repository |

```mermaid
flowchart LR
    user[Browser or curl] -->|HTTP, port 5000| app[Flask app]
    app -->|SQL| db[(PostgreSQL)]
    prom[Prometheus] -->|scrapes /metrics every 5 s| app
    graf[Grafana] -->|PromQL| prom
```

## Run it

```bash
cp .env.example .env          # then change the passwords in .env
docker compose up -d --build
python scripts/smoke_test.py  # wait about ten seconds first; five checks, all should pass
```

| What | Address |
|---|---|
| App | http://localhost:5000 |
| Prometheus | http://localhost:9090 (alert rules: http://localhost:9090/alerts) |
| Grafana | http://localhost:3000 (user and password from `.env`) |

The dashboard "Web app monitoring" is there as soon as Grafana starts: the data source and the dashboard are provisioned from the `grafana/` folder.

![The dashboard during the HTTP 500 drill on 23 Dec 2026](dashboard.png)

## Monitoring

| Panel | Query |
|---|---|
| Requests per second by HTTP status | `sum by (status) (rate(flask_http_request_total[1m]))` |
| 5xx responses per second | `sum(rate(flask_http_request_total{status=~"5.."}[1m]))` |
| Response time, 95th percentile | `histogram_quantile(0.95, sum by (le) (rate(flask_http_request_duration_seconds_bucket[1m])))` |
| App reachable by Prometheus | `up{job="flask_app"}` |

Alert rules in `prometheus/alerts.yml`:

- `AppDown`: Prometheus could not scrape the app for 30 seconds.
- `HighErrorRate`: more than one 5xx response every ten seconds, averaged over a minute, for 30 seconds.

## Failure drills

Three failures the lab can be put into on purpose. Each one is written up in [`incidents/`](incidents/): how it was caused, what a user saw, how the cause was found, the fix, and what would catch it earlier.

| # | Drill | How to cause it | Report |
|---|---|---|---|
| 1 | HTTP 500 errors from the app | request `http://localhost:5000/error` once a second, twenty times | [incident 1](incidents/01-http-500.md) |
| 2 | Database stopped | `docker compose stop db` | [incident 2](incidents/02-database-stopped.md) |
| 3 | Wrong database host name | set `DB_HOST` to a name that does not exist, then `docker compose up -d app` | [incident 3](incidents/03-wrong-db-host-name.md) |

## Zabbix (optional)

Zabbix watches the same app from the outside: it requests the home page the way a user would, while Prometheus reads the numbers the app reports about itself. It needs three more containers (the Zabbix server, its web interface and its own PostgreSQL), so it starts only when asked for:

```bash
docker compose --profile zabbix up -d
python scripts/zabbix_setup.py   # waits until Zabbix is ready, then creates the check through the Zabbix API
```

Zabbix web interface: http://localhost:8080, user `Admin`, password `zabbix`. That is the login every new Zabbix starts with, so the port is open on this computer only.

The script creates a host `lab-web-app` with a web scenario that requests `http://app:5000/` every 15 seconds and expects HTTP 200 and the text "App is running", and a trigger named "Web app home page check failed". While the check fails, the trigger is listed under Monitoring > Problems. It fails when the app is stopped, and also when only the database is stopped: the app then still answers Prometheus, but its home page returns HTTP 500.

The script also disables the host "Zabbix server" that every new Zabbix contains. That host expects a Zabbix agent, which this lab does not run, so it would show a problem all the time.

Stop everything with `docker compose --profile zabbix down`. A plain `docker compose down` leaves the three Zabbix containers running.

## Tests and CI

```bash
pip install -r app/requirements.txt -r requirements-dev.txt
pytest -v
```

The tests replace the database connection with a fake, so they run without Docker. GitHub Actions runs them on every push and also checks that `docker-compose.yml` is valid (`.github/workflows/ci.yml`).

## SQL queries

`sql/queries.sql`: visits per minute, the minutes with no visits at all (the outage window), and the longest pauses between two visits. In incident 2 the last query shows the outage as a 50-second pause in the stored data.

## Layout

```text
app/                    Flask app, Dockerfile, requirements
prometheus/             scrape configuration and alert rules
grafana/provisioning/   data source and dashboard provider
grafana/dashboards/     the dashboard as JSON
incidents/              one report per drill, with screenshots and the raw output
scripts/smoke_test.py   checks that every service answers
scripts/zabbix_setup.py creates the Zabbix check through the Zabbix API
sql/queries.sql         queries on the stored visits
tests/                  pytest tests for the app
```
