---
id: qd12-draft-spec-identity
kind: fix
risk: R2
priority: 4
steps: 45
minutes: 35
data_class: public
depends_on: [qd11-draft-result-contract]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_draft_spec_identity.py
checks:
  - python -m pytest -q tests/aiplatform/test_draft_spec_identity.py tests/aiplatform/test_draft_reply_checks.py tests/aiplatform/test_local_queue_draft_jobs.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_draft_spec_identity.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_draft_spec_identity.py
---
# Refuse a draft job whose saved spec no longer matches its task

## Goal
`draft_attempt` checks the data class of the queue's task record, but the job then reads `tasks/<id>.md`. If that file changed, a job could run with another data class than the one that was checked. Compare the two before anything starts.

## Read only these
- `grep -n "^def draft_attempt" scripts/local-coder/task_queue.py`, then the first 25 lines of that function
- `sed -n 135,155p scripts/local-coder/task_queue.py` (`parse_front(text)` returns the front matter as a dict of strings)
- `sed -n 15,55p tests/aiplatform/test_local_queue_draft_jobs.py`

## Do
1. Above `draft_attempt` add `_check_draft_spec(task: Task, spec: Path) -> None`:
   - If `task.get("job")` is not `"draft"`, `"triage"` or `"summarize"`, raise `AttemptFailed("unknown job kind", final=True)`.
   - Read and parse the file with `parse_front(spec.read_text())`. On `OSError` or `UnicodeDecodeError`, raise `AttemptFailed("the saved job spec can't be read", final=True) from None`.
   - For each of `id`, `job`, `persona`, `data_class`: if `front.get(key) != task.get(key)`, raise `AttemptFailed(f"the saved job spec does not match the task: {key}", final=True)`. Never put a value in the message.
2. In `draft_attempt`, call it with `q.root / "tasks" / f"{task['id']}.md"` straight after the restricted-class check and before `shim.worker_up()`.
3. Create tests/aiplatform/test_draft_spec_identity.py. Import `make` and `tq` from tests.aiplatform.test_local_queue_draft_jobs. Patch `tq.shim.worker_up` with a Mock returning False in every test. Make each task with `make(tmp_path, a="job: draft\n")`.
   - For each key, rewrite its value in the saved file to `tampered`. `draft_attempt` raises AttemptFailed with `final` True, the message contains the key but not `tampered`, and `worker_up` was not called.
   - The same for a deleted saved file, and for a task record whose `job` is `queue-unknown`.
   - An unchanged file for each of the jobs draft, triage and summarize gets past the check: AttemptFailed has `infra` True and `worker_up` was called once.

## Done when
Every check passes in /work.
