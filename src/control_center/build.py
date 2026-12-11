"""What the installed Brain has built, page by page (decision 222).

The installed Brain (`BRAIN_DATA=live`) shows no fixture data. A page whose backend is not built
yet shows a "Not built yet" panel naming the phase that brings it (spec 24.1), and its API
answers 404 `not_built`, so nothing made up can reach the Owner by another path. A partly built
page opens with a note on what is still a stand-in. Local development, tests and the preview
keep the mock world (`BRAIN_DATA=mock`), where every page counts as built.

Update this table when a phase connects a page to its real backend.
"""

from dataclasses import dataclass
from typing import Literal

from control_center.contract.base import ContractModel

Status = Literal["built", "partial", "not_built"]


@dataclass(frozen=True)
class Area:
    """One page of Brain and the API paths behind it."""

    path: str
    name: str
    status: Status
    phase: str
    note: str
    api: tuple[str, ...] = ()
    with_ops: tuple[Status, str] | None = None
    """Status and note when Brain reads the operations daemon (`BRAIN_OPS=socket`, Phase 8)."""
    held_with_ops: tuple[str, ...] = ()
    """API paths that stay `not_built` when `with_ops` opens the page only in part."""
    with_engine: tuple[Status, str] | None = None
    """Status and note when Brain runs on the pipeline engine (`BRAIN_ENGINE` standin or local)."""
    held_with_engine: tuple[str, ...] = ()
    """API paths that stay `not_built` when `with_engine` opens the page only in part."""

    def resolved(self, ops: bool, engine: bool = False) -> tuple[Status, str]:
        """The status and note in force, given the operations daemon and the engine."""
        if engine and self.with_engine:
            return self.with_engine
        return self.with_ops if ops and self.with_ops else (self.status, self.note)

    def held(self, ops: bool, engine: bool = False) -> tuple[str, ...]:
        """API paths still refused while the page is open only in part."""
        if engine and self.with_engine:
            return self.held_with_engine
        return self.held_with_ops if ops and self.with_ops else ()


AREAS: tuple[Area, ...] = (
    Area(
        "/",
        "Today",
        "not_built",
        "Phases 8 to 11",
        "Today gathers the brief, work and team from the pages below as each is built.",
        ("/today",),
        with_engine=(
            "partial",
            "Needs you, Work and Away mode are live: your approval cards and the threads waiting "
            "on you. Live sessions, the team, the agenda and the health and systems tiles are "
            "left off until their sources are built.",
        ),
    ),
    Area(
        "/approvals",
        "Approvals",
        "built",
        "Phase 4",
        "Cards appear here when a built feature asks for your approval.",
        ("/approvals",),
    ),
    Area(
        "/decisions",
        "Decisions",
        "not_built",
        "Phase 8",
        "The critical decision records load from the decision log.",
        ("/decisions",),
    ),
    Area("/live", "Live", "not_built", "Phase 9", "Running work and its transcripts.", ("/live",)),
    Area(
        "/work",
        "Work",
        "not_built",
        "Phases 9 and 11",
        "Threads, ideas, work items and products.",
        ("/work", "/work-items", "/ideas", "/products", "/threads", "/proposals"),
        with_engine=(
            "partial",
            "Threads lists your chats with the leads by state, and resolves, reopens and moves "
            "them. Boards lists the development pipeline's work items and their stages; item "
            "pages, reviews, ideas and products arrive with the rest of Phases 11 and 12.",
        ),
        held_with_engine=("/work-items", "/ideas", "/products", "/proposals"),
    ),
    Area(
        "/chat",
        "Chat",
        "built",
        "Phase 2 (R-28)",
        "Chat runs on the lead loop and the local model on this Mac; nothing is sent anywhere. "
        "Remember saves your message to Memory, and Search finds past chats.",
        ("/chat",),
    ),
    Area(
        "/personal",
        "Personal",
        "not_built",
        "Phase 9",
        "Cases, obligations, domain records and rules.",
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
        (
            "partial",
            "The daily brief (06:15) and the weekly review (Sunday 18:00) are filed and listed "
            "here. Cases, obligations, "
            "domains, rules and sync arrive with the rest of Phase 9.",
        ),
        (
            "/domains",
            "/cases",
            "/changes",
            "/obligations",
            "/records",
            "/rules",
            "/checklist",
            "/principals",
        ),
    ),
    Area(
        "/finance",
        "Finance",
        "not_built",
        "Phase 10",
        "Statements, accounts and figures for each principal.",
        ("/finance",),
    ),
    Area(
        "/contacts",
        "Contacts",
        "not_built",
        "Phase 9",
        "Contacts and household from the Mac bridge.",
        ("/contacts",),
    ),
    Area(
        "/directory",
        "Directory",
        "not_built",
        "Phase 11",
        "The AI team, their roles and proposals.",
        ("/directory",),
    ),
    Area(
        "/system",
        "System",
        "not_built",
        "Phase 8",
        "Health, memory pressure and pool mode from the watchdog and scheduler.",
        ("/system",),
        (
            "partial",
            "Memory pressure, swap, the thermal ladder, drives and degraded modes come from the "
            "watchdog, and the pool mode and loaded models from the engine. Memory zones, lanes, "
            "CPU shares and the model-time floor are not measured yet, and the pool mode can't be "
            "changed from Brain yet.",
        ),
    ),
    Area(
        "/models",
        "Models",
        "not_built",
        "Model selection (spec 8.8)",
        "The local model already runs Chat, and System shows the pool. This page opens when "
        "the token panel, candidates and selection runs are measured instead of simulated.",
        ("/models",),
    ),
    Area(
        "/spend",
        "Spend",
        "not_built",
        "Phase 6",
        "Paid features and the spend ledger.",
        ("/spend",),
    ),
    Area(
        "/services",
        "Services",
        "not_built",
        "Phase 8",
        "Service health and logs from the watchdog.",
        ("/services",),
        (
            "partial",
            "Each service's state and restarts come from the watchdog. Logs arrive with the log "
            "viewer (R-53).",
        ),
    ),
    Area(
        "/connections",
        "Connections",
        "not_built",
        "Phases 6 and 9",
        "Accounts and connectors.",
        ("/connections",),
    ),
    Area(
        "/schedule",
        "Schedule",
        "not_built",
        "Phase 8",
        "Scheduled jobs.",
        ("/schedule",),
        (
            "built",
            "Jobs from later phases are listed as Not built yet until their runners exist.",
        ),
    ),
    Area(
        "/backups",
        "Backups",
        "not_built",
        "Phase 8",
        "Backup targets, drills and pruning. The starter backup already runs nightly.",
        ("/backups",),
        (
            "partial",
            "The nightly backup, restore drills, retention and prune plans are live. Restore "
            "points and pruning by hand from Brain come next (R-53).",
        ),
    ),
    Area(
        "/maintenance",
        "Maintenance",
        "not_built",
        "Phase 14",
        "Maintenance findings and fixes.",
        ("/maintenance",),
        with_engine=(
            "partial",
            "The findings register is live: close a finding as won't-fix or reopen it. Scans, "
            "fix batches, product levels and trends arrive with later Phase 14 slices.",
        ),
        held_with_engine=("/maintenance/running", "/maintenance/fixes"),
    ),
    Area(
        "/security",
        "Security",
        "partial",
        "Phases 4 and 6",
        "Passkeys, the kill switch and workspaces are live. Recovery codes, devices, denied "
        "calls and the audit view arrive with later phases.",
        ("/security",),
    ),
    Area("/docs", "Docs", "not_built", "Phase 9", "The document reader.", ("/docs",)),
    Area(
        "/library",
        "Library",
        "not_built",
        "Phase 17",
        "The offline library.",
        ("/library", "/offline-pack"),
    ),
    Area(
        "/setup", "Setup", "not_built", "Phase 9", "Profile interview and setup steps.", ("/setup",)
    ),
    Area(
        "/settings",
        "Settings",
        "built",
        "Phase 4",
        "Settings are read from and changed at the approval gate.",
        ("/settings",),
    ),
    Area(
        "/updates",
        "Updates",
        "built",
        "Phase 4 (R-37)",
        "Merged changes waiting to install, installed with your passkey (decision 225).",
        ("/updates",),
    ),
    Area(
        "/agents",
        "Local agents",
        "built",
        "Local queue (decision 230)",
        "What the local coding agents are working on, as the queue last reported. Read-only.",
        ("/local-queue", "/build-progress"),
    ),
    Area("/voice", "Voice", "not_built", "Phase 7", "Voice profiles.", ("/voice",)),
    Area(
        "/search",
        "Search",
        "not_built",
        "Phase 9",
        "Search across records and chats.",
        ("/search", "/guide"),
        with_engine=(
            "partial",
            "Search finds your past chats with the leads. Cases, documents, contacts and the "
            "Guide arrive later in Phase 9.",
        ),
        held_with_engine=("/guide",),
    ),
    Area("/trash", "Recently deleted", "not_built", "Phase 9", "The 30-day trash.", ("/trash",)),
    Area("/offline", "Offline pack", "not_built", "Phase 17", "The phone's offline pack.", ()),
    Area(
        "/memory",
        "Memory",
        "not_built",
        "Phase 9",
        "Conversation memory.",
        ("/memory",),
        with_engine=(
            "partial",
            "Notes you save with Remember in Chat or add here are kept on this Mac. Learning from "
            "chats and Used memory under a reply arrive later in Phase 9.",
        ),
    ),
)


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


def build_status(live: bool, *, ops: bool = False, engine: bool = False) -> BuildStatus:
    """Every page's status; with mock data every page counts as built."""
    return BuildStatus(
        live=live,
        areas=[
            AreaStatus(
                path=a.path,
                name=a.name,
                status=a.resolved(ops, engine)[0] if live else "built",
                phase=a.phase,
                note=a.resolved(ops, engine)[1],
            )
            for a in AREAS
        ],
    )


def blocked_api(*, ops: bool = False, engine: bool = False) -> dict[str, Area]:
    """Every API prefix that answers `not_built`, with the area that owns it."""
    blocked: dict[str, Area] = {}
    for area in AREAS:
        if area.resolved(ops, engine)[0] == "not_built":
            blocked.update(dict.fromkeys(area.api, area))
        else:
            blocked.update(dict.fromkeys(area.held(ops, engine), area))
    return blocked


def blocked_prefix(api_path: str, *, ops: bool = False, engine: bool = False) -> Area | None:
    """The unbuilt area that owns `api_path` (after the API prefix), if any."""
    for prefix, area in blocked_api(ops=ops, engine=engine).items():
        if api_path == prefix or api_path.startswith(prefix + "/"):
            return area
    return None
