"""What a benchmark records for one candidate and family (spec 8.6, 8.8, 25.4).

A `Card` is the benchmark card of 8.6: hardware results, the family suite result and the token
profile. Cards come from a `Bench`. On the Mac the bench drives the worker in mode B on the
chosen engine; until Phase 0a has measured this Mac, `StubBench` returns the cards it is given,
so the plan rules can be tested and the first plan drafted as a placeholder (decision 213).
"""

from dataclasses import dataclass, field
from typing import Protocol

from aiplatform.inference.families import Family
from aiplatform.inference.selector.candidates import Candidate

STREAM_COUNTS = (1, 2, 4, 8)
SPECULATIVE_MODES = ("off", "prompt_lookup", "mtp")
REASONING_LEVELS = ("off", "low", "high")


@dataclass(frozen=True)
class Card:
    """One candidate on one family.

    Attributes:
        candidate: The catalog name.
        family: The family measured.
        score: The family suite score, normalized 0 to 1 (at the chosen reasoning level).
        decode_tps: Single-stream decode at the family's context target.
        prefill_tps: Prefill at the context target.
        errors: Errors over repeated runs; any error fails the hardware gate.
        engine: The engine measured (8.5).
        effective_context: Longest length within 10% of the 16k score (decision 87).
        aggregate_tps: Aggregate decode by stream count (8.8.5).
        speculative_tps: Decode by speculative mode; quality by mode in ``speculative_score``.
        speculative_score: Suite score by speculative mode.
        reasoning_score: Suite score by reasoning level (8.8.2).
        pass_at: First-pass gate rate by attempt count (8.9.1).
        gpu_seconds_per_item: GPU time per suite item at one attempt.
    """

    candidate: str
    family: Family
    score: float
    decode_tps: float
    prefill_tps: float = 0.0
    errors: int = 0
    engine: str = "mlx-lm"
    effective_context: int = 0
    aggregate_tps: dict[int, float] = field(default_factory=dict)
    speculative_tps: dict[str, float] = field(default_factory=dict)
    speculative_score: dict[str, float] = field(default_factory=dict)
    reasoning_score: dict[str, float] = field(default_factory=dict)
    pass_at: dict[int, float] = field(default_factory=dict)
    gpu_seconds_per_item: float = 1.0

    def gate_rate_per_gpu_hour(self) -> float:
        """First-pass gate rate per GPU-hour at the best measured attempt count (8.2 step 4)."""
        if not self.pass_at:
            return self.score * 3600 / self.gpu_seconds_per_item
        return max(
            rate * 3600 / (self.gpu_seconds_per_item * k) for k, rate in self.pass_at.items()
        )


class Bench(Protocol):
    """Measures a candidate on a family."""

    def measure(self, candidate: Candidate, family: Family) -> Card | None:
        """The card, or None when the candidate was not run on that family."""
        ...


@dataclass
class StubBench:
    """Returns cards given to it; stands in for the Mac until Phase 0a (decision 213)."""

    cards: dict[tuple[str, Family], Card]

    def measure(self, candidate: Candidate, family: Family) -> Card | None:
        """The stored card."""
        return self.cards.get((candidate.name, family))
