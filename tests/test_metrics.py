from fastapi.testclient import TestClient

from app.main import app


def test_metrics_are_exposed():
    response = TestClient(app).get("/metrics")

    assert response.status_code == 200
    assert "kube_medic_diagnoses_total" in response.text