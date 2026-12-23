---
id: jb2-collect-jobs
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
depends_on: [jb1-read-job]
allowed_paths:
  - scripts/local-coder/job_requests.py
  - tests/aiplatform/test_jb2_collect_jobs.py
checks:
  - python -m pytest -q tests/aiplatform/test_jb2_collect_jobs.py tests/aiplatform/test_jb1_read_job.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/job_requests.py tests/aiplatform/test_jb2_collect_jobs.py
  - ruff format --check scripts/local-coder/job_requests.py tests/aiplatform/test_jb2_collect_jobs.py
  - mypy --follow-imports=silent scripts/local-coder/job_requests.py
  - pydoclint scripts/local-coder/job_requests.py
---
# Queue: take the jobs waiting in Brain's job outbox

## Goal
In scripts/local-coder/job_requests.py write the body of `collect_jobs`, exactly as its docstring says, and delete `_not_written`, which nothing uses after that. Use small private helpers: one that handles one file, one that writes the spec, one that removes an outbox entry.

## Tests
Create tests/aiplatform/test_jb2_collect_jobs.py. Load the module as tests/aiplatform/test_jb1_read_job.py does.
- One good job: inbox/<id>.md holds `render_job(...)`, the outbox is empty, the line is `"<id>: took a summarize job"`.
- Unknown names (`x.json`, `job-1.json`, a good id ending `.txt`): the fixed line without the name, and the file is gone. A name starting with `.` stays and gives no line.
- A broken file gives "refused (...)" and is gone; a file whose reading raises OSError (monkeypatch `read_job`) gives "refused (unreadable)" and is gone.
- `waiting=19` with two jobs takes the first; the second stays in the outbox with no line, and a later call with `waiting=0` takes it. `waiting=20` takes none and leaves every file.
- 21 files: 20 are handled and one stays.
- `os.fsync` raising OSError while the spec is written: "failed, will try again", the outbox file stays, inbox has no `.md` and no temporary file.
- Removing a good job's outbox file raises OSError (monkeypatch the removing helper): the same line, the outbox file stays, and inbox has no `.md`, also after a second call.
- The last rename raises OSError: "failed, start it again", the outbox file is gone, inbox is empty.
- An empty folder named like a job is removed; a folder with a file in it stays and adds "could not remove a file"; the next file is still handled.
- A missing outbox folder gives `[]`. No line holds a title, an instruction or an input.

## Read only these
- `cat scripts/local-coder/job_requests.py`
- `sed -n 1,45p tests/aiplatform/test_jb1_read_job.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
