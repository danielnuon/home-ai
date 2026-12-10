"""Tests for search_contract mapping past-chat hits to Search results."""

from control_center.backends.engine.memory import PAST_CHATS, search_contract


def hit(
    thread: str = "TH-1",
    lead: str = "atlas",
    excerpts: list | None = None,
) -> dict:
    """One hit as the engine's history.search sends it."""
    return {
        "thread": thread,
        "title": "Oil change",
        "lead": lead,
        "state": "resolved",
        "last_activity": "2026-12-10T09:00:00+00:00",
        "excerpts": [{"turn": "TU-1", "text": "Book an [oil] change"}]
        if excerpts is None
        else excerpts,
    }


def test_search_contract_none_answer():
    """search_contract("oil", None) gives query, no answer, no sections."""
    result = search_contract("oil", None)
    assert result.query == "oil"
    assert result.answer is None
    assert result.sections == []


def test_search_contract_empty_hits():
    """{"hits": []} gives sections == []."""
    result = search_contract("oil", {"hits": []})
    assert result.sections == []


def test_search_contract_one_hit():
    """One hit: one section with one result."""
    result = search_contract("oil", {"hits": [hit()]})
    assert len(result.sections) == 1
    assert result.sections[0].name == PAST_CHATS
    sr = result.sections[0].results[0]
    assert sr.id == "TH-1"
    assert sr.title == "Oil change"
    assert sr.meta == "Atlas · Book an [oil] change"
    assert sr.href == "/chat?lead=atlas&thread=TH-1"


def test_search_contract_empty_excerpts():
    """A hit with excerpts=[] gives meta == 'Atlas'."""
    result = search_contract("oil", {"hits": [hit(excerpts=[])]})
    sr = result.sections[0].results[0]
    assert sr.meta == "Atlas"


def test_search_contract_unknown_lead():
    """An unknown lead 'zed' gives meta starting with 'zed · '."""
    result = search_contract("oil", {"hits": [hit(lead="zed")]})
    sr = result.sections[0].results[0]
    assert sr.meta.startswith("zed · ")


def test_search_contract_two_hits_order():
    """Two hits keep their order."""
    h2 = hit(thread="TH-2", lead="spark")
    h1 = hit(thread="TH-1", lead="atlas")
    result = search_contract("oil", {"hits": [h2, h1]})
    ids = [sr.id for sr in result.sections[0].results]
    assert ids == ["TH-2", "TH-1"]
