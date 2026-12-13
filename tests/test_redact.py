import pytest

from app import redact


@pytest.mark.parametrize("line, secret", [
    ("DB_PASSWORD=hunter2", "hunter2"),
    ('{"api_key": "abc123def"}', "abc123def"),
    ("connect to postgres://admin:s3cret@db:5432/app", "s3cret"),
    ("Authorization: Bearer abcdefgh12345678", "abcdefgh12345678"),
    ("using key " + "AKIA" + "A" * 16, "AKIA" + "A" * 16),
])
def test_secrets_are_hidden(line, secret):
    assert secret not in redact.mask(line)


def test_useful_errors_are_kept():
    line = "ERROR: DATABASE_URL is not set"

    assert redact.mask(line) == line
