---
id: ig41-lost-merge-reply
kind: feature
risk: R2
priority: 6
steps: 70
minutes: 45
data_class: public
gates: [done:ig37-network-error, done:ig40-merged-commit]
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_integrator_repeated_pass.py
  - tests/aiplatform/test_ig41_lost_reply.py
checks:
  - python -m pytest -q tests/aiplatform/test_ig41_lost_reply.py tests/aiplatform/test_integrator_repeated_pass.py tests/aiplatform/test_factory_step.py tests/aiplatform/test_factory_integrator_main.py tests/aiplatform/test_integrator_progress.py tests/aiplatform/test_factory_contracts.py
  - mypy --follow-imports=silent scripts/local-coder/integrator.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_integrator_repeated_pass.py tests/aiplatform/test_ig41_lost_reply.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_integrator_repeated_pass.py tests/aiplatform/test_ig41_lost_reply.py
---
# Record a merge whose reply was lost

## Goal
If GitHub merges but its reply never arrives, the ledger has the PR number and no merge. The merge then escapes the daily cap and the revert plan. Fix `step` in scripts/local-coder/integrator.py.
1. Move the `ledger["merges"].append({...})` block of `step` into `_record_merge(ledger: dict[str, Any], task: Task, sha: str, today: date) -> None`, with the same fields and values. `step` calls it after `gh.merge`.
2. In `step`, right after `_check_review(task)` and before the PR title is built: `known = ledger["prs"].get(task.id)`. When it is not None, call `gh.merged_commit(known, task.branch, task.sha)`. When that returns a commit, call `_record_merge` with it and return `Decision("hold", "task already merged")`. When it returns None, continue as today. Let GitHubError through.
Keep the docstring of `step`.

In tests/aiplatform/test_integrator_repeated_pass.py add a method `merged_commit(self, number: int, branch: str, sha: str) -> str | None` that returns None to its `FakeGitHub`. Change nothing else there.
Create tests/aiplatform/test_ig41_lost_reply.py with its own small fake GitHub (methods merged_commit, open_pr, pr_head, pr_files, check_state, merge, each recording its calls) and `ig` imported from tests/aiplatform/test_factory_step.py. Use task t1, branch local/t1, head "a" * 40, risk R0, patterns ["config/"]. Tests:
- prs t1 = 5 and merged_commit returns "b" * 40: hold with that reason, one merge record equal to the full expected dict (date from `today`, the three flags False), merged_commit called once with (5, "local/t1", "a" * 40), and open_pr and merge never called.
- Running `step` again with the same ledger adds no second record and makes no call at all.
- prs t1 = 5 and merged_commit returns None: open_pr is called and the task merges as usual.
- No recorded PR: merged_commit is never called.
- merged_commit raises GitHubError: it passes through, the ledger is unchanged and open_pr is never called.
- Ten recovered records dated today make an eleventh ready R0 task hold with "daily merge cap reached".

## Read only these
- `sed -n '/^def step(/,/^def red_main/p' scripts/local-coder/integrator.py`
- `sed -n 1,75p tests/aiplatform/test_integrator_repeated_pass.py`
- `sed -n 1,28p tests/aiplatform/test_factory_step.py`

## Boundaries
Only the listed paths. Standard library only. No network, no real token, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py. Keep every existing public docstring, signature and constant: they are pinned. New names start with `_` unless this spec says otherwise. No error message may hold the token or a response body.

## Done when
All checks pass.
