"""Tests for LookupService denial paths: identity checks, bad requests, and refusals."""

from datetime import date

import pytest

from aiplatform.web_lookup.service import MESSAGES, LookupService


class FakeAudit:
    """Records every audit event emitted and always returns True."""

    def __init__(self):
        """Initialize an empty event list."""
        self.events: list[dict] = []

    def emit(self, event: dict) -> bool:
        """Record one event and return True."""
        self.events.append(event)
        return True


class FakeFetch:
    """A fetch that raises if called, ensuring no external calls are made."""

    def __call__(self, host: str, path: str, *, body=None, headers=None):
        """Raise to prevent external calls."""
        raise RuntimeError("FakeFetch must not be called")


def _make_service(
    uid=71,
    callers=frozenset({71}),
    search_on=True,
    home_place="",
    town_in_searches=False,
    today=None,
):
    """Build a LookupService with injected fake fetch and audit."""
    if today is None:

        def today():
            return date(2025, 1, 1)

    audit = FakeAudit()
    service = LookupService(
        fetch=FakeFetch(),
        audit=audit,
        callers=callers,
        today=today,
        home_place=home_place,
        search_on=search_on,
        town_in_searches=town_in_searches,
    )
    return service, audit


def _forbidden_result():
    return {"ok": False, "error": "forbidden", "message": MESSAGES["forbidden"]}


def _bad_request_result():
    return {"ok": False, "error": "bad_request", "message": MESSAGES["bad_request"]}


def _off_result():
    return {"ok": False, "error": "off", "message": MESSAGES["off"]}


def _no_place_result():
    return {"ok": False, "error": "no_place", "message": MESSAGES["no_place"]}


class TestCallerIdentity:
    """Unauthorized uid 72 on valid, invalid and unknown operations always forbidden."""

    def test_valid_search_uid_72_forbidden(self):
        """Uid 72 requesting a valid search is forbidden."""
        service, audit = _make_service(uid=72)
        result = service.handle(
            72, {"op": "search", "query": "hello", "when": "any", "near_home": False}
        )
        assert result == _forbidden_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "search", "result": "forbidden"}

    def test_valid_open_uid_72_forbidden(self):
        """Uid 72 requesting a valid open is forbidden."""
        service, audit = _make_service(uid=72)
        result = service.handle(72, {"op": "open", "url": "https://example.org/", "query": ""})
        assert result == _forbidden_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "open", "result": "forbidden"}

    def test_valid_weather_uid_72_forbidden(self):
        """Uid 72 requesting valid weather is forbidden."""
        service, audit = _make_service(uid=72)
        result = service.handle(72, {"op": "weather", "place": "Paris", "days": 3})
        assert result == _forbidden_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "weather", "result": "forbidden"}

    def test_unknown_op_uid_72_forbidden(self):
        """Uid 72 with an unknown op is forbidden before bad_request check."""
        service, audit = _make_service(uid=72)
        result = service.handle(72, {"op": "unknown"})
        assert result == _forbidden_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "other", "result": "forbidden"}


class TestBadRequestUnknownOp:
    """Unknown, missing or list op gives bad_request."""

    def test_unknown_op(self):
        """An unknown operation string is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, {"op": "unknown"})
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "other", "result": "bad_request"}

    def test_missing_op(self):
        """A request without an op key is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, {"query": "hello"})
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "other", "result": "bad_request"}

    def test_list_op(self):
        """An op that is a list is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, {"op": ["search"]})
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "other", "result": "bad_request"}


class TestBadRequestExtraKey:
    """Extra key in request gives bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": "hello", "when": "any", "near_home": False, "extra": 1},
            {"op": "open", "url": "https://example.org/", "query": "", "extra": 1},
            {"op": "weather", "place": "Paris", "days": 3, "extra": 1},
        ],
    )
    def test_extra_key(self, req):
        """An extra key makes the request bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestMissingKey:
    """Missing required key gives bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": "hello", "when": "any"},
            {"op": "search", "query": "hello", "near_home": False},
            {"op": "search", "when": "any", "near_home": False},
            {"op": "open", "url": "https://example.org/"},
            {"op": "open", "query": ""},
            {"op": "weather", "place": "Paris"},
            {"op": "weather", "days": 3},
        ],
    )
    def test_missing_key(self, req):
        """A missing required key makes the request bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestQueryNumber:
    """Query that is a number is bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": 123, "when": "any", "near_home": False},
            {"op": "search", "query": 3.14, "when": "any", "near_home": False},
        ],
    )
    def test_query_number(self, req):
        """A numeric query is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestQueryBlank:
    """Query that is blank is bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": "", "when": "any", "near_home": False},
            {"op": "search", "query": "   ", "when": "any", "near_home": False},
        ],
    )
    def test_query_blank(self, req):
        """A blank query is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestQueryLength121:
    """Query of length 121 is bad_request (MAX_QUERY is 120)."""

    def test_query_length_121(self):
        """A query of 121 characters is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(
            71, {"op": "search", "query": "a" * 121, "when": "any", "near_home": False}
        )
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestQueryContainsProtocol:
    """Query containing :// is bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": "https://example.org", "when": "any", "near_home": False},
            {"op": "search", "query": "http://example.org", "when": "any", "near_home": False},
        ],
    )
    def test_query_contains_protocol(self, req):
        """A query containing :// is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestQueryContainsAt:
    """Query containing @ is bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": "a@b", "when": "any", "near_home": False},
        ],
    )
    def test_query_contains_at(self, req):
        """A query containing @ is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestQueryNewline:
    """Query containing a newline is bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": "hello\nworld", "when": "any", "near_home": False},
        ],
    )
    def test_query_newline(self, req):
        """A query containing a newline is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestWhenHour:
    """when='hour' is bad_request (not in WHEN)."""

    def test_when_hour(self):
        """when='hour' is not a valid value."""
        service, audit = _make_service(uid=71)
        result = service.handle(
            71, {"op": "search", "query": "hello", "when": "hour", "near_home": False}
        )
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestNearHomeNotBool:
    """near_home=1 is bad_request (not a bool)."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "search", "query": "hello", "when": "any", "near_home": 1},
            {"op": "search", "query": "hello", "when": "any", "near_home": 0},
        ],
    )
    def test_near_home_not_bool(self, req):
        """near_home must be a bool."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestDaysInvalid:
    """days=0, days=8, days=True, days=1.0 are all bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "weather", "place": "Paris", "days": 0},
            {"op": "weather", "place": "Paris", "days": 8},
            {"op": "weather", "place": "Paris", "days": True},
            {"op": "weather", "place": "Paris", "days": 1.0},
        ],
    )
    def test_days_invalid(self, req):
        """Invalid days values are bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestPlaceTooLong:
    """Place over 60 characters is bad_request."""

    def test_place_over_60(self):
        """A place longer than 60 characters is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, {"op": "weather", "place": "a" * 61, "days": 3})
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestPlaceNumber:
    """Place that is a number is bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "weather", "place": 123, "days": 3},
            {"op": "weather", "place": 3.14, "days": 3},
        ],
    )
    def test_place_number(self, req):
        """A numeric place is bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestBadRequestOpenBadUrl:
    """open with http://example.org/, https://localhost/ or number as URL is bad_request."""

    @pytest.mark.parametrize(
        "req",
        [
            {"op": "open", "url": "http://example.org/", "query": ""},
            {"op": "open", "url": "https://localhost/", "query": ""},
            {"op": "open", "url": 123, "query": ""},
        ],
    )
    def test_open_bad_url(self, req):
        """Bad URLs in open requests are bad_request."""
        service, audit = _make_service(uid=71)
        result = service.handle(71, req)
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"


class TestSearchOnFalse:
    """Valid search and open when search_on=False are off before unknown URL."""

    def test_search_off(self):
        """A valid search with search_on=False returns off."""
        service, audit = _make_service(uid=71, search_on=False)
        result = service.handle(
            71, {"op": "search", "query": "hello", "when": "any", "near_home": False}
        )
        assert result == _off_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "search", "result": "off"}

    def test_open_off(self):
        """A valid open with search_on=False returns off."""
        service, audit = _make_service(uid=71, search_on=False)
        result = service.handle(71, {"op": "open", "url": "https://example.org/", "query": ""})
        assert result == _off_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "open", "result": "off"}


class TestNoPlace:
    """Blank place without a configured town gives no_place."""

    def test_no_place_blank(self):
        """Weather with blank place and no home_place gives no_place."""
        service, audit = _make_service(uid=71, home_place="")
        result = service.handle(71, {"op": "weather", "place": "", "days": 3})
        assert result == _no_place_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "weather", "result": "no_place"}

    def test_no_place_spaces(self):
        """Weather with spaces-only place and no home_place gives no_place."""
        service, audit = _make_service(uid=71, home_place="")
        result = service.handle(71, {"op": "weather", "place": "   ", "days": 3})
        assert result == _no_place_result()
        assert len(audit.events) == 1
        assert audit.events[0] == {"event": "web.lookup", "op": "weather", "result": "no_place"}


class TestMalformedBeforeOff:
    """Malformed request still fails before off check."""

    def test_bad_request_before_off(self):
        """A bad request returns bad_request even when search is off."""
        service, audit = _make_service(uid=71, search_on=False)
        result = service.handle(
            71, {"op": "search", "query": "", "when": "any", "near_home": False}
        )
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"

    def test_bad_request_before_off_open(self):
        """A bad open request returns bad_request even when search is off."""
        service, audit = _make_service(uid=71, search_on=False)
        result = service.handle(71, {"op": "open", "url": "https://localhost/", "query": ""})
        assert result == _bad_request_result()
        assert len(audit.events) == 1
        assert audit.events[0]["result"] == "bad_request"
