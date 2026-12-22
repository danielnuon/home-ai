---
id: ig40-merged-commit
kind: feature
risk: R2
priority: 6
steps: 70
minutes: 45
data_class: public
depends_on: [ig39-merge-guard]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_ig40_merged_commit.py
checks:
  - python -m pytest -q tests/aiplatform/test_ig40_merged_commit.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_ig40_merged_commit.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_ig40_merged_commit.py
---
# Ask GitHub whether a recorded pull request has merged

## Goal
Add one public method to class `GitHub` in scripts/local-coder/github_client.py, after `merge`: `merged_commit(self, number: int, branch: str, sha: str) -> str | None`. It finds a merge whose reply was lost. (Methods are not pinned, so a new public method is fine.) Give it a docstring in the style of `merge`.
- `data = self._request("GET", f"/repos/{self.repo}/pulls/{_number(number)}", None, 200)`.
- `merged` is exactly False: return None.
- Raise `GitHubError(200, "unexpected merged pull request")` unless `merged` is exactly True, `base.ref` is "main", `head.ref` equals `branch` and `head.sha` equals `sha`. Read `base` and `head` with `_field`.
- Return `_sha(data.get("merge_commit_sha"))`.

Create tests/aiplatform/test_ig40_merged_commit.py using `_make_github` and `GitHubError` from tests.aiplatform.test_factory_github_pr. Start from one good merged reply for PR 7, branch "local/t7", head "a" * 40, merge commit "b" * 40. Tests:
- The good reply returns "b" * 40 with exactly one call, a GET of /repos/owner/repo/pulls/7.
- `merged` False returns None, even with a `merge_commit_sha` set (GitHub sets a test merge there).
- One change each raises GitHubError: `merged` missing, None, "true" or 1; `base.ref` "release"; `head.ref` "local/other"; `head.sha` "c" * 40; `base` None; `head` None; `merge_commit_sha` None or "short".
- A 404 reply raises GitHubError with status 404. Numbers 0, -1 and True raise with no call.

## Read only these
- `sed -n 153,170p scripts/local-coder/github_client.py`
- `sed -n '/    def merge(/,/^def _filename/p' scripts/local-coder/github_client.py`
- `sed -n 1,46p tests/aiplatform/test_factory_github_pr.py`

## Boundaries
Only the listed paths. Standard library only. No network, no real token, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py. Keep every existing public docstring, signature and constant: they are pinned. New names start with `_` unless this spec says otherwise. No error message may hold the token or a response body.

## Done when
All checks pass.
