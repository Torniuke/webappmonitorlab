#!/usr/bin/env python3
"""Set up Zabbix monitoring of the lab's web app through the Zabbix API.

Start Zabbix first. On the first start the server has to create its database; the script waits for that:

    docker compose --profile zabbix up -d
    python scripts/zabbix_setup.py

The script creates, unless they already exist:
  - a host group and a host for the web app,
  - a web scenario that requests the app's home page every 15 seconds and expects
    HTTP 200 and the text "App is running",
  - a trigger that raises a problem while that check fails.
It also disables the host "Zabbix server" that every new Zabbix contains, because this lab runs no Zabbix agent.

Running it a second time changes nothing. Only the Python standard library is used.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("ZABBIX_URL", "http://localhost:8080") + "/api_jsonrpc.php"
USER = os.environ.get("ZABBIX_USER", "Admin")           # the administrator every new Zabbix starts with
PASSWORD = os.environ.get("ZABBIX_PASSWORD", "zabbix")  # and its default password

GROUP = "Lab"
HOST = "lab-web-app"
SCENARIO = "Home page"
URL = "http://app:5000/"   # the app as the Zabbix server container reaches it, not as this computer does
TRIGGER = "Web app home page check failed"
WAIT_SECONDS = 180


class ZabbixError(Exception):
    """The API answered, but with an error."""


def call(method, params, token=None):
    """Send one JSON-RPC request to the Zabbix API and return the "result" part of the answer."""
    body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1}).encode("utf-8")
    headers = {"Content-Type": "application/json-rpc"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(API, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=10) as response:
        answer = json.loads(response.read().decode("utf-8"))
    if "error" in answer:
        error = answer["error"]
        raise ZabbixError(f"{method}: {error.get('message', '')} {error.get('data', '')}".strip())
    return answer["result"]


def log_in():
    """Wait until the API answers and accepts the login, then return (Zabbix version, session token).

    Right after the first start the web interface is up before the server has filled the database,
    so the first attempts fail. That is expected; keep trying for WAIT_SECONDS.
    """
    deadline = time.time() + WAIT_SECONDS
    while True:
        try:
            version = call("apiinfo.version", {})
            token = call("user.login", {"username": USER, "password": PASSWORD})
            return version, token
        except (urllib.error.URLError, OSError, ValueError, ZabbixError) as error:
            if time.time() > deadline:
                sys.exit(f"Zabbix at {API} was not ready after {WAIT_SECONDS} s: {error}")
            print(f"waiting for Zabbix ... ({error})")
            time.sleep(5)


def main():
    version, token = log_in()
    print(f"Connected to Zabbix {version} as {USER}")

    groups = call("hostgroup.get", {"filter": {"name": [GROUP]}}, token)
    if groups:
        group_id = groups[0]["groupid"]
        print(f"host group '{GROUP}': already there")
    else:
        group_id = call("hostgroup.create", {"name": GROUP}, token)["groupids"][0]
        print(f"host group '{GROUP}': created")

    hosts = call("host.get", {"filter": {"host": [HOST]}}, token)
    if hosts:
        host_id = hosts[0]["hostid"]
        print(f"host '{HOST}': already there")
    else:
        # No agent interface is needed: a web scenario is run by the Zabbix server itself.
        host = {"host": HOST, "name": "Lab web app", "groups": [{"groupid": group_id}]}
        host_id = call("host.create", host, token)["hostids"][0]
        print(f"host '{HOST}': created")

    if call("httptest.get", {"hostids": host_id, "filter": {"name": [SCENARIO]}}, token):
        print(f"web scenario '{SCENARIO}': already there")
    else:
        step = {"no": 1, "name": "GET /", "url": URL, "status_codes": "200", "required": "App is running"}
        call("httptest.create", {"name": SCENARIO, "hostid": host_id, "delay": "15s", "steps": [step]}, token)
        print(f"web scenario '{SCENARIO}': created ({URL} every 15 s, expects HTTP 200)")

    if call("trigger.get", {"hostids": host_id, "filter": {"description": [TRIGGER]}}, token):
        print(f"trigger '{TRIGGER}': already there")
    else:
        # web.test.fail is 0 while the scenario passes, and the number of the failed step otherwise.
        expression = f"last(/{HOST}/web.test.fail[{SCENARIO}])<>0"
        call("trigger.create", {"description": TRIGGER, "expression": expression, "priority": 4}, token)
        print(f"trigger '{TRIGGER}': created ({expression})")

    # A new Zabbix comes with a host named "Zabbix server" that expects a Zabbix agent next to the server.
    # This lab runs no agent, so that host would report "Zabbix agent is not available" all the time.
    builtin = call("host.get", {"filter": {"host": ["Zabbix server"]}, "output": ["hostid", "status"]}, token)
    if builtin and builtin[0]["status"] == "0":
        call("host.update", {"hostid": builtin[0]["hostid"], "status": 1}, token)
        print("built-in host 'Zabbix server': disabled (this lab runs no Zabbix agent)")

    call("user.logout", [], token)
    print("\nOpen http://localhost:8080 and log in. The check is under Monitoring > Hosts > Web,")
    print("and the trigger shows up under Monitoring > Problems while the home page check fails.")


if __name__ == "__main__":
    main()
