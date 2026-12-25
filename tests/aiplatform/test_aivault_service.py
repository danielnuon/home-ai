"""aivault (spec v2 7.1): who may ask what, restricted never reaches Brain, and writes stay new."""

import json
import os
from datetime import date
from pathlib import Path

import pytest

from aiplatform.aivault.service import CAPTURES_PER_DAY, LISTS, VaultService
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


def test_unknown_callers_and_ops_are_forbidden(vault: VaultService) -> None:
    """Root, a stranger, or Brain asking for a job op all get forbidden."""
    for uid, op in ((OTHER, "brain.areas"), (1234, "job.read"), (BRAIN, "job.read")):
        assert vault.handle(uid, {"op": op})["error"] == "forbidden"
    assert vault.handle(TOOLS, {"op": "brain.areas"})["error"] == "forbidden"
    assert vault.handle(BRAIN, {"op": ["brain.areas"]})["error"] == "forbidden"


def test_brain_never_sees_restricted(vault: VaultService) -> None:
    """Restricted areas show as locked cards without counts; no text of theirs gets out."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    assert answer["ok"]
    slugs = {a["slug"] for a in answer["areas"]}
    assert slugs == {"side-projects", "home-yard", "finances", "rental", "health"}
    for a in answer["areas"]:
        if a["cls"] == "restricted":
            assert a["locked"] is True
            for name in LISTS:
                assert a[name] == 0
    assert "Secret" not in json.dumps(answer)
    today = vault.handle(BRAIN, {"op": "brain.today"})
    assert [i["title"] for i in today["overdue"]] == ["Roof"]
    assert "Secret" not in json.dumps(today)
    note = {"op": "brain.note", "cls": "restricted", "rel": "projects/taxes.md"}
    assert vault.handle(BRAIN, note)["error"] == "step_up_required"
    area = vault.handle(BRAIN, {"op": "brain.area", "slug": "finances"})
    assert area["error"] == "step_up_required"


def test_restricted_note_filed_in_an_internal_area_still_stays_out(vault: VaultService) -> None:
    """A restricted note tagged with an internal area is not merged into Brain's view."""
    path = class_dir(vault.root, DataClass.RESTRICTED) / "projects" / "mixed.md"
    path.write_text(_note("project", "home-yard", "Hidden mortgage", status="active"))
    vault.refresh()
    detail = vault.handle(BRAIN, {"op": "brain.area", "slug": "home-yard"})
    assert detail["ok"] and "Hidden" not in json.dumps(detail)


def test_brain_reads_a_note_and_an_area(vault: VaultService) -> None:
    """A public note comes back with its front matter and body; an area lists its items."""
    note = vault.handle(BRAIN, {"op": "brain.note", "cls": "internal", "rel": "projects/roof.md"})
    assert note["title"] == "Roof" and note["front"]["area"] == "home-yard"
    detail = vault.handle(BRAIN, {"op": "brain.area", "slug": "home-yard"})
    assert detail["overdue"][0]["cls"] == "internal" and detail["overdue"][0]["area"] == "home-yard"
    assert vault.handle(BRAIN, {"op": "brain.area", "slug": "nowhere"})["error"] == "not_found"


@pytest.mark.parametrize(
    "rel", ["../restricted/projects/taxes.md", "/etc/passwd", "projects/.hidden.md", "x.md"]
)
def test_paths_cannot_leave_their_class(vault: VaultService, rel: str) -> None:
    """Traversal, absolute and hidden paths are refused before any file is opened."""
    answer = vault.handle(BRAIN, {"op": "brain.note", "cls": "internal", "rel": rel})
    assert answer["error"] == "refused"


def test_symlinked_and_hard_linked_notes_are_refused(vault: VaultService) -> None:
    """A link to a restricted note placed in internal/ is never served."""
    target = class_dir(vault.root, DataClass.RESTRICTED) / "projects" / "taxes.md"
    notes = class_dir(vault.root, DataClass.INTERNAL) / "notes"
    os.symlink(target, notes / "soft.md")
    os.link(target, notes / "hard.md")
    for name in ("soft.md", "hard.md"):
        req = {"op": "job.read", "cls": "internal", "rel": f"notes/{name}"}
        assert vault.handle(TOOLS, req)["error"] == "refused"


def test_capture_writes_a_new_note_only_in_captures(vault: VaultService) -> None:
    """Capture checks area and class, writes under captures/, and the note parses."""
    req = {"op": "brain.capture", "cls": "internal", "area": "home-yard", "title": "Gutter"}
    answer = vault.handle(BRAIN, req | {"text": "Clean\x07 the gutter\r\nbefore rain"})
    assert answer["ok"] and answer["rel"].startswith("captures/")
    text = (class_dir(vault.root, DataClass.INTERNAL) / answer["rel"]).read_text()
    assert "\x07" not in text and "\r" not in text and "area: home-yard" in text
    note = vault.handle(BRAIN, {"op": "brain.note", "cls": "internal", "rel": answer["rel"]})
    assert note["ok"] and note["title"] == "Gutter"
    wrong = vault.handle(BRAIN, req | {"area": "side-projects", "text": "x"})
    assert wrong["error"] == "refused"
    secret = vault.handle(BRAIN, req | {"cls": "restricted", "area": "finances", "text": "x"})
    assert secret["error"] == "step_up_required"
    too_long = vault.handle(BRAIN, req | {"text": "x" * 10_001})
    assert too_long["error"] == "too_large"


def test_capture_has_a_daily_cap(vault: VaultService, monkeypatch: pytest.MonkeyPatch) -> None:
    """After the day's cap, Capture refuses."""
    monkeypatch.setattr("aiplatform.aivault.service.CAPTURES_PER_DAY", 2)
    req = {"op": "brain.capture", "cls": "internal", "area": "home-yard", "text": "idea"}
    assert vault.handle(BRAIN, req)["ok"] and vault.handle(BRAIN, req)["ok"]
    assert vault.handle(BRAIN, req)["error"] == "refused"
    assert CAPTURES_PER_DAY == 200


def test_job_draft_list_read_and_search(vault: VaultService) -> None:
    """Drafts are new files under drafts/; list, read and search stay in the named class."""
    draft = {"op": "job.draft", "cls": "restricted", "name": "tax-summary.md", "text": "# Draft\n"}
    assert vault.handle(TOOLS, draft)["rel"] == "drafts/tax-summary.md"
    assert vault.handle(TOOLS, draft)["error"] == "refused"
    for bad in ("../x.md", "Upper.md", "a/b.md", ".x.md", "x.txt"):
        assert vault.handle(TOOLS, draft | {"name": bad})["error"] == "bad_request"
    names = vault.handle(TOOLS, {"op": "job.list", "cls": "restricted", "folder": "drafts"})
    assert names["names"] == ["tax-summary.md"]
    bad_folder = vault.handle(TOOLS, {"op": "job.list", "cls": "public", "folder": "drafts"})
    assert bad_folder["error"] == "bad_request"
    hits = vault.handle(TOOLS, {"op": "job.search", "cls": "internal", "query": "Secret"})
    assert hits["hits"] == []
    found = vault.handle(TOOLS, {"op": "job.search", "cls": "restricted", "query": "Secret"})
    assert [h["rel"] for h in found["hits"]] == ["projects/taxes.md"]
    for limit in (0, 51, True, "5"):
        req = {"op": "job.search", "cls": "public", "query": "x", "limit": limit}
        assert vault.handle(TOOLS, req)["error"] == "bad_request"


def test_refresh_only_rescans_changed_classes(vault: VaultService) -> None:
    """A second refresh with no changes does nothing; touching one class rescans only it."""
    assert vault.refresh() == []
    path = class_dir(vault.root, DataClass.PUBLIC) / "notes" / "new.md"
    path.write_text(_note("note", "engineering", "New"))
    assert vault.refresh() == [DataClass.PUBLIC]
    rollup = json.loads((vault.root / "_system" / "rollup-public.json").read_text())
    assert "engineering" in rollup["areas"]


def test_bad_requests_answer_bad_request(vault: VaultService) -> None:
    """Missing or mistyped fields never raise; they answer bad_request."""
    for req in (
        {"op": "brain.note", "cls": 3, "rel": "x"},
        {"op": "brain.note", "cls": "internal"},
        {"op": "job.read", "cls": "secret", "rel": "notes/a.md"},
        {"op": "brain.capture", "cls": "public", "area": "side-projects", "text": "   "},
    ):
        uid = TOOLS if req["op"].startswith("job") else BRAIN
        assert vault.handle(uid, req)["error"] == "bad_request"


def test_job_ops_and_captures_leave_audit_lines_without_content(vault: VaultService) -> None:
    """R8: one line per job op and capture, with class and path but never text or a query."""
    events: list[dict] = []
    vault.audit = events.append
    vault.handle(TOOLS, {"op": "job.search", "cls": "internal", "query": "Secret words"})
    vault.handle(TOOLS, {"op": "job.draft", "cls": "internal", "name": "a.md", "text": "Body here"})
    vault.handle(BRAIN, {"op": "brain.areas"})
    vault.handle(BRAIN, {"op": "brain.capture", "cls": "restricted", "text": "x"})
    vault.handle(TOOLS, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})
    assert [(e["tool"], e["target"], e["result"]) for e in events] == [
        ("job.search", "internal", "ok"),
        ("job.draft", "internal", "ok"),
        ("brain.capture", "restricted", "step_up_required"),
        ("job.read", "internal", "ok"),
    ]
    assert events[3]["detail"] == {"path": "projects/roof.md"}
    assert events[1]["detail"] == {"path": "a.md"}
    assert "Secret" not in json.dumps(events) and "Body here" not in json.dumps(events)


def test_a_note_without_an_area_does_not_stop_the_index(
    vault: VaultService, tmp_path: Path
) -> None:
    """It shows as an area of its own, and the other areas still update."""
    notes = class_dir(tmp_path, DataClass.INTERNAL) / "notes"
    (notes / "plain.md").write_text("# Just text\n")
    (notes / "wait.md").write_text("---\ntype: task\nstatus: waiting\n---\n# Someone replies\n")
    (notes / "bulb.md").write_text(
        _note("task", "vehicles", "Bulb", status="active", due="2026-12-17")
    )
    assert vault.refresh() == [DataClass.INTERNAL]
    today = vault.handle(BRAIN, {"op": "brain.today"})
    assert [item["title"] for item in today["overdue"]] == ["Roof", "Bulb"]
    cards = {
        card["slug"]: card["name"] for card in vault.handle(BRAIN, {"op": "brain.areas"})["areas"]
    }
    assert cards["no-area"] == "No area" and "" not in cards
    opened = vault.handle(BRAIN, {"op": "brain.area", "slug": "no-area"})
    assert (opened["slug"], opened["name"], opened["cls"]) == ("no-area", "No area", "internal")
    assert [item["title"] for item in opened["waiting"]] == ["Someone replies"]
