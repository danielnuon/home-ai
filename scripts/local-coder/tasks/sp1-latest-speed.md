---
id: sp1-latest-speed
kind: feature
risk: R1
priority: 32
steps: 60
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/job_usage.py
  - tests/aiplatform/test_sp1_latest_speed.py
checks:
  - python -m pytest -q tests/aiplatform/test_sp1_latest_speed.py tests/aiplatform/test_ju9_usage_never_raises.py
  - ruff check scripts/local-coder/job_usage.py tests/aiplatform/test_sp1_latest_speed.py
  - ruff format --check scripts/local-coder/job_usage.py tests/aiplatform/test_sp1_latest_speed.py
---
# How fast the model wrote its latest answer

## Goal
Brain's Live deck shows how fast each running job's agent writes. The model shim already logs one
line per worker call in the run's `model-server.log`. Add one pure reader for the newest line.

## Read only these
- `sed -n 67,105p scripts/local-coder/job_usage.py` (`usage_for_run`, the pattern to follow)
- `sed -n 130,157p scripts/local-coder/bench_parallel.py` (`parse_shim_line`: the line's shape and
  the names and types of its fields)
- `sed -n 1,30p tests/aiplatform/test_ju9_usage_never_raises.py` (how tests import this module)

## Do
1. job_usage.py: add
   `def latest_speed(log_path: Path) -> float | None:`
   It reads at most the last 65_536 bytes of the file (seek from the end; read-only, binary, decoded
   as UTF-8 with errors replaced), takes the last line for which `parse_shim_line` returns a record,
   and returns `(think + answer) / (decode milliseconds / 1000)` rounded to one decimal place.
2. It returns None when the file is missing or unreadable, no line parses, the newest parsed line
   has no tokens or a decode time of zero or less, or the result is not between 0 and 1000. It does
   not fall back to an older line in those cases: an old speed would be a wrong speed.
   A `ValueError` from `parse_shim_line` (too many digits) counts as a line that does not parse.
   The function never raises.
3. When the read starts in the middle of the file, drop the first, possibly cut, line.

## Edge cases (as tests, in the new file; build each log line with one small helper)
- one call: 30 thinking and 10 answer tokens in 1000 ms gives 40.0;
- two calls: only the last one counts;
- unrelated lines after the last call line are skipped;
- newest call with 0 ms, and newest call with 0 tokens: None even though an older call was fine;
- missing file, empty file, a folder instead of a file: None;
- a line with a 5,000-digit number: None, no exception;
- a file longer than 65,536 bytes whose last line is a good call: its speed;
- a file whose only call line sits before the last 65,536 bytes: None.

## Do not
Change `local_usage`, `usage_for_run` or bench_parallel.py.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
