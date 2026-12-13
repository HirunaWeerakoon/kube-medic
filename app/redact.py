"""Hide anything that looks like a password or key before it leaves the cluster."""
import re

RULES = [
    # Bearer and Basic login headers
    (re.compile(r"(?i)\b(bearer\s+|authorization:\s*basic\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1***"),
    # Logins inside addresses: postgres://user:pass@host
    (re.compile(r"://[^/\s]+@"), "://***@"),
    # password=..., "api_key": "...", AWS_SECRET_ACCESS_KEY: ...
    (re.compile(
        r"(?i)([\w.-]*(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key)[\w.-]*[\"']?\s*[=:]\s*)"
        r"(\"[^\"]*\"|'[^']*'|[^\s,;&]+)"
    ), r"\1***"),
    # Keys recognisable by their shape: AWS, Google, Jira, Slack, GitHub, JWT
    (re.compile(
        r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bAIza[\w-]{30,}|\bATATT[\w=-]{20,}"
        r"|\bxox[abp]-[\w-]{10,}|\bgh[pousr]_\w{30,}|\beyJ[\w-]+\.[\w-]+\.[\w-]+"
    ), "***"),
]


def mask(text: str) -> str:
    for pattern, replacement in RULES:
        text = pattern.sub(replacement, text)
    return text