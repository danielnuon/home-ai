"""Tests for aiplatform.vault.memory_export.export_items."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.memory_export import MemoryExportError, export_items
from aiplatform.vault.notes import parse_note


def _make_item(
    id: str = "m1",
    domain: str = "home",
    kind: str = "fact",
    text: str = "Zed",
    status: str = "active",
) -> dict:
    """Return a minimal valid memory item."""
    return {
        "id": id,
        "scope": "owner",
        "domain": domain,
        "kind": kind,
        "text": text,
        "status": status,
        "created": "2026-12-01T10:00:00Z",
        "updated": "2026-12-02T11:30:00Z",
    }


def test_three_active_items_sorted_by_rel() -> None:
    """Three active items with texts Zed, Alpha, Mid come back in rel order."""
    items = [
        _make_item(id="m1", text="Zed"),
        _make_item(id="m2", text="Alpha"),
        _make_item(id="m3", text="Mid"),
    ]
    result = export_items(items)
    assert len(result) == 3
    rels = [r for r, _ in result]
    assert rels == sorted(rels)
    assert rels[0].startswith("notes/memory/alpha")
    assert rels[1].startswith("notes/memory/mid")
    assert rels[2].startswith("notes/memory/zed")


def test_proposed_and_superseded_skipped() -> None:
    """A proposed and a superseded item are skipped; only the active one is returned."""
    items = [
        _make_item(id="m1", text="Active", status="active"),
        _make_item(id="m2", text="Proposed", status="proposed"),
        _make_item(id="m3", text="Superseded", status="superseded"),
    ]
    result = export_items(items)
    assert len(result) == 1
    assert result[0][1].startswith("---")


def test_tax_domain_skipped() -> None:
    """A tax domain item is skipped and the other two are returned."""
    items = [
        _make_item(id="m1", text="Alpha", domain="home"),
        _make_item(id="m2", text="Beta", domain="tax"),
        _make_item(id="m3", text="Gamma", domain="work"),
    ]
    result = export_items(items)
    assert len(result) == 2
    texts = {t for _, t in result}
    assert any("Alpha" in t for t in texts)
    assert any("Gamma" in t for t in texts)


def test_missing_text_raises_memory_export_error() -> None:
    """An active item with no text key raises MemoryExportError."""
    item = _make_item(id="m1", text="Zed")
    del item["text"]
    with pytest.raises(MemoryExportError):
        export_items([item])


def test_empty_list_returns_empty_list() -> None:
    """export_items([]) is []."""
    assert export_items([]) == []


@given(
    items=st.lists(
        st.builds(
            _make_item,
            id=st.text(min_size=1, max_size=2, alphabet="m").map(lambda s: f"m{s}"),
            text=st.text(min_size=1, max_size=80).filter(lambda t: any(c.isalnum() for c in t)),
            status=st.just("active"),
        ),
        min_size=0,
        max_size=10,
        unique_by=lambda i: i["id"],
    ),
)
def test_hypothesis_rels_distinct_and_parseable(items: list[dict]) -> None:
    """For 0-10 active items with ids m0..m9, all rels are distinct and parseable."""
    result = export_items(items)
    rels = [r for r, _ in result]
    assert len(rels) == len(set(rels))
    for rel, text in result:
        parse_note(text, rel=rel, cls=DataClass.INTERNAL)
