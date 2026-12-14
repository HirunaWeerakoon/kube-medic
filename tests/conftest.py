import pytest


@pytest.fixture(autouse=True)
def no_real_slack(monkeypatch):
    monkeypatch.delenv("SLACK_BOT_TOKEN", raising=False)