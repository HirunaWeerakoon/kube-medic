import base64
import json
import os
import urllib.parse
import urllib.request

SETTINGS = ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "JIRA_PROJECT")


def enabled() -> bool:
    return all(os.getenv(name) for name in SETTINGS)


def _auth_header() -> dict:
    login = f"{os.environ['JIRA_EMAIL']}:{os.environ['JIRA_API_TOKEN']}"
    return {"Authorization": "Basic " + base64.b64encode(login.encode()).decode()}


def create_ticket(summary: str, details: str) -> str:
    """Create a Jira task and return its web address."""
    base = os.environ["JIRA_URL"].rstrip("/")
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
        headers={**_auth_header(), "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        key = json.load(response)["key"]
    return f"{base}/browse/{key}"


def recent_tickets(limit: int = 10) -> list[dict]:
    """The newest tickets in the project, newest first."""
    base = os.environ["JIRA_URL"].rstrip("/")
    query = urllib.parse.urlencode({
        "jql": f"project = {os.environ['JIRA_PROJECT']} ORDER BY created DESC",
        "fields": "summary,status,created",
        "maxResults": limit,
    })
    request = urllib.request.Request(f"{base}/rest/api/3/search/jql?{query}", headers=_auth_header())
    with urllib.request.urlopen(request, timeout=10) as response:
        issues = json.load(response)["issues"]
    return [
        {
            "key": issue["key"],
            "summary": issue["fields"]["summary"],
            "status": issue["fields"]["status"]["name"],
            "created": issue["fields"]["created"],
            "url": f"{base}/browse/{issue['key']}",
        }
        for issue in issues
    ]