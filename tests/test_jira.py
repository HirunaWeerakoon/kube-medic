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