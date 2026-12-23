---
id: sp3-runner-records-speed
kind: feature
risk: R1
priority: 33
steps: 50
minutes: 30
data_class: public
depends_on: [sp1-latest-speed, sp2-speed-in-export]
allowed_paths:
  - scripts/local-coder/run.py
checks:
  - python -m py_compile scripts/local-coder/run.py
  - ruff check scripts/local-coder/run.py
  - ruff format --check scripts/local-coder/run.py
  - grep -q "from job_usage import latest_speed, usage_for_run" scripts/local-coder/run.py
  - grep -q "tokens_per_second=latest_speed(self.model_log)" scripts/local-coder/run.py
  - grep -q 'model_log=task_dir / "model-server.log"' scripts/local-coder/run.py
---
# The runner records how fast each step was written

## Goal
`TimelineAgent` writes one timeline line per step. Give it the run's model log so that line carries
the speed of the answer that led to the step.

## Read only these
- `sed -n 44,50p scripts/local-coder/run.py` and `sed -n 294,336p scripts/local-coder/run.py`

## Do
1. Import `latest_speed` beside `usage_for_run`, on the same line.
2. `TimelineAgent.__init__` takes a keyword argument `model_log: Path` and keeps it as
   `self.model_log`; say so in its docstring.
3. In `execute_actions`, add `tokens_per_second=latest_speed(self.model_log)` to the
   `self.timeline.step(...)` call. No model call happens while the commands run, so the newest line
   in the log is still this step's answer.
4. `make_agent` passes `model_log=task_dir / "model-server.log"`.

## Edge cases (spec 8.9.6 rule 2)
None new: `latest_speed` never raises and returns None when there is no speed.

## Do not
Change anything else in run.py. The sandbox cannot import it (mini-swe-agent is not installed), so
there is no test to run; the reviewer checks it on a live job.

## Done when
Every check above passes in /work. Change only the listed path. Then submit.
