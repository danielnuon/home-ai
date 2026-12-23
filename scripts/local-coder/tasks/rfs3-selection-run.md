---
id: rfs3-selection-run
kind: feature
risk: R1
priority: 67
steps: 70
minutes: 45
data_class: public
depends_on: [rfs1-card-store]
allowed_paths:
  - src/aiplatform/inference/selector/run.py
  - tests/aiplatform/test_rfs3_selection_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfs3_selection_run.py
  - ruff check src/aiplatform/inference/selector/run.py tests/aiplatform/test_rfs3_selection_run.py
  - ruff format --check src/aiplatform/inference/selector/run.py tests/aiplatform/test_rfs3_selection_run.py
  - mypy --follow-imports=silent src/aiplatform/inference/selector/run.py
  - pydoclint src/aiplatform/inference/selector/run.py
---
# Model selector: one run from candidates to a report

## Goal
Create src/aiplatform/inference/selector/run.py. A run only reports. It never writes `models.lock`: a new plan is the Owner's decision.
- Frozen dataclass `RunInput(candidates: tuple[Candidate, ...], policy: SourcePolicy, vendor_files: Mapping[str, dict[str, str]], families: tuple[Family, ...], settings: SelectorSettings)`; `vendor_files` is by candidate name.
- `run_selection(given: RunInput, bench: Bench, folder: Path, now: Callable[[], datetime], stop: Callable[[], bool]) -> dict[str, Any]`:
  - candidate names must be unique, else `ValueError`;
  - `admission_problems` comes first, and a name that is not in `vendor_files` is refused with "no vendor files to compare with" (never pass `{}`: a candidate that also has no template files would then be admitted); a refused candidate is never measured;
  - for each admitted candidate and family in the given order, ask `stop()` first and then `bench.measure`. After every card save all cards so far with `save_cards(folder / "cards.json", ...)`, so an interrupted run keeps its work;
  - build the report `{"version": 1, "started", "finished", "complete", "refused": {name: problems}, "measured": [[candidate, family, score]], "plan"}`. `plan` is `record(select(cards, catalog, settings))` when the run is complete, else None;
  - write the report atomically as `folder / "selection.json"` with sorted keys and return it.
- A run that `stop` ended early has `complete` False. Exceptions from the bench propagate after the cards so far were saved.

## Tests
Create tests/aiplatform/test_rfs3_selection_run.py:
Use `StubBench` with made-up cards, or a counting wrapper around it.
- A complete run writes both files, and the report's plan equals `record(select(...))`.
- A refused candidate is listed with its problems and never measured.
- A candidate with no template files and no vendor entry is refused.
- `stop` after two cards: `complete` False, `plan` None, two cards saved.
- A bench that raises on the third card leaves two saved cards and no new report; an older report stays.
- No file named models.lock appears in the folder. Repeated names are refused.

## Read only these
- `sed -n '/^class SourcePolicy/,$p' src/aiplatform/inference/selector/candidates.py`
- `sed -n '/^class SelectorSettings/,/^def fits/p;/^def select(/,/^def _choose/p' src/aiplatform/inference/selector/plan.py`
- `grep -n '^def ' -A3 src/aiplatform/inference/selector/store.py`
- `sed -n 1,70p tests/aiplatform/test_inference_selector.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
