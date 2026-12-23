---
id: rfm6-night-scan
kind: feature
risk: R2
priority: 64
steps: 70
minutes: 45
data_class: public
gates: [done:rfm5-scan-command]
allowed_paths:
  - scripts/local-coder/night_scan.py
  - tests/aiplatform/test_rfm6_night_scan.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm6_night_scan.py
  - ruff check scripts/local-coder/night_scan.py tests/aiplatform/test_rfm6_night_scan.py
  - ruff format --check scripts/local-coder/night_scan.py tests/aiplatform/test_rfm6_night_scan.py
  - mypy --follow-imports=silent scripts/local-coder/night_scan.py
  - pydoclint scripts/local-coder/night_scan.py
---
# Queue: scan main in the sandbox and export the result

## Goal
Create scripts/local-coder/night_scan.py. It scans a fresh clone of main inside the same no-network container the queue uses for checks. The host never runs repository code.
- `REPO_NAME = "home-ai"`, `START_HOUR = 2`, `END_HOUR = 5`, `MAX_BYTES = 5_000_000`.
- `due(last: str, now: datetime) -> bool`: `now` is local time; True when its hour is from START_HOUR up to but not including END_HOUR and `now.date().isoformat() != last`.
- `scan(check_dir: Path, source: Path, sha: str, contained: Callable[[Path, str], tuple[bool, str]], git: Callable[[list[str]], int]) -> bytes`. `sha` must be 40 lower-case hex characters. It removes and makes `check_dir`, clones `source` with `git(["git", "clone", "-q", "--no-hardlinks", "--no-checkout", str(source), str(check_dir / "repo")])`, checks out `sha` detached, and calls `contained(check_dir, "python -m aiplatform.jobs.scan_cli --root /work --repo home-ai --commit <sha> --out /work/.scan.jsonl")`. It then reads `check_dir / "repo" / ".scan.jsonl"` with `O_NOFOLLOW | O_NONBLOCK`, accepting only a regular file with one link and at most MAX_BYTES. Any failed step raises `RuntimeError` with a short reason. It always removes `check_dir` at the end.
- `publish(data: bytes, export_dir: Path) -> None` writes `export_dir / "scans" / "home-ai.jsonl"` atomically with mode 0o640, making `scans` with mode 0o750 when missing. The bytes come from a container, so nothing on the host parses them; Brain checks them when it reads the file.
The container sees `check_dir / "repo"` as /work and can write there.

## Tests
Create tests/aiplatform/test_rfm6_night_scan.py:
Import the module by path as tests/aiplatform/test_factory_contracts.py does in `_load`. Fake `contained` and `git`; no Docker.
- `due` at 01:59, 02:00, 04:59 and 05:00, and for the same date.
- `scan` returns the bytes the fake container wrote; the command holds the sha; the folder is gone afterwards, also after a failure.
- A failed clone, a refused container, a missing file, a symlink, a FIFO and an over-size file each raise RuntimeError. A bad sha raises before git runs.
- `publish` replaces an older file, has mode 0o640 and leaves no temporary file.

## Read only these
- `sed -n '/^def verify(/,/^def publish(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def run_args/,/^def /p' scripts/local-coder/run.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
