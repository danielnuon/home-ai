---
id: rj1-review-spec
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/review_job.py
  - tests/aiplatform/test_factory_review_spec.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_review_spec.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_job.py tests/aiplatform/test_factory_review_spec.py
  - ruff format --check scripts/local-coder/review_job.py tests/aiplatform/test_factory_review_spec.py
---
# Review job: write `review_id` and `review_spec`

## Goal
Write the bodies of `review_id` and `review_spec` in `scripts/local-coder/review_job.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `outcome` and `rework_spec` as they are (tasks rj2-rj3).
Create `tests/aiplatform/test_factory_review_spec.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/review_job.py` (constants).
- `sed -n '/^def review_id(/,/^def outcome(/p' scripts/local-coder/review_job.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Parse your own output in tests with the queue's parser: `sys.path.insert(0, str(_PATH.parent)); import task_queue; task_queue.parse_front(text)`.
## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "review_job.py"
_SPEC = importlib.util.spec_from_file_location("review_job_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
rj = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rj
_SPEC.loader.exec_module(rj)
```

## Tests to write
1. `review_id("abc")` is `"rv-abc"`; a 64-char id gives a 64-char result starting `rv-`; a cut that would end in `-` drops the trailing dashes.
2. `review_spec("mu1-changed-lines", "abc1234", "Write it", "## Goal\nX\n", "3 checks passed")` parses with `task_queue.parse_front` to `id == "rv-mu1-changed-lines"`, `job == "review"`, `persona == "qa-3-redline"`, `depends_on == ["mu1-changed-lines"]`, `allowed_paths == ["review/verdict.md"]`, `checks == ["test -s review/verdict.md"]`.
3. The body contains `git diff abc1234..HEAD`, the title line `# Review mu1-changed-lines: Write it`, the spec body and the checks note verbatim, and the four section headings in the docstring's order.
4. The text ends with exactly one newline.
5. A spec body containing a line `---` does not break the front matter (still parses the same).

## Done when
Every command under `checks` passes.
