"""The Models page on the Phase 2 inference layer (spec 7.2, Models; 8.2 to 8.8).

The pool mode, what is loaded, switches, the family assignments and the call figures come from
the engine's arbiter, ``models.lock`` and ledger. The parts that need measurements Phase 0a has
not made yet (the token panel, candidates, selection runs) stay on the mock until R-28.
"""

from aiplatform.inference.families import Family
from aiplatform.pipeline_engine.standin import StandInEngine
from control_center.backends.mock.status import MockStatusAggregator
from control_center.backends.mock.world import MockWorld
from control_center.contract.common import Metric, StatusLabel
from control_center.contract.status import FamilyAssignment, ModelsOverview, PoolState

MODE_WORDS = {"L": "Mode L", "S": "Mode S", "I": "Mode I", "B": "Mode B", "F": "Mode F"}


class EngineStatus(MockStatusAggregator):
    """The mock status aggregator, with the Models page read from the inference layer."""

    def __init__(self, world: MockWorld, engine: StandInEngine) -> None:
        """Read pool, lock and ledger from `engine`; everything else from `world`."""
        super().__init__(world)
        self._engine = engine

    def pool_state(self) -> PoolState:
        """The pool's mode and the models the lock keeps resident, for the System page.

        Changing the mode from Brain is not wired to the arbiter yet, so no options are offered.
        """
        arbiter = self._engine.arbiter
        mode = arbiter.mode.value
        return PoolState(
            mode=mode,  # type: ignore[arg-type]
            label=MODE_WORDS[mode],
            loaded=list(arbiter.lock.resident_set),
            can_end=False,
            options=[],
        )

    def models(self) -> ModelsOverview:
        """The Models page with live pool, assignments and call figures."""
        arbiter = self._engine.arbiter
        engine_name = self._engine.engine_name
        lock = arbiter.lock
        resident = StatusLabel(status="healthy", label="Resident")
        batch = StatusLabel(status="in_progress", label="Batch")
        pins = self._world.ops.pins
        assignments = [
            FamilyAssignment(
                family=family.value,
                model=lock.model_for(family),
                meta=f"{engine_name} · {lock.catalog[lock.model_for(family)].size_gb:g} GB",
                residency=resident if lock.model_for(family) in lock.resident_set else batch,
                pinned=family.value in pins,
            )
            for family in Family
        ]
        calls = self._engine.ledger.calls()
        answer = sum(int(str(c["answer_tokens"])) for c in calls)
        local = sum(1 for c in calls if c["local_or_cloud"] == "local")
        stats = [
            Metric(name="Model calls", value=str(len(calls))),
            Metric(name="Run locally", value=f"{local} of {len(calls)}"),
            Metric(name="Answer tokens", value=str(answer)),
            Metric(name="Switches this hour", value=str(arbiter.switches_last_hour())),
        ]
        return (
            super()
            .models()
            .model_copy(
                update={
                    "pool_mode": MODE_WORDS[arbiter.mode.value],
                    "resident": " + ".join(lock.resident_set),
                    "swaps_today": f"{arbiter.switches_last_hour()} this hour · plan ≤ 6",
                    "assignments": assignments,
                    "stats": stats,
                }
            )
        )
