import re
from pathlib import Path

RUNBOOK_DIR = Path(__file__).resolve().parent.parent / "runbooks"


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", text.lower()))


def keywords(runbook: str) -> set[str]:
    match = re.search(r"^Keywords:(.*)$", runbook, re.MULTILINE)
    return words(match.group(1)) if match else set()


def search(query: str, directory: Path = RUNBOOK_DIR, limit: int = 2) -> list[tuple[str, str]]:
    query_words = words(query)
    scored = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        score = len(query_words & keywords(text))
        if score:
            scored.append((score, path.name, text))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [(name, text) for _, name, text in scored[:limit]]