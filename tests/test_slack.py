from app import slack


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