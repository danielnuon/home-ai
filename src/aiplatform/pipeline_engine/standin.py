"""The engine assembled on the Phase 2 stand-in, for tests and Brain's stand-in mode (decision 217).

Everything is real except the model's words and the GPU: a ``models.lock`` with the plan's
shape, the arbiter holding the pool in mode L, the worker on ``MockEngine``, the router writing
every call to a ledger, the tool server enforcing the ``config/policy.yaml`` template, and
``tasks.db`` (in memory unless a path is given). Nothing is installed and nothing leaves the
process. On the Mac the same pieces are built by ``local.build_local`` from the installed lock
and policy, with the MLX worker service as the engine (R-28); `assemble` is shared by both.
"""

import os
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from aiplatform.development.work_items import WorkItems
from aiplatform.inference.arbiter import Arbiter
from aiplatform.inference.engine import MockEngine, MockModel
from aiplatform.inference.families import GB, Family
from aiplatform.inference.ledger import Ledger
from aiplatform.inference.lock import Assignment, CatalogEntry, ModelsLock, PlanInfo
from aiplatform.inference.router import PoolView, Router
from aiplatform.inference.worker import Worker
from aiplatform.maintenance.findings import Findings
from aiplatform.personal.store import utc_now
from aiplatform.pipeline_engine.build_view import BuildReport
from aiplatform.pipeline_engine.endpoints import Callers, ChatEndpoints
from aiplatform.pipeline_engine.front_door import FrontDoor
from aiplatform.pipeline_engine.lead_chats import LeadChats
from aiplatform.pipeline_engine.lead_loop import LeadLoop, LoopSettings
from aiplatform.pipeline_engine.lead_notes import LeadNotes
from aiplatform.pipeline_engine.lead_web import LeadWeb
from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps
from aiplatform.pipeline_engine.memory_ops import MemoryOps, open_history, open_memory
from aiplatform.pipeline_engine.model import LeadModel, RoutedModel, StandInModel
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.pipeline_engine.tools import LEADS, PlatformTools
from aiplatform.pipeline_engine.work_item_endpoints import WorkItemOps
from aiplatform.policy import DEFAULT_PATH as POLICY_DEFAULT_PATH
from aiplatform.policy import load_policy
from aiplatform.tool_server.server import ToolServer

POLICY_TEMPLATE = Path(__file__).resolve().parents[3] / "config" / "policy.yaml"
"""The template beside the source tree; an installed release has no ``config/`` there."""


def standin_policy_path() -> Path:
    """The template in a checkout, else the installed ``/etc/aiplatform/policy.yaml``."""
    return POLICY_TEMPLATE if POLICY_TEMPLATE.exists() else POLICY_DEFAULT_PATH


STANDIN_MODELS = {
    "standin-converse": (20.0, "qwen"),
    "standin-embed": (0.5, "qwen"),
    "standin-coder": (18.0, "qwen"),
    "standin-vision": (15.0, "gemma"),
    "standin-fallback": (5.0, "qwen"),
}
"""Stand-in models with the plan's sizes in GB until the first assignment plan (R-28)."""


@dataclass
class AuditList:
    """An audit sink that keeps events in memory (the stand-in has no audit logger)."""

    events: list[dict[str, Any]] = field(default_factory=list)

    def emit(self, event: dict[str, Any]) -> bool:
        """Keep the event."""
        self.events.append(event)
        return True


@dataclass
class EngineParts:
    """The pieces, so tests and Brain can look inside."""

    store: WorkStore
    loop: LeadLoop
    endpoints: ChatEndpoints
    router: Router
    arbiter: PoolView
    ledger: Ledger
    tools: ToolServer
    audit: AuditList
    words: LeadModel
    engine_name: str = "mock"
    memory: MemoryOps | None = None


StandInEngine = EngineParts
"""The name the stand-in's callers and tests use."""


def standin_lock() -> ModelsLock:
    """A lock shaped like the first plan: CONVERSE resident, CODE and REVIEW a specialist."""
    catalog = {
        name: CatalogEntry(
            repo=f"standin/{name}",
            revision="0" * 40,
            sha256="0" * 64,
            quant="4bit",
            family_of_origin=origin,
            license="apache-2.0",
            size_gb=size,
            path=f"/var/aiplatform/data/models/{name}",
            kv_bytes_per_token=0 if name == "standin-embed" else 20 * 1024,
        )
        for name, (size, origin) in STANDIN_MODELS.items()
    }
    converse = Assignment("standin-converse")
    return ModelsLock(
        catalog=catalog,
        assignments={
            Family.CONVERSE: converse,
            Family.EXTRACT: converse,
            Family.WRITE: converse,
            Family.REASON: Assignment("standin-converse", reasoning="low"),
            Family.EMBED: Assignment("standin-embed"),
            Family.CODE: Assignment("standin-coder"),
            Family.REVIEW: Assignment("standin-coder"),
            Family.VISION: Assignment("standin-vision"),
        },
        resident_set=["standin-converse", "standin-embed"],
        specialists=["standin-coder", "standin-vision"],
        fallback="standin-fallback",
        plan=PlanInfo("CDR-standin", "2026-12-03T00:00:00Z", 1.0),
    )


@dataclass(frozen=True)
class StandInOptions:
    """How to build the stand-in engine."""

    db_path: str = ":memory:"
    ledger_path: str = ":memory:"
    memory_path: str = ":memory:"
    history_path: str = ":memory:"
    memory_paused_flag: Path | None = None
    settings: LoopSettings = field(default_factory=LoopSettings)
    callers: Callers | None = None
    front_door: FrontDoor | None = None
    words: LeadModel | None = None
    clock: Callable[[], datetime] | None = None
    build: Callable[[], BuildReport] | None = None
    web: Callable[[WorkStore], LeadWeb] | None = None
    """Makes the web lookup tool; None offers none."""
    notes: LeadNotes | None = None
    """Reads the vault for chat; None offers no note tools."""


LEAD_ROLES = {lead.name: Family.CONVERSE for lead in LEADS.values()}
"""Every lead talks to the Owner, so every lead's calls are CONVERSE calls (14.3)."""


@dataclass(frozen=True)
class Core:
    """What differs between the stand-in and the Mac: the router, its pool and the words."""

    router: Router
    ledger: Ledger
    words: LeadModel
    model: LeadModel
    policy_path: Path
    engine_name: str


def assemble(core: Core, opts: StandInOptions) -> EngineParts:
    """The store, tool server, lead loop and endpoints around ``core``."""
    pool = core.router.worker.arbiter
    audit = AuditList()
    tools = ToolServer(policy=load_policy(core.policy_path), audit=audit)
    conn = sqlite3.connect(opts.db_path, check_same_thread=False, isolation_level=None)
    store = WorkStore(conn, opts.clock)

    def status() -> dict[str, Any]:
        return {
            "pool_mode": pool.mode.value,
            "loaded": sorted(pool.state.loaded),
            "switches_last_hour": pool.switches_last_hour(),
            "cloud": "off",
            "engine": core.engine_name,
        }

    PlatformTools(store, status, opts.build).register(tools)
    if opts.web is not None:
        tools.handlers.update(opts.web(store).handlers())
    if opts.notes is not None:
        tools.handlers.update(opts.notes.handlers())
    loop = LeadLoop(store, tools, core.model, audit, opts.settings)
    callers = opts.callers or Callers(brain=frozenset({os.getuid()}), adapter=frozenset())
    endpoints = ChatEndpoints(loop, callers, audit, opts.front_door)
    clock = opts.clock
    iso: Callable[[], str] = (lambda: clock().isoformat()) if clock else utc_now
    memory = MemoryOps(
        store,
        open_memory(opts.memory_path, iso),
        open_history(opts.history_path),
        opts.memory_paused_flag,
        iso,
    )
    endpoints.serve(memory.ops())
    tools.handlers.update(LeadChats(memory.ops()["history.search"]).handlers())
    loop.saved_notes = memory.for_chat
    work_items = WorkItems(store.conn, clock, store.lock)
    endpoints.serve(WorkItemOps(work_items, store.lock, audit).ops())
    register = sqlite3.connect(opts.db_path, check_same_thread=False, isolation_level=None)
    endpoints.serve(MaintenanceOps(Findings(register, clock)).ops())
    loop.listeners.append(memory.index)
    return EngineParts(
        store, loop, endpoints, core.router, pool, core.ledger, tools, audit, core.words,
        core.engine_name, memory,
    )  # fmt: skip


def build_standin(options: StandInOptions | None = None) -> EngineParts:
    """Assemble the engine on the stand-in; Brain's own user ID may call the chat endpoints."""
    opts = options or StandInOptions()
    engine = MockEngine(
        {n: MockModel(int(s * GB), answer_tokens=24) for n, (s, _) in STANDIN_MODELS.items()}
    )
    arbiter = Arbiter(standin_lock(), engine)
    arbiter.start()
    ledger = Ledger(opts.ledger_path)
    router = Router(Worker(arbiter), ledger, LEAD_ROLES)
    words = opts.words or StandInModel()
    model = RoutedModel(router, words)
    return assemble(Core(router, ledger, words, model, standin_policy_path(), engine.name), opts)
