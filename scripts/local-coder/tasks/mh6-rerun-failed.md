---
id: mh6-rerun-failed
kind: feature
risk: R2
priority: 7
steps: 55
minutes: 40
data_class: public
gates: [done:wp7-failed-jobs]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_mh6_rerun_failed.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh6_rerun_failed.py tests/aiplatform/test_wp7_failed_jobs.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_mh6_rerun_failed.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_mh6_rerun_failed.py
  - mypy --follow-imports=silent scripts/local-coder/github_client.py
---
# GitHub: run the failed jobs again

## Goal
Add a public method to class `GitHub` in scripts/local-coder/github_client.py, after `failed_jobs`:

`def rerun_failed(self, sha: str) -> None:` with a docstring in the style of `failed_jobs`
1. `sha` goes through `_sha` first. Read the check runs the way `failed_jobs` does, with the same refusals (share one private helper `_runs(sha)` that returns the list of runs; `failed_jobs` must behave as before).
2. Keep runs whose `app` is a dict with `slug` "github-actions", whose `head_sha` is `sha`, and whose `status` is "completed" with a `conclusion` other than "success", "skipped" and "neutral". From each `details_url` take the run id with `re.fullmatch(re.escape(f"https://github.com/{self.repo}/actions/runs/") + r"([0-9]{1,20})/job/[0-9]{1,20}", url)`. A url of any other shape raises `GitHubError(200, "invalid check run link")`: it is outside text and must never reach a request.
3. No such run: raise `GitHubError(200, "no failed run")`.
4. For each different id, in ascending order: `self._request("POST", f"/repos/{self.repo}/actions/runs/{id}/rerun-failed-jobs", None, 201)`. The token may lack this right; the error of `_request` then comes out.

## Tests
Create tests/aiplatform/test_mh6_rerun_failed.py.
Use `_make_github` and `GitHubError` from tests.aiplatform.test_factory_github_pr.
- Two failed jobs of run 7 and one of run 12: exactly one POST for 7, then one for 12, and one GET.
- A run in progress, a success, another app and another `head_sha` are left out; when only those exist: "no failed run" and no POST.
- Refused with no POST: `details_url` missing, None, of another repository, with "http:", with "/../", with a query, with a line break at the end.
- A 403 on the POST raises GitHubError with status 403, and the token is not in its text.
- A short sha: ValueError or GitHubError as `_sha` raises, and no request at all.

## Read only these
- `sed -n '/    def failed_jobs(/,/    def merge(/p' scripts/local-coder/github_client.py`
- `sed -n '/    def check_state(/,/^    def merge(/p' scripts/local-coder/github_client.py | head -40`
- `sed -n '/^def _sha/,/^class /p' scripts/local-coder/github_client.py`
- `sed -n '/^def _make_github/,/^def /p' tests/aiplatform/test_factory_github_pr.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
