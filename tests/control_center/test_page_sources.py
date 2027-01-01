"""Page states follow the wiring (decision 250): the source map, the resolver and the guards."""

import ast
import dataclasses
import inspect
import textwrap
from collections.abc import Iterator
from dataclasses import fields, replace
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from aiplatform.inference.router import Router
from control_center import build
from control_center.app import create_app
from control_center.backends.engine.guide import EngineGuide
from control_center.backends.live_ideas import live_ideas
from control_center.backends.protocols import Backends
from control_center.backends.vault_client import AivaultVault
from control_center.page_sources import (
    MASKED_ON_LIVE,
    MOCK_PACKAGE,
    SAMPLE_IN_REAL,
    WORLD_BACKED,
    route_sources,
)
from control_center.wiring import build_mock_backends
from tests.control_center.conftest import make_config
from tests.control_center.test_live_data import _get_paths

NOWHERE = Path("/nonexistent")

EXPECTED = {
    "/": "partial",
    "/approvals": "built",
    "/decisions": "built",
    "/personas": "built",
    "/decision-log": "not_built",
    "/live": "not_built",
    "/work": "partial",
    "/idea-chats": "built",
    "/chat": "built",
    "/personal": "partial",
    "/areas": "built",
    "/capture": "built",
    "/vault-recent": "not_built",
    "/capture/file": "not_built",
    "/capture/jobs": "not_built",
    "/finance": "built",
    "/contacts": "not_built",
    "/directory": "not_built",
    "/system": "built",
    "/models": "not_built",
    "/model-finder": "not_built",
    "/media": "not_built",
    "/spend": "not_built",
    "/services": "built",
    "/connections": "not_built",
    "/schedule": "built",
    "/backups": "built",
    "/maintenance": "partial",
    "/security": "built",
    "/docs": "not_built",
    "/library": "not_built",
    "/setup": "not_built",
    "/settings": "built",
    "/updates": "built",
    "/agents": "built",
    "/voice": "not_built",
    "/voice-calls": "not_built",
    "/search": "partial",
    "/trash": "not_built",
    "/offline": "not_built",
    "/memory": "built",
}
"""What the installed Brain shows on the mini's composition (gate, ops daemon, engine). A PR that
wires a page changes this table, so the flip shows in review; Brain flips the page by itself."""


@pytest.fixture
def installed() -> Backends:
    """The backends the mini runs: real gate, ops daemon and engine (sockets not dialled).

    The stand-in engine has no planner, so the idea chat of the "local" engine is put in here;
    `test_live_ideas.py` checks that the wiring gives that engine the same class.
    """
    backends, _ = build_mock_backends(
        NOWHERE / "gate.sock", "standin", live=True, ops_socket=NOWHERE / "ops.sock"
    )
    chat = live_ideas(cast(Router, None), AivaultVault(NOWHERE), NOWHERE, lambda _id, _text: "")
    return replace(backends, ideas=chat)


def test_the_mini_shows_the_expected_page_states(installed: Backends) -> None:
    """Every page's derived state on the mini's composition, pinned for review."""
    states = build.derive(installed)
    assert {path: status for path, (status, _) in states.statuses.items()} == EXPECTED


def test_a_partly_built_page_names_what_is_not_built(installed: Backends) -> None:
    """The note lists the planned sample sources and the work with no route yet."""
    status, note = build.derive(installed).statuses["/maintenance"]
    assert status == "partial"
    assert "stage MT1" in note
    _, today = build.derive(installed).statuses["/"]
    assert "Not built yet:" in today
    assert "the alerts" not in today  # real sources are not named


def test_gaps_no_phase_builds_stay_held_but_do_not_flag_the_page(installed: Backends) -> None:
    """A no_phase source keeps its route refused, with a reason that says no phase builds it."""
    states = build.derive(installed)
    assert states.statuses["/approvals"][0] == "built"
    reason = states.refusal("POST", "/approvals/a1/allow-recipient")
    assert reason == "This part of Approvals is not built, and no phase of the plan builds it yet."
    assert states.refusal("GET", "/approvals") is None
    planned = states.refusal("POST", "/maintenance/fixes/f1/revert")
    assert planned is not None and "stage MT1" in planned
    assert states.refusal("GET", "/voice") == (
        "Approval by phone is not built yet. Arrives with stage V1, voice with Atlas (spec v2 14)."
    )


def test_no_phase_names_only_real_sources() -> None:
    """Every no_phase entry is a source one of the page's routes calls, so typos can't hide."""
    sources = route_sources()
    for area in build.AREAS:
        mine = {
            s
            for key, srcs in sources.items()
            if build.area_for(key.split(" ", 1)[1]) is area
            for s in srcs
        }
        assert set(area.no_phase) <= mine, (area.path, set(area.no_phase) - mine)


def test_private_pages_never_open_until_cleared(
    installed: Backends, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even with every source real, an uncleared private page stays not built."""
    monkeypatch.setattr(build, "is_real", lambda _backends, _source: True)
    states = build.derive(installed)
    for area in build.AREAS:
        if area.private and not area.cleared:
            assert states.statuses[area.path][0] == "not_built", area.path
    assert states.statuses["/finance"][0] == "built"  # cleared by decision 252
    assert states.statuses["/updates"][0] == "built"


def test_every_api_route_belongs_to_a_page_or_is_shell() -> None:
    """A route outside every page would never be held; only shell routes may be."""
    shell = (*build.SHELL_ROUTES, "/metrics")
    for key in route_sources():
        path = key.split(" ", 1)[1]
        if build.area_for(path) is None:
            assert path.startswith(shell), key


class _Recorder:
    """Records every backend method a route reaches."""

    def __init__(self, name: str, inner: object, calls: set[str]) -> None:
        self._name, self._inner, self._calls = name, inner, calls

    def __getattr__(self, attr: str) -> Any:
        value = getattr(self._inner, attr)
        if callable(value):
            self._calls.add(f"{self._name}.{attr}")
        return value


@pytest.fixture
def recorded() -> Iterator[tuple[TestClient, set[str]]]:
    """Brain on the mock world with every backend call recorded."""
    app = create_app(make_config())
    calls: set[str] = set()
    backends = app.state.backends
    app.state.backends = replace(
        backends,
        **{
            f.name: _Recorder(f.name, getattr(backends, f.name), calls)
            for f in fields(backends)
            if f.name != "bus"
        },
    )
    with TestClient(app) as client:
        yield client, calls


def test_the_source_map_covers_what_routes_really_call(
    recorded: tuple[TestClient, set[str]],
) -> None:
    """Every backend call a GET makes at run time is in its route's AST sources."""
    client, calls = recorded
    sources = route_sources()
    for path in _get_paths(client):
        calls.clear()
        client.get(f"/api/v1{path}")
        assert calls <= set(sources.get(f"GET {path}", [])), (path, calls)


def _chain(backend: object) -> Iterator[object]:
    while backend is not None:
        yield backend
        backend = getattr(backend, "_inner", None)


def _fixture_names(module_source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(module_source)):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(
            f"{MOCK_PACKAGE}.fixtures"
        ):
            names |= {alias.asname or alias.name for alias in node.names}
    return names


def _reaches_mock_code(fn: ast.FunctionDef, fixture_names: set[str]) -> bool:
    """Whether `fn` calls a mock method through super() or _inner, or reads the fixtures."""
    for node in ast.walk(fn):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Call)
            and isinstance(node.func.value.func, ast.Name)
            and node.func.value.func.id == "super"
        ):
            return True
        if isinstance(node, ast.Attribute) and (
            isinstance(node.value, ast.Attribute) and node.value.attr == "_inner"
        ):
            return True
        if isinstance(node, ast.Name) and node.id in fixture_names:
            return True
    return False


def _real_classes(installed: Backends) -> Iterator[tuple[str, type]]:
    """Every (backend attr, class) outside the mock package that the mini's backends run."""
    for attr in (f.name for f in fields(installed) if f.name != "bus"):
        for backend in _chain(getattr(installed, attr)):
            yield from (
                (attr, cls)
                for cls in type(backend).__mro__
                if not cls.__module__.startswith(MOCK_PACKAGE) and cls is not object
            )


def _flagged_methods(attr: str, cls: type) -> Iterator[str]:
    """`attr.method` for each method of `cls` that reaches mock code."""
    module = inspect.getmodule(cls)
    names = _fixture_names(inspect.getsource(module)) if module else set()
    body = ast.parse(textwrap.dedent(inspect.getsource(cls))).body[0]
    assert isinstance(body, ast.ClassDef)
    for fn in body.body:
        if isinstance(fn, ast.FunctionDef) and _reaches_mock_code(fn, names):
            yield f"{attr}.{fn.name}"


def test_real_classes_that_reach_mock_code_are_listed(installed: Backends) -> None:
    """A real method that reaches mock code must say whether it blanks it on live data."""
    used = {s for sources in route_sources().values() for s in sources}
    flagged = {
        key
        for attr, cls in _real_classes(installed)
        for key in _flagged_methods(attr, cls)
        if key in used
    }
    listed = set(SAMPLE_IN_REAL) | set(MASKED_ON_LIVE)
    assert flagged <= listed, sorted(flagged - listed)
    assert listed <= flagged, f"stale entries: {sorted(listed - flagged)}"


def test_world_backed_sources_start_empty(installed: Backends) -> None:
    """A mock method counted as real holds nothing a fixture made on a fresh live world."""
    used = {s for sources in route_sources().values() for s in sources}
    assert set(WORLD_BACKED) <= used
    security = installed.status.security()
    for key in ("tiles", "flags", "denied", "allowlist", "devices", "passkeys"):
        assert getattr(security, key) == [], key


def test_held_routes_answer_not_built_and_open_ones_pass() -> None:
    """On live data with the engine: held reads and writes refuse, open ones answer."""
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        engine="standin",
        data="live",
    )
    owner = {"Tailscale-User-Login": "owner@example.com"}
    with TestClient(create_app(config), headers=owner) as live:
        live.headers["X-CSRF-Token"] = live.get("/api/v1/session").json()["csrf_token"]
        assert live.get("/api/v1/work").status_code == 200
        held = live.get("/api/v1/work-items/WI-1")
        assert held.status_code == 404 and held.json()["error"] == "not_built"
        idea = live.post("/api/v1/ideas", json={})
        assert idea.status_code == 404 and idea.json()["error"] == "not_built"
        assert live.get("/api/v1/approvals").json()["error"] == "not_built"
        assert live.get("/api/v1/finance/self").json()["error"] == "not_built"
        assert live.get("/api/v1/metrics").json()["error"] == "not_built"  # sample trends
        assert live.get("/api/v1/platform").status_code == 200  # the shell is never held


def test_installed_search_is_built(installed: Backends) -> None:
    """The installed composition has /search built and /guide/ask reachable."""
    fake_library = object()

    def fake_ask(msgs: list[dict[str, str]]) -> str:
        return "ok"

    guide_engine = EngineGuide(installed.engine, fake_library, fake_ask)
    guide_backends = replace(installed, engine=guide_engine)
    states = build.derive(guide_backends)
    assert states.statuses["/search"][0] == "built"
    assert states.refusal("POST", "/guide/ask") is None
