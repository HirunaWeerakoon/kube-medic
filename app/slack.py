import json
import logging
import os
import urllib.parse
import urllib.request

log = logging.getLogger("kube-medic")


class SlackError(Exception):
    pass


def enabled() -> bool:
    return bool(os.getenv("SLACK_BOT_TOKEN"))


def call(method: str, **fields) -> dict:
    request = urllib.request.Request(
        f"https://slack.com/api/{method}",
        data=urllib.parse.urlencode(fields).encode(),
        headers={"Authorization": f"Bearer {os.environ['SLACK_BOT_TOKEN']}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.load(response)
    except (OSError, ValueError) as error:
        raise SlackError(type(error).__name__) from error
    # Slack reports most failures inside a successful reply
    if not data.get("ok"):
        raise SlackError(data.get("error", "unknown"))
    return data


def get_channel(name: str) -> str:
    """Create the incident channel, or find it if it already exists."""
    try:
        return call("conversations.create", name=name)["channel"]["id"]
    except SlackError as error:
        if str(error) != "name_taken":
            raise
    for channel in call("conversations.list", types="public_channel", limit=1000)["channels"]:
        if channel["name"] == name:
            return channel["id"]
    raise SlackError("channel_not_found")


def open_incident(namespace: str, pod: str, owner: str | None, messages: list[str]) -> None:
    channel = get_channel(f"inc-{namespace}-{pod}".replace(".", "-")[:80])
    if owner:
        try:
            call("conversations.invite", channel=channel, users=owner)
        except SlackError as error:
            if str(error) != "already_in_channel":
                log.warning("Could not invite the owner: %s", error)
    for message in messages:
        call("chat.postMessage", channel=channel, text=message[:3500])