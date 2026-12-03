"""Who may reach a lead from Discord, checked again inside the engine (spec 10.3, 22.4, 22.10).

The Assistant bot adapter (deferred with Discord's setup, decision 214) is the first check; the
engine repeats it on every Discord turn, so a flaw in the adapter alone cannot let anyone else
reach a lead. The sender is ``owner.discord_user_id`` matched by numeric ID only: display names,
nicknames and roles are never read. Bots, webhooks and direct messages are ignored, and only the
channels listed in ``channels.yaml`` reach a lead.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CHANNELS = Path("/etc/aiplatform/channels.yaml")


@dataclass(frozen=True)
class DiscordMessage:
    """What the adapter knows about a message; ``display_name`` is carried but never trusted."""

    author_id: str
    channel_id: str
    text: str
    discord_thread_id: str | None = None
    display_name: str = ""
    author_is_bot: bool = False
    webhook_id: str | None = None
    direct: bool = False


@dataclass(frozen=True)
class FrontDoor:
    """The Owner's numeric ID, the lead channels, and the ``front_door.accept`` keys."""

    owner_id: str
    channels: dict[str, str]
    """Channel ID to the lead bound to it."""
    accept: dict[str, bool]

    def admit(self, message: DiscordMessage) -> tuple[str | None, str]:
        """The lead a message goes to, or None with the reason it is ignored."""
        checks = (
            (message.direct and not self.accept.get("direct_messages"), "direct message"),
            (message.author_is_bot and not self.accept.get("bots"), "from a bot"),
            (message.webhook_id is not None and not self.accept.get("webhooks"), "from a webhook"),
            (not _same_id(message.author_id, self.owner_id), "not the Owner's user ID"),
            (message.channel_id not in self.channels, "not a lead channel"),
        )
        refused = next((reason for failed, reason in checks if failed), None)
        if refused is not None:
            return None, refused
        return self.channels[message.channel_id], "accepted"


def _same_id(given: str, owner: str) -> bool:
    """Numeric Discord IDs only; anything else, or an unset Owner ID, never matches."""
    return given.isdigit() and owner.isdigit() and int(given) == int(owner)


def load_front_door(owner_id: str, channels_path: Path, policy_raw: dict[str, Any]) -> FrontDoor:
    """Build the front door from ``channels.yaml`` (JSON syntax) and ``policy.yaml``'s keys."""
    raw = json.loads(channels_path.read_text())
    channels = {
        str(entry["id"]): str(entry["lead"])
        for entry in raw["channels"].values()
        if str(entry.get("id", "")).isdigit()
    }
    accept = dict(policy_raw.get("front_door", {}).get("accept", {}))
    return FrontDoor(owner_id=owner_id, channels=channels, accept=accept)
