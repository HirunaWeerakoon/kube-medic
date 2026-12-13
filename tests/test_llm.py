import io
import json

from app import llm


def test_gemini_reply_is_read(monkeypatch):
    reply = {"steps": [
        {"type": "thought"},
        {"type": "model_output", "content": [{"type": "text", "text": "Set DATABASE_URL"}]},
    ]}
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm.urllib.request, "urlopen",
                        lambda request, timeout: io.BytesIO(json.dumps(reply).encode()))

    assert llm.ask_model("why?") == "Set DATABASE_URL"