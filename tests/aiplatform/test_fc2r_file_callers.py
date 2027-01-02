"""File callers restricted to Brain and refuse the wrong area or class."""

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TODAY, TOOLS, vault  # noqa: F401


def test_file_callers_restricted_to_brain(vault: VaultService) -> None:  # noqa: F811
    """Seed a capture, then reject wrong callers, areas, classes and missing rel."""
    vault.jobs_uid = 999
    req = {
        "op": "brain.capture",
        "cls": "internal",
        "area": "home-yard",
        "title": "Gutter",
        "text": "Orange fixture words",
    }
    answer = vault.handle(BRAIN, req)
    assert answer["ok"]
    rel = answer["rel"]
    cls = DataClass.INTERNAL
    source = (class_dir(vault.root, cls) / rel).read_bytes()
    valid = {
        "op": "brain.file",
        "cls": "internal",
        "area": "home-yard",
        "rel": rel,
        "kind": "task",
        "due": TODAY.isoformat(),
    }
    for uid, label in ((TOOLS, "tools"), (OTHER, "other"), (999, "999")):
        r = vault.handle(uid, valid)
        assert not r["ok"] and r["error"] == "forbidden", f"{label} should be forbidden"
    areas = {"health": "restricted", "nowhere": "internal", "side-projects": "internal"}
    for area, cls_name in areas.items():
        r = vault.handle(BRAIN, valid | {"area": area, "cls": cls_name})
        if cls_name == "internal":
            assert not r["ok"] and r["error"] == "refused", f"{area} should be refused"
        else:
            assert not r["ok"] and r["error"] == "step_up_required"
    missing_rel = vault.handle(
        BRAIN,
        {
            "op": "brain.file",
            "cls": "internal",
            "area": "home-yard",
            "kind": "task",
            "due": TODAY.isoformat(),
        },
    )
    assert not missing_rel["ok"] and missing_rel["error"] == "bad_request"
    assert (class_dir(vault.root, cls) / rel).read_bytes() == source
    no_due = vault.handle(
        BRAIN,
        {"op": "brain.file", "cls": "internal", "area": "home-yard", "rel": rel, "kind": "task"},
    )
    assert no_due["ok"]
