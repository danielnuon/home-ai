"""The engine on the Mac: the lead loop on the real local model (R-28; decision 220, CDR-0002).

Built from the installed ``models.lock`` and ``policy.yaml``, with the MLX worker service as the
engine: the router runs here and sends each call to the worker LaunchAgent on 127.0.0.1:8402 with
its bearer token, and the words come back as the model writes them (``EngineModel``). ``tasks.db``
and ``ledger.db`` live on disk, so chats survive a restart. Until R-40 moves the engine into its
own service, Brain builds it in-process, exactly as it built the stand-in.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from aiplatform import ipc
from aiplatform.aivault.client import DEFAULT_SOCKET
from aiplatform.inference import lock as lockfile
from aiplatform.inference.client import RemoteWorker
from aiplatform.inference.families import Family
from aiplatform.inference.ledger import Ledger
from aiplatform.inference.router import Router
from aiplatform.inference.service import PORT
from aiplatform.jobs.idea_ask import router_ask
from aiplatform.pipeline_engine.build_view import BuildReport
from aiplatform.pipeline_engine.engine_model import EngineModel
from aiplatform.pipeline_engine.lead_loop import LoopSettings
from aiplatform.pipeline_engine.lead_notes import LeadNotes
from aiplatform.pipeline_engine.lead_web import READER_ROLE, TIMEOUT_S, WRITER_ROLE, LeadWeb
from aiplatform.pipeline_engine.standin import (
    LEAD_ROLES,
    Core,
    EngineParts,
    StandInOptions,
    assemble,
)
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.policy import DEFAULT_PATH as POLICY_PATH
from aiplatform.web_lookup.rounds import Rounds
from aiplatform.web_lookup.service import SOCKET

LOCK_PATH = Path("/etc/aiplatform/models.lock")
WEB_ROLES = {WRITER_ROLE: Family.EXTRACT, READER_ROLE: Family.EXTRACT}


@dataclass(frozen=True)
class LocalOptions:
    """Where the installed engine finds its files.

    Attributes:
        data_dir: Holds ``tasks.db``, ``ledger.db``, ``memory.db``, ``history.db`` and
            ``worker.token``; owned by Brain's user.
        lock_path: The installed ``models.lock``.
        policy_path: The installed ``policy.yaml``.
        port: The MLX worker service's port.
        settings: The lead loop's settings.
        build: A callable returning a build report, or None.
        web_socket: The web lookup daemon's socket.
        vault_socket: The vault service's socket, which chat reads notes through.
    """

    data_dir: Path
    lock_path: Path = LOCK_PATH
    policy_path: Path = POLICY_PATH
    port: int = PORT
    settings: LoopSettings = field(default_factory=LoopSettings)
    build: Callable[[], BuildReport] | None = None
    web_socket: Path = SOCKET
    vault_socket: Path = DEFAULT_SOCKET


def model_label(lock: lockfile.ModelsLock) -> str:
    """The CONVERSE model's short name for the chat's reply note, e.g. ``Qwen3.6-35B-A3B``."""
    repo = lock.catalog[lock.model_for(Family.CONVERSE)].repo
    name = repo.rsplit("/", 1)[-1]
    for suffix in ("-OptiQ-4bit", "-4bit", "-Instruct"):
        name = name.removesuffix(suffix)
    return name


def web_rounds(router: Router, socket: Path = SOCKET) -> Rounds:
    """The steps of a web lookup, on the local model and the lookup daemon.

    Args:
        router: The engine's router; its role table must hold :data:`WEB_ROLES`.
        socket: The daemon's socket.

    Returns:
        The steps. Nothing is asked of the daemon until they run.
    """
    write, read = router_ask(router, WRITER_ROLE), router_ask(router, READER_ROLE)
    return Rounds(write, read, lambda request: ipc.call(socket, request, timeout=TIMEOUT_S))


def lead_web(store: WorkStore, router: Router, socket: Path) -> LeadWeb:
    """The web lookup tool, on the local model and the lookup daemon.

    Args:
        store: The chats.
        router: The engine's router; its role table must hold :data:`WEB_ROLES`.
        socket: The daemon's socket.

    Returns:
        The tool. Nothing is asked of the daemon until a lead calls it.
    """
    return LeadWeb(store, web_rounds(router, socket), date.today)


def build_local(opts: LocalOptions) -> EngineParts:
    """Assemble the engine on the installed lock and the MLX worker service.

    Args:
        opts: Where the files are.

    Returns:
        The engine's parts; ``words`` is the `EngineModel`.
    """
    lock = lockfile.load(opts.lock_path)
    token = (opts.data_dir / "worker.token").read_text().strip()
    worker = RemoteWorker(lock, token, opts.port)
    ledger = Ledger(str(opts.data_dir / "ledger.db"))
    router = Router(worker, ledger, LEAD_ROLES | WEB_ROLES)
    model = EngineModel(router)
    store_opts = StandInOptions(
        db_path=str(opts.data_dir / "tasks.db"),
        memory_path=str(opts.data_dir / "memory.db"),
        history_path=str(opts.data_dir / "history.db"),
        memory_paused_flag=opts.data_dir / "memory-paused",
        settings=opts.settings,
        build=opts.build,
        web=lambda store: lead_web(store, router, opts.web_socket),
        notes=LeadNotes(opts.vault_socket),
    )
    core = Core(router, ledger, model, model, opts.policy_path, worker.name)
    parts = assemble(core, store_opts)
    parts.store.recover()
    return parts
