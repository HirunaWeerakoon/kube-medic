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


def channel_name(namespace: str, pod: str) -> str:
    return f"inc-{namespace}-{pod}".replace(".", "-")[:80]


def find_channel(name: str) -> str | None:
    for channel in call("conversations.list", types="public_channel", limit=1000)["channels"]:
        if channel["name"] == name:
            return channel["id"]
    return None


def get_channel(name: str) -> str:
    """Create the incident channel, or find it if it already exists."""
    try:
        return call("conversations.create", name=name)["channel"]["id"]
    except SlackError as error:
        channel = find_channel(name) if str(error) == "name_taken" else None
        if channel is None:
            raise
        return channel


def post(channel: str, message: str) -> None:
    call("chat.postMessage", channel=channel, text=message[:3500])


def open_incident(namespace: str, pod: str, owner: str | None, messages: list[str]) -> None:
    channel = get_channel(channel_name(namespace, pod))
    if owner:
        try:
            call("conversations.invite", channel=channel, users=owner)
        except SlackError as error:
            if str(error) != "already_in_channel":
                log.warning("Could not invite the owner: %s", error)
    for message in messages:
        post(channel, message)


def read_incident(namespace: str, pod: str) -> tuple[str, str] | None:
    """Return the incident channel and what has been said in it, oldest first."""
    channel = find_channel(channel_name(namespace, pod))
    if channel is None:
        return None
    messages = call("conversations.history", channel=channel, limit=30)["messages"]
    return channel, "\n\n".join(m.get("text", "") for m in reversed(messages))[-12000:]