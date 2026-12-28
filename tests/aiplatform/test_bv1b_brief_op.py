"""``brief.notes`` for the scheduler only: root gets one op, nothing else."""

import os
from pathlib import Path

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, _note, vault  # noqa: F401


def _write(root: Path, cls: DataClass, rel: str, text: str, when: int) -> None:
    """A note with a fixed file time."""
    path = class_dir(root, cls) / rel
    path.write_text(text)
    os.utime(path, (when, when))


def _brief(service: VaultService) -> list[dict[str, object]]:
    """Root's brief.notes."""
    answer = service.handle(0, {"op": "brief.notes"})
    assert answer["ok"], answer
    return answer["notes"]


def test_root_gets_open_notes_of_public_and_internal(vault: VaultService):  # noqa: F811
    """Public and internal notes show; restricted project never shows."""
    vault.brief_uid = 0
    notes = _brief(vault)
    cls_names = {n["cls"] for n in notes}
    assert "public" in cls_names
    assert "internal" in cls_names
    assert "restricted" not in cls_names
    # Each entry has a cls key
    for n in notes:
        assert "cls" in n


def test_internal_task_with_health_area_does_not_show(vault: VaultService, tmp_path: Path):  # noqa: F811
    """An internal task with area: health is hidden."""
    vault.brief_uid = 0
    _write(
        tmp_path,
        DataClass.INTERNAL,
        "projects/health.md",
        _note("task", "health", "Health task"),
        100,
    )
    vault.refresh()
    notes = _brief(vault)
    assert "Health task" not in [n["title"] for n in notes]


def test_root_other_ops_are_forbidden(vault: VaultService):  # noqa: F811
    """Root asking for each other op is forbidden."""
    vault.brief_uid = 0
    for op in ("brain.areas", "brain.note", "job.read", "job.draft", "brain.capture"):
        assert vault.handle(0, {"op": op})["error"] == "forbidden"


def test_brain_tools_jobs_uid_get_brief_notes_forbidden(vault: VaultService):  # noqa: F811
    """BRAIN, TOOLS and a jobs_uid asking for brief.notes are forbidden."""
    vault.brief_uid = 0
    for uid in (BRAIN, TOOLS, 467):
        assert vault.handle(uid, {"op": "brief.notes"})["error"] == "forbidden"
    service = VaultService(vault.root, BRAIN, TOOLS, jobs_uid=467)
    assert service.handle(467, {"op": "brief.notes"})["error"] == "forbidden"


def test_brief_uid_none_makes_root_forbidden(tmp_path: Path):  # noqa: F811
    """With brief_uid None, root is forbidden."""
    service = VaultService(tmp_path, BRAIN, TOOLS)
    assert service.handle(0, {"op": "brief.notes"})["error"] == "forbidden"


def test_brief_uid_bRAIN_gets_no_brief_notes(vault: VaultService):  # noqa: F811
    """With brief_uid = BRAIN, Brain keeps its own ops and does not get brief.notes."""
    service = VaultService(vault.root, BRAIN, TOOLS, brief_uid=BRAIN)
    assert service.handle(BRAIN, {"op": "brain.areas"})["ok"]
    assert service.handle(BRAIN, {"op": "brief.notes"})["error"] == "forbidden"


def test_brief_notes_class_order(vault: VaultService):  # noqa: F811
    """Notes appear in class order: public first, then internal."""
    vault.brief_uid = 0
    notes = _brief(vault)
    pairs = [(n["cls"], n["rel"]) for n in notes]
    assert pairs == [("public", "projects/site.md"), ("internal", "projects/roof.md")]
