---
id: sp1b-cut-line
kind: fix
risk: R1
priority: 32
steps: 60
minutes: 35
data_class: public
depends_on: [sp1-latest-speed]
allowed_paths:
  - scripts/local-coder/job_usage.py
  - tests/aiplatform/test_sp1_latest_speed.py
checks:
  - python -m pytest -q tests/aiplatform/test_sp1_latest_speed.py tests/aiplatform/test_ju9_usage_never_raises.py
  - ruff check scripts/local-coder/job_usage.py tests/aiplatform/test_sp1_latest_speed.py
  - ruff format --check scripts/local-coder/job_usage.py tests/aiplatform/test_sp1_latest_speed.py
---
# Never read a speed from a line that was cut

## Finding from review
`latest_speed` reads the last 65,536 bytes. When that read starts inside the file, its first line may
be cut and must be dropped. The code keeps it when it is the only line (`and len(lines) > 1`). It was
kept because one test builds its file wrongly: the padding has no newline before the good call.

## Read only these
- `grep -n "def latest_speed" scripts/local-coder/job_usage.py`, then from that line to the file's end
- `sed -n 1,35p tests/aiplatform/test_sp1_latest_speed.py` and
  `grep -n -A10 "def test_file_longer_than_65536" tests/aiplatform/test_sp1_latest_speed.py`

## Do
1. job_usage.py: when the read started inside the file, always drop the first line, also when it is
   the only one.
2. job_usage.py: add the missing type hints: `_find_last_record(lines: list[str]) -> dict[str, Any] | None`
   and `_compute_speed(record: dict[str, Any]) -> float | None`. Import `Any` if it is not imported.
3. `test_file_longer_than_65536_last_line_good`: put a newline between the padding and the good line.
   It still expects 40.0.

## New tests (same file)
- 65,600 padding characters and a good call on one single line: None;
- a file of exactly 65,536 bytes whose first line is its only call line: that call's speed (nothing
  was cut, so nothing is dropped);
- 1000 tokens in 1000 ms: 1000.0; 1001 tokens in 1000 ms: None.

## Do not
Change any other test or any other function.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
