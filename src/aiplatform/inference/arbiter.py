"""The arbiter: one pool mode at a time, inside 42GB, with few switches (spec 8.3 to 8.5).

| Mode | Loaded |
| --- | --- |
| L | the resident set (CONVERSE, EMBED, any co-resident models) |
| S | one specialist family's model plus EMBED, and the resident set too if everything fits; |
|   | otherwise ``fallback`` as well, so Owner chat still has a CONVERSE-capable model (8.5) |
| I | the image engine, ``fallback`` and EMBED |
| B | one candidate model, exclusive (selector runs) |
| F | ``fallback`` and EMBED (recovery) |

Entering S, I or B counts as a switch and is refused past ``models.pool.max_switches_per_hour``;
returning to L or F is never refused, because it is how the pool recovers. Before every switch the
arbiter computes the new set's weights and KV budgets and refuses a set over the pool, and the
engine itself is capped at the pool size (8.4), so the pool cannot pass 42GB.
"""

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from aiplatform.inference.engine import Engine
from aiplatform.inference.families import (
    GB,
    POOL_BYTES,
    WIRED_LIMIT_FLOOR_BYTES,
    WIRED_LIMIT_MB,
    Family,
)
from aiplatform.inference.lock import PROMPT_CACHE_BYTES, ModelsLock, footprint, model_bytes

SWITCH_HARD_LIMIT = 6
"""``policy.yaml`` hard limit on switches per hour (8.5)."""

IMAGE = "image"
"""The image engine's name in the pool (mode I)."""


class Mode(StrEnum):
    """The pool modes of 8.3."""

    L = "L"
    S = "S"
    I = "I"  # noqa: E741 - the spec's name for image mode
    B = "B"
    F = "F"


class SwitchRefused(RuntimeError):
    """A mode switch the arbiter will not make, with the reason."""


@dataclass(frozen=True)
class ArbiterSettings:
    """The settings the arbiter reads (``models.pool.*``, 8.5).

    Attributes:
        max_switches_per_hour: Switches into S, I or B allowed in a rolling hour.
        interactive_max_wait_s: Longest Owner wait before a batch window ends.
        image_gb: The image engine's memory in mode I.
        converse_capable: Specialist models that passed the CONVERSE gates.
    """

    max_switches_per_hour: int = 2
    interactive_max_wait_s: float = 180.0
    image_gb: float = 12.0
    converse_capable: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        """Refuse a switch cap above the hard limit."""
        if not 1 <= self.max_switches_per_hour <= SWITCH_HARD_LIMIT:
            raise ValueError(f"max_switches_per_hour must be 1 to {SWITCH_HARD_LIMIT}")


@dataclass
class ModeState:
    """What the pool holds now."""

    mode: Mode = Mode.F
    loaded: set[str] = field(default_factory=set)
    family: Family | None = None


class Arbiter:
    """Owns the pool: which models are loaded, in which mode."""

    def __init__(
        self,
        lock: ModelsLock,
        engine: Engine,
        settings: ArbiterSettings | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Bind the arbiter to a lock and an engine; nothing loads until `start`."""
        self.lock = lock
        self.engine = engine
        self.settings = settings or ArbiterSettings()
        self.clock = clock
        self.state = ModeState()
        self.switches: deque[float] = deque()
        self.history: list[tuple[Mode, Mode]] = []

    @property
    def mode(self) -> Mode:
        """The current mode."""
        return self.state.mode

    def wired_limit_check(self) -> dict[str, int | bool]:
        """Whether the boot job must raise the GPU wired limit (8.4), for the record."""
        working_set = self.engine.gpu_working_set_bytes()
        needed = working_set < WIRED_LIMIT_FLOOR_BYTES
        return {
            "working_set_bytes": working_set,
            "needed": needed,
            "wired_limit_mb": WIRED_LIMIT_MB,
        }

    def start(self) -> None:
        """Cap the engine at the pool size and enter mode L."""
        self.engine.set_memory_limit(POOL_BYTES)
        self.enter(Mode.L)

    def enter(self, mode: Mode, *, family: Family | None = None, candidate: str = "") -> None:
        """Switch to ``mode``; S needs a family and B a candidate."""
        target = self._target(mode, family, candidate)
        if self._bytes(target) > POOL_BYTES:
            raise SwitchRefused(f"mode {mode} would exceed the 42GB pool")
        if mode in (Mode.S, Mode.I, Mode.B) and not self._switch_allowed():
            raise SwitchRefused(
                "switch cap reached for this hour (models.pool.max_switches_per_hour)"
            )
        for name in sorted(self.state.loaded - target):
            self.state.loaded.discard(name)
            self.engine.unload(name)
        for name in sorted(target - self.state.loaded):
            self.engine.load(name, self._weights(name))
            self.state.loaded.add(name)
        self.history.append((self.state.mode, mode))
        self.state = ModeState(mode, target, family if mode is Mode.S else None)

    def serving_model(self, family: Family) -> str | None:
        """The loaded model that serves ``family`` now, or None to wait for its window."""
        assigned = self.lock.pins.get(family, self.lock.model_for(family))
        if assigned in self.state.loaded:
            return assigned
        if family is not Family.CONVERSE:
            return None
        loaded_specialist = next(
            (m for m in self.state.loaded if m in self.settings.converse_capable), None
        )
        if loaded_specialist:
            return loaded_specialist
        return self.lock.fallback if self.lock.fallback in self.state.loaded else None

    def owner_waiting(self, waited_s: float) -> bool:
        """End a batch window when the Owner would wait too long (8.5); True if it ended one."""
        if self.mode is Mode.L or waited_s <= self.settings.interactive_max_wait_s:
            return False
        self.enter(Mode.L)
        return True

    def switches_last_hour(self) -> int:
        """Switches into S, I or B in the rolling hour."""
        cutoff = self.clock() - 3600
        while self.switches and self.switches[0] < cutoff:
            self.switches.popleft()
        return len(self.switches)

    def _switch_allowed(self) -> bool:
        """Count the switch if it is within the cap."""
        if self.switches_last_hour() >= self.settings.max_switches_per_hour:
            return False
        self.switches.append(self.clock())
        return True

    def _target(self, mode: Mode, family: Family | None, candidate: str) -> set[str]:
        """The models mode ``mode`` holds."""
        embed = self.lock.model_for(Family.EMBED)
        fallback = self.lock.fallback
        if mode is Mode.L:
            return set(self.lock.resident_set)
        if mode is Mode.F:
            return {fallback, embed}
        if mode is Mode.I:
            return {IMAGE, fallback, embed}
        if mode is Mode.B:
            if candidate not in self.lock.catalog:
                raise SwitchRefused(f"unknown candidate {candidate!r}")
            return {candidate}
        if family is None:
            raise SwitchRefused("mode S needs a specialist family")
        assignment = self.lock.assignments[family]
        strong = assignment.strong_model
        specialist = strong if strong else self.lock.model_for(family)
        with_resident = {specialist, embed, *self.lock.resident_set}
        if self._bytes(with_resident) <= POOL_BYTES:
            return with_resident
        return {specialist, embed, fallback}

    def _weights(self, name: str) -> int:
        """Weights of a pool member."""
        if name == IMAGE:
            return int(self.settings.image_gb * GB)
        return model_bytes(self.lock, name)

    def _bytes(self, names: set[str]) -> int:
        """Weights plus KV budgets of a set, plus the prompt-cache budget."""
        models = [n for n in names if n != IMAGE]
        total = footprint(self.lock, models) if models else PROMPT_CACHE_BYTES
        return total + (self._weights(IMAGE) if IMAGE in names else 0)
