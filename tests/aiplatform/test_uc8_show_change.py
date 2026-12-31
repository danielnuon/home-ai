"""Show one change with its note text (spec v2 7.1, uc8)."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from aiplatform.aivault import changes
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, _note, vault  # noqa: F401


def _change(service: VaultService, change_id: str, proof: str | None = None) -> dict:
    return service.handle(BRAIN, {"op": "brain.change", "change": change_id, "proof": proof})


def _undo(service: VaultService, change_id: str, proof: str | None = None) -> dict:
    return service.handle(BRAIN, {"op": "brain.undo", "change": change_id, "proof": proof})


def _file(service: VaultService, cap: dict) -> str:
    """The captured note's text on disk."""
    return (class_dir(service.root, DataClass.INTERNAL) / cap["rel"]).read_text()


def _changes(service: VaultService) -> list[dict]:
    return service.handle(BRAIN, {"op": "brain.changes"})["changes"]


def _capture(service: VaultService, cls: str, area: str, text: str) -> dict:
    return service.handle(BRAIN, {"op": "brain.capture", "cls": cls, "area": area, "text": text})


def test_capture_note_text(vault: VaultService) -> None:  # noqa: F811
    """A captured note shows as added with before=None, after and current equal, edited=False."""
    text = "Hello note body.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    after_text = _file(vault, cap)

    resp = _changes(vault)
    change_id = resp[0]["id"]

    result = _change(vault, change_id)
    assert result["ok"]
    note = result["notes"][0]
    assert note["change"] == "added"
    assert note["before"] is None
    assert note["after"] == after_text
    assert note["current"] == after_text
    assert note["edited"] is False


def test_edit_and_restore(vault: VaultService) -> None:  # noqa: F811
    """Editing the note by hand makes edited=True; restoring it makes edited=False."""
    text = "Original body.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    rel = cap["rel"]
    after_text = _file(vault, cap)

    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Edit the file by hand
    note_path = class_dir(vault.root, DataClass.INTERNAL) / rel
    new_text = "Edited body.\n"
    note_path.write_text(new_text)

    # Show: current is new text, after is old, edited=True
    result = _change(vault, change_id)
    assert result["ok"]
    note = result["notes"][0]
    assert note["current"] == new_text
    assert note["after"] == after_text
    assert note["edited"] is True

    # Write the original text back
    note_path.write_text(after_text)

    # Show: current equals after, edited=False
    result = _change(vault, change_id)
    assert result["ok"]
    note = result["notes"][0]
    assert note["current"] == after_text
    assert note["edited"] is False


def test_remove_file(vault: VaultService) -> None:  # noqa: F811
    """Removing the note file makes current=None and edited=True."""
    text = "Body to remove.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    rel = cap["rel"]

    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Remove the file
    note_path = class_dir(vault.root, DataClass.INTERNAL) / rel
    note_path.unlink()

    # Show: current is None, edited=True
    result = _change(vault, change_id)
    assert result["ok"]
    note = result["notes"][0]
    assert note["current"] is None
    assert note["edited"] is True


def test_undo_capture(vault: VaultService) -> None:  # noqa: F811
    """Undoing a capture makes it undone with current=None, edited=False.
    The undo itself is removed with before=text, after=None.
    """
    text = "Body to undo.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    whole = _file(vault, cap)

    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Show the capture before undo
    result = _change(vault, change_id)
    assert result["ok"]
    assert result["state"] == "done"

    # Undo the capture
    undo_result = _undo(vault, change_id)
    assert undo_result["ok"]
    undo_change_id = undo_result["change"]

    # Show the capture after undo: state=undone, current=None, edited=False
    result = _change(vault, change_id)
    assert result["ok"]
    assert result["state"] == "undone"
    note = result["notes"][0]
    assert note["current"] is None
    assert note["edited"] is False

    # Show the undo itself: kind=removed (it removed the capture), before=full content, after=None
    result = _change(vault, undo_change_id)
    assert result["ok"]
    assert result["state"] == "done"
    note = result["notes"][0]
    assert note["change"] == "removed"
    # before is the full note content (with front matter), not just the body text
    assert note["before"] == whole
    assert note["after"] is None


def test_symlink_outside_vault(vault: VaultService, tmp_path: Path) -> None:  # noqa: F811
    """A note replaced by a symlink to outside the vault: current=None, edited=True."""
    text = "Body for symlink test.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    rel = cap["rel"]

    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Replace the note with a symlink to a file outside the vault
    note_path = class_dir(vault.root, DataClass.INTERNAL) / rel
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("outside text\n")
    note_path.unlink()
    note_path.symlink_to(outside_file)

    # A note that can't be read has no path in the list, so its change needs the passkey
    assert _change(vault, change_id)["error"] == "step_up_required"
    vault.redeem_view_proof = lambda proof: proof == "good"

    # Show: current is None (read_note raises ChangeError for links), edited=True
    result = _change(vault, change_id, "good")
    assert result["ok"]
    note = result["notes"][0]
    assert note["current"] is None
    assert note["edited"] is True
    # The outside file's text must not appear anywhere in the answer
    answer_text = str(result)
    assert "outside text" not in answer_text


def test_restricted_step_up(vault: VaultService) -> None:  # noqa: F811
    """Restricted changes require proof: no proof or refused proof -> step_up_required."""
    # Capture an internal note first
    cap = _capture(vault, "internal", "home-yard", "Internal note text.\n")
    assert cap["ok"]

    resp = _changes(vault)
    change_id = resp[0]["id"]

    # brain.change with a non-restricted change should work fine
    result = _change(vault, change_id)
    assert result["ok"]

    # Create a restricted note file, then commit a removal change
    restricted_note = class_dir(vault.root, DataClass.RESTRICTED) / "projects" / "secret.md"
    restricted_note.write_text("test content")
    edit = changes.Edit("projects/secret.md", "test content", None)
    restricted_change = changes.commit(
        vault.root, DataClass.RESTRICTED, (edit,), actor="owner", kind="note", now=datetime.now(UTC)
    )
    # Commit removes the file; recreate it so brain.change can read it
    restricted_note.write_text("test content")

    # Try brain.change without proof - should get step_up_required
    result = _change(vault, restricted_change.id)
    assert not result["ok"]
    assert result["error"] == "step_up_required"

    # Try with a bad proof - should still get step_up_required
    result = _change(vault, restricted_change.id, proof="wrong")
    assert not result["ok"]
    assert result["error"] == "step_up_required"


def test_restricted_read_note_not_called_without_proof(vault: VaultService) -> None:  # noqa: F811
    """Without a proof for a restricted change, read_note should not be called."""
    # Create a restricted note file, then commit a removal change
    restricted_note = class_dir(vault.root, DataClass.RESTRICTED) / "projects" / "secret2.md"
    restricted_note.write_text("secret content")
    edit = changes.Edit("projects/secret2.md", "secret content", None)
    restricted_change = changes.commit(
        vault.root, DataClass.RESTRICTED, (edit,), actor="owner", kind="note", now=datetime.now(UTC)
    )
    # Commit removes the file; recreate it so brain.change can read it
    restricted_note.write_text("secret content")

    # Monkeypatch read_note to fail
    with patch.object(changes, "read_note", side_effect=changes.ChangeError("fail")):
        # Without proof, should get step_up_required before read_note is called
        result = _change(vault, restricted_change.id)
        assert not result["ok"]
        assert result["error"] == "step_up_required"


def test_restricted_good_proof(vault: VaultService) -> None:  # noqa: F811
    """A restricted change with a good proof shows the text."""
    # Capture an internal note first
    cap = _capture(vault, "internal", "home-yard", "Internal note text.\n")
    assert cap["ok"]
    resp = _changes(vault)
    change_id = resp[0]["id"]
    result = _change(vault, change_id)
    assert result["ok"]

    # Create a restricted note file, then commit a removal change
    restricted_note = class_dir(vault.root, DataClass.RESTRICTED) / "projects" / "secret3.md"
    restricted_note.write_text("secret content")
    edit = changes.Edit("projects/secret3.md", "secret content", None)
    restricted_change = changes.commit(
        vault.root, DataClass.RESTRICTED, (edit,), actor="owner", kind="note", now=datetime.now(UTC)
    )
    # Commit removes the file; recreate it so brain.change can read it
    restricted_note.write_text("secret content")

    # With a good proof the text is there
    vault.redeem_view_proof = lambda p: p == "good"
    result = _change(vault, restricted_change.id, proof="good")
    assert result["ok"]
    note = result["notes"][0]
    # File still exists (we didn't actually remove it), so current=before, edited=True
    assert note["current"] == "secret content"
    assert note["edited"] is True


def test_tools_other_jobs_uid_forbidden(vault: VaultService) -> None:  # noqa: F811
    """TOOLS, OTHER and a jobs_uid get forbidden for brain.change."""
    # TOOLS
    result = vault.handle(TOOLS, {"op": "brain.change", "change": "chg-20260101-000000-000000"})
    assert not result["ok"]
    assert result["error"] == "forbidden"

    # OTHER
    result = vault.handle(OTHER, {"op": "brain.change", "change": "chg-20260101-000000-000000"})
    assert not result["ok"]
    assert result["error"] == "forbidden"


def test_jobs_forbidden(vault: VaultService) -> None:  # noqa: F811
    """The queue's jobs may not see a change either."""
    vault.jobs_uid = 999
    assert vault.handle(999, {"op": "brain.change", "change": "x"})["error"] == "forbidden"


def _edit(
    service: VaultService, second: int, rel: str, before: str | None, after: str | None
) -> None:
    """A recorded edit of an internal note."""
    changes.commit(
        service.root,
        DataClass.INTERNAL,
        (changes.Edit(rel, before, after),),
        actor="owner",
        kind="edit",
        now=datetime(2030, 1, 1, 0, 0, second, tzinfo=UTC),
    )


def _hidden_later(service: VaultService) -> str:
    """A note that is added, then put in a restricted area, then removed; its first text."""
    seen, hidden = _note("note", "home-yard", "Plan"), _note("note", "health", "Plan")
    _edit(service, 0, "notes/plan.md", None, seen)
    assert _change(service, _changes(service)[0]["id"])["notes"][0]["after"] == seen
    _edit(service, 1, "notes/plan.md", seen, hidden)
    _edit(service, 2, "notes/plan.md", hidden, None)
    return seen


def test_forgetting_what_hides_a_change_needs_the_passkey(vault: VaultService) -> None:  # noqa: F811
    """Without a proof the records that hide the first change stay, and it stays hidden."""
    _hidden_later(vault)
    vault.redeem_view_proof = lambda proof: proof == "good"
    listed = [change["id"] for change in _changes(vault)]
    for change_id in listed:
        asked = {"op": "brain.forget", "change": change_id, "proof": "wrong"}
        assert vault.handle(BRAIN, asked)["error"] == "step_up_required"
    assert [change["id"] for change in _changes(vault)] == listed
    assert _change(vault, listed[-1])["error"] == "step_up_required"
    asked = {"op": "brain.forget", "change": listed[0], "proof": "good"}
    assert vault.handle(BRAIN, asked)["ok"] is True


def test_undoing_a_nameless_change_shows_nothing(vault: VaultService) -> None:  # noqa: F811
    """An undo needs no proof there: its answer has no path, and the older change stays hidden."""
    _hidden_later(vault)
    listed = [change["id"] for change in _changes(vault)]
    for change_id in listed[:2]:
        undone = _undo(vault, change_id)
        assert undone["ok"] is True
        assert undone["notes"][0]["rel"] == ""
    assert _change(vault, listed[-1])["error"] == "step_up_required"


def test_a_change_too_old_for_the_list_needs_the_passkey(vault: VaultService) -> None:  # noqa: F811
    """What hid it may be too old to be seen as well."""
    seen = _hidden_later(vault)
    first = _changes(vault)[-1]["id"]
    for number in range(changes.RECENT_MAX):
        _edit(vault, 3 + number, f"notes/other-{number}.md", None, seen)
    assert first not in {change["id"] for change in _changes(vault)}
    vault.redeem_view_proof = lambda proof: proof == "good"
    for op in ("brain.change", "brain.forget"):
        assert vault.handle(BRAIN, {"op": op, "change": first})["error"] == "step_up_required"
    assert _change(vault, first, "good")["notes"][0]["after"] == seen


def test_hidden_area_needs_the_passkey(vault: VaultService) -> None:  # noqa: F811
    """A change listed without its path shows neither path nor text without a proof.

    That holds for the older change too, from before the note was put in a restricted area.
    """
    seen = _hidden_later(vault)
    vault.redeem_view_proof = lambda proof: proof == "good"
    listed = _changes(vault)
    assert len(listed) == 3
    for change in listed:
        for proof in (None, "wrong"):
            refused = _change(vault, change["id"], proof)
            assert refused["error"] == "step_up_required"
            assert "lan" not in str(refused)
    shown = _change(vault, listed[-1]["id"], "good")
    assert shown["notes"][0]["rel"] == "notes/plan.md"
    assert shown["notes"][0]["after"] == seen


def test_started_change(vault: VaultService) -> None:  # noqa: F811
    """A change a crash cut off may have been made or not; both count as untouched."""
    cap = _capture(vault, "internal", "home-yard", "Words.\n")
    [change] = changes.recent(vault.root, [DataClass.INTERNAL])
    changes.save(vault.root, replace(change, state="started"))
    assert _change(vault, change.id)["notes"][0]["edited"] is False
    path = class_dir(vault.root, DataClass.INTERNAL) / cap["rel"]
    path.write_text("Other.\n")
    assert _change(vault, change.id)["notes"][0]["edited"] is True
    path.unlink()
    assert _change(vault, change.id)["notes"][0]["edited"] is False


def test_unknown_id_refused(vault: VaultService) -> None:  # noqa: F811
    """An unknown change id returns refused."""
    result = _change(vault, "chg-20260101-000000-000000")
    assert not result["ok"]
    assert result["error"] == "refused"


def test_number_as_change_bad_request(vault: VaultService) -> None:  # noqa: F811
    """A number as change returns bad_request."""
    result = vault.handle(BRAIN, {"op": "brain.change", "change": 123})
    assert not result["ok"]
    assert result["error"] == "bad_request"


def test_no_audit_line(vault: VaultService) -> None:  # noqa: F811
    """brain.change leaves no audit line."""
    # Capture a note
    cap = _capture(vault, "internal", "home-yard", "Audit test\n")
    assert cap["ok"]

    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Capture audit events
    events: list[dict] = []
    vault.audit = lambda e: events.append(e)

    # Show the change
    result = _change(vault, change_id)
    assert result["ok"]

    # No audit line for brain.change
    change_events = [e for e in events if e["tool"] == "brain.change"]
    assert len(change_events) == 0
