"""The lookup daemon's decisions: what is sent, what is refused, and how often (task wl7).

Every value that looks private is made up, and nothing here reaches a network.
"""

import threading
from datetime import date
from typing import Any

import pytest

from aiplatform.web_lookup import search, service, weather
from aiplatform.web_lookup.search import SearchError
from aiplatform.web_lookup.service import MESSAGES, LookupService
from aiplatform.web_lookup.transport import FetchError

BRAIN = 71
PHONE_URL = "https://example.com/?phone=415-555-0123"
GEO = {
    "results": [
        {
            "name": "Springfield",
            "admin1": "Oregon",
            "country": "United States",
            "country_code": "US",
            "latitude": 44.05,
            "longitude": -123.02,
        }
    ]
}


class Web:
    """A fetch that records what would leave the Mac and answers from a list, then a default."""

    def __init__(self, *answers: Any) -> None:
        """Answers are returned in turn; an exception is raised. The last one repeats."""
        self.answers = list(answers)
        self.calls: list[tuple[str, str, Any, Any]] = []

    def __call__(self, host: str, path: str, *, body: Any = None, headers: Any = None) -> Any:
        """Record one request."""
        self.calls.append((host, path, body, headers))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


class Log:
    """An audit sink that keeps its events."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[dict[str, Any]] = []

    def emit(self, event: dict[str, Any]) -> bool:
        """Keep one event."""
        self.events.append(event)
        return True


def found(*urls: str) -> dict[str, Any]:
    """A search answer with these addresses."""
    return {"results": [{"url": u, "title": "Tides", "content": "High at noon."} for u in urls]}


def make(web: Web, **more: Any) -> LookupService:
    """A service that answers Brain only."""
    day = more.pop("today", lambda: date(2026, 12, 30))
    return LookupService(web, Log(), frozenset({BRAIN}), day, **more)


def find(words: Any = "tide times", when: Any = "any", near_home: Any = False) -> dict[str, Any]:
    """A search request."""
    return {"op": "search", "query": words, "when": when, "near_home": near_home}


def read(url: Any, words: Any = "") -> dict[str, Any]:
    """A request to open a page."""
    return {"op": "open", "url": url, "query": words}


def sky(place: Any = "Springfield", days: Any = 1) -> dict[str, Any]:
    """A forecast request."""
    return {"op": "weather", "place": place, "days": days}


def no(code: str, sent: str | None = None) -> dict[str, Any]:
    """The whole answer of a refusal; ``sent`` when the request had left the Mac."""
    answer = {"ok": False, "error": code, "message": MESSAGES[code]}
    return answer if sent is None else {**answer, "sent": sent}


def daily(days: int) -> dict[str, Any]:
    """A forecast answer of the shape the weather service documents."""
    names = [
        "temperature_2m_max",
        "temperature_2m_min",
        "precipitation_probability_max",
        "wind_speed_10m_max",
        "weather_code",
    ]
    return {
        "current": {
            "temperature_2m": 50.0,
            "apparent_temperature": 48.0,
            "weather_code": 1,
            "wind_speed_10m": 5.0,
        },
        "daily": {
            "time": [f"2026-12-{30 + n}" for n in range(days)],
            **{name: [1] * days for name in names},
        },
    }


def test_a_search_sends_the_words_and_nothing_else() -> None:
    """The answer, the request and the log line of a search that works."""
    web = Web(found("https://example.org/a"))
    desk = make(web, home_place="Springfield")
    assert desk.handle(BRAIN, find(when="week", near_home=True)) == {
        "ok": True,
        "sent": "tide times",
        "pages": [{"url": "https://example.org/a", "title": "Tides", "text": "High at noon."}],
    }
    body = search.request_body("tide times", "week")
    assert web.calls == [(search.HOST, search.PATH, body, search.HEADERS)]
    assert desk.audit.events == [{"event": "web.lookup", "op": "search", "result": "ok"}]


def test_an_open_sends_the_address_and_the_search_it_came_from() -> None:
    """The answer and the request of a page that opens."""
    web = Web({"results": [{"raw_content": "Read me"}]})
    desk = make(web)
    assert desk.handle(BRAIN, read("https://example.org/a", "tide times")) == {
        "ok": True,
        "page": {"url": "https://example.org/a", "title": "", "text": "Read me"},
    }
    body = search.open_body("https://example.org/a", "tide times")
    assert web.calls == [(search.HOST, search.OPEN_PATH, body, search.HEADERS)]


@pytest.mark.parametrize("place", ["Springfield", ""])
def test_a_forecast_asks_twice_and_works_with_search_off(place: str) -> None:
    """A named town, or the home town when none is named."""
    web = Web(GEO, daily(2))
    desk = make(web, home_place="Springfield", search_on=False)
    where = weather.parse_place(GEO)
    assert where is not None
    assert desk.handle(BRAIN, sky(place, 2)) == {
        "ok": True,
        "forecast": weather.parse_forecast(daily(2), where, 2),
    }
    assert [call[:2] for call in web.calls] == [
        (weather.GEOCODING_HOST, weather.place_path("Springfield")),
        (weather.FORECAST_HOST, weather.forecast_path(where, 2)),
    ]
    assert [call[2:] for call in web.calls] == [(None, None)] * 2


@pytest.mark.parametrize(
    "request_",
    [
        [],
        None,
        {"op": ["search"]},
        find("tide\ntimes"),
        find("tide  times"),
        find(" tide"),
        find("tide\u202etimes"),
        find("\ud800"),
        find({"a": 1}),
        find("水" * 121),
        read("https://example.org/a", "x" * 121),
        read("https://example.org/a", " "),
        read("https://example.org/a", None),
        read("https://user@example.org/"),
        sky("a\tb"),
    ],
)
def test_a_request_brain_would_not_write_is_refused(request_: Any) -> None:
    """Also words Brain would have tidied first: they show the request is not its own."""
    web = Web({})
    assert make(web, home_place="Springfield").handle(BRAIN, request_) == no("bad_request")
    assert web.calls == []


def test_a_long_query_in_another_script_is_sent() -> None:
    """The length limit counts characters, not the bytes or escapes they are written with."""
    web = Web(found())
    assert make(web).handle(BRAIN, find("𠮷" * 120))["sent"] == "𠮷" * 120


@pytest.mark.parametrize(
    "request_",
    [
        find("call 415-555-0123"),
        find("plumber near 12 Oak Street"),
        find("call 415%2D555%2D0123"),
        find("call 415%252D555%252D0123"),
        find("someone%40mailhost.net"),
        sky("415%2D555%2D0123"),
        read("https://example.org/a", "415%2D555%2D0123"),
        sky("415-555-0123"),
        read("https://example.org/a", "415-555-0123"),
        read(PHONE_URL),
        read("https://example.com/?phone=415%2D555%2D0123"),
        read("https://example.com/?phone=415%252D555%252D0123"),
        read("https://example.com/?mail=someone%40mailhost.net"),
        read("https://example.com/?q=12+Oak+Street"),
    ],
)
def test_private_words_stay_on_the_mac(request_: dict[str, Any]) -> None:
    """Nothing is sent, nothing is counted, and neither the answer nor the log repeats them."""
    web = Web(found())
    desk = make(web)
    assert desk.handle(BRAIN, request_) == no("private")
    assert web.calls == []
    assert desk._counted is None
    assert desk.audit.events == [{"event": "web.lookup", "op": request_["op"], "result": "private"}]


def test_an_address_coded_too_often_is_private_unread() -> None:
    """Nobody writes six layers of percent codes to say something harmless."""
    web = Web(found())
    url = "https://example.com/?q=a%" + "25" * 6 + "20b"
    assert make(web).handle(BRAIN, read(url)) == no("private")
    assert web.calls == []


def test_a_private_home_town_does_not_go_into_a_search() -> None:
    """The words that are scanned are the ones really sent."""
    web = Web(found())
    desk = make(web, home_place="12 Oak Street", town_in_searches=True)
    assert desk.handle(BRAIN, find("plumber", near_home=True)) == no("private")
    assert desk.handle(BRAIN, sky("")) == no("private")
    assert web.calls == []


def test_an_address_a_search_returned_may_be_opened_until_500_newer_ones() -> None:
    """One that is returned again counts as new."""
    web = Web(found(PHONE_URL))
    desk = make(web)
    page = {"results": [{"raw_content": "Read me"}]}

    def opens() -> bool:
        web.answers = [page]
        return bool(desk.handle(BRAIN, read(PHONE_URL))["ok"])

    def add(first: int, count: int, *more: str) -> None:
        for at in range(first, first + count, 5):
            web.answers = [found(*(f"https://example.org/{n}" for n in range(at, at + 5)))]
            assert desk.handle(BRAIN, find())["ok"]
        if more:
            web.answers = [found(*more)]
            assert desk.handle(BRAIN, find())["ok"]

    assert not opens()
    add(0, 0, PHONE_URL)
    assert opens()
    add(0, 245, PHONE_URL)
    add(245, 245)
    assert opens()
    desk.today = lambda: date(2026, 12, 31)
    add(490, 250)
    assert opens()
    add(740, 5)
    assert not opens()


@pytest.mark.parametrize(
    ("op", "limit", "request_", "answer"),
    [
        ("search", 100, find(), found()),
        ("open", 150, read("https://example.org/a"), {"results": [{"raw_content": "x"}]}),
        ("weather", 200, sky(), {"results": []}),
    ],
)
def test_each_op_has_its_own_daily_limit(
    op: str, limit: int, request_: dict[str, Any], answer: dict[str, Any]
) -> None:
    """A failed request counts, the others go on, and the next day starts again."""
    day = [date(2026, 12, 30)]
    web = Web(FetchError("down", 500), answer)
    desk = make(web, today=lambda: day[0])
    codes = [desk.handle(BRAIN, request_).get("error") for _ in range(limit + 1)]
    assert codes[0] == "unreachable"
    assert "limit" not in codes[:limit]
    assert codes[limit] == "limit"
    assert len(web.calls) == limit
    for other in (find(), read("https://example.org/a"), sky()):
        if other["op"] != op:
            assert desk.handle(BRAIN, other).get("error") != "limit"
    day[0] = date(2026, 12, 31)
    assert desk.handle(BRAIN, request_).get("error") != "limit"


def test_the_limit_holds_when_many_ask_at_once() -> None:
    """Two threads can't both take the last request of the day."""
    web = Web(found())
    desk = make(web)
    gate = threading.Barrier(8)

    def ask() -> None:
        gate.wait()
        for _ in range(20):
            desk.handle(BRAIN, find())

    threads = [threading.Thread(target=ask) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(web.calls) == 100


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (FetchError("secret", 429), "busy"),
        (FetchError("secret", 432), "busy"),
        (FetchError("secret", 433), "busy"),
        (FetchError("secret", 500), "unreachable"),
        (FetchError("secret"), "unreachable"),
        (SearchError("secret"), "unreachable"),
        ([], "unreachable"),
    ],
)
def test_a_failure_gives_its_code_and_what_was_sent(answer: Any, code: str) -> None:
    """The three "too many" answers are busy; everything else is unreachable."""
    requests = [(find(), "tide times"), (read("https://example.org/a"), ""), (sky(), "Springfield")]
    for request_, sent in requests:
        desk = make(Web(answer))
        assert desk.handle(BRAIN, request_) == no(code, sent)
        assert desk.audit.events == [{"event": "web.lookup", "op": request_["op"], "result": code}]


def test_what_was_not_found_has_its_own_code() -> None:
    """A page without text, a town nobody knows, and no town at all."""
    none = Web({"results": []})
    assert make(none).handle(BRAIN, read("https://example.org/a")) == no("unopened", "")
    assert make(none).handle(BRAIN, sky("Nowhere")) == no("unknown_place", "Nowhere")
    assert make(none, home_place="Oldtown").handle(BRAIN, sky("")) == no("unknown_place", "Oldtown")
    assert make(Web({})).handle(BRAIN, sky("")) == no("no_place")


def test_an_unexpected_error_is_logged_once_and_not_hidden() -> None:
    """A bug must show, and the log still says that a lookup was tried."""
    desk = make(Web(ZeroDivisionError()))
    with pytest.raises(ZeroDivisionError):
        desk.handle(BRAIN, find())
    assert desk.audit.events == [{"event": "web.lookup", "op": "search", "result": "unreachable"}]


def test_a_home_town_that_is_not_one_plain_line_switches_search_off(tmp_path: Any) -> None:
    """A line break or an invisible character in the file is a broken file."""
    path = tmp_path / "web.json"
    path.write_text('{"version": 1, "home_place": "Spring\\nfield", "search": true}')
    assert service.load_config(path) == ("", False, False)
    path.write_text('{"version": 1, "home_place": " Springfield ", "search": true}')
    assert service.load_config(path) == ("Springfield", True, False)
