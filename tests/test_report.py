from app import report


def test_splits_the_three_sections():
    text = "ROOT CAUSE: DATABASE_URL is missing.\nFIX:\n1. Add it.\n**Prevention:** Check before deploying."
    assert report.parse(text) == {
        "root_cause": "DATABASE_URL is missing.",
        "fix": "1. Add it.",
        "prevention": "Check before deploying.",
    }


def test_free_text_gives_no_report():
    assert report.parse("I am not sure.") is None
