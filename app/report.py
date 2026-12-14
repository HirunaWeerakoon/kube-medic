import re

# What we ask the AI to do
FORMAT = (
    "Answer in three sections, each starting on a new line with its label:\n"
    "ROOT CAUSE: one or two sentences, quoting the evidence\n"
    "FIX: the steps to take\n"
    "PREVENTION: how to stop it happening again"
)

# Finds the labels, even if the AI adds ** or # around them
LABEL = re.compile(r"^[*#\s]*(ROOT CAUSE|FIX|PREVENTION)[*\s]*:[* \t]*", re.MULTILINE | re.IGNORECASE)


def parse(text: str) -> dict | None:
    """Split the AI's reply into sections. None means it didn't follow the format."""
    pieces = LABEL.split(text)  # [intro, label, body, label, body, ...]
    sections = {
        label.lower().replace(" ", "_"): body.strip()
        for label, body in zip(pieces[1::2], pieces[2::2])
    }
    if all(sections.get(key) for key in ("root_cause", "fix", "prevention")):
        return sections
    return None