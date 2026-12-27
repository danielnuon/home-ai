"""Tests for LookupService.handle consent and search consent (wl7)."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from aiplatform.web_lookup.search import HEADERS, HOST, OPEN_PATH, PATH
from aiplatform.web_lookup.service import MESSAGES, LookupService


def _make_today() -> date:
    """Return a fixed today for tests."""
    return date(2026, 1, 15)


@dataclass
class FakeAudit:
    """Records every audit event and always returns True."""

    events: list[dict[str, Any]]

    def emit(self, event: dict[str, Any]) -> bool:
        """Record one event; True when it was recorded."""
        self.events.append(event)
        return True


@dataclass
class FakeFetch:
    """Records every fetch call and returns fake search results."""

    calls: list[dict[str, Any]]
    result: dict[str, Any] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        """Initialize the fake result."""
        if self.result is None:
            self.result = {
                "results": [
                    {
                        "url": "https://example.org/parks",
                        "title": "Parks",
                        "content": "Tall trees",
                    }
                ]
            }

    def __call__(
        self,
        host: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Return the fake search results, recording the call."""
        self.calls.append({"host": host, "path": path, "body": body, "headers": headers})
        return self.result


def _build_service(
    *,
    home_place: str = "",
    town_in_searches: bool = False,
    search_on: bool = True,
) -> LookupService:
    """Build a LookupService with injected fakes."""
    audit = FakeAudit(events=[])
    fetch = FakeFetch(calls=[])
    return LookupService(
        fetch=fetch,
        audit=audit,
        callers=frozenset({71}),
        today=_make_today,
        home_place=home_place,
        town_in_searches=town_in_searches,
        search_on=search_on,
    )


def _make_search_request(
    *,
    query: str = "parks",
    when: str = "week",
    near_home: bool = True,
    town: str = "",
) -> dict[str, Any]:
    """Build a search request dict."""
    req: dict[str, Any] = {"op": "search", "query": query, "when": when, "near_home": near_home}
    if town:
        req["town"] = town
    return req


def _make_open_request(url: str = "https://example.org/parks") -> dict[str, Any]:
    """Build an open request dict."""
    return {"op": "open", "url": url, "query": "parks"}


def _make_weather_request(place: str = "Testville", days: int = 2) -> dict[str, Any]:
    """Build a weather request dict."""
    return {"op": "weather", "place": place, "days": days}


class TestSearchConsentCombinations:
    """Verify town is sent only with both permissions."""

    def test_near_home_and_town_in_searches_sends_town(self) -> None:
        """Both permissions and home_place means town goes into the query."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        request = _make_search_request(near_home=True)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert result["sent"] == "parks near Testville"
        assert len(svc.fetch.calls) == 1
        call = svc.fetch.calls[0]
        assert call["host"] == HOST
        assert call["path"] == PATH
        assert call["headers"] == HEADERS
        assert call["body"]["query"] == "parks near Testville"
        assert call["body"]["max_results"] == 5
        assert call["body"]["search_depth"] == "basic"
        assert call["body"]["time_range"] == "week"
        assert len(svc.audit.events) == 1
        evt = svc.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "ok"}
        assert "query" not in evt
        assert "town" not in evt

    def test_near_home_without_town_in_searches_omits_town(self) -> None:
        """near_home is True but town_in_searches is False, so no town."""
        svc = _build_service(home_place="Testville", town_in_searches=False)
        request = _make_search_request(near_home=True)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert result["sent"] == "parks"
        assert len(svc.fetch.calls) == 1
        call = svc.fetch.calls[0]
        assert call["body"]["query"] == "parks"

    def test_town_in_searches_without_near_home_omits_town(self) -> None:
        """near_home is False, so town is not appended regardless of flag."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        request = _make_search_request(near_home=False)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert result["sent"] == "parks"
        assert len(svc.fetch.calls) == 1
        call = svc.fetch.calls[0]
        assert call["body"]["query"] == "parks"

    def test_neither_permission_omits_town(self) -> None:
        """Both permissions off: no town appended."""
        svc = _build_service(home_place="Testville", town_in_searches=False)
        request = _make_search_request(near_home=False)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert result["sent"] == "parks"

    def test_empty_home_place_omits_town(self) -> None:
        """No home_place means no town even with both permissions."""
        svc = _build_service(home_place="", town_in_searches=True)
        request = _make_search_request(near_home=True)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert result["sent"] == "parks"
        assert len(svc.fetch.calls) == 1
        call = svc.fetch.calls[0]
        assert call["body"]["query"] == "parks"

    def test_empty_town_with_near_home_ok(self) -> None:
        """Empty town with near_home=True is fine when home_place is set."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        request = _make_search_request(near_home=True, town="")
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert result["sent"] == "parks near Testville"

    def test_no_home_place_and_near_home_gives_no_place_error(self) -> None:
        """near_home with no home_place and no town is refused."""
        svc = _build_service(home_place="", town_in_searches=False)
        request = _make_search_request(near_home=True)
        result = svc.handle(71, request)
        assert result == {"ok": False, "error": "no_place", "message": MESSAGES["no_place"]}
        assert len(svc.fetch.calls) == 0
        assert len(svc.audit.events) == 1
        evt = svc.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "no_place"}

    def test_audit_event_has_no_query_or_town_or_url(self) -> None:
        """Audit events never contain query, town or URL data."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        request = _make_search_request(near_home=True)
        svc.handle(71, request)
        evt = svc.audit.events[0]
        for key in ("query", "town", "url", "sent", "pages"):
            assert key not in evt


class TestSearchFetchVerification:
    """Verify the exact fetch call made by a successful search."""

    def test_fetch_body_computed_after_handle(self) -> None:
        """The body matches what request_body would produce for the sent query."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        request = _make_search_request(near_home=True)
        result = svc.handle(71, request)
        assert result["ok"] is True
        sent = result["sent"]
        assert len(svc.fetch.calls) == 1
        call = svc.fetch.calls[0]
        # The body should match what request_body(sent, 'week') would produce
        expected_body = {
            "query": sent,
            "max_results": 5,
            "search_depth": "basic",
            "time_range": "week",
        }
        assert call["body"] == expected_body

    def test_pages_returned_from_fake_results(self) -> None:
        """Pages list comes from parse_results of the fake."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        request = _make_search_request(near_home=True)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert len(result["pages"]) == 1
        page = result["pages"][0]
        assert page["url"] == "https://example.org/parks"
        assert page["title"] == "Parks"
        assert page["text"] == "Tall trees"


class TestQueryLengthLimits:
    """Test query length boundaries."""

    def test_120_char_query_is_valid(self) -> None:
        """A 120-character raw query passes validation."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        query_str = "x" * 120
        request = _make_search_request(query=query_str, near_home=True)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert len(svc.fetch.calls) == 1

    def test_120_char_query_with_town_suffix_exceeds_120(self) -> None:
        """The authorized town suffix may push the sent query past 120."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        query_str = "x" * 120
        request = _make_search_request(query=query_str, near_home=True)
        result = svc.handle(71, request)
        assert result["ok"] is True
        assert len(result["sent"]) > 120

    def test_121_char_query_is_rejected(self) -> None:
        """A 121-character raw query is refused with zero fetch calls."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        query_str = "x" * 121
        request = _make_search_request(query=query_str, near_home=True)
        result = svc.handle(71, request)
        assert result == {
            "ok": False,
            "error": "bad_request",
            "message": MESSAGES["bad_request"],
        }
        assert len(svc.fetch.calls) == 0
        assert len(svc.audit.events) == 1
        evt = svc.audit.events[0]
        assert evt == {"event": "web.lookup", "op": "search", "result": "bad_request"}


class TestRefusals:
    """Test refusal responses."""

    def test_forbidden_uid(self) -> None:
        """A uid not in callers is refused."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        result = svc.handle(99, _make_search_request())
        assert result == {
            "ok": False,
            "error": "forbidden",
            "message": MESSAGES["forbidden"],
        }
        assert len(svc.fetch.calls) == 0

    def test_search_off(self) -> None:
        """Search with search_on=False is refused."""
        svc = _build_service(home_place="Testville", town_in_searches=True, search_on=False)
        result = svc.handle(71, _make_search_request())
        assert result == {
            "ok": False,
            "error": "off",
            "message": MESSAGES["off"],
        }
        assert len(svc.fetch.calls) == 0

    def test_open_refusal(self) -> None:
        """An open request that fails returns unopened."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        result = svc.handle(71, _make_open_request())
        assert result == {
            "ok": False,
            "error": "unopened",
            "message": MESSAGES["unopened"],
        }

    def test_weather_refusal(self) -> None:
        """A weather request that fails returns unreachable."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        result = svc.handle(71, _make_weather_request())
        assert result == {
            "ok": False,
            "error": "unreachable",
            "message": MESSAGES["unreachable"],
        }


class TestOtherOps:
    """Test audit events for different ops."""

    def test_audit_op_is_search(self) -> None:
        """Audit event op is 'search' for a search request."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        svc.handle(71, _make_search_request(near_home=True))
        assert svc.audit.events[0]["op"] == "search"

    def test_audit_op_is_open(self) -> None:
        """Audit event op is 'open' for an open request."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        svc.handle(71, _make_open_request())
        assert svc.audit.events[0]["op"] == "open"

    def test_audit_op_is_weather(self) -> None:
        """Audit event op is 'weather' for a weather request."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        svc.handle(71, _make_weather_request())
        assert svc.audit.events[0]["op"] == "weather"


class TestFetchPathAndHeaders:
    """Verify exact fetch parameters."""

    def test_search_uses_correct_host_path_and_headers(self) -> None:
        """Search fetch uses HOST, PATH and HEADERS."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        svc.handle(71, _make_search_request(near_home=True))
        call = svc.fetch.calls[0]
        assert call["host"] == HOST
        assert call["path"] == PATH
        assert call["headers"] == HEADERS

    def test_open_uses_open_path(self) -> None:
        """Open fetch uses OPEN_PATH."""
        svc = _build_service(home_place="Testville", town_in_searches=True)
        svc.handle(71, _make_open_request())
        call = svc.fetch.calls[0]
        assert call["path"] == OPEN_PATH
