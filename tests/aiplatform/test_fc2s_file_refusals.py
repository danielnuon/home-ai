"""File refusals: missing captures, existing targets, and write failures."""

from unittest.mock import patch

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, TODAY, vault  # noqa: F401


def test_missing_capture_returns_not_found(vault: VaultService) -> None:  # noqa: F811
    """A brain.file for a non-existent capture returns error not_found."""
    resp = vault.handle(
        BRAIN,
        {
            "op": "brain.file",
            "cls": "internal",
            "area": "home-yard",
            "rel": "captures/gone.md",
            "kind": "task",
            "due": TODAY.isoformat(),
        },
    )
    assert resp["error"] == "not_found"


def test_existing_target_returns_refused(vault: VaultService) -> None:  # noqa: F811
    """A brain.file where the target note already exists returns error refused."""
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
    cp = class_dir(vault.root, DataClass.INTERNAL) / rel
    original_bytes = cp.read_bytes()
    name = rel.split("/")[-1]
    target = class_dir(vault.root, DataClass.INTERNAL) / "notes" / name
    target.write_text("different contents")
    resp = vault.handle(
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
    assert resp["error"] == "refused"
    assert cp.read_bytes() == original_bytes
    assert target.read_bytes() == b"different contents"


def test_oserror_on_commit_returns_refused(vault: VaultService) -> None:  # noqa: F811
    """A commit OSError returns error refused with the expected message."""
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
    cp = class_dir(vault.root, DataClass.INTERNAL) / rel
    original_bytes = cp.read_bytes()
    name = rel.split("/")[-1]
    target = class_dir(vault.root, DataClass.INTERNAL) / "notes" / name
    if target.exists():
        target.unlink()
    sentinel = "/synthetic/path/not-for-user"
    with patch("aiplatform.aivault.changes.commit", side_effect=OSError(sentinel)) as mc:
        resp = vault.handle(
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
    mc.assert_called_once()
    assert resp["error"] == "refused"
    assert resp["message"] == "The Mac couldn't write the note. Try again."
    assert sentinel not in str(resp)
    assert cp.read_bytes() == original_bytes
    assert not target.exists()
