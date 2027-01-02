"""File a capture in the temporary fixture and undo the whole move."""

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, TODAY, vault  # noqa: F401


def test_file_a_capture_and_undo(vault: VaultService) -> None:  # noqa: F811
    """Seed a capture, file it to notes/, and undo the filing."""
    # Seed a capture
    cap = vault.handle(
        BRAIN,
        {
            "op": "brain.capture",
            "cls": "internal",
            "area": "home-yard",
            "title": "Gutter",
            "text": "Orange fixture words",
        },
    )
    assert cap["ok"]
    rel = cap["rel"]

    # Save the exact source bytes
    old_path = class_dir(vault.root, DataClass.INTERNAL) / rel
    old_bytes = old_path.read_bytes()

    # File the capture
    filed = vault.handle(
        BRAIN,
        {
            "op": "brain.file",
            "cls": "internal",
            "area": "home-yard",
            "rel": rel,
            "kind": "task",
            "due": TODAY.isoformat(),
        },
    )
    assert filed["ok"]
    assert "change" in filed
    assert filed["cls"] == "internal"
    new_rel = filed["rel"]
    assert new_rel.startswith("notes/")
    assert new_rel.split("/")[-1] == rel.split("/")[-1]

    # Old path absent, new one present
    assert not old_path.exists()
    new_path = class_dir(vault.root, DataClass.INTERNAL) / new_rel
    assert new_path.exists()

    # After refresh, brain.today due_soon includes the new rel
    vault.refresh()
    today = vault.handle(BRAIN, {})
    due_soon = today["due_soon"]
    assert any(item["rel"] == new_rel for item in due_soon)

    # Old rel is not_found
    note = vault.handle(BRAIN, {"op": "brain.note", "cls": "internal", "rel": rel})
    assert note.get("error") == "not_found"

    # Undo the filing
    undo_resp = vault.handle(
        BRAIN,
        {"op": "brain.undo", "change": filed["change"], "proof": None},
    )
    assert undo_resp["ok"]
    assert not new_path.exists()
    assert old_path.exists()
    assert old_path.read_bytes() == old_bytes

    # Old rel is back
    note = vault.handle(BRAIN, {"op": "brain.note", "cls": "internal", "rel": rel})
    assert note["ok"]
