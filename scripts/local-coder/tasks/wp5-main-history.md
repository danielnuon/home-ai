---
id: wp5-main-history
kind: feature
risk: R2
priority: 6
steps: 60
minutes: 40
data_class: public
gates: [done:ig41-lost-merge-reply]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_wp5_main_history.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp5_main_history.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_wp5_main_history.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_wp5_main_history.py
  - mypy --follow-imports=silent scripts/local-coder/github_client.py
---
# List main's recent commits with their CI state

## Goal
`main_watch.response` needs main's recent commits, newest first, as `(commit, first parent, state)` with `state` "green", "red" or "pending". Nothing reads them from GitHub yet. Add a private method to class `GitHub` in scripts/local-coder/github_client.py, after `main_sha`:

`def _main_history(self) -> list[tuple[str, str, str]]:` with the one-line docstring `"""Main's commits, newest first, down to the first green one."""`
1. `data = self._request("GET", f"/repos/{self.repo}/commits?sha={self.main_sha()}&per_page=30", None, 200)`. When it is not a list of 1 to 30 dicts, raise `GitHubError(200, "invalid commit list")`.
2. The first entry's `sha` must be that same main commit, else raise `GitHubError(200, "main changed while reading")`.
3. For each entry in order: `sha` through `_sha`; the first parent is `_sha` of the first dict in `parents`, or `""` when `parents` is an empty list; anything else raises `GitHubError(200, "invalid commit list")`. The parent of each entry must be the next entry's `sha` while the list goes on: main has one line of squash merges, and a merge commit's side line would be wrong here. When it is not, stop and return what was read so far, that entry included.
4. The state from `self.check_state(sha)`: "success" is "green", "failure" is "red", "pending" and "missing" are "pending". Stop after the first green entry, so at most one request more than the red window needs is sent.

## Tests
Create tests/aiplatform/test_wp5_main_history.py with a small fake transport written the way `Remote` in tests/aiplatform/test_remote_merge_guard.py is. It answers the main ref, the commit list and the check runs (a run has `id`, `name` "ci", `status`, `conclusion`, `head_sha` and `app` with `slug` "github-actions").
- Head green: one row, exactly one check-runs request.
- Red, red, green, green: three rows, newest first, with the right parents.
- A run in progress and a commit without runs are both "pending".
- The root commit has parent "".
- A break in the parent line ends the list with that entry.
- Refused: a reply that is a dict, an empty list, 31 entries, an entry without `sha`, a short sha, `parents` missing, another first commit than main's.
- `main_watch.response(gh._main_history(), <main>, <factory shas>)` works on the red, red, green case: read its docstring for what to expect.

## Read only these
- `sed -n '/    def check_state(/,/    def merge(/p' scripts/local-coder/github_client.py`
- `sed -n '/    def main_sha(/,/^def _review_target/p' scripts/local-coder/github_client.py`
- `sed -n '/^def _checks/,/^def /p' scripts/local-coder/github_client.py`
- `sed -n '/^def _sha/,/^def /p' scripts/local-coder/github_client.py`
- `sed -n '/^def response/,$p' scripts/local-coder/main_watch.py`
- `sed -n 1,85p tests/aiplatform/test_remote_merge_guard.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no Docker, no git, no model, no new packages, only made-up values.

## Done when
All checks pass.
