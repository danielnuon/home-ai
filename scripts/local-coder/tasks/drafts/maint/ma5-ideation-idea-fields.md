---
id: ma5-ideation-idea-fields
kind: feature
priority: 35
steps: 30
minutes: 20
data_class: public
allowed_paths:
  - tests/aiplatform/test_ideation_idea_fields.py
checks:
  - python -m pytest -q tests/aiplatform/test_ideation_idea_fields.py
  - ruff check tests/aiplatform/test_ideation_idea_fields.py
  - ruff format --check tests/aiplatform/test_ideation_idea_fields.py
---
# Ideation: validate Idea dataclass fields

## Goal
Write `tests/aiplatform/test_ideation_idea_fields.py` that validates the `Idea` dataclass
from `src/aiplatform/ideation/ideas.py` has all expected fields with correct types.
This is a contract test that pins the dataclass shape for downstream tasks.

## Read only these
- `sed -n '/^class Idea/,/^def /p' src/aiplatform/ideation/ideas.py` (Idea dataclass fields).

## Rules
- Standard library only. No network, no new files other than the test file.
- Import the `Idea` dataclass from `aiplatform.ideation.ideas`.
- Use `dataclasses.fields()` to inspect the fields.
- Each test is concrete: exact field names and expected types.

## Tests to write
1. `Idea` has exactly 15 fields.
2. The field names are: `id`, `slug`, `title`, `summary`, `state`, `data_class`,
   `cloud`, `paused`, `withdrawn`, `thread_id`, `parked_from`, `experiment_loops`,
   `pivots`, `readiness`, `created`, `updated`.
3. `id` is `str`.
4. `slug` is `str`.
5. `title` is `str`.
6. `summary` is `str`.
7. `state` is `str`.
8. `data_class` is `str`.
9. `cloud` is `bool`.
10. `paused` is `bool`.
11. `withdrawn` is `bool`.
12. `thread_id` is `str | None`.
13. `parked_from` is `str | None`.
14. `experiment_loops` is `int`.
15. `pivots` is `int`.
16. `readiness` is `dict[str, int] | None`.
17. `created` is `str`.
18. `updated` is `str`.
19. `Idea` is a frozen dataclass (immutable).
20. An `Idea` instance can be created with all required fields and is hashable.
