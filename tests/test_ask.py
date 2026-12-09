import pytest
from fastapi.testclient import TestClient

from app import llm, main, runbooks
from tests.test_evidence import FakeApi


@pytest.mark.parametrize(
    "symptom, runbook",
    [
        ("ImagePullBackOff", "image-pull-error.md"),
        ("CrashLoopBackOff", "crash-loop.md"),
        ("OOMKilled", "out-of-memory.md"),
    ],
)
def test_search_finds_the_right_runbook(symptom, runbook):
    assert runbooks.search(symptom)[0][0] == runbook


def test_ask_uses_the_model_and_runbooks(monkeypatch):
    monkeypatch.setattr(llm, "ask_model", lambda prompt: "ANSWER " + str("DATABASE_URL" in prompt))
    main.app.dependency_overrides[main.get_api] = FakeApi
    try:
        response = TestClient(main.app).post("/ask", json={"question": "Why is it failing?"})
    finally:
        main.app.dependency_overrides.clear()
    body = response.json()
    assert body["answer"] == "ANSWER True"
    assert body["runbooks"][0] == "crash-loop.md"