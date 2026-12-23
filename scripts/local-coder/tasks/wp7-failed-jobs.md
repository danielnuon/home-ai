---
id: wp7-failed-jobs
kind: feature
risk: R2
priority: 6
steps: 50
minutes: 40
data_class: public
depends_on: [wp5-main-history]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_wp7_failed_jobs.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp7_failed_jobs.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_wp7_failed_jobs.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_wp7_failed_jobs.py
  - mypy --follow-imports=silent scripts/local-coder/github_client.py
---
# List the CI jobs that failed on a commit

## Goal
When CI fails on a factory pull request, the factory needs to know which jobs failed, so it can repeat them. Add a public method to class `GitHub` in scripts/local-coder/github_client.py, after `check_state`:

`def failed_jobs(self, sha: str) -> list[str]:` with a docstring in the style of `check_state`
1. `sha` goes through `_sha` first. `data = self._request("GET", f"/repos/{self.repo}/commits/{sha}/check-runs?filter=latest&per_page={PAGE_SIZE}", None, 200)`.
2. When `data` is not a dict, `check_runs` is not a list of dicts, or `total_count` is not an int (True is not one) equal to the number of runs, raise `GitHubError(200, "incomplete check runs")`: more than one page never counts as read.
3. Keep runs whose `app` is a dict with `slug` "github-actions", whose `head_sha` is `sha` and whose `status` is "completed" with a `conclusion` other than "success", "skipped" and "neutral".
4. Return their names, sorted, each once, without "ci" (that job only sums up the others) and without "dependency audit" (`ci` does not wait for it, so it never explains a failed `ci`). A `name` that is not a string matching `[A-Za-z0-9 _().-]{1,60}` becomes "other": it is outside text.

## Tests
Create tests/aiplatform/test_wp7_failed_jobs.py using `_make_github` and `GitHubError` from tests.aiplatform.test_factory_github_pr.
- "test" and "ci" failed, "lint" succeeded, "motion" skipped, "x" neutral: `["test"]`, with exactly one GET.
- Conclusions "cancelled", "timed_out" and None on a completed run count as failed; a run in progress does not.
- "dependency audit" failed beside "test": `["test"]`. Only "dependency audit" failed: `[]`.
- Another app, or another `head_sha`: left out. Two runs with one name: named once. Order: sorted.
- A name with a backtick, a line break, 61 characters or None: "other".
- Refused: a list reply, `check_runs` missing or holding a string, `total_count` 2 with one run, `total_count` True with one run, a 404, a short sha (no call).

## Read only these
- `sed -n '/    def check_state(/,/    def merge(/p' scripts/local-coder/github_client.py`
- `sed -n '/^def _sha/,/^def /p' scripts/local-coder/github_client.py`
- `grep -n "^PAGE_SIZE" scripts/local-coder/github_client.py`
- `sed -n '/^def _make_github/,/^def /p' tests/aiplatform/test_factory_github_pr.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no Docker, no git, no model, no new packages, only made-up values.

## Done when
All checks pass.
