"""vq1at-search-scope: Brain note search across class boundaries."""

import json
from datetime import date
from pathlib import Path

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir

BRAIN, TOOLS, OTHER = 466, 462, 0
TODAY = date(2026, 12, 18)


def _note(note_type: str, area: str, title: str, **extra: str) -> str:
    lines = [f"type: {note_type}", f"area: {area}", *(f"{k}: {v}" for k, v in extra.items())]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


@pytest.fixture
def search_vault(tmp_path: Path) -> VaultService:
    """A vault with public, internal and restricted notes containing zebrafish."""
    for cls in DataClass:
        for sub in SUBDIRS[cls]:
            (class_dir(tmp_path, cls) / sub).mkdir(parents=True)
    (tmp_path / "_system").mkdir()
    pub = class_dir(tmp_path, DataClass.PUBLIC) / "projects" / "zebrafish_public.md"
    pub.write_text(_note("project", "side-projects", "Zebrafish breeding", status="active"))
    home = class_dir(tmp_path, DataClass.INTERNAL) / "projects" / "zebrafish_internal.md"
    home.write_text(_note("project", "home-yard", "Zebrafish habitat", status="active"))
    tax = class_dir(tmp_path, DataClass.RESTRICTED) / "projects" / "zebrafish_restricted.md"
    tax.write_text(
        _note("project", "finances", "Secret zebrafish plan", status="active", due="2026-12-01")
    )
    service = VaultService(tmp_path, BRAIN, TOOLS, today=lambda: TODAY)
    assert set(service.refresh()) == set(DataClass)
    return service


def test_brain_search_returns_public_and_internal(search_vault: VaultService) -> None:
    """Brain search for zebrafish returns public and internal rows, no restricted."""
    answer = search_vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish"})
    assert answer["ok"]
    hits = answer["hits"]
    assert len(hits) == 2
    assert hits[0]["cls"] == "public"
    assert hits[1]["cls"] == "internal"
    for hit in hits:
        assert set(hit.keys()) == {"rel", "cls", "title", "snippet"}
    assert hits[0]["title"] == "Zebrafish breeding"
    assert hits[1]["title"] == "Zebrafish habitat"
    assert "projects/zebrafish_public.md" in hits[0]["rel"]
    assert "projects/zebrafish_internal.md" in hits[1]["rel"]
    assert "Secret" not in json.dumps(answer)


def test_brain_search_with_restricted_cls_and_proof_is_same(search_vault: VaultService) -> None:
    """Adding cls=restricted, limit=1000 and proof does not change the answer."""
    base = search_vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish"})
    extended = search_vault.handle(
        BRAIN,
        {
            "op": "brain.search",
            "query": "zebrafish",
            "cls": "restricted",
            "limit": 1000,
            "proof": "unused-proof-string",
            "extra": "ignored-key",
        },
    )
    assert extended == base
