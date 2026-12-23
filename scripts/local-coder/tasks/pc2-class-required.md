---
id: pc2-class-required
kind: fix
risk: R2
priority: 3
steps: 90
minutes: 55
data_class: public
depends_on: [pc1c-public-push-only]
allowed_paths:
  - scripts/local-coder/spec_check.py
  - tests/aiplatform/test_pc2_class_required.py
  - tests/aiplatform/test_pc1_public_push_only.py
  - tests/aiplatform/test_local_queue.py
  - tests/aiplatform/test_local_queue_self_help.py
  - tests/aiplatform/test_local_queue_split.py
  - tests/aiplatform/test_local_queue_scheduling.py
  - tests/aiplatform/test_local_queue_metrics.py
  - tests/aiplatform/test_local_queue_timeline.py
  - tests/control_center/test_local_queue.py
checks:
  - python -m pytest -q tests/aiplatform/test_pc2_class_required.py tests/aiplatform/test_pc1_public_push_only.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_local_queue_split.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue_timeline.py tests/control_center/test_local_queue.py
  - ruff check scripts/local-coder/spec_check.py tests/aiplatform/test_pc2_class_required.py
  - ruff format --check scripts/local-coder/spec_check.py tests/aiplatform/test_pc2_class_required.py
  - mypy --follow-imports=silent scripts/local-coder/spec_check.py
---
# Queue: a code job must name its data class

## Goal
After pc1b, scripts/local-coder/spec_check.py refuses a code job whose `data_class` is anything but `public`, but a code job with NO `data_class` line still queues and is stored as public, so a private code job whose spec forgot the line would still be pushed to the public repository. Close that: in `problems`, a code job (`_code_job(lines)` true) with no `data_class` key now gets the same problem text pc1b added (`"a code job must be data_class: public (its branch is pushed to a public repository)"`). Update the docstring's "Checked:" sentence. Change nothing else in spec_check.py. The file is protected: an independent reviewer reads every line.

Existing tests build code specs without the line and will now be refused at arrival. In the test files listed in allowed_paths, add `data_class: public` to the spec-building helpers (for example the `spec()` helper in tests/aiplatform/test_local_queue.py) or to individual specs, so every existing test keeps testing what it tested before. Do not change any assertion, and do not touch specs that already name a class. Find them by running the checks and reading the failures; change only what fails.

Create tests/aiplatform/test_pc2_class_required.py. Import the modules the way tests/aiplatform/test_local_queue_self_help.py does (`sc = tq.spec_check`). Tests:
- A minimal code spec with no `data_class` line gets exactly the problem text once; with `data_class: public` it gets none.
- `job: draft` with no `data_class` gets no data-class problem from this check.
- Misspelled class lines are not a class, so each of these code specs gets the problem: `data_class : restricted`, `data-class: restricted`, `"data_class": restricted`.
- `data_class: 'public'` (single quotes) gets no problem; `data_class: 'public"` (quotes that don't match) gets the problem.
- `_run_code_path` with an internal task: monkeypatch `tq.sh` (returns 0), `tq.run_agent` (returns a Submitted result with one touched file and no outside paths) and `tq.verify` (returns `(True, "ok")`), and record calls to `tq.publish`'s git steps through the fake `sh`. It raises `AttemptFailed` with `final=True`, and no `git push` command reached `sh`.
- The problem text is the same string pc1c uses (compare with the text in test_pc1_public_push_only.py).

## Read only these
- `sed -n '/^def _code_job(/,/^def read_lines(/p' scripts/local-coder/spec_check.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue_self_help.py`
- `grep -n "def spec\|data_class" tests/aiplatform/test_local_queue.py | head -20`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.

Also, in tests/aiplatform/test_local_queue_metrics.py, `test_successful_outcome_writes_review_line` still queues a restricted code job: change that spec to `job: draft` (keep the persona and class), so the test still checks a restricted job's metrics line.
