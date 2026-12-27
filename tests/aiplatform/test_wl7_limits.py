"""Tests for daily lookup limits and audit recording (wl7, spec v2 section 17.4).

Synthetic tests only: injected fake fetch and audit, no external calls or real state.
"""

from datetime import date
from typing import Any

from aiplatform.web_lookup.service import MESSAGES, LookupService
from aiplatform.web_lookup.transport import FetchError


class FakeAudit:
    """Records every emit call and always returns True."""

    def __init__(self) -> None:
        """Start with no events recorded."""
        self.events: list[dict[str, object]] = []

    def emit(self, event: dict[str, object]) -> bool:
        """Store the event and return True."""
        self.events.append(event)
        return True


class FakeFetch:
    """Records every call and returns a controllable value."""

    def __init__(self) -> None:
        """Start with no calls recorded."""
        self.calls: list[tuple[str, str, dict[str, Any] | None, dict[str, str] | None]] = []
        self._responses: list[Any] = []
        self._raise: Exception | None = None

    def record_response(self, response: Any) -> None:
        """Queue a response for the next fetch call."""
        self._responses.append(response)

    def raise_on_next(self, exc: Exception) -> None:
        """Make the next fetch call raise this exception."""
        self._raise = exc

    def reset_raise(self) -> None:
        """Clear any pending raise."""
        self._raise = None

    def __call__(
        self,
        host: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Return the next queued response or raise."""
        self.calls.append((host, path, body, headers))
        if self._raise is not None:
            exc = self._raise
            self._raise = None
            raise exc
        if self._responses:
            return self._responses.pop(0)
        return {}


def _make_service(
    fetch: FakeFetch | None = None,
    audit: FakeAudit | None = None,
    today: date | None = None,
    search_on: bool = True,
    home_place: str = "",
    town_in_searches: bool = False,
) -> LookupService:
    """Build a LookupService with injected dependencies."""
    if fetch is None:
        fetch = FakeFetch()
    if audit is None:
        audit = FakeAudit()
    if today is None:
        today = date(2026, 12, 24)

    today_val = today

    def today_fn() -> date:
        return today_val

    return LookupService(
        fetch=fetch,
        audit=audit,
        callers=frozenset({71}),
        today=today_fn,
        search_on=search_on,
        home_place=home_place,
        town_in_searches=town_in_searches,
    )


class TestForbiddenAndMalformed:
    """Requests from unknown callers and malformed requests are refused."""

    def test_unknown_uid_is_forbidden(self) -> None:
        """A uid not in callers gets forbidden with no fetch or count."""
        svc = _make_service()
        result = svc.handle(99, {"op": "search", "query": "hello"})
        assert result == {"ok": False, "error": "forbidden", "message": MESSAGES["forbidden"]}
        assert len(svc.fetch.calls) == 0
        assert len(svc.audit.events) == 1
        assert svc.audit.events[0] == {
            "event": "web.lookup",
            "op": "search",
            "result": "forbidden",
        }

    def test_malformed_request_is_bad_request(self) -> None:
        """A request missing required keys gets bad_request."""
        svc = _make_service()
        result = svc.handle(71, {"op": "search"})
        assert result == {"ok": False, "error": "bad_request", "message": MESSAGES["bad_request"]}
        assert len(svc.fetch.calls) == 0
        assert len(svc.audit.events) == 1
        assert svc.audit.events[0] == {
            "event": "web.lookup",
            "op": "search",
            "result": "bad_request",
        }

    def test_private_request_does_not_consume_lookup(self) -> None:
        """A request flagged as private does not consume a lookup slot."""
        svc = _make_service()
        result = svc.handle(71, {"op": "search", "query": "secret123"})
        assert result["ok"] is False
        assert result["error"] in ("private", "bad_request")
        assert len(svc.fetch.calls) == 0

    def test_malformed_request_does_not_consume_lookup(self) -> None:
        """A malformed request does not consume a lookup slot."""
        svc = _make_service()
        result = svc.handle(71, {"op": "search"})
        assert result["ok"] is False
        assert len(svc.fetch.calls) == 0


class TestSearchLimit:
    """100 searches are allowed; the 101st is denied."""

    def test_100_searches_succeed(self) -> None:
        """Exactly 100 searches each succeed and consume one slot."""
        svc = _make_service()
        for _ in range(100):
            result = svc.handle(71, {"op": "search", "query": "tide"})
            assert result["ok"] is True
        assert len(svc.fetch.calls) == 100
        assert len(svc.audit.events) == 100

    def test_101st_search_is_denied(self) -> None:
        """The 101st search is denied with limit."""
        svc = _make_service()
        for _ in range(100):
            svc.handle(71, {"op": "search", "query": "tide"})
        result = svc.handle(71, {"op": "search", "query": "tide"})
        assert result == {"ok": False, "error": "limit", "message": MESSAGES["limit"]}
        assert len(svc.fetch.calls) == 100
        assert len(svc.audit.events) == 101

    def test_search_failure_counts_toward_limit(self) -> None:
        """A FetchError(500) still counts as one of the 100 searches."""
        svc = _make_service()
        svc.fetch.record_response({"results": []})
        for _ in range(99):
            svc.handle(71, {"op": "search", "query": "tide"})
        svc.fetch.raise_on_next(FetchError("synthetic", 500))
        result = svc.handle(71, {"op": "search", "query": "tide"})
        assert result == {"ok": False, "error": "unreachable", "message": MESSAGES["unreachable"]}
        assert len(svc.fetch.calls) == 100
        # 100th call was the failure; one more should be denied
        result2 = svc.handle(71, {"op": "search", "query": "tide"})
        assert result2 == {"ok": False, "error": "limit", "message": MESSAGES["limit"]}
        assert len(svc.audit.events) == 101


class TestOpenLimit:
    """150 opens on a known URL are allowed; the 151st is denied."""

    def test_150_opens_succeed(self) -> None:
        """Exactly 150 opens on a known URL each succeed."""
        svc = _make_service()
        first_url = "https://example.com/page"
        # First search returns the URL so it becomes known
        svc.fetch.record_response({"results": [{"url": first_url, "title": "", "text": ""}]})
        svc.handle(71, {"op": "search", "query": "test"})
        for _ in range(150):
            result = svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
            assert result["ok"] is True
        assert len(svc.fetch.calls) == 151  # 1 search + 150 opens
        assert len(svc.audit.events) == 151

    def test_151st_open_is_denied(self) -> None:
        """The 151st open on a known URL is denied with limit."""
        svc = _make_service()
        first_url = "https://example.com/page"
        svc.fetch.record_response({"results": [{"url": first_url, "title": "", "text": ""}]})
        svc.handle(71, {"op": "search", "query": "test"})
        for _ in range(150):
            svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        result = svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        assert result == {"ok": False, "error": "limit", "message": MESSAGES["limit"]}
        assert len(svc.fetch.calls) == 151

    def test_no_call_on_refusal(self) -> None:
        """A refused request does not trigger a fetch call."""
        svc = _make_service()
        first_url = "https://example.com/page"
        svc.fetch.record_response({"results": [{"url": first_url, "title": "", "text": ""}]})
        svc.handle(71, {"op": "search", "query": "test"})
        for _ in range(150):
            svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        call_count = len(svc.fetch.calls)
        result = svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        assert result["ok"] is False
        assert len(svc.fetch.calls) == call_count


class TestWeatherLimit:
    """200 weather requests returning unknown_place; the 201st is denied."""

    def test_200_weather_unknown_place_succeed(self) -> None:
        """200 geocoding requests returning empty results each succeed."""
        svc = _make_service()
        for _ in range(200):
            svc.fetch.record_response({"results": []})
            result = svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
            assert result == {
                "ok": False,
                "error": "unknown_place",
                "message": MESSAGES["unknown_place"],
            }
        assert len(svc.fetch.calls) == 200
        assert len(svc.audit.events) == 200

    def test_201st_weather_is_denied(self) -> None:
        """The 201st weather request is denied with limit."""
        svc = _make_service()
        for _ in range(200):
            svc.fetch.record_response({"results": []})
            svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
        svc.fetch.record_response({"results": []})
        result = svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
        assert result == {"ok": False, "error": "limit", "message": MESSAGES["limit"]}
        assert len(svc.fetch.calls) == 201
        assert len(svc.audit.events) == 201


class TestNextDayResets:
    """Advancing today resets all counters."""

    def test_next_day_allows_searches_again(self) -> None:
        """After advancing today, searches can run again."""
        today = date(2026, 12, 24)

        def today_fn() -> date:
            return today

        svc = _make_service(today=today)
        for _ in range(100):
            svc.handle(71, {"op": "search", "query": "tide"})
        result = svc.handle(71, {"op": "search", "query": "tide"})
        assert result["ok"] is False
        assert result["error"] == "limit"

        # Advance the day
        today = date(2026, 12, 25)
        result = svc.handle(71, {"op": "search", "query": "tide"})
        assert result["ok"] is True

    def test_next_day_allows_opens_again(self) -> None:
        """After advancing today, opens can run again."""
        today = date(2026, 12, 24)

        def today_fn() -> date:
            return today

        svc = _make_service(today=today)
        first_url = "https://example.com/page"
        svc.fetch.record_response({"results": [{"url": first_url, "title": "", "text": ""}]})
        svc.handle(71, {"op": "search", "query": "test"})
        for _ in range(150):
            svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        result = svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        assert result["ok"] is False
        assert result["error"] == "limit"

        today = date(2026, 12, 25)
        result = svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        assert result["ok"] is True

    def test_next_day_allows_weather_again(self) -> None:
        """After advancing today, weather can run again."""
        today = date(2026, 12, 24)

        def today_fn() -> date:
            return today

        svc = _make_service(today=today)
        for _ in range(200):
            svc.fetch.record_response({"results": []})
            svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
        svc.fetch.record_response({"results": []})
        result = svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
        assert result["ok"] is False
        assert result["error"] == "limit"

        today = date(2026, 12, 25)
        svc.fetch.record_response({"results": []})
        result = svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
        assert result["ok"] is False
        assert result["error"] == "unknown_place"


class TestAuditRecording:
    """Every request generates exactly one audit event."""

    def test_audit_event_structure_on_success(self) -> None:
        """A successful search has the correct audit event."""
        svc = _make_service()
        svc.fetch.record_response({"results": []})
        svc.handle(71, {"op": "search", "query": "tide"})
        assert len(svc.audit.events) == 1
        evt = svc.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "ok"}

    def test_audit_event_structure_on_refusal(self) -> None:
        """A refused request has the correct audit event with error code."""
        svc = _make_service()
        svc.handle(71, {"op": "search"})
        evt = svc.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "bad_request"}

    def test_audit_op_is_weather(self) -> None:
        """Weather requests record op='weather'."""
        svc = _make_service()
        svc.fetch.record_response({"results": []})
        svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
        evt = svc.audit.events[0]
        assert evt["op"] == "weather"
        assert evt["result"] == "unknown_place"

    def test_audit_op_is_open(self) -> None:
        """Open requests record op='open'."""
        svc = _make_service()
        svc.fetch.record_response({"results": []})
        svc.handle(71, {"op": "search", "query": "test"})
        svc.fetch.record_response({"page": {"url": "https://example.com", "title": "", "text": ""}})
        first_url = "https://example.com"
        svc.handle(71, {"op": "open", "url": first_url, "query": "test"})
        evt = svc.audit.events[-1]
        assert evt["op"] == "open"

    def test_audit_event_on_limit(self) -> None:
        """A limit refusal records the error code, not 'ok'."""
        svc = _make_service()
        for _ in range(100):
            svc.handle(71, {"op": "search", "query": "tide"})
        svc.handle(71, {"op": "search", "query": "tide"})
        evt = svc.audit.events[-1]
        assert evt["result"] == "limit"

    def test_audit_has_only_expected_keys(self) -> None:
        """Each audit dict has only event, op, and result keys."""
        svc = _make_service()
        svc.fetch.record_response({"results": []})
        svc.handle(71, {"op": "search", "query": "tide"})
        evt = svc.audit.events[0]
        assert set(evt.keys()) == {"event", "op", "result"}

    def test_audit_no_query_or_place(self) -> None:
        """Audit events never contain the query, place or address."""
        svc = _make_service()
        svc.fetch.record_response({"results": []})
        svc.handle(71, {"op": "search", "query": "tide times"})
        evt = svc.audit.events[0]
        for key in evt:
            assert "tide" not in str(evt[key]).lower()

    def test_one_audit_per_request(self) -> None:
        """Each handle call produces exactly one audit event."""
        svc = _make_service()
        initial_count = len(svc.audit.events)
        svc.handle(71, {"op": "search", "query": "test"})
        assert len(svc.audit.events) == initial_count + 1
        svc.handle(71, {"op": "open", "url": "https://example.com", "query": "test"})
        assert len(svc.audit.events) == initial_count + 2

    def test_refusal_audit_has_error_code_as_result(self) -> None:
        """Refusals record the error code in result, not 'ok'."""
        svc = _make_service()
        svc.handle(71, {"op": "search"})
        evt = svc.audit.events[0]
        assert evt["result"] == "bad_request"
        assert evt["result"] != "ok"
