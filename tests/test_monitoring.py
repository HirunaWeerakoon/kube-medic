from fastapi.testclient import TestClient

from app import main, monitoring


def test_alerts_lists_only_this_namespaces_firing_alerts(monkeypatch):
    labels = {"alertname": "KubeMedicPodFailing", "namespace": "demo", "pod": "web", "severity": "warning"}
    monkeypatch.setattr(monitoring, "get_json", lambda url: [
        {"labels": labels, "startsAt": "2026-12-15T05:00:00Z"},
        {"labels": {"alertname": "Other", "namespace": "other", "pod": "x"}, "startsAt": "2026-12-15T05:00:00Z"},
        {"labels": {"alertname": "Watchdog"}, "startsAt": "2026-12-15T05:00:00Z"},
    ])

    response = TestClient(main.app).get("/alerts?namespace=demo")

    assert response.json() == {"alerts": [{
        "name": "KubeMedicPodFailing", "namespace": "demo", "pod": "web",
        "severity": "warning", "since": "2026-12-15T05:00:00Z",
    }]}

def test_trends_turn_prometheus_text_into_numbers(monkeypatch):
    seen = []

    def fake(url):
        seen.append(url)
        return {"data": {"result": [{"values": [[1000, "3"], [1060, "4"]]}]}}

    monkeypatch.setattr(monitoring, "get_json", fake)

    body = TestClient(main.app).get("/trends?namespace=demo&hours=1").json()

    assert body["failing"] == [[1000.0, 3.0], [1060.0, 4.0]]
    assert "namespace%3D%22demo%22" in seen[0]


def test_trends_reject_a_silly_range():
    assert TestClient(main.app).get("/trends?hours=99").status_code == 422