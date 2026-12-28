"""Brain search must exclude restricted areas and honour class ordering."""

from datetime import date
from pathlib import Path

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir

BRAIN, TOOLS = 466, 462
TODAY = date(2026, 12, 18)


def _note(note_type: str, area: str, title: str, **extra: str) -> str:
    """Build a note with front matter and a markdown body."""
    lines = [
        f"type: {note_type}",
        f"area: {area}",
        *(f"{k}: {v}" for k, v in extra.items()),
    ]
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


def test_brain_search_excludes_restricted_area(vault: VaultService, tmp_path: Path) -> None:
    """60 internal notes in health plus 3 allowed ones: only the 3 appear in brain.search."""
    health_dir = class_dir(tmp_path, DataClass.INTERNAL) / "projects"

    # 60 internal project notes in restricted area "health"
    for i in range(60):
        fname = f"health-zf-{i:03d}.md"
        text = _note("project", "health", f"Zebrafish Study {i}", status="active")
        (health_dir / fname).write_text(text)

    # 3 weak matches with zebrafish only once far into a long body
    for i in range(3):
        fname = f"health-zf-weak-{i:03d}.md"
        long_body = "x " * 1000 + " zebrafish "
        text = _note("project", "health", f"Health Weak {i}", status="active")
        (health_dir / fname).write_text(text + long_body)

    # 3 allowed notes: home-yard, unknown area, no area (omitted)
    home_rel = class_dir(tmp_path, DataClass.INTERNAL) / "projects" / "zf-home.md"
    home_rel.write_text(_note("project", "home-yard", "Zebrafish Home", status="active"))

    unknown_rel = class_dir(tmp_path, DataClass.INTERNAL) / "projects" / "zf-unknown.md"
    unknown_rel.write_text(_note("project", "unknown-area", "Zebrafish Unknown", status="active"))

    noarea_rel = class_dir(tmp_path, DataClass.INTERNAL) / "projects" / "zf-noarea.md"
    noarea_rel.write_text(
        "---\ntype: project\n---\n\n# Zebrafish No Area\n\nBody of Zebrafish No Area.\n"
    )

    vault.refresh()

    answer = vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish"})
    assert answer["ok"]
    hits = answer["hits"]

    # Only the 3 allowed notes should appear; restricted area health is excluded
    assert len(hits) == 3
    hit_rels = {h["rel"] for h in hits}
    assert "projects/zf-home.md" in hit_rels
    assert "projects/zf-unknown.md" in hit_rels
    assert "projects/zf-noarea.md" in hit_rels

    # Every hit has a visible title, nothing hidden
    for h in hits:
        assert h["title"].startswith("Zebrafish")


def test_index_search_sees_hidden_notes(vault: VaultService, tmp_path: Path) -> None:
    """index.search on INTERNAL can still see notes in restricted areas."""
    health_dir = class_dir(tmp_path, DataClass.INTERNAL) / "projects"
    fname = "health-hidden.md"
    text = _note("project", "health", "Hidden Zebrafish", status="active")
    (health_dir / fname).write_text(text)

    vault.refresh()

    index = vault.index(DataClass.INTERNAL)
    with vault._locks[DataClass.INTERNAL]:
        hits = index.search("zebrafish", 20)

    assert len(hits) >= 1
    hit_rels = {h.rel for h in hits}
    assert "projects/health-hidden.md" in hit_rels


def test_brain_search_class_ordering(vault: VaultService, tmp_path: Path) -> None:
    """25 public plus 25 internal notes: public group first, no duplicates."""
    public_dir = class_dir(tmp_path, DataClass.PUBLIC) / "projects"
    internal_dir = class_dir(tmp_path, DataClass.INTERNAL) / "projects"

    for i in range(25):
        fname = f"pub-zf-{i:03d}.md"
        text = _note("project", "side-projects", f"Public Zebrafish {i}", status="active")
        (public_dir / fname).write_text(text)

    for i in range(25):
        fname = f"int-zf-{i:03d}.md"
        text = _note("project", "home-yard", f"Internal Zebrafish {i}", status="active")
        (internal_dir / fname).write_text(text)

    vault.refresh()

    # With limit=20: all 20 are public (public group first)
    answer = vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish", "limit": 20})
    assert answer["ok"]
    hits = answer["hits"]
    assert len(hits) == 20
    for h in hits:
        assert h["rel"].startswith("projects/pub-zf-")

    # With limit=1: exactly 1 public result
    answer = vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish", "limit": 1})
    assert answer["ok"]
    hits = answer["hits"]
    assert len(hits) == 1
    assert hits[0]["rel"].startswith("projects/pub-zf-")

    # With limit=50: 25 public + 25 internal, public first, no duplicates
    answer = vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish", "limit": 50})
    assert answer["ok"]
    hits = answer["hits"]
    assert len(hits) == 50
    pub_hits = [h for h in hits if h["rel"].startswith("projects/pub-zf-")]
    int_hits = [h for h in hits if h["rel"].startswith("projects/int-zf-")]
    assert len(pub_hits) == 25
    assert len(int_hits) == 25
    all_rels = [h["rel"] for h in hits]
    assert len(all_rels) == len(set(all_rels))
