\# Containerized Web App Monitoring Lab



A compact self-hosted monitoring and troubleshooting lab built with \*\*Docker Compose\*\*, \*\*Python (Flask)\*\*, \*\*PostgreSQL\*\*, \*\*Prometheus\*\*, and \*\*Grafana\*\*.



\## Architecture

\- \*\*app\*\*: Flask web application connecting to PostgreSQL, exposing `/` (records visits), `/error` (intentional HTTP 500 for drills), and `/metrics` (Prometheus metrics via `prometheus-flask-exporter`).

\- \*\*db\*\*: PostgreSQL 16 database with a persistent Docker volume and healthcheck.

\- \*\*prometheus\*\*: Scrapes metrics from `http://app:5000/metrics` every 5 seconds.

\- \*\*grafana\*\*: Visualizes HTTP request counts grouped by status code (`200`, `404`, `500`).



\## Monitoring Dashboard

!\[Grafana Dashboard showing HTTP 200, 404, and simulated HTTP 500 spike](dashboard.png)



\## Quick Start

```bash

docker compose up -d --build



