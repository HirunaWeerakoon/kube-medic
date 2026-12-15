import json
import urllib.request
from fastapi.testclient import TestClient

from app import jira

from app.main import app

client = TestClient(app)
TICKET = {"summary": "Pod is crashing", "details": "some evidence"}


def test_ticket_needs_jira_settings(monkeypatch):
    monkeypatch.setattr(jira, "enabled", lambda: False)

    assert client.post("/tickets", json=TICKET).status_code == 503


def test_ticket_is_created(monkeypatch):
    monkeypatch.setattr(jira, "enabled", lambda: True)
    monkeypatch.setattr(jira, "create_ticket", lambda summary, details: "https://example.test/browse/KM-1")

    response = client.post("/tickets", json=TICKET)

    assert response.json() == {"url": "https://example.test/browse/KM-1"}


def test_ticket_list_needs_jira_settings(monkeypatch):
    monkeypatch.setattr(jira, "enabled", lambda: False)

    assert client.get("/tickets").status_code == 503


def test_ticket_list_is_returned(monkeypatch):
    monkeypatch.setattr(jira, "enabled", lambda: True)
    monkeypatch.setattr(jira, "recent_tickets", lambda: [{"key": "KM-1"}])

    assert client.get("/tickets").json() == {"tickets": [{"key": "KM-1"}]}


def test_recent_tickets_keep_only_what_the_page_needs(monkeypatch):
    for name, value in (("JIRA_URL", "https://example.test/"), ("JIRA_EMAIL", "a@b.c"),
                        ("JIRA_API_TOKEN", "token"), ("JIRA_PROJECT", "KM")):
        monkeypatch.setenv(name, value)
    reply = {"issues": [{"key": "KM-1", "fields": {
        "summary": "Pod down", "status": {"name": "To Do"}, "created": "2026-12-15T12:30:51.098+0530"}}]}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(reply).encode()

    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: FakeResponse())

    assert jira.recent_tickets() == [{
        "key": "KM-1", "summary": "Pod down", "status": "To Do",
        "created": "2026-12-15T12:30:51.098+0530", "url": "https://example.test/browse/KM-1",
    }]