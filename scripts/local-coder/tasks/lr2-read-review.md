---
id: lr2-read-review
kind: feature
risk: R2
priority: 6
steps: 60
minutes: 40
data_class: public
depends_on: [lr1-candidates]
allowed_paths:
  - scripts/local-coder/local_review.py
  - tests/aiplatform/test_lr2_read_review.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr2_read_review.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/local_review.py tests/aiplatform/test_lr2_read_review.py
  - ruff format --check scripts/local-coder/local_review.py tests/aiplatform/test_lr2_read_review.py
  - mypy --follow-imports=silent scripts/local-coder/local_review.py
---
# Local reviewer: read the verdict from a review patch

## Goal
In scripts/local-coder/local_review.py, write the bodies of `verdict_text` and `read_review`. Each body is now `_ = ...` plus `_not_written(...)`: replace both lines, keep the docstring, which is the contract. Leave the stubs of other tasks alone.

The patch comes from an agent that read untrusted text, so it is outside input. `read_review` never raises, whatever the patch holds.

- Add `import re`, `import diffcheck`, `import verdict` (siblings, plain imports), and `import review_job` if it is not there.
- `diffcheck.parse_diff(patch)` returns one object per file with `path: str`, `created: bool` and `added: list[tuple[int, str]]` (line number, text). It ignores file modes, so check the mode yourself: the line after `diff --git a/review/verdict.md b/review/verdict.md` must be exactly `new file mode 100644` or `new file mode 100755`. Search with `re.MULTILINE`, anchor both lines, and build the header from `re.escape` and `review_job.VERDICT_PATH`.
- `verdict.parse_verdict(text)` returns an object with `verdict`, `findings` (each `file`, `line`, `severity`, `why`) and `probes`, or raises `ValueError`. `verdict.blocks(parsed, 0)` returns a bool.
- Error texts are fixed words that never quote the patch: `"the review wrote no verdict file"` for a missing, repeated, not created or empty file, `"the verdict is not a plain file"` for a wrong mode. A `parse_verdict` error is kept as it is, cut to `MAX_ERROR`.

## Tests
Create tests/aiplatform/test_lr2_read_review.py. Import the module like this at the top of the test file:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr  # noqa: E402
```
Write a helper `patch(text, mode="100644", path="review/verdict.md")` that returns a git patch creating the file: the `diff --git` line, `new file mode <mode>`, `index 0000000..1111111`, `--- /dev/null`, `+++ b/<path>`, `@@ -0,0 +1,<n> @@`, then every line with `+` in front. A verdict is a fenced `json` block with `verdict`, `findings` and `probes`.
- An approving verdict gives `verdict` "approve", `blocks` False, `findings` [], `error` "".
- A "changes" verdict with one blocking finding gives `blocks` True and exactly that finding as a dict.
- `meta` values are copied; missing ones are None. The record has exactly the ten keys the docstring names.
- An extra file before the verdict in the patch is ignored.
- Parametrized, each gives `verdict` "none", `blocks` None, `findings` [] and a non-empty `error`: an empty patch, mode 120000 (a link), mode 160000, the same file twice, text that is not a verdict, only another path, a patch that modifies an existing review/verdict.md.
- One probe in the verdict gives `probes` 1.
- An error longer than 200 characters is cut to 200 (monkeypatch `lr.verdict.parse_verdict` to raise `ValueError("x" * 500)`).

## Read only these
- `sed -n '/^def verdict_text/,/^def frontier_records/p' scripts/local-coder/local_review.py`
- `sed -n '/^def parse_verdict/,/^def blocks/p' scripts/local-coder/verdict.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
