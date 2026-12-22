---
id: rj1f-review-markdown-ticks
kind: fix
priority: 25
steps: 50
minutes: 25
data_class: public
allowed_paths:
  - scripts/local-coder/review_job.py
  - tests/aiplatform/test_review_job_markdown.py
checks:
  - python -m pytest -q tests/aiplatform/test_review_job_markdown.py tests/aiplatform/test_factory_contracts.py
  - python -m pytest -q tests/aiplatform -k review_job
  - ruff check scripts/local-coder/review_job.py tests/aiplatform/test_review_job_markdown.py
  - ruff format --check scripts/local-coder/review_job.py tests/aiplatform/test_review_job_markdown.py
---
# Review job: Markdown backticks in the review spec body

## Goal
`review_spec` in `scripts/local-coder/review_job.py` writes a Markdown spec for the local
reviewer, but the body text (the f-string assigned to `body`) uses reStructuredText double
backticks, for example ``` ``git diff {base}..HEAD`` ``` and ``` ``verdict`` ```. In Markdown
those render as literal doubled ticks. In the `body` f-string only, replace every pair of
double backticks with single backticks (`` `git diff {base}..HEAD` ``, `` `verdict` ``, and so
on). Do not change any docstring, signature, constant or the front matter; they are pinned.
NEVER edit `tests/aiplatform/test_factory_contracts.py`.

## Read only these
- `grep -n "def review_spec" -A60 scripts/local-coder/review_job.py`

## Tests (`tests/aiplatform/test_review_job_markdown.py`, about 3)
Import with `sys.path.insert(0, "scripts/local-coder")` then `import review_job`.
1. `review_spec("t1", "abcd1234", "T", "body", "ok")` has no "``" anywhere after the front
   matter's closing `---` line.
2. It contains `` `git diff abcd1234..HEAD` `` (single backticks).
3. It still ends with exactly one newline when `spec_body` and `checks_note` end in blank lines.
