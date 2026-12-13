import base64
import json
import os
import urllib.request

SETTINGS = ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "JIRA_PROJECT")


def enabled() -> bool:
    return all(os.getenv(name) for name in SETTINGS)


def create_ticket(summary: str, details: str) -> str:
    """Create a Jira task and return its web address."""
    base = os.environ["JIRA_URL"].rstrip("/")
    login = f"{os.environ['JIRA_EMAIL']}:{os.environ['JIRA_API_TOKEN']}"
    body = {
        "fields": {
            "project": {"key": os.environ["JIRA_PROJECT"]},
            "issuetype": {"name": "Task"},
            "summary": summary,
            # Jira wants rich text as a small JSON document
            "description": {
                "type": "doc",
                "version": 1,
                "content": [{"type": "codeBlock", "content": [{"type": "text", "text": details}]}],
            },
        }
    }
    request = urllib.request.Request(
        f"{base}/rest/api/3/issue",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": "Basic " + base64.b64encode(login.encode()).decode(),
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        key = json.load(response)["key"]
    return f"{base}/browse/{key}"