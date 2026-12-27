"""Synthetic tests for the lookup service's search and open flow.

Verifies fake fetch, audit recording, address generation, MAX_KNOWN eviction,
daily quota reset, and refusal messages without any real network calls.
"""

from datetime import date

from aiplatform.audit_logger.client import AuditSink
from aiplatform.web_lookup import search
from aiplatform.web_lookup.service import MESSAGES, LookupService


class FakeAudit(AuditSink):
    """An audit sink that keeps what it was given."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[dict[str, object]] = []

    def emit(self, event: dict[str, object]) -> bool:
        """Record one event; True when it was recorded."""
        self.events.append(event)
        return True


def _fake_fetch_factory():
    """Return a list that collects fetch calls."""
    calls: list[dict[str, object]] = []
    results: list[list[dict[str, str]]] = []

    def fake_fetch(
        host: str,
        path: str,
        *,
        body: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, object]:
        """Capture the call and return synthetic results."""
        calls.append({"host": host, "path": path, "body": body, "headers": headers})
        if path == search.PATH:
            return {"results": results[-1] if results else []}
        if path == search.OPEN_PATH:
            return {"results": results[-1] if results else []}
        return {}

    return fake_fetch, calls, results


def test_search_returns_five_results() -> None:
    """A search returns exactly five synthetic pages."""
    fake_fetch, calls, results = _fake_fetch_factory()
    results.append(
        [
            {
                "url": "https://example.org/result/aaa",
                "title": "First",
                "content": "Content one",
            },
            {
                "url": "https://example.org/result/bbb",
                "title": "Second",
                "content": "Content two",
            },
            {
                "url": "https://example.org/result/ccc",
                "title": "Third",
                "content": "Content three",
            },
            {
                "url": "https://example.org/result/ddd",
                "title": "Fourth",
                "content": "Content four",
            },
            {
                "url": "https://example.org/result/eee",
                "title": "Fifth",
                "content": "Content five",
            },
        ]
    )

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    resp = svc.handle(71, {"op": "search", "query": "hello", "when": "any", "near_home": False})
    assert resp["ok"] is True
    assert len(resp["pages"]) == 5
    assert len(calls) == 1
    assert calls[0]["host"] == search.HOST
    assert calls[0]["path"] == search.PATH
    assert calls[0]["headers"] == search.HEADERS
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt["event"] == "web.lookup"
    assert evt["op"] == "search"
    assert evt["result"] == "ok"


def test_open_returns_page_with_empty_title() -> None:
    """Opening one of the search results returns the page with empty title."""
    fake_fetch, calls, results = _fake_fetch_factory()
    results.append(
        [
            {
                "url": "https://example.org/result/aaa",
                "title": "First",
                "content": "Content one",
            },
        ]
    )

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    svc.handle(71, {"op": "search", "query": "hello", "when": "any", "near_home": False})

    results.append(
        [
            {
                "raw_content": "Opened page content",
            },
        ]
    )

    resp = svc.handle(
        71,
        {"op": "open", "url": "https://example.org/result/aaa", "query": ""},
    )
    assert resp["ok"] is True
    assert resp["page"]["url"] == "https://example.org/result/aaa"
    assert resp["page"]["title"] == ""
    assert len(calls) == 2
    assert calls[1]["host"] == search.HOST
    assert calls[1]["path"] == search.OPEN_PATH
    assert calls[1]["headers"] == search.HEADERS
    assert len(audit.events) == 2
    assert audit.events[1]["event"] == "web.lookup"
    assert audit.events[1]["op"] == "open"
    assert audit.events[1]["result"] == "ok"


def test_fetch_matches_open_body_for_blank_query() -> None:
    """The fetch call for open with blank query matches search.open_body."""
    fake_fetch, calls, results = _fake_fetch_factory()
    results.append(
        [
            {
                "url": "https://example.org/result/aaa",
                "title": "First",
                "content": "Content one",
            },
        ]
    )

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    svc.handle(71, {"op": "search", "query": "hello", "when": "any", "near_home": False})

    results.append([{"raw_content": "Opened page content"}])

    svc.handle(
        71,
        {"op": "open", "url": "https://example.org/result/aaa", "query": ""},
    )

    open_call = calls[1]
    expected_body = {
        "urls": ["https://example.org/result/aaa"],
        "extract_depth": "basic",
        "format": "text",
    }
    assert open_call["body"] == expected_body


def test_max_known_evicts_initial_address() -> None:
    """After 100 searches with 5 results each the initial address is evicted."""
    fake_fetch, _calls, results = _fake_fetch_factory()

    def make_batch(n: int) -> list[dict[str, str]]:
        """Return five results with unique addresses."""
        return [
            {
                "url": f"https://example.org/result/{n:03d}-{i}",
                "title": f"Title {n}-{i}",
                "content": f"Content {n}-{i}",
            }
            for i in range(5)
        ]

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    # 100 searches, each returning 5 results = 500 total = MAX_KNOWN
    for batch_idx in range(100):
        results.append(make_batch(batch_idx))
        svc.handle(
            71,
            {
                "op": "search",
                "query": f"search {batch_idx}",
                "when": "any",
                "near_home": False,
            },
        )

    # The initial address (from batch 0) should now be evicted from _known
    results.append([{"raw_content": "Old page"}])
    resp = svc.handle(
        71,
        {"op": "open", "url": "https://example.org/result/000-0", "query": "search 0"},
    )
    assert resp["ok"] is False
    assert resp["error"] == "private"


def test_newest_address_still_opens() -> None:
    """The newest address from the last search still opens."""
    fake_fetch, _calls, results = _fake_fetch_factory()

    def make_batch(n: int) -> list[dict[str, str]]:
        return [
            {
                "url": f"https://example.org/result/{n:03d}-{i}",
                "title": f"Title {n}-{i}",
                "content": f"Content {n}-{i}",
            }
            for i in range(5)
        ]

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    for batch_idx in range(100):
        results.append(make_batch(batch_idx))
        svc.handle(
            71,
            {
                "op": "search",
                "query": f"search {batch_idx}",
                "when": "any",
                "near_home": False,
            },
        )

    results.append([{"raw_content": "New page content"}])
    resp = svc.handle(
        71,
        {"op": "open", "url": "https://example.org/result/099-0", "query": "search 99"},
    )
    assert resp["ok"] is True
    assert resp["page"]["url"] == "https://example.org/result/099-0"


def test_known_url_with_empty_list_returns_unopened() -> None:
    """Opening a known URL that returned empty list gives unopened."""
    fake_fetch, _calls, results = _fake_fetch_factory()
    results.append(
        [
            {
                "url": "https://example.org/result/aaa",
                "title": "First",
                "content": "Content one",
            },
        ]
    )

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    svc.handle(71, {"op": "search", "query": "hello", "when": "any", "near_home": False})

    # Return an empty results list for the open
    results.append([])
    resp = svc.handle(
        71,
        {"op": "open", "url": "https://example.org/result/aaa", "query": "hello"},
    )
    assert resp["ok"] is False
    assert resp["error"] == "unopened"


def test_today_advance_resets_quota() -> None:
    """Moving today one day ahead resets the daily search count."""
    fake_fetch, _calls, results = _fake_fetch_factory()
    current_day = [date(2025, 1, 1)]

    def make_batch(n: int) -> list[dict[str, str]]:
        return [
            {
                "url": f"https://example.org/result/{n:03d}-{i}",
                "title": f"Title {n}-{i}",
                "content": f"Content {n}-{i}",
            }
            for i in range(5)
        ]

    def today_fn() -> date:
        return current_day[0]

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=today_fn,
    )

    # Fill up the daily search quota (100 searches)
    for batch_idx in range(100):
        results.append(make_batch(batch_idx))
        svc.handle(
            71,
            {
                "op": "search",
                "query": f"search {batch_idx}",
                "when": "any",
                "near_home": False,
            },
        )

    # Next search should be limited
    results.append(make_batch(999))
    resp = svc.handle(
        71,
        {"op": "search", "query": "after limit", "when": "any", "near_home": False},
    )
    assert resp["ok"] is False
    assert resp["error"] == "limit"

    # Move today one day ahead
    current_day[0] = date(2025, 1, 2)

    # Should work again
    results.append(make_batch(999))
    resp = svc.handle(
        71,
        {"op": "search", "query": "next day", "when": "any", "near_home": False},
    )
    assert resp["ok"] is True


def test_refusal_message_matches_messages() -> None:
    """A refusal returns the exact message from MESSAGES."""
    fake_fetch, _calls, _results = _fake_fetch_factory()

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    resp = svc.handle(
        99,
        {"op": "search", "query": "hello", "when": "any", "near_home": False},
    )
    assert resp == {
        "ok": False,
        "error": "forbidden",
        "message": MESSAGES["forbidden"],
    }


def test_audit_event_no_addresses() -> None:
    """Audit events never contain addresses."""
    fake_fetch, _calls, results = _fake_fetch_factory()
    results.append(
        [
            {
                "url": "https://example.org/result/aaa",
                "title": "T",
                "content": "C",
            },
        ]
    )

    audit = FakeAudit()
    svc = LookupService(
        fetch=fake_fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: date(2025, 1, 1),
    )

    svc.handle(71, {"op": "search", "query": "hello", "when": "any", "near_home": False})

    evt = audit.events[0]
    for _key, value in evt.items():
        if isinstance(value, str):
            assert "https://" not in value
            assert "http://" not in value
