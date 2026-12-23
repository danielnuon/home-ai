---
id: rfs1-card-store
kind: feature
risk: R1
priority: 66
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/inference/selector/store.py
  - tests/aiplatform/test_rfs1_card_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfs1_card_store.py
  - ruff check src/aiplatform/inference/selector/store.py tests/aiplatform/test_rfs1_card_store.py
  - ruff format --check src/aiplatform/inference/selector/store.py tests/aiplatform/test_rfs1_card_store.py
  - mypy --follow-imports=silent src/aiplatform/inference/selector/store.py
  - pydoclint src/aiplatform/inference/selector/store.py
---
# Model selector: keep benchmark cards on disk

## Goal
Create src/aiplatform/inference/selector/store.py with `VERSION = 1`, `MAX_BYTES = 2_000_000`, and
- `cards_to_json(cards: Sequence[Card], measured: str) -> str`: `{"version", "measured", "cards"}` with every `Card` field, `family` as its string, sorted keys, one final newline. The int keys of `aggregate_tps` and `pass_at` become strings in JSON.
- `cards_from_json(text: str) -> tuple[list[Card], str]`: the inverse. Raise `ValueError` for text over MAX_BYTES, another version (True is refused), a `measured` that is not an ISO time with an offset, unknown or missing card fields, an unknown family, a wrong type, a bool where a number belongs, NaN or an infinity, a negative number, `score` or a `pass_at` rate outside 0 to 1, a non-positive attempt or stream count, or two cards for one candidate and family.
- `save_cards(path: Path, cards: Sequence[Card], measured: str) -> None`: atomic replace in the same folder, no temporary file left on failure.

## Tests
Create tests/aiplatform/test_rfs1_card_store.py:
- Round trip of a card with every field set and of a default card; int keys come back as ints.
- Hypothesis (at most 100 examples): valid cards survive the round trip.
- One case per refusal, including `NaN` in the text and a duplicate card.
- `save_cards` replaces an older file; when `os.replace` raises, the old file stays and no temporary file is left.

## Read only these
- `sed -n 15,65p src/aiplatform/inference/selector/bench.py`
- `sed -n 15,35p src/aiplatform/inference/families.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
