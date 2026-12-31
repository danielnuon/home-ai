"""Tests for action copies: recipients, digests, and context isolation."""

from collections.abc import Mapping

from aiplatform.personal.send_items import (
    OutgoingInvite,
    OutgoingText,
    invite_action,
    item_hash,
    text_action,
)
from aiplatform.personal.send_path import OutgoingMail, action_for, draft_hash

CONTEXT: dict[str, str] = {
    "workspace": "w-home",
    "data_class": "internal",
    "task_id": "task-1",
    "tier": "T3",
    "class": "C",
}


def test_mail_action_includes_all_recipients() -> None:
    """The mail action contains to, cc and bcc lists from the stored copy."""
    mail = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com", "carol@corp.com"),
        subject="Quarterly report",
        body="See attached.",
        cc=("dave@corp.com",),
        bcc=("eve@corp.com",),
        attachments=(("report.pdf", "abc123"),),
    )
    action = action_for(mail, "outbound", CONTEXT)
    assert action["tool"] == "mail.send"
    assert action["args"]["to"] == ["bob@corp.com", "carol@corp.com"]
    assert action["args"]["cc"] == ["dave@corp.com"]
    assert action["args"]["bcc"] == ["eve@corp.com"]
    assert action["args"]["account"] == "acme@corp.com"
    assert action["args"]["principal"] == "alice@corp.com"
    assert action["args"]["subject"] == "Quarterly report"
    assert action["args"]["kind"] == "outbound"
    assert action["principal"] == "alice@corp.com"


def test_mail_action_digest_matches_draft_hash() -> None:
    """The stored draft_sha256 equals the draft_hash of the mail."""
    mail = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Hello",
        body="World",
    )
    action = action_for(mail, "outbound", CONTEXT)
    assert action["args"]["draft_sha256"] == draft_hash(mail)


def test_mail_body_not_in_action_args() -> None:
    """The mail body text does not appear as a string in the action."""
    mail = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Secret",
        body="CONFIDENTIAL",
    )
    action = action_for(mail, "outbound", CONTEXT)
    action_str = str(action)
    assert "CONFIDENTIAL" not in action_str


def test_mail_body_change_changes_digest() -> None:
    """Changing only the body changes the draft hash."""
    mail1 = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Hello",
        body="Body A",
    )
    mail2 = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Hello",
        body="Body B",
    )
    assert draft_hash(mail1) != draft_hash(mail2)


def test_mail_context_copied_in_action() -> None:
    """The action copies workspace, data_class, task_id, tier and class from context."""
    mail = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Hello",
        body="World",
    )
    action = action_for(mail, "outbound", CONTEXT)
    assert action["workspace"] == "w-home"
    assert action["data_class"] == "internal"
    assert action["task_id"] == "task-1"
    assert action["tier"] == "T3"
    assert action["class"] == "C"


def test_mail_action_retains_tier_class_after_context_change() -> None:
    """An action made before context change retains its original tier and class."""
    mail = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Hello",
        body="World",
    )
    old_tier = CONTEXT["tier"]
    old_class = CONTEXT["class"]
    action = action_for(mail, "outbound", CONTEXT)
    # Now change the context dict
    CONTEXT["tier"] = "T1"
    CONTEXT["class"] = "A"
    assert action["tier"] == "T3"
    assert action["class"] == "C"
    # Restore
    CONTEXT["tier"] = old_tier
    CONTEXT["class"] = old_class


def test_mail_two_constructions_have_independent_recipients() -> None:
    """A second construction has independent recipient lists."""
    mail1 = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Hello",
        body="World",
    )
    mail2 = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("carol@corp.com",),
        subject="Hello",
        body="World",
    )
    action1 = action_for(mail1, "outbound", CONTEXT)
    action2 = action_for(mail2, "outbound", CONTEXT)
    assert action1["args"]["to"] == ["bob@corp.com"]
    assert action2["args"]["to"] == ["carol@corp.com"]


def test_invite_action_includes_all_recipients() -> None:
    """The invite action contains attendees list from the stored copy."""
    invite = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com", "carol@corp.com"),
        title="Sprint planning",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
        notes="Private notes here",
    )
    action = invite_action(invite, "outbound", CONTEXT)
    assert action["tool"] == "calendar.invite"
    assert action["args"]["attendees"] == ["bob@corp.com", "carol@corp.com"]
    assert action["args"]["account"] == "acme@corp.com"
    assert action["args"]["principal"] == "alice@corp.com"
    assert action["args"]["title"] == "Sprint planning"
    assert action["args"]["start"] == "2026-01-15T09:00:00+00:00"
    assert action["args"]["end"] == "2026-01-15T10:00:00+00:00"
    assert action["args"]["kind"] == "outbound"
    assert action["principal"] == "alice@corp.com"


def test_invite_action_digest_matches_item_hash() -> None:
    """The stored event_sha256 equals the item_hash of the invite."""
    from aiplatform.personal.send_items import INVITE

    invite = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com",),
        title="Meeting",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
    )
    action = invite_action(invite, "outbound", CONTEXT)
    assert action["args"]["event_sha256"] == item_hash(INVITE, invite)


def test_invite_notes_not_in_action_args() -> None:
    """The invite notes text does not appear as a string in the action."""
    invite = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com",),
        title="Meeting",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
        notes="PRIVATE CONFIDENTIAL",
    )
    action = invite_action(invite, "outbound", CONTEXT)
    action_str = str(action)
    assert "PRIVATE CONFIDENTIAL" not in action_str


def test_invite_notes_change_changes_digest() -> None:
    """Changing only the notes changes the item hash."""
    invite1 = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com",),
        title="Meeting",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
        notes="Notes A",
    )
    invite2 = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com",),
        title="Meeting",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
        notes="Notes B",
    )
    from aiplatform.personal.send_items import INVITE

    assert item_hash(INVITE, invite1) != item_hash(INVITE, invite2)


def test_invite_context_copied_in_action() -> None:
    """The invite action copies context keys into the action."""
    invite = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com",),
        title="Meeting",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
    )
    action = invite_action(invite, "outbound", CONTEXT)
    assert action["workspace"] == "w-home"
    assert action["data_class"] == "internal"
    assert action["task_id"] == "task-1"
    assert action["tier"] == "T3"
    assert action["class"] == "C"


def test_invite_action_retains_tier_class_after_context_change() -> None:
    """An invite action made before context change retains its original tier and class."""
    invite = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com",),
        title="Meeting",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
    )
    old_tier = CONTEXT["tier"]
    old_class = CONTEXT["class"]
    action = invite_action(invite, "outbound", CONTEXT)
    CONTEXT["tier"] = "T1"
    CONTEXT["class"] = "A"
    assert action["tier"] == "T3"
    assert action["class"] == "C"
    # Restore
    CONTEXT["tier"] = old_tier
    CONTEXT["class"] = old_class


def test_invite_two_constructions_have_independent_recipients() -> None:
    """A second invite construction has independent attendee lists."""
    invite1 = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com",),
        title="Meeting 1",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
    )
    invite2 = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("carol@corp.com",),
        title="Meeting 2",
        start="2026-01-15T09:00:00+00:00",
        end="2026-01-15T10:00:00+00:00",
    )
    action1 = invite_action(invite1, "outbound", CONTEXT)
    action2 = invite_action(invite2, "outbound", CONTEXT)
    assert action1["args"]["attendees"] == ["bob@corp.com"]
    assert action2["args"]["attendees"] == ["carol@corp.com"]


def test_text_action_includes_all_recipients() -> None:
    """The text action contains the to list from the stored copy."""
    text = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com", "carol@corp.com"),
        body="Hey there",
    )
    action = text_action(text, "outbound", CONTEXT)
    assert action["tool"] == "messages.send"
    assert action["args"]["to"] == ["bob@corp.com", "carol@corp.com"]
    assert action["args"]["account"] == "acme@corp.com"
    assert action["args"]["principal"] == "alice@corp.com"
    assert action["args"]["kind"] == "outbound"
    assert action["principal"] == "alice@corp.com"


def test_text_action_digest_matches_item_hash() -> None:
    """The stored message_sha256 equals the item_hash of the text."""
    from aiplatform.personal.send_items import TEXT

    text = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        body="Hello",
    )
    action = text_action(text, "outbound", CONTEXT)
    assert action["args"]["message_sha256"] == item_hash(TEXT, text)


def test_text_body_not_in_action_args() -> None:
    """The text body does not appear as a string in the action."""
    text = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        body="SECRET MESSAGE",
    )
    action = text_action(text, "outbound", CONTEXT)
    action_str = str(action)
    assert "SECRET MESSAGE" not in action_str


def test_text_body_change_changes_digest() -> None:
    """Changing only the body changes the item hash."""
    text1 = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        body="Body A",
    )
    text2 = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        body="Body B",
    )
    from aiplatform.personal.send_items import TEXT

    assert item_hash(TEXT, text1) != item_hash(TEXT, text2)


def test_text_context_copied_in_action() -> None:
    """The text action copies context keys into the action."""
    text = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        body="Hello",
    )
    action = text_action(text, "outbound", CONTEXT)
    assert action["workspace"] == "w-home"
    assert action["data_class"] == "internal"
    assert action["task_id"] == "task-1"
    assert action["tier"] == "T3"
    assert action["class"] == "C"


def test_text_action_retains_tier_class_after_context_change() -> None:
    """A text action made before context change retains its original tier and class."""
    text = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        body="Hello",
    )
    old_tier = CONTEXT["tier"]
    old_class = CONTEXT["class"]
    action = text_action(text, "outbound", CONTEXT)
    CONTEXT["tier"] = "T1"
    CONTEXT["class"] = "A"
    assert action["tier"] == "T3"
    assert action["class"] == "C"
    # Restore
    CONTEXT["tier"] = old_tier
    CONTEXT["class"] = old_class


def test_text_two_constructions_have_independent_recipients() -> None:
    """A second text construction has independent recipient lists."""
    text1 = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        body="Hello",
    )
    text2 = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("carol@corp.com",),
        body="Hello",
    )
    action1 = text_action(text1, "outbound", CONTEXT)
    action2 = text_action(text2, "outbound", CONTEXT)
    assert action1["args"]["to"] == ["bob@corp.com"]
    assert action2["args"]["to"] == ["carol@corp.com"]


def test_mail_with_attachments_and_empty_lists() -> None:
    """Mail with cc, bcc, body, and one attachment has correct action."""
    mail = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com", "carol@corp.com"),
        subject="Report",
        body="Please review the attached report.",
        cc=("dave@corp.com",),
        bcc=("eve@corp.com", "frank@corp.com"),
        attachments=(("report.pdf", "sha256hex"),),
    )
    action = action_for(mail, "outbound", CONTEXT)
    assert action["args"]["to"] == ["bob@corp.com", "carol@corp.com"]
    assert action["args"]["cc"] == ["dave@corp.com"]
    assert action["args"]["bcc"] == ["eve@corp.com", "frank@corp.com"]
    assert action["args"]["subject"] == "Report"
    assert action["args"]["account"] == "acme@corp.com"
    assert action["args"]["principal"] == "alice@corp.com"
    assert draft_hash(mail) == action["args"]["draft_sha256"]
    assert "Please review the attached report." not in str(action)


def test_invite_with_two_attendees_and_private_notes() -> None:
    """Invite with two attendees and private notes has correct action."""
    invite = OutgoingInvite(
        account="acme@corp.com",
        principal="alice@corp.com",
        attendees=("bob@corp.com", "carol@corp.com"),
        title="Design review",
        start="2026-02-01T14:00:00+00:00",
        end="2026-02-01T15:00:00+00:00",
        location="Room 3",
        notes="CONFIDENTIAL: salary discussion",
    )
    from aiplatform.personal.send_items import INVITE

    action = invite_action(invite, "outbound", CONTEXT)
    assert action["args"]["attendees"] == ["bob@corp.com", "carol@corp.com"]
    assert action["args"]["title"] == "Design review"
    assert action["args"]["start"] == "2026-02-01T14:00:00+00:00"
    assert action["args"]["end"] == "2026-02-01T15:00:00+00:00"
    assert item_hash(INVITE, invite) == action["args"]["event_sha256"]
    assert "CONFIDENTIAL: salary discussion" not in str(action)


def test_text_with_two_recipients() -> None:
    """Text with two recipients has correct action."""
    text = OutgoingText(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com", "carol@corp.com"),
        body="Team standup at 9",
    )
    from aiplatform.personal.send_items import TEXT

    action = text_action(text, "outbound", CONTEXT)
    assert action["args"]["to"] == ["bob@corp.com", "carol@corp.com"]
    assert action["args"]["account"] == "acme@corp.com"
    assert action["args"]["principal"] == "alice@corp.com"
    assert item_hash(TEXT, text) == action["args"]["message_sha256"]
    assert "Team standup at 9" not in str(action)


def test_mail_context_is_mapping() -> None:
    """The context passed to action_for is a Mapping."""
    mail = OutgoingMail(
        account="acme@corp.com",
        principal="alice@corp.com",
        to=("bob@corp.com",),
        subject="Hello",
        body="World",
    )
    assert isinstance(CONTEXT, Mapping)
    action = action_for(mail, "outbound", CONTEXT)
    assert "workspace" in action
