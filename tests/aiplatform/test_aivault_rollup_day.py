"""aivault: re-roll the rollups when the day changes."""

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir

BRAIN, TOOLS = 466, 462


def _note(note_type: str, area: str, title: str, **extra: str) -> str:
    lines = [f"type: {note_type}", f"area: {area}", *(f"{k}: {v}" for k, v in extra.items())]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


def _make_vault(tmp_path: Path, today: date) -> VaultService:
    """Build a VaultService on a temp vault with a settable today."""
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
    service = VaultService(tmp_path, BRAIN, TOOLS, today=lambda: today)
    return service


def test_first_refresh_writes_rollup(tmp_path: Path) -> None:
    """First refresh writes the rollup; second on same day writes nothing."""
    today = date(2026, 12, 18)
    service = _make_vault(tmp_path, today)
    # First refresh: should write rollups for all indexed classes
    result = service.refresh()
    assert len(result) == 3
    # Second refresh on same day, no file changes: should return []
    result2 = service.refresh()
    assert result2 == []


def test_day_change_rerolls(tmp_path: Path) -> None:
    """Same files, today moved one day: refresh returns indexed classes."""
    today1 = date(2026, 12, 18)
    service = _make_vault(tmp_path, today1)
    result1 = service.refresh()
    assert len(result1) == 3

    # Check a rollup file has content with the old date
    rollup_path = tmp_path / "_system" / "rollup-internal.json"
    content1 = json.loads(rollup_path.read_text())
    # Roof is due 2026-12-10, so on 2026-12-18 it's overdue
    assert content1["areas"]["home-yard"]["overdue"] == [
        {
            "rel": "projects/roof.md",
            "title": "Roof",
            "due": "2026-12-10",
            "detail": "",
        }
    ]

    # Move today forward one day
    today2 = date(2026, 12, 19)
    service.today = lambda: today2
    result2 = service.refresh()
    # Should return the indexed classes (re-rolled)
    assert len(result2) == 3

    # The rollup file should have changed: the task is still overdue
    content2 = json.loads(rollup_path.read_text())
    assert content2["areas"]["home-yard"]["overdue"] == [
        {
            "rel": "projects/roof.md",
            "title": "Roof",
            "due": "2026-12-10",
            "detail": "",
        }
    ]


def test_day_change_does_not_rescan(tmp_path: Path) -> None:
    """A day change does not rescan: scan_class is not called for re-rolled classes."""
    today1 = date(2026, 12, 18)
    service = _make_vault(tmp_path, today1)
    result1 = service.refresh()
    assert len(result1) == 3

    # Patch scan_class to count calls
    call_count = 0
    import aiplatform.aivault.service as svc_module

    original_scan_class = svc_module.scan_class

    def counting_scan_class(root, cls, index):
        nonlocal call_count
        call_count += 1
        return original_scan_class(root, cls, index)

    today2 = date(2026, 12, 19)
    service.today = lambda: today2
    with patch.object(svc_module, "scan_class", side_effect=counting_scan_class):
        service.refresh()
    # scan_class should not be called for re-rolled classes
    assert call_count == 0


def test_unindexed_class_not_re_rolled(tmp_path: Path) -> None:
    """A class never indexed is not re-rolled."""
    today1 = date(2026, 12, 18)
    # Set up all classes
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

    service = VaultService(tmp_path, BRAIN, TOOLS, today=lambda: today1)
    result1 = service.refresh()
    # All 3 classes get indexed on first call
    assert len(result1) == 3
    assert set(service._indexes.keys()) == set(DataClass)

    # Simulate: remove INTERNAL and RESTRICTED from _indexes
    # (they were "never indexed" in this scenario)
    del service._indexes[DataClass.INTERNAL]
    del service._indexes[DataClass.RESTRICTED]

    # Move today forward
    today2 = date(2026, 12, 19)
    service.today = lambda: today2
    result2 = service.refresh()
    # Only PUBLIC should be re-rolled, not INTERNAL or RESTRICTED
    assert len(result2) == 1
    assert result2[0] == DataClass.PUBLIC
