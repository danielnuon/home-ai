"""16.1 follow-ups and 16.5 batch cards in the gate (decision 246; spec 11.6 to 11.8)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate import outbound, quiet, totp
from aiplatform.approval_gate.approvals import EXPIRY_SECONDS, held_until
from aiplatform.approval_gate.gate import BATCH_MAX, Ask, GateError
from aiplatform.approval_gate.server import GateServer
from tests.aiplatform.gate_fixtures import BRAIN, World, build_world

PAT, SAM = "pat@example.org", "sam@example.org"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """Mail sending on; Pat and Sam allowlisted for replies; Owner's phone enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    world.gate.change_setting("outbound.mail_send", "on", world.brain())
    for address, name in ((PAT, "Pat"), (SAM, "Sam")):
        world.gate.allowlist.add(
            outbound.Entry(address, name, "home", "owner", frozenset({"reply"})), "ap_seed"
        )
    yield world


def send(to: str = PAT, subject: str = "Re: Thursday", **extra: Any) -> dict[str, Any]:
    """A T2 mail.send reply from the owner's principal."""
    return {
        "tool": "mail.send",
        "args": {
            "draft_sha256": (to[0] * 64)[:64],
            "account": "icloud",
            "principal": "owner",
            "to": [to],
            "subject": subject,
            "kind": "reply",
        },
        "workspace": "personal",
        "data_class": "internal",
        "class": "R",
        "tier": "T2",
        "principal": "owner",
        "task_id": "task-1",
        **extra,
    }


def code(world: World) -> str:
    """The current TOTP code."""
    return totp.code_at(world.secrets[totp.SECRET_NAME], int(world.clock.now // 30))


# TOTP reuse (11.7) ------------------------------------------------------------------------


def test_a_discord_send_code_covers_sends_for_15_minutes(world: World) -> None:
    """After one accepted code, T2 sends in Discord need none until 15 minutes pass."""
    first = world.gate.request_approval(send(), "aitools")
    with pytest.raises(GateError, match="refused"):
        world.gate.decide(first["id"], True, Ask("discord", "owner"))
    world.gate.decide(first["id"], True, Ask("discord", "owner", code(world)))
    world.clock.now += 14 * 60
    second = world.gate.request_approval(send(SAM), "aitools")
    assert world.gate.decide(second["id"], True, Ask("discord", "owner"))["status"] == "approved"
    world.clock.now += 61
    third = world.gate.request_approval(send(subject="Re: Friday"), "aitools")
    with pytest.raises(GateError, match="refused"):
        world.gate.decide(third["id"], True, Ask("discord", "owner"))


def test_reuse_never_covers_class_c_or_restricted(world: World) -> None:
    """A recent code does not stand in for the code a class C or restricted card needs."""
    first = world.gate.request_approval(send(), "aitools")
    world.gate.decide(first["id"], True, Ask("discord", "owner", code(world)))
    new = send("new@example.org", tier="T3")
    new["class"] = "C"
    card = world.gate.request_approval(new, "aitools")
    with pytest.raises(GateError, match="refused"):
        world.gate.decide(card["id"], True, Ask("discord", "owner"))
    restricted = world.gate.request_approval(send(SAM, data_class="restricted"), "aitools")
    with pytest.raises(GateError, match="refused"):
        world.gate.decide(restricted["id"], True, Ask("discord", "owner"))


def test_reuse_is_cleared_by_a_lockout_and_a_desk_reset(world: World) -> None:
    """Five wrong codes or a step-up reset end the reuse window."""
    first = world.gate.request_approval(send(), "aitools")
    world.gate.decide(first["id"], True, Ask("discord", "owner", code(world)))
    second = world.gate.request_approval(send(SAM), "aitools")
    for _ in range(5):
        with pytest.raises(GateError):
            world.gate.resume(None, Ask("discord", "owner", "000000"))
    with pytest.raises(GateError, match="refused"):
        world.gate.decide(second["id"], True, Ask("discord", "owner"))
    world.clock.now += 16 * 60
    third = world.gate.request_approval(send(subject="Re: later"), "aitools")
    world.gate.decide(third["id"], True, Ask("discord", "owner", code(world)))
    assert world.gate._totp_at is not None
    world.gate.reset_step_up()
    assert world.gate._totp_at is None


def test_denying_or_brain_never_needs_a_code(world: World) -> None:
    """Brain stays one tap for T2 sends; denying never asks."""
    card = world.gate.request_approval(send(), "aitools")
    assert world.gate.decide(card["id"], False, Ask("discord", "owner"))["status"] == "denied"
    other = world.gate.request_approval(send(SAM), "aitools")
    assert world.gate.decide(other["id"], True, BRAIN)["status"] == "approved"


# Quiet hours (11.8) -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("clock", "value", "release"),
    [
        ("23:30", "22:00–06:00", "+1 06:00"),
        ("01:00", "22:00–06:00", "06:00"),
        ("22:00", "22:00–06:00", "+1 06:00"),
        ("06:00", "22:00–06:00", None),
        ("12:00", "22:00–06:00", None),
        ("02:00", "01:00-05:00", "05:00"),
        ("05:30", "01:00-05:00", None),
        ("00:30", "01:00-05:00", None),
        ("23:00", "23:00–07:00", "+1 07:00"),
        ("03:00", "22:00–22:00", None),
        ("03:00", "late", None),
        ("03:00", None, None),
        ("03:00", "25:00–06:00", None),
    ],
)
def test_quiet_window(clock: str, value: object, release: str | None) -> None:
    """Inside the window a card is held until its end; the end itself is outside."""
    day = datetime(2027, 1, 15, tzinfo=UTC)
    hour, minute = map(int, clock.split(":"))
    now = (day + timedelta(hours=hour, minutes=minute)).timestamp()
    expected = None
    if release:
        plus, _, at = release.rpartition(" ")
        hour, minute = map(int, at.split(":"))
        expected = (day + timedelta(days=1 if plus else 0, hours=hour, minutes=minute)).timestamp()
    assert quiet.held_until(now, value, UTC) == expected


def test_quiet_window_uses_the_given_zone() -> None:
    """03:00 UTC is 19:00 the day before in UTC-8, outside 22:00–06:00."""
    now = datetime(2027, 1, 15, 3, tzinfo=UTC).timestamp()
    assert quiet.held_until(now, "22:00–06:00", timezone(timedelta(hours=-8))) is None
    assert quiet.held_until(now, "22:00–06:00", UTC) is not None


def test_a_night_card_expires_two_hours_after_delivery(world: World) -> None:
    """A card raised in quiet hours is held to 06:00 and expires two hours after."""
    world.clock.now = datetime(2027, 1, 15, 23, 30, tzinfo=UTC).timestamp()
    card = world.gate.request_approval(send(), "aitools")
    six = datetime(2027, 1, 16, 6, tzinfo=UTC).timestamp()
    assert card["held_until"] == six
    assert card["expires_at"] == six + EXPIRY_SECONDS["R"]
    row = world.gate.approvals.get(card["id"])
    assert held_until(row) == six
    world.clock.now = six + 3600
    assert world.gate.decide(card["id"], True, BRAIN)["status"] == "approved"


def test_a_day_card_is_not_held(world: World) -> None:
    """Outside quiet hours the expiry starts at once."""
    world.clock.now = datetime(2027, 1, 15, 12, tzinfo=UTC).timestamp()
    card = world.gate.request_approval(send(), "aitools")
    assert card["held_until"] is None
    assert held_until(world.gate.approvals.get(card["id"])) is None
    assert card["expires_at"] == world.clock.now + EXPIRY_SECONDS["R"]


# Batch cards (11.6) -------------------------------------------------------------------------


def test_a_batch_is_hash_bound_per_item_and_ticked_items_get_tokens(world: World) -> None:
    """One decision approves the ticked messages and denies the rest; each redeems alone."""
    actions = [send(), send(SAM)]
    batch = world.gate.request_batch(actions, "aitools")
    first, second = (item["id"] for item in batch["items"])
    assert world.gate.batch(batch["id"]) == [first, second]
    result = world.gate.decide_batch(batch["id"], [first], BRAIN)
    assert set(result["approved"]) == {first} and result["denied"] == [second]
    world.clock.now += 9
    with pytest.raises(GateError):
        world.gate.redeem(first, result["approved"][first], actions[1], "aitools")
    world.gate.redeem(first, result["approved"][first], actions[0], "aitools")
    assert world.gate.approvals.get(second)["status"] == "denied"


def test_a_batch_counts_once_toward_the_hourly_limit(world: World) -> None:
    """Ten messages on one card do not cancel the task."""
    actions = [send(f"p{i}@example.org", tier="T3", **{"class": "C"}) for i in range(BATCH_MAX)]
    batch = world.gate.request_batch(actions, "aitools")
    assert len(batch["items"]) == BATCH_MAX
    for i in range(4):
        world.gate.request_approval(send(subject=f"Re: {i}"), "aitools")
    with pytest.raises(GateError, match="cancelled"):
        world.gate.request_approval(send(subject="Re: one too many"), "aitools")


@pytest.mark.parametrize(
    "build",
    [
        lambda: [send()],
        lambda: [send(f"p{i}@example.org") for i in range(BATCH_MAX + 1)],
        lambda: [send(), send(SAM, task_id="task-2")],
        lambda: [send(), send(SAM, workspace="household")],
        lambda: [send(), {**send(SAM), "tool": "fs.write"}],
        lambda: [send(), send()],
        lambda: [send(), "not an action"],
        lambda: "not a list",
    ],
)
def test_bad_batches_are_refused_whole(world: World, build: Any) -> None:
    """Size, one task and workspace, send tools only, no duplicates: else nothing is recorded."""
    with pytest.raises(GateError):
        world.gate.request_batch(build(), "aitools")
    assert world.gate.approvals.pending() == []


def test_one_bad_item_records_nothing(world: World) -> None:
    """An understated tier on one item refuses the whole batch before any card exists."""
    with pytest.raises(GateError, match="T3"):
        world.gate.request_batch([send(), send("new@example.org")], "aitools")
    assert world.gate.approvals.pending() == []


def test_batch_decisions_need_the_strictest_proof(world: World) -> None:
    """A class C item needs the passkey in Brain; unticking it makes the batch one tap."""
    new = send("new@example.org", tier="T3", **{"class": "C"})
    batch = world.gate.request_batch([send(), new], "aitools")
    first, second = (item["id"] for item in batch["items"])
    with pytest.raises(GateError, match="step"):
        world.gate.decide_batch(batch["id"], [first, second], BRAIN)
    assert world.gate.approvals.get(second)["status"] == "pending"
    result = world.gate.decide_batch(batch["id"], [first], BRAIN)
    assert set(result["approved"]) == {first}


def test_batch_ids_must_belong_and_items_must_be_pending(world: World) -> None:
    """Foreign ids are refused; a batch partly decided elsewhere cannot be decided again."""
    batch = world.gate.request_batch([send(), send(SAM)], "aitools")
    other = world.gate.request_approval(send(subject="Other"), "aitools")
    with pytest.raises(GateError, match="this batch"):
        world.gate.decide_batch(batch["id"], [other["id"]], BRAIN)
    world.gate.decide(batch["items"][0]["id"], True, BRAIN)
    with pytest.raises(GateError, match="already decided"):
        world.gate.decide_batch(batch["id"], [], BRAIN)
    with pytest.raises(GateError, match="no longer exists"):
        world.gate.decide_batch("bt_missing", [], BRAIN)


def test_a_discord_batch_needs_one_code(world: World) -> None:
    """One TOTP code covers every ticked send in a Discord batch."""
    batch = world.gate.request_batch([send(), send(SAM)], "aitools")
    ids = [item["id"] for item in batch["items"]]
    with pytest.raises(GateError, match="refused"):
        world.gate.decide_batch(batch["id"], ids, Ask("discord", "owner"))
    result = world.gate.decide_batch(batch["id"], ids, Ask("discord", "owner", code(world)))
    assert set(result["approved"]) == set(ids)


def test_a_recent_code_does_not_cover_a_class_c_item_in_a_batch(world: World) -> None:
    """Reuse applies to a Discord batch only when every ticked item is a plain T2 send."""
    first = world.gate.request_approval(send(subject="Warm-up"), "aitools")
    world.gate.decide(first["id"], True, Ask("discord", "owner", code(world)))
    new = send("new@example.org", tier="T3", **{"class": "C"})
    batch = world.gate.request_batch([send(), new], "aitools")
    ids = [item["id"] for item in batch["items"]]
    with pytest.raises(GateError, match="refused"):
        world.gate.decide_batch(batch["id"], ids, Ask("discord", "owner"))
    assert set(
        world.gate.decide_batch(batch["id"], ids[:1], Ask("discord", "owner"))["approved"]
    ) == {ids[0]}


# Socket ops -----------------------------------------------------------------------------------


def _server(world: World, account: str) -> Any:
    """A handler bound to one account."""
    server = GateServer(world.gate, lambda _uid: account)
    return lambda op, **fields: server.handle(0, {"op": op, **fields})


def test_allowlist_ops_by_account(world: World) -> None:
    """Agents read, flag and redeem allow cards; only the Owner removes; nobody adds directly."""
    tools, portal = _server(world, "aitools"), _server(world, "aiportal")
    listed = tools("allowlist")["result"]
    assert [e["address"] for e in listed] == [PAT, SAM] and listed[0]["kinds"] == ["reply"]
    assert tools("remove_contact", address=PAT) == {"ok": False, "error": "denied"}
    assert tools("flag_recipient", address=SAM, flag="tenant")["ok"]
    assert portal("allow_contact", id="x", token="y", action={}) == {
        "ok": False,
        "error": "denied",
    }
    assert portal("remove_contact", address=PAT) == {"ok": True, "result": True}
    assert [e["address"] for e in portal("allowlist")["result"]] == [SAM]


def test_batch_ops_by_account(world: World) -> None:
    """Agents request batches; only the Owner reads and decides them."""
    tools, portal = _server(world, "aitools"), _server(world, "aiportal")
    batch = tools("request_batch", actions=[send(), send(SAM)])["result"]
    assert tools("decide_batch", id=batch["id"], approve=[])["error"] == "denied"
    assert portal("request_batch", actions=[send(), send(SAM)])["error"] == "denied"
    ids = portal("batch", id=batch["id"])["result"]
    assert portal("decide_batch", id=batch["id"], approve="all")["error"] == "bad_request"
    decided = portal("decide_batch", id=batch["id"], approve=ids)["result"]
    assert set(decided["approved"]) == set(ids)


def test_pending_carries_held_until(world: World) -> None:
    """Brain's pending list says when a held card is delivered."""
    world.clock.now = datetime(2027, 1, 15, 23, tzinfo=UTC).timestamp()
    world.gate.request_approval(send(), "aitools")
    pending = _server(world, "aiportal")("pending")["result"]
    assert pending[0]["held_until"] == datetime(2027, 1, 16, 6, tzinfo=UTC).timestamp()
