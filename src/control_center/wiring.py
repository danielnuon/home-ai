"""Which implementation of each backend Brain uses. The only place that names the mocks."""

from pathlib import Path

from aiplatform.approval_gate.client import GateClient
from aiplatform.pipeline_engine.lead_loop import LoopSettings
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from control_center.backends.engine.chat import EngineLeadChat
from control_center.backends.engine.status import EngineStatus
from control_center.backends.gate.bridge import GateBridge
from control_center.backends.gate.releases import FileReleases
from control_center.backends.mock.chat import MockLeadChat
from control_center.backends.mock.engine import MockPipelineEngine
from control_center.backends.mock.gate import MockApprovalGate
from control_center.backends.mock.memory import MockMemory
from control_center.backends.mock.releases import MockReleases
from control_center.backends.mock.status import MockStatusAggregator
from control_center.backends.mock.world import MockWorld, build_world
from control_center.backends.protocols import Backends, LeadChat, Releases, StatusAggregator
from control_center.events import EventBus

STANDIN_WORD_DELAY_SECONDS = 0.06
"""Pause between streamed words on the stand-in, as the mock chat streams (8.1)."""


def build_mock_backends(
    gate_socket: Path | None = None, engine: str = "mock", *, live: bool = False
) -> tuple[Backends, MockWorld]:
    """Build the backends over one fresh world. The world is returned for the activity loop.

    Args:
        gate_socket: The real gate's socket (`BRAIN_BACKENDS=gate`); None for the mock gate.
        engine: "standin" runs web chat and the Models page on the pipeline engine in-process,
            on the Phase 2 stand-in model (decision 217); "mock" keeps them on the mocks.
        live: Start from an empty world with no fixture data (decision 222).

    Returns:
        The backends and their world.
    """
    bus = EventBus()
    world = build_world(bus, live=live)
    gate = (
        MockApprovalGate(world)
        if gate_socket is None
        else GateBridge(world, GateClient(gate_socket))
    )
    releases: Releases = (
        MockReleases(bus, live=live)
        if gate_socket is None
        else FileReleases(GateClient(gate_socket))
    )
    chat: LeadChat = MockLeadChat(world)
    status: StatusAggregator = MockStatusAggregator(world)
    if engine == "standin":
        settings = LoopSettings(word_delay_s=STANDIN_WORD_DELAY_SECONDS)
        standin = build_standin(StandInOptions(settings=settings))
        chat = EngineLeadChat(standin.endpoints, bus)
        status = EngineStatus(world, standin)
    backends = Backends(
        gate=gate,
        engine=MockPipelineEngine(world),
        status=status,
        chat=chat,
        memory=MockMemory(world),
        releases=releases,
        bus=bus,
    )
    return backends, world
