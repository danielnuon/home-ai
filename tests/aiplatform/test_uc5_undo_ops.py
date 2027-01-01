"""Undo and forget changes (spec v2 7.1, uc5)."""

from aiplatform.aivault import changes
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, vault  # noqa: F401


def _undo(service: VaultService, change_id: str, proof: str | None = None) -> dict:
    return service.handle(BRAIN, {"op": "brain.undo", "change": change_id, "proof": proof})


def _forget(service: VaultService, change_id: str, proof: str | None = None) -> dict:
    return service.handle(BRAIN, {"op": "brain.forget", "change": change_id, "proof": proof})


def _changes(service: VaultService) -> list[dict]:
    return service.handle(BRAIN, {"op": "brain.changes"})["changes"]


def test_undo_a_capture_and_list(vault: VaultService) -> None:  # noqa: F811
    """Capture a note, list it, undo it by its id: the note is gone, and the list shows an
    undo and an undone capture.
    """
    # Capture a note
    cap = vault.handle(
        BRAIN,
        {"op": "brain.capture", "cls": "internal", "area": "home-yard", "text": "Clean the gutter"},
    )
    assert cap["ok"]
    rel = cap["rel"]

    # List changes
    resp = _changes(vault)
    assert len(resp) >= 1
    change_id = resp[0]["id"]
    assert resp[0]["kind"] == "capture"
    assert resp[0]["state"] == "done"

    # Undo it
    undo_resp = _undo(vault, change_id)
    assert undo_resp["ok"]
    assert "change" in undo_resp
    assert undo_resp["cls"] == "internal"

    # The note should be gone
    note_path = class_dir(vault.root, DataClass.INTERNAL) / rel
    assert not note_path.exists()

    # List changes again: should show the undo and the undone
    resp2 = _changes(vault)
    kinds = {c["kind"] for c in resp2}
    states = {c["state"] for c in resp2}
    assert "undo" in kinds
    assert "undone" in states


def test_undo_restricted_without_proof(vault: VaultService) -> None:  # noqa: F811
    """A restricted draft from TOOLS is not in the list. Undoing it without a proof, and with a
    proof the gate refuses, gives step_up_required and the draft stays; with a good proof
    (redeem_view_proof returning True) it is gone.
    """

    # Set up redeem_view_proof to refuse
    def refuse(proof: str) -> bool:
        return False

    vault.redeem_view_proof = refuse

    # Create a restricted draft via TOOLS
    draft = vault.handle(
        TOOLS, {"op": "job.draft", "cls": "restricted", "name": "secret.md", "text": "Secret text"}
    )
    assert draft["ok"]

    # List changes: restricted should not be in the Brain list
    resp = _changes(vault)
    restricted_ids = {c["id"] for c in resp if c["cls"] == "restricted"}
    assert len(restricted_ids) == 0

    # Get the change id from the changes module directly
    all_changes = changes.recent(vault.root, list(DataClass), limit=50)
    restricted_change = None
    for c in all_changes:
        if c.cls == DataClass.RESTRICTED:
            restricted_change = c
            break
    assert restricted_change is not None
    change_id = restricted_change.id

    # Undo without proof -> step_up_required
    result = _undo(vault, change_id)
    assert not result["ok"]
    assert result["error"] == "step_up_required"

    # Undo with bad proof -> step_up_required
    result = _undo(vault, change_id, proof="wrong")
    assert not result["ok"]
    assert result["error"] == "step_up_required"

    # The draft should still exist
    draft_path = class_dir(vault.root, DataClass.RESTRICTED) / draft["rel"]
    assert draft_path.exists()

    # Set up redeem_view_proof to accept
    def accept(proof: str) -> bool:
        return True

    vault.redeem_view_proof = accept

    # Undo with good proof -> success
    result = _undo(vault, change_id, proof="valid")
    assert result["ok"]

    # The draft should be gone
    assert not draft_path.exists()


def test_forget_change(vault: VaultService) -> None:  # noqa: F811
    """brain.forget: the change leaves the list, the note stays, and undoing it is refused.
    A restricted one needs the proof.
    """
    # Capture a note
    cap = vault.handle(
        BRAIN,
        {"op": "brain.capture", "cls": "internal", "area": "home-yard", "text": "Forget this"},
    )
    assert cap["ok"]

    # Get the change id
    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Forget it
    forget_resp = _forget(vault, change_id)
    assert forget_resp["ok"]
    assert forget_resp["change"] == change_id

    # The change should be gone from the list
    resp2 = _changes(vault)
    ids = {c["id"] for c in resp2}
    assert change_id not in ids

    # The note should still exist
    note_path = class_dir(vault.root, DataClass.INTERNAL) / cap["rel"]
    assert note_path.exists()

    # Undoing it is refused
    undo_resp = _undo(vault, change_id)
    assert not undo_resp["ok"]
    assert undo_resp["error"] == "refused"


def test_forget_restricted_needs_proof(vault: VaultService) -> None:  # noqa: F811
    """A restricted record stays until a good proof; the draft itself stays after that too."""
    asked = {"op": "job.draft", "cls": "restricted", "name": "secret.md", "text": "Secret text"}
    draft = vault.handle(TOOLS, asked)
    [change] = changes.recent(vault.root, [DataClass.RESTRICTED])
    vault.redeem_view_proof = lambda proof: proof == "good"
    for proof in (None, "wrong"):
        assert _forget(vault, change.id, proof)["error"] == "step_up_required"
    assert changes.recent(vault.root, [DataClass.RESTRICTED]) == [change]
    assert _forget(vault, change.id, "good") == {"ok": True, "change": change.id}
    assert changes.recent(vault.root, [DataClass.RESTRICTED]) == []
    assert (class_dir(vault.root, DataClass.RESTRICTED) / draft["rel"]).exists()


def test_a_disk_error_and_a_long_id(vault: VaultService, monkeypatch) -> None:  # noqa: F811, ANN001
    """A disk error is a fixed sentence without its path, and an id has a length limit."""
    vault.handle(
        BRAIN, {"op": "brain.capture", "cls": "internal", "area": "home-yard", "text": "Gutter"}
    )
    change_id = _changes(vault)[0]["id"]

    def broken(*_args: object, **_kwargs: object) -> None:
        raise OSError("/secret/path")

    monkeypatch.setattr(changes, "undo", broken)
    assert _undo(vault, change_id) == {
        "ok": False,
        "error": "refused",
        "message": "The Mac couldn't write the note. Try again.",
    }
    assert _undo(vault, "x" * 65)["error"] == "too_large"


def test_forbidden_for_non_brain(vault: VaultService) -> None:  # noqa: F811
    """TOOLS, OTHER and a jobs_uid get forbidden for both."""
    # TOOLS
    assert vault.handle(TOOLS, {"op": "brain.undo", "change": "x"})["error"] == "forbidden"
    assert vault.handle(TOOLS, {"op": "brain.forget", "change": "x"})["error"] == "forbidden"

    # OTHER
    assert vault.handle(OTHER, {"op": "brain.undo", "change": "x"})["error"] == "forbidden"
    assert vault.handle(OTHER, {"op": "brain.forget", "change": "x"})["error"] == "forbidden"

    # jobs_uid
    vault.jobs_uid = 999
    assert vault.handle(999, {"op": "brain.undo", "change": "x"})["error"] == "forbidden"
    assert vault.handle(999, {"op": "brain.forget", "change": "x"})["error"] == "forbidden"


def test_refused_and_bad_request(vault: VaultService) -> None:  # noqa: F811
    """A note edited by hand after the change: refused, and the edit stays. An unknown id:
    refused. A number as change: bad_request.
    """
    # Capture a note
    cap = vault.handle(
        BRAIN, {"op": "brain.capture", "cls": "internal", "area": "home-yard", "text": "Hand edit"}
    )
    assert cap["ok"]
    rel = cap["rel"]

    # Get the change id
    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Edit the note by hand
    note_path = class_dir(vault.root, DataClass.INTERNAL) / rel
    note_path.write_text("# Edited\n\nNew body\n")

    # Undo should be refused
    result = _undo(vault, change_id)
    assert not result["ok"]
    assert result["error"] == "refused"

    # The edit should stay
    assert note_path.read_text().startswith("# Edited")

    # Unknown id
    result = _undo(vault, "chg-20260101-000000-000000")
    assert not result["ok"]
    assert result["error"] == "refused"

    # Number as change
    result = vault.handle(BRAIN, {"op": "brain.undo", "change": 123})
    assert not result["ok"]
    assert result["error"] == "bad_request"


def test_audit_lines_for_undo_and_refused(vault: VaultService) -> None:  # noqa: F811
    """An undo leaves one audit line with the change id and no path or text; a refused one too."""
    # Capture a note
    cap = vault.handle(
        BRAIN, {"op": "brain.capture", "cls": "internal", "area": "home-yard", "text": "Audit test"}
    )
    assert cap["ok"]

    # Get the change id
    resp = _changes(vault)
    change_id = resp[0]["id"]

    # Capture audit events
    events: list[dict] = []
    vault.audit = lambda e: events.append(e)

    # Undo successfully
    result = _undo(vault, change_id)
    assert result["ok"]

    # Audit line for successful undo should have the change id as path
    undo_events = [e for e in events if e["tool"] == "brain.undo"]
    assert len(undo_events) == 1
    assert undo_events[0]["detail"]["path"] == change_id

    # Undo again (should refuse since already undone)
    _undo(vault, change_id)

    # Find the refused undo event
    refused = [e for e in events if e["tool"] == "brain.undo" and e["result"] == "refused"]
    assert len(refused) >= 1
    assert refused[-1]["detail"]["path"] == change_id
