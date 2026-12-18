"""What the installed Brain has built, page by page (decision 222), worked out from the code.

The installed Brain (`BRAIN_DATA=live`) shows no fixture data. A page whose backend is not built
yet shows a "Not built yet" panel naming the phase that brings it (spec 24.1), and its API
answers 404 `not_built`, so nothing made up can reach the Owner by another path. A partly built
page opens with a note on what is still to come. Local development, tests and the preview keep
the mock world (`BRAIN_DATA=mock`), where every page counts as built.

Page states are not kept by hand (decision 250). At start-up `derive` reads which backend methods
each route calls (`page_sources.route_sources`) and whether each is served by a real class on the
backends Brain actually runs (`page_sources.is_real`):

- a read route opens when any of its sources is real (its sample sources must return nothing on
  live data, which `tests/control_center/test_page_fingerprints.py` checks); a write route opens
  only when all its sources are real;
- a page is built when every route and source is real, partly built when some route opens, and
  not built when none does;
- a page that shows private or restricted data (`private=True`) never opens on its own: it stays
  not built until a reviewed change sets `cleared=True` (a real read path can land before the
  page's step-up does); `to_come` names work with no route yet and keeps a page partly built.

What a person writes here per page is only its name, phase, description and those three fields.
"""

import re
from dataclasses import dataclass, field
from typing import Literal

from control_center.backends.protocols import Backends
from control_center.contract.base import ContractModel
from control_center.page_sources import is_real, route_sources, source_label

Status = Literal["built", "partial", "not_built"]


@dataclass(frozen=True)
class Area:
    """One page of Brain and the API paths behind it."""

    path: str
    name: str
    phase: str
    note: str
    """What the page holds, shown on its "Not built yet" panel and above a partly built page."""
    api: tuple[str, ...] = ()
    private: bool = False
    """Shows private or restricted data: never opens on its own (see `cleared`)."""
    cleared: bool = False
    """A reviewed change has checked the page's guards, so a private page may open."""
    to_come: str = ""
    """Work with no route yet (such as learning from chats); keeps the page partly built."""

    def owns(self, api_path: str) -> bool:
        """Whether `api_path` (after the API prefix) belongs to this page."""
        return any(api_path == p or api_path.startswith(p + "/") for p in self.api)


AREAS: tuple[Area, ...] = (
    Area(
        "/",
        "Today",
        "Phases 8 to 11",
        "Today gathers your approvals, threads, alerts, the agenda, the team and the systems "
        "tiles.",
        ("/today", "/alerts"),
    ),
    Area(
        "/approvals",
        "Approvals",
        "Phase 16.5",
        "Approval cards from the gate, decided with your passkey where the gate asks for it.",
        ("/approvals",),
        to_come="A card doesn't show its stored message yet, and a contact can't be allowed "
        "from it yet.",
    ),
    Area(
        "/decisions",
        "Decisions",
        "Pivot phase 2 (decision 258)",
        "Why the agents did what they did: each job step's stated reason from its timeline, "
        "newest first. Read-only.",
        ("/local-queue/decisions",),
    ),
    Area(
        "/decision-log",
        "Decision log (v1)",
        "Frozen (decision 251)",
        "The v1 critical-decision log behind the gate. Not restored; removed in pivot phase 3.",
        ("/decisions",),
    ),
    Area(
        "/personas",
        "Personas",
        "Pivot phase 2 (decision 258)",
        "Who each persona is and what it may touch, from the persona files. Read-only.",
        ("/personas",),
    ),
    Area("/live", "Live", "Phase 9", "Running work and its transcripts.", ("/live",)),
    Area(
        "/work",
        "Work",
        "Phases 9 and 11",
        "Threads, ideas, work items and products.",
        ("/work", "/work-items", "/ideas", "/products", "/threads", "/proposals"),
    ),
    Area(
        "/chat",
        "Chat",
        "Phase 2 (R-28)",
        "Chat runs on the lead loop and the local model on this Mac; nothing is sent anywhere. "
        "Remember saves your message to Memory, and Search finds past chats.",
        ("/chat",),
        private=True,
        cleared=True,
    ),
    Area(
        "/personal",
        "Personal",
        "Phase 9",
        "The daily brief (06:15) and weekly review (Sunday 18:00), cases, obligations, domain "
        "records and rules.",
        (
            "/personal",
            "/domains",
            "/cases",
            "/changes",
            "/obligations",
            "/records",
            "/rules",
            "/checklist",
            "/principals",
        ),
        private=True,
        cleared=True,
    ),
    Area(
        "/areas",
        "Areas",
        "Pivot phase 2 (spec v2 8.1)",
        "One card per area from the vault's rollups: projects, due and overdue tasks, waiting "
        "items and obligations, and each note read-only.",
        ("/areas", "/notes", "/vault-today"),
        private=True,
        cleared=True,  # the aivault service refuses restricted notes to Brain (spec v2 7.1)
    ),
    Area(
        "/capture",
        "Capture",
        "Pivot phase 2 (spec v2 8.1)",
        "A quick note from the phone into the vault's captures folder, filed later by a triage "
        "job.",
        ("/capture",),
        private=True,
        cleared=True,  # public and internal captures only; restricted is refused by aivault
    ),
    Area(
        "/finance",
        "Finance",
        "Phase 10",
        "Statements, accounts and figures for each principal.",
        ("/finance",),
        private=True,
        cleared=True,  # reads need the passkey through the gate (decision 252)
    ),
    Area(
        "/contacts",
        "Contacts",
        "Phase 9",
        "Contacts and household from the Mac bridge.",
        ("/contacts",),
        private=True,
    ),
    Area(
        "/directory",
        "Directory",
        "Phase 11",
        "The AI team, their roles and proposals.",
        ("/directory",),
    ),
    Area(
        "/system",
        "System",
        "Phase 8",
        "Health, memory pressure, the thermal ladder, drives, degraded modes and the model pool.",
        ("/system",),
        to_come="Memory zones, lanes, CPU shares and the model-time floor are not measured yet.",
    ),
    Area(
        "/models",
        "Models",
        "Model selection (spec 8.8)",
        "Model assignments, the token panel, candidates and selection runs.",
        ("/models",),
    ),
    Area("/spend", "Spend", "Phase 6", "Paid features and the spend ledger.", ("/spend",)),
    Area(
        "/services",
        "Services",
        "Phase 8",
        "Service health and restarts from the watchdog, and their logs.",
        ("/services",),
        to_come="Logs arrive with the log viewer (R-53).",
    ),
    Area(
        "/connections",
        "Connections",
        "Phases 6 and 9",
        "Accounts and connectors.",
        ("/connections",),
    ),
    Area(
        "/schedule",
        "Schedule",
        "Phase 8",
        "Scheduled jobs. Jobs from later phases are listed as Not built yet until their runners "
        "exist.",
        ("/schedule",),
    ),
    Area(
        "/backups",
        "Backups",
        "Phase 8",
        "The nightly backup, restore drills, retention and prune plans.",
        ("/backups",),
        to_come="Restore points and pruning by hand from Brain come next (R-53).",
    ),
    Area(
        "/maintenance",
        "Maintenance",
        "Phase 14",
        "Maintenance findings and fixes.",
        ("/maintenance",),
        to_come="Scans, fix batches, product levels and trends arrive with later Phase 14 slices.",
    ),
    Area(
        "/security",
        "Security",
        "Phases 4 and 6",
        "Passkeys, the kill switch, workspaces, recovery codes, devices, denied calls and the "
        "audit view.",
        ("/security",),
    ),
    Area("/docs", "Docs", "Phase 9", "The document reader.", ("/docs",), private=True),
    Area(
        "/library",
        "Library",
        "Phase 17",
        "The offline library.",
        ("/library", "/offline-pack"),
    ),
    Area("/setup", "Setup", "Phase 9", "Profile interview and setup steps.", ("/setup",)),
    Area(
        "/settings",
        "Settings",
        "Phase 4",
        "Settings are read from and changed at the approval gate, and your data can be exported.",
        ("/settings", "/exports"),
    ),
    Area(
        "/updates",
        "Updates",
        "Phase 4 (R-37)",
        "Merged changes waiting to install, installed with your passkey (decision 225).",
        ("/updates",),
    ),
    Area(
        "/agents",
        "Local agents",
        "Local queue (decision 230)",
        "What the local coding agents are working on, as the queue last reported. Read-only.",
        ("/local-queue", "/build-progress"),
    ),
    Area("/voice", "Voice", "Phase 7", "Voice profiles.", ("/voice",)),
    Area(
        "/search",
        "Search",
        "Phase 9",
        "Search across your past chats, cases, documents and contacts, and the Guide.",
        ("/search", "/guide"),
        private=True,
        cleared=True,
        to_come="Cases, documents and contacts join the results later in Phase 9.",
    ),
    Area("/trash", "Recently deleted", "Phase 9", "The 30-day trash.", ("/trash",), private=True),
    Area("/offline", "Offline pack", "Phase 17", "The phone's offline pack.", ()),
    Area(
        "/memory",
        "Memory",
        "Phase 9",
        "Notes you save with Remember in Chat or add here, kept on this Mac.",
        ("/memory",),
        private=True,
        cleared=True,
        to_come="Learning from chats and Used memory under a reply arrive later in Phase 9.",
    ),
)


SHELL_ROUTES = ("/session", "/platform", "/events", "/step-up", "/build")
"""Routes every page needs (the kill switch, banners, step-up): never held, whatever serves them."""

SHELL = Area("", "This part of Brain", "a later phase", "Parts of Brain outside any page.")
"""Owner of routes outside every page (such as `/metrics`): held while their data is sample."""


class AreaStatus(ContractModel):
    """One page's build status, for the front end's panel and navigation."""

    path: str
    name: str
    status: Status
    phase: str
    note: str


class BuildStatus(ContractModel):
    """Whether Brain shows live data, and each page's status there."""

    live: bool
    areas: list[AreaStatus]


@dataclass(frozen=True)
class Route:
    """One API route and whether it answers on the installed Brain."""

    method: str
    template: str
    sources: tuple[str, ...]
    sample: tuple[str, ...]
    """The sources still served by the mock world."""
    pattern: re.Pattern[str] = field(compare=False)

    @property
    def open(self) -> bool:
        """A read opens when any source is real; a write only when all are."""
        if self.method == "GET":
            return len(self.sample) < len(self.sources)
        return not self.sample


@dataclass(frozen=True)
class PageStates:
    """Every page's derived status on one set of backends, and the routes it holds."""

    statuses: dict[str, tuple[Status, str]]
    """Status and note by page path."""
    held: tuple[Route, ...]
    """Routes that answer `not_built`."""
    closed: tuple[Area, ...]
    """Pages not built: every path under them answers `not_built`."""

    def blocked(self, method: str, api_path: str) -> Area | None:
        """The page that refuses `method api_path` (after the API prefix), if any."""
        for area in self.closed:
            if area.owns(api_path):
                return area
        for route in self.held:
            if route.method == method and route.pattern.fullmatch(api_path):
                return area_for(api_path) or SHELL
        return None


def area_for(api_path: str) -> Area | None:
    """The page that owns `api_path`, by its longest matching prefix."""
    owners = [(len(p), a) for a in AREAS for p in a.api if api_path == p or api_path.startswith(p)]
    owners = [(n, a) for n, a in owners if a.owns(api_path)]
    return max(owners, key=lambda pair: pair[0])[1] if owners else None


def _pattern(template: str) -> re.Pattern[str]:
    """A regex for a route template such as `/finance/{principal}/requests`."""
    parts = re.split(r"(\{[^}]+\})", template)
    return re.compile("".join("[^/]+" if p.startswith("{") else re.escape(p) for p in parts))


def _routes(backends: Backends) -> list[Route]:
    """Every route that calls a backend, with its sample sources on `backends`."""
    routes = []
    for key, sources in route_sources().items():
        if not sources:
            continue
        method, template = key.split(" ", 1)
        sample = tuple(s for s in sources if not is_real(backends, s))
        routes.append(Route(method, template, tuple(sources), sample, _pattern(template)))
    return routes


LABELS_SHOWN = 6
"""The most "Not built yet" items a note names; the rest are counted."""


def _labels(sources: list[str]) -> str:
    """Plain words for `sources`, each once, in order, the first few named."""
    labels = list(dict.fromkeys(source_label(s) for s in sources))
    if len(labels) <= LABELS_SHOWN:
        return ", ".join(labels)
    return f"{', '.join(labels[:LABELS_SHOWN])} and {len(labels) - LABELS_SHOWN} more"


def _derive(area: Area, routes: list[Route]) -> tuple[Status, str]:
    """One page's status and note from its routes."""
    if area.private and not area.cleared:
        return "not_built", area.note
    opened = [r for r in routes if r.open]
    if not opened:
        return "not_built", area.note
    sample = [s for r in routes for s in r.sample]
    if not sample and not area.to_come:
        return "built", area.note
    note = area.note
    if sample:
        note += f" Not built yet: {_labels(sample)}."
    if area.to_come:
        note += f" {area.to_come}"
    return "partial", note


def derive(backends: Backends) -> PageStates:
    """Every page's status on `backends`, the routes partly built pages hold, and closed pages.

    Args:
        backends: The backends Brain runs on.

    Returns:
        The page states.
    """
    routes = _routes(backends)
    statuses: dict[str, tuple[Status, str]] = {}
    held: list[Route] = []
    closed: list[Area] = []
    for area in AREAS:
        mine = [r for r in routes if area_for(r.template) is area]
        statuses[area.path] = _derive(area, mine)
        if statuses[area.path][0] == "not_built":
            closed.append(area)
        else:
            held.extend(r for r in mine if not r.open)
    held.extend(
        r
        for r in routes
        if area_for(r.template) is None and not r.open and not r.template.startswith(SHELL_ROUTES)
    )
    return PageStates(statuses, tuple(held), tuple(closed))


def build_status(live: bool, states: PageStates | None = None) -> BuildStatus:
    """Every page's status; with mock data every page counts as built."""
    areas = []
    for area in AREAS:
        status, note = states.statuses[area.path] if live and states else ("built", area.note)
        areas.append(
            AreaStatus(path=area.path, name=area.name, status=status, phase=area.phase, note=note)
        )
    return BuildStatus(live=live, areas=areas)
