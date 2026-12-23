"""Tests for the Flask app.

They need no database: the function that opens the PostgreSQL connection is replaced
by a fake, so the tests check the app's own behaviour (routes, status codes, metrics).
"""
import psycopg2
import pytest

import app as lab


class FakeCursor:
    def __init__(self, count):
        self.count = count
        self.statements = []

    def execute(self, sql):
        self.statements.append(sql)

    def fetchone(self):
        return (self.count,)

    def close(self):
        pass


class FakeConnection:
    def __init__(self, count):
        self.cur = FakeCursor(count)
        self.committed = False
        self.closed = False

    def cursor(self):
        return self.cur

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


@pytest.fixture
def client():
    return lab.app.test_client()


def test_home_page_records_a_visit_and_shows_the_count(client, monkeypatch):
    fake = FakeConnection(count=7)
    monkeypatch.setattr(lab, "get_db_connection", lambda: fake)

    response = client.get("/")

    assert response.status_code == 200
    assert "Total visits recorded in PostgreSQL: 7" in response.get_data(as_text=True)
    assert any("INSERT INTO visits" in sql for sql in fake.cur.statements)
    assert fake.committed
    assert fake.closed


def test_home_page_returns_500_when_the_database_is_unreachable(client, monkeypatch):
    def broken_connection():
        raise psycopg2.OperationalError("could not connect to server")

    monkeypatch.setattr(lab, "get_db_connection", broken_connection)

    response = client.get("/")

    assert response.status_code == 500


def test_error_route_returns_500(client):
    assert client.get("/error").status_code == 500


def test_unknown_path_returns_404(client):
    assert client.get("/no-such-page").status_code == 404


def test_metrics_endpoint_counts_requests_by_status(client):
    client.get("/error")

    response = client.get("/metrics")
    text = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "flask_http_request_total" in text
    assert 'status="500"' in text
