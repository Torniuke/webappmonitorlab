#!/usr/bin/env python3
"""Smoke test for the lab: is every service answering, and is Prometheus scraping the app?

Run it after `docker compose up -d`, and again before and after each failure drill:

    python scripts/smoke_test.py

Exit code 0 means every check passed, 1 means at least one failed.
Only the Python standard library is used, so nothing has to be installed.
"""
import json
import sys
import urllib.error
import urllib.request

APP = "http://localhost:5000"
PROMETHEUS = "http://localhost:9090"
GRAFANA = "http://localhost:3000"
TIMEOUT_SECONDS = 5


def http_get(url):
    """Return (status code, body text). Status 0 means there was no HTTP answer at all."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:        # the server answered, but with 4xx or 5xx
        return error.code, error.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError) as error:   # refused, timed out, name not resolved
        return 0, str(error)


def check_status(name, url, expected=200):
    status, body = http_get(url)
    if status == expected:
        return True, f"{name}: HTTP {status}"
    # With no answer at all, the body holds the reason. The HTML of an error page adds nothing.
    detail = body.strip().splitlines()[0][:80] if status == 0 and body.strip() else ""
    return False, f"{name}: expected HTTP {expected}, got {status or 'no answer'} {detail}".rstrip()


def check_prometheus_target(job="flask_app"):
    """Ask Prometheus whether its last scrape of the app succeeded."""
    name = f"Prometheus target '{job}'"
    status, body = http_get(f"{PROMETHEUS}/api/v1/targets")
    if status != 200:
        return False, f"{name}: Prometheus API gave {status or 'no answer'}"
    try:
        targets = json.loads(body)["data"]["activeTargets"]
    except (ValueError, KeyError, TypeError):
        return False, f"{name}: unexpected answer from the Prometheus API"
    for target in targets:
        if target.get("labels", {}).get("job") == job:
            health = target.get("health", "unknown")
            if health == "up":
                return True, f"{name}: up"
            return False, f"{name}: {health} ({target.get('lastError', '')})"
    return False, f"{name}: Prometheus has no such target"


def main():
    results = [
        check_status("App home page", f"{APP}/"),
        check_status("App metrics endpoint", f"{APP}/metrics"),
        check_status("Prometheus", f"{PROMETHEUS}/-/ready"),
        check_prometheus_target(),
        check_status("Grafana", f"{GRAFANA}/api/health"),
    ]
    for ok, message in results:
        print(("PASS  " if ok else "FAIL  ") + message)
    failed = sum(1 for ok, _ in results if not ok)
    print(f"\n{len(results) - failed} of {len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
