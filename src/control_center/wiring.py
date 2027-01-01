"""Which implementation of each backend Brain uses. The only place that names the mocks."""

from collections.abc import Callable
from pathlib import Path
from typing import cast

from aiplatform.approval_gate.client import GateClient
from aiplatform.inference.client import RemoteWorker
from aiplatform.inference.image_client import ImageClient
from aiplatform.jobs.guide_docs import GuideLibrary
from aiplatform.jobs.idea_ask import router_ask
from aiplatform.pipeline_engine.build_view import BuildReport
from aiplatform.pipeline_engine.lead_loop import LoopSettings
from aiplatform.pipeline_engine.local import LocalOptions, build_local, model_label, web_rounds
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from control_center.backends.build_report import build_report
from control_center.backends.engine.chat import EngineLeadChat
from control_center.backends.engine.guide import EngineGuide
from control_center.backends.engine.maintenance import EngineMaintenance
from control_center.backends.engine.memory import EngineMemory
from control_center.backends.engine.status import EngineStatus
from control_center.backends.engine.work import EngineWork
from control_center.backends.gate.bridge import GateBridge
from control_center.backends.gate.releases import FileReleases
from control_center.backends.job_outbox import JobOutbox
from control_center.backends.live_ideas import live_ideas
from control_center.backends.local_queue import EXPORT_PATH
from control_center.backends.local_queue_runs import FileJobs
from control_center.backends.local_speech import LocalSpeech
from control_center.backends.media import LiveMedia
from control_center.backends.mock.chat import MockLeadChat
from control_center.backends.mock.engine import MockPipelineEngine
from control_center.backends.mock.finder import MockFinder
from control_center.backends.mock.gate import MockApprovalGate
from control_center.backends.mock.ideas import MockIdeas
from control_center.backends.mock.local_queue import MockLocalQueue
from control_center.backends.mock.media import MockMedia
from control_center.backends.mock.memory import MockMemory
from control_center.backends.mock.releases import MockReleases
from control_center.backends.mock.requests import MockRequests
from control_center.backends.mock.speech import MockSpeech
from control_center.backends.mock.status import MockStatusAggregator
from control_center.backends.mock.vault import MockVault
from control_center.backends.mock.vault_jobs import MockVaultJobs
from control_center.backends.mock.world import MockWorld, build_world
from control_center.backends.ops.client import OpsClient
from control_center.backends.ops.engine import OpsEngine
from control_center.backends.ops.status import OpsStatus
from control_center.backends.outbox import Outbox
from control_center.backends.personas import FilePersonas
from control_center.backends.protocols import (
    Backends,
    ChatMemory,
    Ideas,
    LeadChat,
    LocalQueue,
    Media,
    PipelineEngine,
    Releases,
    Requests,
    StatusAggregator,
)
from control_center.backends.requests import EXPORT_NAME, FileRequests
from control_center.backends.vault_client import DEFAULT_SOCKET, AivaultVault
from control_center.events import EventBus
from control_center.routes.build_progress import load_build_progress

STANDIN_WORD_DELAY_SECONDS = 0.06
"""Pause between streamed words on the stand-in, as the mock chat streams (8.1)."""


def _build_state(jobs: LocalQueue, requests: Requests) -> Callable[[], BuildReport]:
    """What reads the build's state for Atlas each time it asks, from what Brain's pages show."""
    return lambda: build_report(jobs, requests, load_build_progress())


def build_mock_backends(  # noqa: PLR0913 -- one switch for each part of the Mac
    gate_socket: Path | None = None,
    engine: str = "mock",
    *,
    live: bool = False,
    engine_dir: Path | None = None,
    ops_socket: Path | None = None,
    queue_export: Path = EXPORT_PATH,
    vault_socket: Path = DEFAULT_SOCKET,
) -> tuple[Backends, MockWorld]:
    """Build the backends over one fresh world. The world is returned for the activity loop.

    Args:
        gate_socket: The real gate's socket (`BRAIN_BACKENDS=gate`); None for the mock gate.
        engine: "standin" runs web chat and the Models page on the pipeline engine in-process,
            on the Phase 2 stand-in model (decision 217); "local" runs them on the real model
            through the MLX worker service (R-28); "mock" keeps them on the mocks.
        live: Start from an empty world with no fixture data (decision 222).
        engine_dir: The "local" engine's data folder (``tasks.db``, ``ledger.db``, the token).
        ops_socket: The scheduler daemon's socket (`BRAIN_OPS=socket`, Phase 8); None keeps
            Schedule, Services, System and Backups on the mocks.
        queue_export: The queue's report, read on live data by the pages and by Atlas alike; the
            requests' report is beside it.
        vault_socket: The ``aivault`` service, for the vault pages and the idea chat's notes on
            live data.

    Returns:
        The backends and their world.
    """
    bus = EventBus()
    world = build_world(bus, live=live)
    gate = (
        MockApprovalGate(world)
        if gate_socket is None
        else GateBridge(world, GateClient(gate_socket), queue_export=queue_export)
    )
    releases: Releases = (
        MockReleases(bus, live=live)
        if gate_socket is None
        else FileReleases(GateClient(gate_socket))
    )
    chat: LeadChat = MockLeadChat(world)
    status: StatusAggregator = MockStatusAggregator(world)
    endpoints = None
    live_vault = AivaultVault(vault_socket)
    outbox = Outbox()  # one for ideas and requests: its lock covers every file Brain drops
    ideas: Ideas = MockIdeas()
    media: Media = MockMedia()
    jobs: LocalQueue = FileJobs(queue_export) if live else MockLocalQueue()
    requests: Requests = (
        FileRequests(queue_export.with_name(EXPORT_NAME), outbox) if live else MockRequests()
    )
    build = _build_state(jobs, requests)
    if engine == "standin":
        settings = LoopSettings(word_delay_s=STANDIN_WORD_DELAY_SECONDS)
        standin = build_standin(StandInOptions(settings=settings, build=build))
        chat = EngineLeadChat(standin.endpoints, bus)
        endpoints = standin.endpoints
        status = EngineStatus(world, standin)
    if engine == "local":
        data_dir = engine_dir or Path("/var/lib/aiplatform/portal")
        local = build_local(LocalOptions(data_dir=data_dir, build=build))
        label = model_label(local.router.worker.arbiter.lock)
        chat = EngineLeadChat(local.endpoints, bus, note=f"{label} · on this Mac")
        endpoints = local.endpoints
        status = EngineStatus(world, local)
        if live:
            ideas = live_ideas(
                local.router, live_vault, data_dir, outbox.request, web_rounds(local.router)
            )
            worker = cast(RemoteWorker, local.router.worker)
            media = LiveMedia(ImageClient(worker.token, worker.port))
    pipeline: PipelineEngine = MockPipelineEngine(world)
    if ops_socket is not None:
        client = OpsClient(ops_socket)
        ops_status = OpsStatus(world, client, models_from=status)
        world.degraded_banners = ops_status.banners
        world.prune_by_hand = False
        status, pipeline = ops_status, OpsEngine(world, client)
    memory: ChatMemory = MockMemory(world)
    if endpoints is not None:
        # Threads, past-chat search and findings come from the engine (decisions 231, 233, 239);
        # the rest stays where it was. EngineWork and EngineMaintenance forward the other calls
        # with __getattr__, which mypy cannot follow.
        pipeline = cast(PipelineEngine, EngineWork(pipeline, endpoints))
        pipeline = cast(PipelineEngine, EngineMaintenance(pipeline, endpoints))
        if engine == "local":
            _guide_root = (
                Path("/opt/aiplatform/current/src")
                if Path("/opt/aiplatform/current/src").is_dir()
                else Path(__file__).resolve().parent.parent.parent
            )
            pipeline = cast(
                PipelineEngine,
                EngineGuide(
                    pipeline,
                    GuideLibrary(_guide_root),
                    router_ask(local.router, "Wayfinder"),
                ),
            )
        memory = EngineMemory(endpoints, bus)
    backends = Backends(
        gate=gate,
        engine=pipeline,
        status=status,
        chat=chat,
        memory=memory,
        releases=releases,
        bus=bus,
        requests=requests,
        local_queue=jobs,
        personas=FilePersonas(),
        vault=live_vault if live else MockVault(),  # spec v2 7.1
        vault_jobs=JobOutbox() if live else MockVaultJobs(),
        ideas=ideas,
        media=media,
        speech=LocalSpeech() if live else MockSpeech(),
        finder=MockFinder(),  # FileFinder (mf1) takes over once a run writes the selector's report
    )
    return backends, world
