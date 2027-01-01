"""What Wayfinder says about a page before anyone asks: true, current and free of page contents."""

import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from control_center import build
from control_center.backends.errors import BackendError
from control_center.backends.protocols import Backends
from control_center.guide_pages import IN_PART, NOTHING, PAGES, UNKNOWN, guide_page
from control_center.wiring import build_mock_backends

API = "/api/v1"
NOWHERE = Path("/nonexistent")
WEB = Path(__file__).parents[2] / "src/control_center/web/src"


@pytest.fixture
def mock() -> Backends:
    """The sample world."""
    return build_mock_backends()[0]


@pytest.fixture
def installed() -> Backends:
    """The backends as on the Mac, with nothing behind the sockets."""
    return build_mock_backends(
        NOWHERE / "gate.sock", "standin", live=True, ops_socket=NOWHERE / "ops.sock"
    )[0]


def test_every_page_in_the_front_end_has_facts() -> None:
    """A page address in the front end's table is described here or in `build.AREAS`."""
    table = (WEB / "routes.tsx").read_text()
    paths = {re.sub(r"/[:*].*", "", p) for p in re.findall(r'route\(\s*"([^"]+)"', table)}
    described = set(PAGES) | {area.path for area in build.AREAS}
    assert len(paths) > 20
    assert {p for p in paths if p and p not in described} == {"/work/items"}  # under Work


def test_every_button_named_exists_in_the_front_end() -> None:
    """A renamed button can't leave a wrong instruction behind."""
    code = "\n".join(
        f.read_text()
        for f in WEB.rglob("*.tsx")
        if ".test." not in f.name and "preview" not in f.parts
    )
    buttons = {
        b for page in PAGES.values() for line in page.can for b in re.findall("“(.+?)”", line)
    }
    assert buttons
    assert {b for b in buttons if not re.search(rf'["`>\s]{re.escape(b)}\s*["`<\n]', code)} == set()


def test_a_page_under_another_gets_its_parents_facts(mock: Backends) -> None:
    """The most exact address wins, and the address itself is kept."""
    assert guide_page("/areas/home", None, mock).name == "Areas"
    assert guide_page("/idea-chats/IC-1", None, mock).name == "New work"
    assert guide_page("/areas/home", None, mock).page == "/areas/home"
    assert guide_page("/", None, mock).name == "Today"
    assert guide_page("/nowhere", None, mock).name == "This page"


def test_waiting_approvals_are_counted_and_not_described(mock: Backends) -> None:
    """The count matches the page; no card's title is in the facts."""
    waiting = [card for card in mock.gate.list_approvals() if card.state == "pending"]
    facts = guide_page("/approvals", None, mock)
    assert facts.waits is not None
    assert facts.waits.startswith(f"{len(waiting)} approval")
    assert not any(card.title in facts.model_dump_json() for card in waiting)


def test_a_page_without_a_count_says_so_with_none(mock: Backends) -> None:
    """No count is not the same as nothing waiting."""
    assert guide_page("/finance", None, mock).waits is None


def test_an_unreachable_source_is_unknown_and_not_nothing(mock: Backends) -> None:
    """A failed count must never read as "nothing waits"."""

    class Down:
        def list_approvals(self) -> None:
            raise BackendError("down")

        def overview(self) -> None:
            raise BackendError("down")

    broken = replace(mock, gate=Down())  # type: ignore[arg-type]
    assert guide_page("/approvals", None, broken).waits == UNKNOWN
    everything = replace(broken, requests=Down(), releases=Down())  # type: ignore[arg-type]
    assert guide_page("/", None, everything).waits == UNKNOWN


def test_one_failed_source_does_not_hide_the_others_on_today(mock: Backends) -> None:
    """Approvals still show when the request report is missing, with a line that says so."""

    class Down:
        def overview(self) -> None:
            raise BackendError("no report yet")

    waits = guide_page("/", None, replace(mock, requests=Down())).waits  # type: ignore[arg-type]
    approvals = guide_page("/approvals", None, mock).waits
    assert waits is not None
    assert approvals is not None
    assert waits.startswith(approvals)
    assert waits.endswith(IN_PART)


def _updates(mock: Backends, **changes: object) -> str | None:
    """What the Updates page says waits, with the watcher's report changed."""
    report = mock.releases.overview().model_copy(update=changes)
    releases = SimpleNamespace(overview=lambda: report)
    return guide_page("/updates", None, replace(mock, releases=releases)).waits  # type: ignore[arg-type]


def test_an_update_says_whether_brain_can_install_it(mock: Backends) -> None:
    """Brain refuses an update that needs the desk, so it is never "ready to install"."""
    at_desk, here = SimpleNamespace(needs_desk=True), SimpleNamespace(needs_desk=False)
    assert "at the desk" in str(_updates(mock, available=at_desk))
    assert _updates(mock, available=here) == "A new version is ready to install."


def test_a_failed_update_check_is_unknown(mock: Backends) -> None:
    """A watcher that failed or never ran can't say that nothing waits."""
    now = datetime.now(UTC)
    assert _updates(mock, available=None, check_error="offline", checked_at=now) == UNKNOWN
    assert _updates(mock, available=None, check_error=None, checked_at=None) == UNKNOWN
    assert _updates(mock, available=None, check_error=None, checked_at=now) == NOTHING


def test_an_unbuilt_page_offers_nothing_to_do(installed: Backends) -> None:
    """Planned work is not described as something the Owner can use today."""
    states = build.derive(installed)
    facts = guide_page("/media", states, installed)
    assert (facts.status, facts.can, facts.waits) == ("not_built", [], None)
    partly = guide_page("/maintenance", states, installed)
    assert partly.status == "partial"
    assert "stage MT1" in partly.missing


def test_questions_are_offered_only_when_a_model_answers(installed: Backends) -> None:
    """The stand-in has only the sample answers, so the panel shows facts alone."""
    states = build.derive(installed)
    assert states.refusal("GET", "/guide/page") is None
    assert guide_page("/services", states, installed).can_ask is False


def test_the_route_answers(client: TestClient) -> None:
    """The panel's request, as the front end sends it."""
    answer = client.get(f"{API}/guide/page", params={"path": "/updates"})
    assert answer.status_code == 200
    assert answer.json()["name"] == "Updates"
    assert client.get(f"{API}/guide/page", params={"path": "/" + "a" * 200}).status_code == 422
    assert NOTHING.endswith(".")
