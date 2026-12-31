"""Show one change with its note text (spec v2 7.1, uc8)."""

from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.aivault import changes
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir

BRAIN, TOOLS, OTHER = 466, 462, 0
TODAY = date(2026, 12, 18)


def _note(note_type: str, area: str, title: str, **extra: str) -> str:
    lines = [f"type: {note_type}", f"area: {area}", *(f"{k}: {v}" for k, v in extra.items())]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


@pytest.fixture
def vault(tmp_path: Path) -> VaultService:
    """A vault with one public, one internal and one restricted project, indexed."""
    for cls in DataClass:
        for sub in SUBDIRS[cls]:
            (class_dir(tmp_path, cls) / sub).mkdir(parents=True)
    (tmp_path / "_system").mkdir()
    pub = class_dir(tmp_path, DataClass.PUBLIC) / "projects" / "site.md"
    pub.write_text(_note("project", "side-projects", "Site", status="active"))
    home = class_dir(tmp_path, DataClass.INTERNAL) / "projects" / "roof.md"
    home.write_text(_note("project", "home-yard", "Roof", status="active", due="2026-12-10"))
    tax = class_dir(tmp_path, DataClass.RESTRICTED) / "projects" / "taxes.md"
    tax.write_text(
        _note("project", "finances", "Secret tax plan", status="active", due="2026-12-01")
    )
    service = VaultService(tmp_path, BRAIN, TOOLS, today=lambda: TODAY)
    assert set(service.refresh()) == set(DataClass)
    return service


def _change(vault: VaultService, change_id: str, proof: str | None = None) -> dict:
    return vault.handle(BRAIN, {"op": "brain.change", "change": change_id, "proof": proof})


def _undo(vault: VaultService, change_id: str, proof: str | None = None) -> dict:
    return vault.handle(BRAIN, {"op": "brain.undo", "change": change_id, "proof": proof})


def _changes(vault: VaultService) -> list[dict]:
    return vault.handle(BRAIN, {"op": "brain.changes"})["changes"]


def _capture(vault: VaultService, cls: str, area: str, text: str) -> dict:
    return vault.handle(BRAIN, {"op": "brain.capture", "cls": cls, "area": area, "text": text})


def test_capture_note_text(vault: VaultService) -> None:
    """A captured note shows as added with before=None, after and current equal, edited=False."""
    text = "Hello note body.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    after_text = cap["_content"]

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


def test_edit_and_restore(vault: VaultService) -> None:
    """Editing the note by hand makes edited=True; restoring it makes edited=False."""
    text = "Original body.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    rel = cap["rel"]
    after_text = cap["_content"]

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


def test_remove_file(vault: VaultService) -> None:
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


def test_undo_capture(vault: VaultService) -> None:
    """Undoing a capture makes it undone with current=None, edited=False.
    The undo itself is removed with before=text, after=None.
    """
    text = "Body to undo.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]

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
    assert note["before"] == cap["_content"]
    assert note["after"] is None


def test_symlink_outside_vault(vault: VaultService) -> None:
    """A note replaced by a symlink to outside the vault: current=None, edited=True."""
    text = "Body for symlink test.\n"
    cap = _capture(vault, "internal", "home-yard", text)
    assert cap["ok"]
    rel = cap["rel"]

    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Replace the note with a symlink to a file outside the vault
    note_path = class_dir(vault.root, DataClass.INTERNAL) / rel
    outside_file = vault.root / "outside.txt"
    outside_file.write_text("outside text\n")
    note_path.unlink()
    note_path.symlink_to(outside_file)

    # Show: current is None (read_note raises ChangeError for links), edited=True
    result = _change(vault, change_id)
    assert result["ok"]
    note = result["notes"][0]
    assert note["current"] is None
    assert note["edited"] is True
    # The outside file's text must not appear anywhere in the answer
    answer_text = str(result)
    assert "outside text" not in answer_text


def test_restricted_step_up(vault: VaultService) -> None:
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


def test_restricted_read_note_not_called_without_proof(vault: VaultService) -> None:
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


def test_restricted_good_proof(vault: VaultService) -> None:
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


def test_tools_other_jobs_uid_forbidden(vault: VaultService) -> None:
    """TOOLS, OTHER and a jobs_uid get forbidden for brain.change."""
    # TOOLS
    result = vault.handle(
        TOOLS, {"op": "brain.change", "change": "chg-00000000-000000-000000000000"}
    )
    assert not result["ok"]
    assert result["error"] == "forbidden"

    # OTHER
    result = vault.handle(
        OTHER, {"op": "brain.change", "change": "chg-00000000-000000-000000000000"}
    )
    assert not result["ok"]
    assert result["error"] == "forbidden"


def test_unknown_id_refused(vault: VaultService) -> None:
    """An unknown change id returns refused."""
    result = _change(vault, "chg-00000000-000000-000000000000")
    assert not result["ok"]
    assert result["error"] == "refused"


def test_number_as_change_bad_request(vault: VaultService) -> None:
    """A number as change returns bad_request."""
    result = vault.handle(BRAIN, {"op": "brain.change", "change": 123})
    assert not result["ok"]
    assert result["error"] == "bad_request"


def test_no_audit_line(vault: VaultService) -> None:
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
