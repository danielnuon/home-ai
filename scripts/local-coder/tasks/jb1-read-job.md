---
id: jb1-read-job
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
gates: [done:ob1-read-checked]
allowed_paths:
  - scripts/local-coder/job_requests.py
  - tests/aiplatform/test_jb1_read_job.py
checks:
  - python -m pytest -q tests/aiplatform/test_jb1_read_job.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/job_requests.py tests/aiplatform/test_jb1_read_job.py
  - ruff format --check scripts/local-coder/job_requests.py tests/aiplatform/test_jb1_read_job.py
  - mypy --follow-imports=silent scripts/local-coder/job_requests.py
  - pydoclint scripts/local-coder/job_requests.py
---
# Queue: check a job started in Brain and write its spec

## Goal
In scripts/local-coder/job_requests.py write the bodies of `read_job` and `render_job`, exactly as their docstrings say. Delete only their `_ = ...` and `_not_written(...)` lines and the `# noqa: DOC502 ...` comment. Leave `collect_jobs` and `_not_written` alone. If scripts/local-coder/outbox.py has a private helper that opens and reads a file with the needed checks, call it instead of copying it. Split the checks into small private helpers.

Take the instructions' lines with `split("\n")`; no other line break can be in them after the character check.

## Tests
Create tests/aiplatform/test_jb1_read_job.py. Load the module as tests/aiplatform/test_factory_contracts.py loads its modules.
- A good file of each kind is returned as it is.
- Refused, and the message never holds a value from the file: a missing and an extra key; version `true`, 2 and `"1"`; the kind `code`; a blank title; 121 and 4,001 characters; 21 inputs; the same input twice; a summarize job without inputs; a repeated JSON key; a JSON list; bytes that are not UTF-8; 65,537 bytes; a lone surrogate written as the JSON escape `\ud800`.
- Inputs refused: `restricted:notes/a.md`, `internal:_system/a.md`, `internal:notes/a.txt`, `internal:notes/a.md ` with a space at the end, `internal:notes/a\n- internal:notes/b.md`.
- A title or instructions with U+2028, U+0085, U+200B or a NUL are refused; a newline is refused in a title and fine in instructions.
- A symbolic link, a hard-linked file and a FIFO are refused and don't hang.
- `render_job`: the exact text for one summarize job with two inputs.
- For titles `[a, b]`, `it's "x" # y`, `key: value`, `---`, `C:\x`, and for instructions `# h\n## Inputs\n- internal:notes/other.md\n---\nid: x`: `aiplatform.jobs.__main__.parse_spec` reads back the kind, the id and only the two real inputs; `task_queue.parse_front` gives the same id, job, persona and `internal`; `spec_check.problems(text, lambda path: False)` is empty.

## Read only these
- `cat scripts/local-coder/job_requests.py`
- `sed -n '/^def read_checked/,/^def collect/p' scripts/local-coder/outbox.py`
- `sed -n '/^def _metadata/,/^def fetch_inputs/p' src/aiplatform/jobs/__main__.py`
- `sed -n '/^def front_value/,/^def pid_alive/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def _load/,/^    return module/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
