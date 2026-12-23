---
id: qd11-draft-result-contract
kind: fix
risk: R2
priority: 4
steps: 60
minutes: 45
data_class: public
depends_on: [qd5t-private-failure]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_local_queue_draft_jobs.py
  - tests/aiplatform/test_draft_reply_checks.py
checks:
  - python -m pytest -q tests/aiplatform/test_local_queue_draft_jobs.py tests/aiplatform/test_draft_reply_checks.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_local_queue_draft_jobs.py tests/aiplatform/test_draft_reply_checks.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_local_queue_draft_jobs.py tests/aiplatform/test_draft_reply_checks.py
---
# Accept only an exact draft reply, and keep a job's own words out of the queue

## Goal
`draft_attempt` runs a job that may read private notes. Today it crashes when the job writes to stderr (`Path.write_text` has no `mode` argument), copies the job's output and error text into the queue's log and notes, and accepts any reply with a truthy `ok`. Fix all three.

## Read only these
- `grep -n "^def draft_attempt\|^def _run_code_path" scripts/local-coder/task_queue.py`, then only the lines between them
- `sed -n 30,105p tests/aiplatform/test_local_queue_draft_jobs.py`

## Do
1. Above `draft_attempt` add `DRAFT_PATH = re.compile(r"drafts/[a-z0-9][a-z0-9-]*\.md")` with a one-line docstring, and `_draft_note(stdout: str, returncode: int, data_class: str) -> str`:
   - Parse the WHOLE of `stdout` with `json.loads`. Do not use `last_json`: it would accept extra output before the reply. On `ValueError` or `RecursionError`, or when the value is not a dict, `raise AttemptFailed("job gave no result") from None`.
   - If `returncode != 0` or `reply.get("ok") is not True`, raise `AttemptFailed("job reported an error")`. Never include the reply's `error` text.
   - If `reply.get("cls") != data_class`, or `draft` is not a str, or `DRAFT_PATH.fullmatch(draft)` is None, raise `AttemptFailed("job gave an invalid result")`.
   - Return `f"draft {data_class}/{draft}"`.
2. In `draft_attempt`, replace everything after the `finally` block with:
   - `log.write_text(f"job finished with exit status {result.returncode}\n")`. No stdout or stderr goes in the log.
   - `return {"ok": True, "branch": None, "note": _draft_note(result.stdout, result.returncode, data_class)}`
3. In `draft_attempt`, call `shim.start_shim(Path(os.devnull))`, because the shim's own log can quote the model's answer. On `RuntimeError`, raise `AttemptFailed("the worker shim did not start", infra=True) from None`.
4. In test_local_queue_draft_jobs.py, `_completed_process` has the default `draft="x.md"`, which is not a valid draft path. Change the default to `"drafts/2026-01-02-draft-example-a.md"`. Change nothing else there.
5. Create tests/aiplatform/test_draft_reply_checks.py. Use `from tests.aiplatform.test_local_queue_draft_jobs import make, tq`. Let `good = {"ok": True, "draft": "drafts/2026-01-02-draft-a.md", "cls": "internal"}`.
   - `_draft_note(json.dumps(good), 0, "internal")` returns `"draft internal/drafts/2026-01-02-draft-a.md"`.
   - Each of these raises `tq.AttemptFailed`: exit status 1 with `good`; `ok` as 1; no `draft`; no `cls`; `cls` "public"; draft `"../x.md"`, `"drafts/../x.md"`, `"/drafts/x.md"`, `"drafts/x.md\n"` and 5; stdout `""`, `"[]"`, `"not json"`; two JSON objects on two lines; `"note\n" + json.dumps(good)`.
   - Through `draft_attempt`, with `data_class: internal`, `tq.shim.worker_up`, `tq.shim.start_shim` and `tq.subprocess.run` patched: when stdout is a failed reply whose `error` is `FAKE_MARKER` and stderr is `FAKE_MARKER`, it raises AttemptFailed, the marker is not in the exception text, and no file under tmp_path contains it. With `good` on stdout and `FAKE_MARKER` on stderr it succeeds, and again no file contains the marker. Both times `terminate` was called once, and `start_shim` got `Path(os.devnull)`.

## Do not
Change `attempt`, `_run_code_path`, `last_json`, the restricted-class refusal, the timeout handling or the `finally` that stops the shim.

## Done when
Every check passes in /work.
