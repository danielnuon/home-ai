"""Tests for item_contract and overview_contract in the memory engine view."""

from datetime import UTC, datetime

from aiplatform.personal.memory import PINNED_MAX
from control_center.backends.engine.memory import item_contract, overview_contract


def row(**over: object) -> dict:
    """A memories row as the engine sends it."""
    return {
        "id": "mem_1",
        "scope": "owner",
        "scope_id": None,
        "domain": None,
        "principal": "owner",
        "kind": "fact",
        "text": "Likes window seats",
        "source": "owner_said",
        "source_thread_id": None,
        "source_message_sha256": None,
        "status": "active",
        "supersedes_id": None,
        "pinned": 0,
        "created": "2026-12-10T09:00:00+00:00",
        "updated": "2026-12-10T09:00:00+00:00",
        "last_used": None,
        "use_count": 0,
    } | over


def test_default_row():
    """Default row: kind note, scope Everyone, how said, pinned False, etc."""
    r = row(kind="note")
    result = item_contract(r, {}, [])
    assert result.kind == "note"
    assert result.scope_label == "Everyone"
    assert result.how == "said"
    assert result.pinned is False
    assert result.lead_id is None
    assert result.principal == "owner"
    assert result.source is None
    assert result.saved_at == datetime(2026, 12, 10, 9, tzinfo=UTC)
    assert result.superseded_by is None


def test_kind_mapping():
    """kind='avoid' gives 'avoid'; kind='preference' gives 'note'."""
    r = row(kind="avoid")
    result = item_contract(r, {}, [])
    assert result.kind == "avoid"

    r = row(kind="preference")
    result = item_contract(r, {}, [])
    assert result.kind == "note"


def test_how_mapping():
    """How for each source: learned, imported, owner_confirmed, closing."""
    for source, expected_how in [
        ("learned", "learned"),
        ("imported", "imported"),
        ("owner_confirmed", "confirmed"),
        ("closing", "said"),
    ]:
        r = row(source=source)
        result = item_contract(r, {}, [])
        assert result.how == expected_how, f"source={source}"


def test_source_imported():
    """source='imported' gives source == 'from an import'."""
    r = row(source="imported")
    result = item_contract(r, {}, [])
    assert result.source == "from an import"


def test_lead_scope():
    """scope='lead', scope_id='spark' gives lead_id and scope_label."""
    r = row(scope="lead", scope_id="spark")
    result = item_contract(r, {}, [])
    assert result.lead_id == "spark"
    assert result.scope_label == "One lead only"


def test_source_thread():
    """source_thread_id with threads gives title and lead; empty threads gives None."""
    threads = {"TH-1": {"title": "Trip", "lead": "atlas"}}
    r = row(source_thread_id="TH-1")
    result = item_contract(r, threads, [])
    assert result.source_thread_title == "Trip"
    assert result.source_lead_id == "atlas"

    result2 = item_contract(r, {}, [])
    assert result2.source_thread_title is None
    assert result2.source_lead_id is None
    assert result2.source_thread_id == "TH-1"


def test_superseded_by():
    """superseded_by: rows with supersedes_id links correctly."""
    r1 = row(id="mem_1", status="superseded")
    r2 = row(id="mem_2", supersedes_id="mem_1")
    result1 = item_contract(r1, {}, [r1, r2])
    result2 = item_contract(r2, {}, [r1, r2])
    assert result1.superseded_by == "mem_2"
    assert result2.superseded_by is None


def test_pinned_use_count_last_used():
    """pinned=1, use_count=3, last_used carries over."""
    r = row(pinned=1, use_count=3, last_used="2026-12-10T10:00:00+00:00")
    result = item_contract(r, {}, [])
    assert result.pinned is True
    assert result.use_count == 3
    assert result.last_used == datetime(2026, 12, 10, 10, tzinfo=UTC)


def test_overview_contract():
    """overview_contract with items, paused, threads, and forgotten."""
    answer = {
        "items": [row(), row(id="mem_2")],
        "paused": True,
        "threads": {},
        "forgotten": [
            {
                "id": "mem_9",
                "text": "Old",
                "undo_until": "2026-12-10T09:10:00+00:00",
            }
        ],
    }
    result = overview_contract(answer)
    assert [i.id for i in result.items] == ["mem_1", "mem_2"]
    assert result.paused is True
    assert result.pinned_max == PINNED_MAX
    assert len(result.forgotten) == 1
    assert result.forgotten[0].id == "mem_9"
    assert result.forgotten[0].text == "Old"
    assert result.forgotten[0].undo_until == datetime(2026, 12, 10, 9, 10, tzinfo=UTC)
