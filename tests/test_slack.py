from app import llm, main, slack
from fastapi.testclient import TestClient


def test_existing_channel_is_reused(monkeypatch):
    calls = []

    def fake_call(method, **fields):
        calls.append(method)
        if method == "conversations.create":
            raise slack.SlackError("name_taken")
        if method == "conversations.list":
            return {"channels": [{"name": "inc-demo-web", "id": "C1"}]}
        return {}

    monkeypatch.setattr(slack, "call", fake_call)

    slack.open_incident("demo", "web", "U123", ["hello"])

    assert calls == ["conversations.create", "conversations.list",
                     "conversations.invite", "chat.postMessage"]


def test_recovery_posts_a_report(monkeypatch):
    posted = []
    monkeypatch.setattr(slack, "read_incident",
                        lambda namespace, pod: ("C1", "what was said"))
    monkeypatch.setattr(slack, "post", lambda channel,
                        message: posted.append(message))
    monkeypatch.setattr(llm, "model_enabled", lambda: True)
    monkeypatch.setattr(llm, "ask_model", lambda prompt: "the report")

    main.close_incident("demo", "web")

    assert len(posted) == 2
    assert "the report" in posted[1]

def test_incident_link_points_at_the_channel(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "test")
    monkeypatch.setattr(slack, "find_channel",
                        lambda name: "C123" if name == "inc-demo-crash-on-start" else None)
    client = TestClient(main.app)

    assert client.get("/incidents/demo/crash-on-start").json() == {
        "url": "https://slack.com/app_redirect?channel=C123"}
    assert client.get("/incidents/demo/web").json() == {"url": None}
