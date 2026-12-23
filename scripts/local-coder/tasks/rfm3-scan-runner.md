---
id: rfm3-scan-runner
kind: feature
risk: R1
priority: 63
steps: 70
minutes: 45
data_class: public
depends_on: [rfm2-test-records]
allowed_paths:
  - src/aiplatform/jobs/scan_run.py
  - tests/aiplatform/test_rfm3_scan_runner.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm3_scan_runner.py
  - ruff check src/aiplatform/jobs/scan_run.py tests/aiplatform/test_rfm3_scan_runner.py
  - ruff format --check src/aiplatform/jobs/scan_run.py tests/aiplatform/test_rfm3_scan_runner.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_run.py
  - pydoclint src/aiplatform/jobs/scan_run.py
---
# Maintenance: run one check with limits

## Goal
Create src/aiplatform/jobs/scan_run.py with `MAX_OUTPUT = 2_000_000` (bytes) and `check_runner(root: Path, repo: str) -> Callable[[Check], tuple[int, tuple[FindingRecord, ...]]]`, the adapter `scan_batch.scan_batch` takes. For one check it:
- starts `check.argv` with `subprocess.Popen`, no shell, `cwd=root`, stdin from DEVNULL, `start_new_session=True`, stdout and stderr together into one `tempfile.TemporaryFile`, and an environment of only PATH and HOME from `os.environ` plus `NO_COLOR=1`, `COLUMNS=500` and `PYTHONDONTWRITEBYTECODE=1`.
- waits in steps of at most 0.2 seconds up to `check.timeout_s` and looks at the output file's size (`os.fstat`) after each step, so a runaway command cannot fill the disk.
- always kills the whole process group at the end (`os.killpg`, SIGKILL, ignoring ProcessLookupError), also after a normal exit, so no child is left. When time ran out it raises `TimeoutError(check.name)`.
- raises `TimeoutError(f"{check.name}: output over {MAX_OUTPUT} bytes")` as soon as the file is larger than `MAX_OUTPUT`, and checks once more at the end; `scan_batch` then lists the check as incomplete instead of trusting a part.
- decodes with `errors="replace"` and returns `(exit code, PARSERS[check.name](text, repo))`.
A missing program raises `FileNotFoundError` as `Popen` does; an unknown check name raises `KeyError` before anything starts.

## Tests
Create tests/aiplatform/test_rfm3_scan_runner.py:
Use real short commands through `sys.executable -c`, a `Check` named "ruff" or "pytest", and `tmp_path`.
- A command printing one ruff line and exiting 1 returns `(1, one record)`; it ran in `root`.
- An environment variable set with monkeypatch (`SECRET_TOKEN`) is not visible to the command.
- A command that starts a sleeping child and sleeps itself, with `timeout_s=1`: TimeoutError in under 10 seconds, and within 5 seconds the child is gone or a zombie (it wrote its pid to a file; read the state from /proc/<pid>/stat, because nothing may reap it in the container).
- A command that prints without end is stopped long before `timeout_s=60`.
- A command that exits 0 and leaves a sleeping child: the child is gone or a zombie too.
- Output over the limit (monkeypatch `MAX_OUTPUT` to 100) raises TimeoutError; a missing program raises FileNotFoundError; an unknown name raises KeyError.
- `scan_batch(check_runner(...))` with `checks` monkeypatched to two of these returns the record and the incomplete name.

## Read only these
- `cat src/aiplatform/jobs/scan_batch.py`
- `grep -n '^def \|^PARSERS' src/aiplatform/jobs/scan_parse.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
