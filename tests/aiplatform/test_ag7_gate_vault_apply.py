"""The vault service may ask the gate for ``vault.apply``, and for nothing else (spec v2 15.3)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate.server import GateServer
from tests.aiplatform.gate_fixtures import World, build_world

SUGGESTION = "sug-20260102-030405-a1b2c3"
ACTION = {
    "tool": "vault.apply",
    "args": {"suggestion": SUGGESTION},
    "workspace": "vault",
    "data_class": "internal",
    "class": "R",
    "task_id": SUGGESTION,
}
WRITE = {**ACTION, "tool": "docs.write", "workspace": "home"}
UNDO_SECONDS = 8


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's passkey enrolled, in the daytime."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    world.clock.now = datetime(2027, 1, 16, 12, 0, tzinfo=UTC).timestamp()
    yield world


def _as(world: World, account: str) -> Any:
    server = GateServer(world.gate, lambda _uid: account)
    return lambda op, **fields: server.handle(0, {"op": op, **fields})


def approved(world: World, account: str, action: dict[str, Any]) -> str:
    """The id of a card ``account`` asked for and the Owner approved without a proof."""
    card = _as(world, account)("request_approval", action=action)
    assert card["ok"], card
    decided = _as(world, "aiportal")("decide", id=card["result"]["id"], approve=True)
    assert decided["ok"], decided
    assert "token" not in decided["result"]
    return str(card["result"]["id"])


def test_the_whole_path(world: World) -> None:
    """The vault service asks, the Owner taps, and the token works once, after the undo time."""
    vault = _as(world, "aivault")
    card = approved(world, "aivault", ACTION)
    token = vault("collect", id=card)["result"]["token"]
    spend = {"id": card, "token": token, "action": ACTION}
    assert vault("redeem", **spend)["error"] == "held"
    world.clock.now += UNDO_SECONDS
    assert vault("redeem", **spend) == {"ok": True, "result": None}
    assert vault("redeem", **spend)["error"] == "used"


def test_a_changed_action_is_refused(world: World) -> None:
    """One other character in the arguments is another action."""
    vault = _as(world, "aivault")
    card = approved(world, "aivault", ACTION)
    token = vault("collect", id=card)["result"]["token"]
    world.clock.now += UNDO_SECONDS
    other = {**ACTION, "args": {"suggestion": SUGGESTION[:-1] + "4"}}
    assert vault("redeem", id=card, token=token, action=other)["error"] == "changed"


def test_the_tool_service_cannot_use_the_vault_tool(world: World) -> None:
    """It may not request it, spend its token, or hide it in a batch."""
    tools = _as(world, "aitools")
    assert tools("request_approval", action=ACTION)["error"] == "denied"
    card = approved(world, "aivault", ACTION)
    token = _as(world, "aivault")("collect", id=card)["result"]["token"]
    world.clock.now += UNDO_SECONDS
    assert tools("redeem", id=card, token=token, action=ACTION)["error"] == "denied"
    assert tools("request_batch", actions=[WRITE, ACTION])["error"] == "denied"
    assert _as(world, "aivault")("redeem", id=card, token=token, action=ACTION)["ok"]


def test_a_batch_of_something_else_is_still_the_gates_to_refuse(world: World) -> None:
    """An entry that isn't an object gets the gate's own answer."""
    assert _as(world, "aitools")("request_batch", actions=["x", "y"])["error"] == "bad_request"


@pytest.mark.parametrize("tool", ["docs.write", "vault.apply ", "Vault.apply", ""])
def test_the_vault_service_can_use_no_other_tool(world: World, tool: str) -> None:
    """Any other tool name is denied."""
    vault = _as(world, "aivault")
    action = {**ACTION, "tool": tool}
    assert vault("request_approval", action=action)["error"] == "denied"
    assert vault("redeem", id="ap_1", token="t", action=action)["error"] == "denied"


def denials(world: World) -> list[tuple[Any, ...]]:
    """Who was refused which tool, from the audit log."""
    return [
        (one["actor"]["account"], one["target"])  # type: ignore[index]
        for one in world.audit.events
        if one["result"] == "denied"
    ]


@pytest.mark.parametrize(
    ("account", "op", "fields", "tool"),
    [
        ("aitools", "request_approval", {"action": ACTION}, "vault.apply"),
        ("aitools", "redeem", {"id": "ap_1", "token": "t", "action": ACTION}, "vault.apply"),
        ("aitools", "request_batch", {"actions": [WRITE, ACTION]}, "vault.apply"),
        ("aivault", "request_approval", {"action": WRITE}, "docs.write"),
        ("aivault", "redeem", {"id": "ap_1", "token": "t", "action": WRITE}, "docs.write"),
    ],
)
def test_a_refused_tool_is_audited(
    world: World, account: str, op: str, fields: dict[str, Any], tool: str
) -> None:
    """The log names the account and the tool, and none of the arguments."""
    assert _as(world, account)(op, **fields)["error"] == "denied"
    assert denials(world) == [(account, tool)]
    row = world.audit.events[-1]
    assert row["event"] == "gate_request"
    assert row["actor"] == {"account": account, "via": "control_center"}
    assert SUGGESTION not in str(world.audit.events)


def test_a_long_tool_name_is_cut_in_the_log(world: World) -> None:
    """The caller chose the name, so it can't fill the log."""
    _as(world, "aivault")("request_approval", action={**ACTION, "tool": "x" * 500})
    assert denials(world) == [("aivault", "x" * 64)]


@pytest.mark.parametrize("account", ["aitools", "aivault"])
@pytest.mark.parametrize("tool", [None, ["vault.apply"], {}, 7])
def test_a_tool_that_is_not_text_is_a_bad_request(world: World, account: str, tool: Any) -> None:
    """A list used to stop the gate's answer with an error."""
    caller = _as(world, account)
    action = {**ACTION, "tool": tool}
    assert caller("request_approval", action=action)["error"] == "bad_request"
    assert caller("redeem", id="ap_1", token="t", action=action)["error"] == "bad_request"


@pytest.mark.parametrize(
    "changes",
    [
        {"class": "C"},
        {"class": "P"},
        {"class": None},
        {"data_class": "restricted"},
        {"data_class": "untrusted"},
        {"data_class": None},
    ],
)
def test_only_reversible_changes_to_open_notes(world: World, changes: dict[str, Any]) -> None:
    """Another class, or a class of data Atlas may not touch, is a bad request."""
    vault = _as(world, "aivault")
    action = {**ACTION, **changes}
    assert vault("request_approval", action=action)["error"] == "bad_request"
    assert vault("redeem", id="ap_1", token="t", action=action)["error"] == "bad_request"


def test_public_notes_are_allowed(world: World) -> None:
    """The other allowed class of data."""
    assert _as(world, "aivault")("request_approval", action={**ACTION, "data_class": "public"})[
        "ok"
    ]


def test_each_service_collects_only_its_own(world: World) -> None:
    """A token goes to the account that asked for the card."""
    ours = approved(world, "aivault", ACTION)
    theirs = approved(world, "aitools", WRITE)
    assert _as(world, "aitools")("collect", id=ours)["error"] == "not_found"
    assert _as(world, "aivault")("collect", id=theirs)["error"] == "not_found"
    assert _as(world, "aitools")("collect", id=theirs)["ok"]


@pytest.mark.parametrize(
    "op",
    ["decide", "undo", "pending", "request_batch", "allow_contact", "stop", "change_setting"],
)
def test_the_vault_service_can_do_nothing_else(world: World, op: str) -> None:
    """It can't decide its own card, or anything of the Owner's."""
    card = _as(world, "aivault")("request_approval", action=ACTION)["result"]["id"]
    answer = _as(world, "aivault")(op, id=card, approve=True, actions=[ACTION], action=ACTION)
    assert answer == {"ok": False, "error": "denied"}


def test_quiet_hours_hold_only_the_tool_service(world: World) -> None:
    """The Owner has just tapped, so a vault card is delivered and expires from now."""
    world.clock.now = datetime(2027, 1, 16, 23, 0, tzinfo=UTC).timestamp()
    morning = datetime(2027, 1, 17, 6, 0, tzinfo=UTC).timestamp()
    ours = _as(world, "aivault")("request_approval", action=ACTION)["result"]
    theirs = _as(world, "aitools")("request_approval", action=WRITE)["result"]
    assert ours["held_until"] is None
    assert theirs["held_until"] == morning
    assert theirs["expires_at"] - morning == ours["expires_at"] - world.clock.now


def test_nothing_while_stopped(world: World) -> None:
    """The kill switch stops both ends."""
    vault = _as(world, "aivault")
    card = approved(world, "aivault", ACTION)
    token = vault("collect", id=card)["result"]["token"]
    world.clock.now += UNDO_SECONDS
    assert _as(world, "aiportal")("stop")["ok"]
    assert vault("request_approval", action=ACTION)["error"] == "stopped"
    assert vault("redeem", id=card, token=token, action=ACTION)["error"] == "stopped"
