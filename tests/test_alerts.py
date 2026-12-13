from fastapi.testclient import TestClient

from app import cluster, jira, llm
from app.main import app, get_api


def test_only_firing_alerts_create_tickets(monkeypatch):
    created = []
    monkeypatch.setitem(app.dependency_overrides, get_api, lambda: None)
    monkeypatch.setattr(cluster, "collect_evidence", lambda api, namespace, pod: "some evidence")
    monkeypatch.setattr(llm, "model_enabled", lambda: False)
    monkeypatch.setattr(jira, "enabled", lambda: True)
    monkeypatch.setattr(jira, "create_ticket", lambda summary, details: created.append(summary) or "url")

    alerts = [
        {"status": "firing", "labels": {"namespace": "demo", "pod": "crash-on-start"}},
        {"status": "resolved", "labels": {"namespace": "demo", "pod": "memory-hog"}},
    ]
    response = TestClient(app).post("/alerts", json={"alerts": alerts})

    assert response.status_code == 202
    assert created == ["[demo] crash-on-start is failing"]