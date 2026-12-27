"""Tests for web lookup scrubbing: private data must never leave the Mac."""

from datetime import date

from aiplatform.web_lookup.service import MESSAGES, LookupService


class RecordingAudit:
    """An audit sink that stores each event and returns True."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[dict[str, object]] = []

    def emit(self, event: dict[str, object]) -> bool:
        """Record one event; True when it was recorded."""
        self.events.append(event)
        return True


class FakeFetch:
    """A fake fetch that records calls and returns controlled data."""

    def __init__(self) -> None:
        """Start with no recorded calls."""
        self.calls: list[tuple] = []

    def __call__(
        self,
        host: str,
        path: str,
        *,
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict:
        """Record the call and return controlled data."""
        self.calls.append((host, path, body, headers))
        return {}


def make_service(
    fetch: FakeFetch | None = None,
    audit: RecordingAudit | None = None,
    today: date | None = None,
) -> LookupService:
    """Build a LookupService with injected fake dependencies."""
    if fetch is None:
        fetch = FakeFetch()
    if audit is None:
        audit = RecordingAudit()
    if today is None:
        today = date(2025, 1, 1)
    return LookupService(
        fetch=fetch,
        audit=audit,
        callers=frozenset({71}),
        today=lambda: today,
    )


class TestCallerNotInCallers:
    """A uid not in callers gets forbidden."""

    def test_unknown_uid_is_forbidden(self) -> None:
        """A caller not in callers gets forbidden."""
        service = make_service()
        result = service.handle(
            99, {"op": "search", "query": "weather", "when": "any", "near_home": False}
        )
        assert result == {"ok": False, "error": "forbidden", "message": MESSAGES["forbidden"]}
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "forbidden"}


class TestPrivateSearch:
    """A search holding private data must be refused before any fetch."""

    def test_phone_in_search_is_private(self) -> None:
        """A query containing a phone number is refused."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        result = service.handle(
            71, {"op": "search", "query": "call 415-555-0123", "when": "any", "near_home": False}
        )
        assert result == {"ok": False, "error": "private", "message": MESSAGES["private"]}
        assert len(fetch.calls) == 0
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "private"}
        assert "415-555-0123" not in str(evt)

    def test_address_in_search_is_private(self) -> None:
        """A query containing an address is refused."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        result = service.handle(
            71,
            {
                "op": "search",
                "query": "plumber near 12 Oak Street",
                "when": "any",
                "near_home": False,
            },
        )
        assert result == {"ok": False, "error": "private", "message": MESSAGES["private"]}
        assert len(fetch.calls) == 0
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "private"}
        assert "12 Oak Street" not in str(evt)


class TestBenignSearch:
    """A benign search returns a properly shaped page."""

    def test_benign_search_returns_page(self) -> None:
        """A benign query returns pages with the expected shape."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        fetch.return_value = {
            "results": [
                {
                    "title": "Example",
                    "content": "Benign text about weather.",
                    "url": "https://example.com/?phone=415-555-0123",
                }
            ]
        }
        result = service.handle(
            71, {"op": "search", "query": "weather today", "when": "any", "near_home": False}
        )
        assert result["ok"] is True
        assert "pages" in result
        assert len(result["pages"]) == 1
        page = result["pages"][0]
        assert "url" in page
        assert "title" in page
        assert "text" in page
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "ok"}
        for val in ["415-555-0123", "weather today", "Benign"]:
            assert val not in str(evt)


class TestOpen:
    """Opening pages: known URLs may be opened, phone queries stay private."""

    def test_open_with_known_url_succeeds(self) -> None:
        """A URL returned by search can be opened with blank query."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        fetch.return_value = {"results": [{"raw_content": "Read me"}]}
        result = service.handle(
            71,
            {"op": "open", "url": "https://example.com/?phone=415-555-0123", "query": ""},
        )
        assert result["ok"] is True
        assert "page" in result
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "open", "result": "ok"}

    def test_open_with_phone_query_is_private(self) -> None:
        """Using a phone number as the OPEN query is still private."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        result = service.handle(
            71,
            {"op": "open", "url": "https://example.com", "query": "415-555-0123"},
        )
        assert result == {"ok": False, "error": "private", "message": MESSAGES["private"]}
        assert len(fetch.calls) == 0
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "open", "result": "private"}
        assert "415-555-0123" not in str(evt)


class TestWeather:
    """Weather requests: place validation and scrubbing."""

    def test_weather_with_known_place_ok(self) -> None:
        """A weather request with a known place returns ok."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        fetch.return_value = {"forecasts": []}
        result = service.handle(
            71,
            {"op": "weather", "place": "San Francisco", "days": 1},
        )
        assert result["ok"] is True
        assert "forecast" in result
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "weather", "result": "ok"}

    def test_weather_with_phone_place_is_private(self) -> None:
        """A weather place containing a phone number is refused."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        result = service.handle(
            71,
            {"op": "weather", "place": "415-555-0123", "days": 1},
        )
        assert result == {"ok": False, "error": "private", "message": MESSAGES["private"]}
        assert len(fetch.calls) == 0
        assert len(service.audit.events) == 1
        evt = service.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "weather", "result": "private"}
        assert "415-555-0123" not in str(evt)


class TestAuditValues:
    """Audit events must never contain the test values."""

    def test_no_test_values_in_any_audit(self) -> None:
        """None of the test values appear in any audit event."""
        audit = RecordingAudit()
        service = make_service(audit=audit)
        fetch = FakeFetch()
        service.fetch = fetch
        fetch.return_value = {"results": [{"raw_content": "Read me"}]}

        # Trigger various operations
        service.handle(
            71, {"op": "search", "query": "call 415-555-0123", "when": "any", "near_home": False}
        )
        service.handle(
            71,
            {
                "op": "search",
                "query": "plumber near 12 Oak Street",
                "when": "any",
                "near_home": False,
            },
        )
        service.handle(
            71,
            {
                "op": "open",
                "url": "https://example.com/?phone=415-555-0123",
                "query": "415-555-0123",
            },
        )
        service.handle(71, {"op": "weather", "place": "415-555-0123", "days": 1})

        all_text = " ".join(str(evt) for evt in audit.events)
        for val in ["415-555-0123", "12 Oak Street", "call ", "plumber"]:
            assert val not in all_text, f"Found '{val}' in audit events"


class TestCallCounting:
    """Fetch calls must be counted exactly."""

    def test_benign_search_makes_one_call(self) -> None:
        """A benign search makes exactly one fetch call."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        fetch.return_value = {
            "results": [
                {
                    "title": "Example",
                    "content": "Benign text.",
                    "url": "https://example.com/page",
                }
            ]
        }
        service.handle(71, {"op": "search", "query": "weather", "when": "any", "near_home": False})
        assert len(fetch.calls) == 1

    def test_refused_search_makes_no_call(self) -> None:
        """A refused search makes zero fetch calls."""
        service = make_service()
        fetch = FakeFetch()
        service.fetch = fetch
        service.handle(
            71, {"op": "search", "query": "call 415-555-0123", "when": "any", "near_home": False}
        )
        assert len(fetch.calls) == 0
