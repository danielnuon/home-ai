"""Verify the scheduler role never expands the rights of other vault clients."""

from datetime import date
from pathlib import Path

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir

BRAIN, TOOLS, OTHER = 466, 462, 0
TODAY = date(2026, 12, 18)


def _note(note_type: str, area: str, title: str, **extra: str) -> str:
    """Build a minimal note file."""
    lines = [f"type: {note_type}", f"area: {area}", *(f"{k}: {v}" for k, v in extra.items())]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


def _make_vault(
    tmp_path: Path,
    brain_uid: int,
    tools_uid: int,
    jobs_uid: int | None = None,
    brief_uid: int | None = None,
) -> VaultService:
    """Create a fresh VaultService with the given UIDs and seed data."""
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
    service = VaultService(
        tmp_path, brain_uid, tools_uid, jobs_uid=jobs_uid, brief_uid=brief_uid, today=lambda: TODAY
    )
    assert set(service.refresh()) == set(DataClass)
    return service


def test_scheduler_uid_collision_with_brain_forbids_brief_notes(tmp_path: Path) -> None:
    """When scheduler UID collides with brain UID, brain must not get brief.notes."""
    uid = 466  # same as BRAIN
    service = _make_vault(tmp_path, brain_uid=uid, tools_uid=TOOLS, brief_uid=uid)
    # Brain's own ops still work
    assert service.handle(uid, {"op": "brain.areas"})["ok"]
    # But brief.notes is forbidden for the colliding caller
    assert service.handle(uid, {"op": "brief.notes"})["error"] == "forbidden"


def test_scheduler_uid_collision_with_tools_forbids_brief_notes(tmp_path: Path) -> None:
    """When scheduler UID collides with tools UID, tools must not get brief.notes."""
    uid = 462  # same as TOOLS
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=uid, brief_uid=uid)
    # Tools' own ops still work
    assert service.handle(uid, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})[
        "ok"
    ]
    # But brief.notes is forbidden for the colliding caller
    assert service.handle(uid, {"op": "brief.notes"})["error"] == "forbidden"


def test_scheduler_uid_collision_with_jobs_forbids_brief_notes(tmp_path: Path) -> None:
    """When scheduler UID collides with jobs UID, jobs must not get brief.notes."""
    uid = 467  # distinct jobs uid that also serves as brief_uid
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, jobs_uid=uid, brief_uid=uid)
    # Jobs' own ops still work
    assert service.handle(uid, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})[
        "ok"
    ]
    # But brief.notes is forbidden for the colliding caller
    assert service.handle(uid, {"op": "brief.notes"})["error"] == "forbidden"


def test_different_uid_spoofing_scheduler_payload_forbidden(tmp_path: Path) -> None:
    """A different UID asking for brief.notes with a spoofed scheduler payload must be forbidden."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=0)
    # Spoof: another uid tries to get brief.notes
    assert service.handle(999, {"op": "brief.notes"})["error"] == "forbidden"
    # Even a brain uid trying to spoof
    assert service.handle(BRAIN, {"op": "brief.notes"})["error"] == "forbidden"


def test_brief_uid_none_makes_root_forbidden(tmp_path: Path) -> None:
    """With brief_uid None, root is forbidden from brief.notes."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=None)
    assert service.handle(0, {"op": "brief.notes"})["error"] == "forbidden"


def test_unknown_uid_forbidden_for_brief_notes(tmp_path: Path) -> None:
    """An unknown uid is forbidden from brief.notes."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=0)
    assert service.handle(12345, {"op": "brief.notes"})["error"] == "forbidden"


def test_distinct_scheduler_gets_brief_notes(tmp_path: Path) -> None:
    """With distinct scheduler UID 0, brief.notes returns only public and internal notes."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=0)
    answer = service.handle(0, {"op": "brief.notes"})
    assert answer["ok"]
    notes = answer["notes"]
    cls_names = {n["cls"] for n in notes}
    assert "public" in cls_names
    assert "internal" in cls_names
    assert "restricted" not in cls_names
    for n in notes:
        assert "cls" in n


def test_brief_notes_with_restricted_cls_no_body(tmp_path: Path) -> None:
    """brief.notes with cls restricted still only returns public and internal notes without bodies."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=0)
    answer = service.handle(0, {"op": "brief.notes", "cls": "restricted"})
    assert answer["ok"]
    notes = answer["notes"]
    cls_names = {n["cls"] for n in notes}
    assert "restricted" not in cls_names
    for n in notes:
        # brief_notes never returns body fields
        assert "body" not in n


def test_brief_notes_arbitrary_path_no_body(tmp_path: Path) -> None:
    """brief.notes with a synthetic arbitrary path returns only public and internal notes without bodies."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=0)
    answer = service.handle(0, {"op": "brief.notes", "rel": "arbitrary/path.md"})
    assert answer["ok"]
    notes = answer["notes"]
    for n in notes:
        assert "body" not in n
        assert "cls" in n


def test_brain_uid_collision_with_brain_allows_brain_ops(tmp_path: Path) -> None:
    """When brief_uid = BRAIN, Brain keeps its own ops and does not get brief.notes."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=BRAIN)
    assert service.handle(BRAIN, {"op": "brain.areas"})["ok"]
    assert service.handle(BRAIN, {"op": "brief.notes"})["error"] == "forbidden"


def test_tools_uid_collision_with_tools_allows_tools_ops(tmp_path: Path) -> None:
    """When brief_uid = TOOLS, Tools keeps its own ops and does not get brief.notes."""
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, brief_uid=TOOLS)
    assert service.handle(TOOLS, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})[
        "ok"
    ]
    assert service.handle(TOOLS, {"op": "brief.notes"})["error"] == "forbidden"


def test_scheduler_collision_with_brain_brain_ops_still_work(tmp_path: Path) -> None:
    """When scheduler collides with brain, brain ops still route correctly."""
    uid = 466
    service = _make_vault(tmp_path, brain_uid=uid, tools_uid=TOOLS, brief_uid=uid)
    assert service.handle(uid, {"op": "brain.areas"})["ok"]
    assert service.handle(uid, {"op": "brain.note", "cls": "internal", "rel": "projects/roof.md"})[
        "ok"
    ]
    assert service.handle(uid, {"op": "brief.notes"})["error"] == "forbidden"


def test_scheduler_collision_with_tools_tools_ops_still_work(tmp_path: Path) -> None:
    """When scheduler collides with tools, tools ops still route correctly."""
    uid = 462
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=uid, brief_uid=uid)
    assert service.handle(uid, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})[
        "ok"
    ]
    assert service.handle(uid, {"op": "job.list", "cls": "internal", "folder": "projects"})["ok"]
    assert service.handle(uid, {"op": "brief.notes"})["error"] == "forbidden"


def test_scheduler_collision_with_jobs_jobs_ops_still_work(tmp_path: Path) -> None:
    """When scheduler collides with jobs, jobs ops still route correctly."""
    uid = 467
    service = _make_vault(tmp_path, brain_uid=BRAIN, tools_uid=TOOLS, jobs_uid=uid, brief_uid=uid)
    assert service.handle(uid, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})[
        "ok"
    ]
    assert service.handle(uid, {"op": "job.list", "cls": "internal", "folder": "projects"})["ok"]
    assert service.handle(uid, {"op": "brief.notes"})["error"] == "forbidden"
