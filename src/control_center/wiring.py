"""Which implementation of each backend Brain uses. The only place that names the mocks."""

from aiplatform.pipeline_engine.lead_loop import LoopSettings
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from control_center.backends.engine.chat import EngineLeadChat
from control_center.backends.engine.status import EngineStatus
from control_center.backends.mock.chat import MockLeadChat
from control_center.backends.mock.engine import MockPipelineEngine
from control_center.backends.mock.gate import MockApprovalGate
from control_center.backends.mock.memory import MockMemory
from control_center.backends.mock.status import MockStatusAggregator
from control_center.backends.mock.world import MockWorld, build_world
from control_center.backends.protocols import Backends, LeadChat, StatusAggregator
from control_center.events import EventBus

STANDIN_WORD_DELAY_SECONDS = 0.06
"""Pause between streamed words on the stand-in, as the mock chat streams (8.1)."""


def build_mock_backends(engine: str = "mock") -> tuple[Backends, MockWorld]:
    """Build the mocks over one fresh world. The world is returned for the activity loop.

    With `engine` "standin", web chat and the Models page run on the pipeline engine in-process,
    on the Phase 2 stand-in model (decision 217); the rest stays on the mocks.
    """
    bus = EventBus()
    world = build_world(bus)
    chat: LeadChat = MockLeadChat(world)
    status: StatusAggregator = MockStatusAggregator(world)
    if engine == "standin":
        settings = LoopSettings(word_delay_s=STANDIN_WORD_DELAY_SECONDS)
        standin = build_standin(StandInOptions(settings=settings))
        chat = EngineLeadChat(standin.endpoints, bus)
        status = EngineStatus(world, standin)
    backends = Backends(
        gate=MockApprovalGate(world),
        engine=MockPipelineEngine(world),
        status=status,
        chat=chat,
        memory=MockMemory(world),
        bus=bus,
    )
    return backends, world
