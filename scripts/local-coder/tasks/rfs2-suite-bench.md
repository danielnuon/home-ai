---
id: rfs2-suite-bench
kind: feature
risk: R1
priority: 66
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/inference/selector/suite_bench.py
  - tests/aiplatform/test_rfs2_suite_bench.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfs2_suite_bench.py
  - ruff check src/aiplatform/inference/selector/suite_bench.py tests/aiplatform/test_rfs2_suite_bench.py
  - ruff format --check src/aiplatform/inference/selector/suite_bench.py tests/aiplatform/test_rfs2_suite_bench.py
  - mypy --follow-imports=silent src/aiplatform/inference/selector/suite_bench.py
  - pydoclint src/aiplatform/inference/selector/suite_bench.py
---
# Model selector: a bench over an injected solver

## Goal
Create src/aiplatform/inference/selector/suite_bench.py. `StubBench` only returns cards it is given; this one measures through functions the caller injects. It loads no model itself.
- Frozen dataclass `Speed(decode_tps: float, prefill_tps: float, errors: int, effective_context: int)`.
- `class SuiteBench` with `__init__(self, suites: Mapping[Family, list[Item]], solver: Callable[[Candidate, Family], Solver], speed: Callable[[Candidate, Family], Speed], clock: Callable[[], float], attempts: tuple[int, ...] = (1, 3))` and `measure(self, candidate: Candidate, family: Family) -> Card | None`, so it satisfies `Bench`.
- `measure` returns None when the family has no suite. Otherwise it reads the speed first. When `errors` is above 0 or the decode speed is below `SPECS[family].min_decode_tps`, it returns a card with score 0.0 and does not run the suite, because the hardware gate has already failed.
- Otherwise it runs `run_suite(items, solve, attempts)`, times it with `clock`, and returns a card with the suite's score and `pass_at`, the four speed values, and `gpu_seconds_per_item` as the elapsed time divided by `len(items) * max(attempts)` (at least 0.001).
- An exception from the solver counts as one error and an empty answer for that attempt; the suite goes on. `KeyboardInterrupt` propagates.
- The constructor refuses an empty suite, repeated item ids and attempts below 1 with `ValueError`.

## Tests
Create tests/aiplatform/test_rfs2_suite_bench.py:
Use small made-up items whose scorer checks for a word, and a scripted clock.
- A perfect solver scores 1.0 with the right seconds per item; one that succeeds only on attempt 2 has score 0.0, `pass_at[1] == 0.0` and `pass_at[3] == 1.0`.
- A slow candidate and one with errors get score 0.0 and the solver is never called.
- A solver that raises once gives a card with `errors == 1`, which `plan.passes_gates` refuses.
- No suite gives None; each bad constructor argument is refused.
- `select` accepts the cards of a run over all families (reuse the catalog helper of tests/aiplatform/test_inference_selector.py).

## Read only these
- `sed -n 1,82p src/aiplatform/inference/selector/bench.py`
- `sed -n '/^class Item/,/^def tool_call/p;/^def run_suite/,$p' src/aiplatform/inference/selector/suites.py`
- `sed -n '/^def passes_gates/,/^def eligible/p' src/aiplatform/inference/selector/plan.py`
- `sed -n 1,70p tests/aiplatform/test_inference_selector.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
