"""FC2T: keep title and body out of successful and refused filing events."""

import json

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, TODAY
from tests.aiplatform.test_aivault_service import vault as vault

events: list[dict] = []


def test_audit_excludes_capture_content(vault: VaultService) -> None:
    """Audit for brain.file omits capture title and body on both refused and ok."""
    seed = vault.handle(
        BRAIN,
        {
            "op": "brain.capture",
            "cls": "internal",
            "area": "home-yard",
            "title": "Gutter",
            "text": "Orange fixture words",
        },
    )
    assert seed["ok"]
    rel: str = seed["rel"]
    path = class_dir(vault.root, DataClass.INTERNAL) / rel
    old_bytes = path.read_bytes()
    vault.audit = events.append
    refused = vault.handle(
        BRAIN,
        {
            "op": "brain.file",
            "cls": "internal",
            "area": "nowhere",
            "rel": rel,
            "due": TODAY.isoformat(),
        },
    )
    assert not refused["ok"] and refused["error"] == "refused"
    assert len(events) == 1
    valid = vault.handle(
        BRAIN,
        {
            "op": "brain.file",
            "cls": "internal",
            "area": "home-yard",
            "rel": rel,
            "due": TODAY.isoformat(),
        },
    )
    assert valid["ok"]
    assert len(events) == 2
    for evt in events:
        assert evt["tool"] == "brain.file"
        assert evt["actor"] == "brain"
        assert evt["component"] == "aivault"
        assert evt["target"] == "internal"
        assert evt["detail"] == {"path": rel}
    assert events[0]["result"] == "refused"
    assert events[1]["result"] == "ok"
    dumped = json.dumps(events)
    assert "Gutter" not in dumped
    assert "Orange fixture words" not in dumped
    assert path.read_bytes() == old_bytes
