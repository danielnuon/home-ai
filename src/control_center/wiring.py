"""Which implementation of each backend Brain uses. The only place that names the mocks."""

from pathlib import Path

from aiplatform.approval_gate.client import GateClient
from control_center.backends.gate.bridge import GateBridge
from control_center.backends.mock.chat import MockLeadChat
from control_center.backends.mock.engine import MockPipelineEngine
from control_center.backends.mock.gate import MockApprovalGate
from control_center.backends.mock.memory import MockMemory
from control_center.backends.mock.status import MockStatusAggregator
from control_center.backends.mock.world import MockWorld, build_world
from control_center.backends.protocols import Backends
from control_center.events import EventBus


def build_mock_backends(gate_socket: Path | None = None) -> tuple[Backends, MockWorld]:
    """Build the backends over one fresh world. The world is returned for the activity loop.

    Args:
        gate_socket: The real gate's socket (`BRAIN_BACKENDS=gate`); None for the mock gate.

    Returns:
        The backends and their world.
    """
    bus = EventBus()
    world = build_world(bus)
    gate = (
        MockApprovalGate(world)
        if gate_socket is None
        else GateBridge(world, GateClient(gate_socket))
    )
    backends = Backends(
        gate=gate,
        engine=MockPipelineEngine(world),
        status=MockStatusAggregator(world),
        chat=MockLeadChat(world),
        memory=MockMemory(world),
        bus=bus,
    )
    return backends, world
