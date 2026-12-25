"""A bench over an injected solver that measures through callable functions (spec 8.6, 25.4).

`SuiteBench` does not load a model itself; it receives a solver, a speed reader, and a clock
via its constructor, then drives ``run_suite`` and returns benchmark cards.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from aiplatform.inference.families import SPECS, Family
from aiplatform.inference.selector.bench import Card
from aiplatform.inference.selector.candidates import Candidate
from aiplatform.inference.selector.suites import Item, run_suite


@dataclass(frozen=True)
class Speed:
    """Hardware speed measurements for one candidate and family.

    Attributes:
        decode_tps: Decode throughput in tokens per second.
        prefill_tps: Prefill throughput in tokens per second.
        errors: Error count over repeated runs.
        effective_context: Longest context within 10 % of the 16 k score.
    """

    decode_tps: float
    prefill_tps: float
    errors: int
    effective_context: int


class SuiteBench:
    """Bench that drives ``run_suite`` with caller-injected functions."""

    def __init__(
        self,
        suites: Mapping[Family, list[Item]],
        solver: Callable[[Candidate, Family], Callable[[Item, int], str]],
        speed: Callable[[Candidate, Family], Speed],
        clock: Callable[[], float],
        attempts: tuple[int, ...] = (1, 3),
    ) -> None:
        """Create a SuiteBench with the given suites and callables."""
        for family, items in suites.items():
            if not items:
                raise ValueError(f"empty suite for {family}")
        for a in attempts:
            if a < 1:
                raise ValueError("attempts must be at least 1")
        if not attempts:
            raise ValueError("attempts must not be empty")
        for items in suites.values():
            seen_ids: set[str] = set()
            for item in items:
                if item.id in seen_ids:
                    raise ValueError(f"duplicate item id: {item.id}")
                seen_ids.add(item.id)
        self.suites = dict(suites)
        self.solver = solver
        self.speed = speed
        self.clock = clock
        self.attempts = attempts

    def measure(self, candidate: Candidate, family: Family) -> Card | None:
        """Measure the candidate on a family, returning a card or None."""
        items = self.suites.get(family)
        if items is None:
            return None
        spd = self.speed(candidate, family)
        if spd.errors > 0 or spd.decode_tps < SPECS[family].min_decode_tps:
            return Card(
                candidate=candidate.name,
                family=family,
                score=0.0,
                decode_tps=spd.decode_tps,
                prefill_tps=spd.prefill_tps,
                errors=spd.errors,
                effective_context=spd.effective_context,
                pass_at={},
                gpu_seconds_per_item=0.0,
            )
        base_solve = self.solver(candidate, family)
        error_count = 0

        def wrapped_solve(item: Item, n: int) -> str:
            nonlocal error_count
            try:
                return base_solve(item, n)
            except KeyboardInterrupt:
                raise
            except Exception:  # noqa: BLE001
                error_count += 1
                return ""

        start = self.clock()
        result = run_suite(items, wrapped_solve, self.attempts)
        elapsed = self.clock() - start
        gpu_seconds_per_item = elapsed / (len(items) * max(self.attempts))
        gpu_seconds_per_item = max(gpu_seconds_per_item, 0.001)
        return Card(
            candidate=candidate.name,
            family=family,
            score=result.score,
            decode_tps=spd.decode_tps,
            prefill_tps=spd.prefill_tps,
            errors=error_count,
            effective_context=spd.effective_context,
            pass_at=result.pass_at,
            gpu_seconds_per_item=gpu_seconds_per_item,
        )
