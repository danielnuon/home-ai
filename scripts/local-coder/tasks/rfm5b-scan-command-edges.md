---
id: rfm5b-scan-command-edges
kind: rework
risk: R1
priority: 64
steps: 20
minutes: 20
data_class: public
depends_on: [rfm5-scan-command]
allowed_paths:
  - src/aiplatform/jobs/scan_cli.py
  - tests/aiplatform/test_rfm5b_scan_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm5b_scan_edges.py tests/aiplatform/test_rfm5_scan_command.py
  - ruff check src/aiplatform/jobs/scan_cli.py tests/aiplatform/test_rfm5b_scan_edges.py
  - ruff format --check src/aiplatform/jobs/scan_cli.py tests/aiplatform/test_rfm5b_scan_edges.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_cli.py
  - pydoclint src/aiplatform/jobs/scan_cli.py
---
# Maintenance: exact names and UTC time in the scan command

## Goal
Review found two faults in `src/aiplatform/jobs/scan_cli.py`:
- `--repo` and `--commit` accept a trailing newline, because `$` matches before one. The name must match fully.
- A start time in another time zone is labeled `Z` without being converted to UTC.

The import inside `main` also moves to the top of the file, and the file is read back as UTF-8.

## Step 1
Run this from the repository root, exactly as it is:

```python
"""Apply the reviewed edits to the scan command."""

from pathlib import Path

path = Path("src/aiplatform/jobs/scan_cli.py")
text = path.read_text()
edits = [
    (
        "import MAX_RECORDS, ScanExport, write\n",
        "import MAX_RECORDS, ScanExport, from_text, write\n",
    ),
    ("_REPO_RE.match(", "_REPO_RE.fullmatch("),
    ("_COMMIT_RE.match(", "_COMMIT_RE.fullmatch("),
    ('r"^[a-z0-9][a-z0-9-]{0,63}$"', 'r"[a-z0-9][a-z0-9-]{0,63}"'),
    ('r"^[0-9a-f]{40}$"', 'r"[0-9a-f]{40}"'),
    ("now_dt.strftime(", "now_dt.astimezone(UTC).strftime("),
    ("        from aiplatform.jobs.scan_export import from_text\n\n", ""),
    (
        "        with open(out_path) as f:\n            text = f.read()\n"
        "        from_text(text, args.repo)\n",
        '        from_text(out_path.read_text(encoding="utf-8"), args.repo)\n',
    ),
]
for old, new in edits:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

## Step 2
Create `tests/aiplatform/test_rfm5b_scan_edges.py` with exactly this text, without its first line (`# FILE ...`):

```python
# FILE tests/aiplatform/test_rfm5b_scan_edges.py
"""Edge cases of the scan command: exact names, UTC time and the order of equal priorities."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from aiplatform.jobs import scan_cli
from aiplatform.jobs.scan_batch import Check
from aiplatform.jobs.scan_export import ScanExport, from_text
from aiplatform.maintenance.findings import FindingRecord

COMMIT = "a" * 40
Result = tuple[int, tuple[FindingRecord, ...]]


def _record(rule: str) -> FindingRecord:
    """A finding whose priority is the same for every rule."""
    return FindingRecord(
        repo="demo",
        rule=rule,
        category="bug",
        title="Made-up finding",
        detail="detail",
        location=f"src/{rule}.py:1",
        severity=3,
        confidence=3,
        blast_radius=3,
        effort=3,
        evidence=(),
    )


def _use(monkeypatch: pytest.MonkeyPatch, records: tuple[FindingRecord, ...]) -> list[str]:
    """Replace the tools with a fake where ruff reports *records*; returns the checks it ran."""
    ran: list[str] = []

    def runner(root: Path, repo: str) -> Callable[[Check], Result]:
        def run(check: Check) -> Result:
            ran.append(check.name)
            return (1, records) if check.name == "ruff" and records else (0, ())

        return run

    monkeypatch.setattr(scan_cli, "check_runner", runner)
    return ran


def _scan(tmp_path: Path, now: datetime, repo: str = "demo", commit: str = COMMIT) -> int:
    """Run the command with an output file in *tmp_path*."""
    out = str(tmp_path / "scan.jsonl")
    argv = ["--root", str(tmp_path), "--repo", repo, "--commit", commit, "--out", out]
    return scan_cli.main(argv, now=lambda: now)


def _export(tmp_path: Path) -> ScanExport:
    """The file the command wrote."""
    return from_text((tmp_path / "scan.jsonl").read_text(encoding="utf-8"), "demo")


NOON = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("repo", "commit"),
    [("demo\n", COMMIT), ("demo", COMMIT + "\n"), ("a" * 65, COMMIT), ("-demo", COMMIT)],
)
def test_a_name_that_is_not_exact_is_refused_before_any_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: str, commit: str
) -> None:
    """A trailing newline, a long name or a leading dash runs nothing and writes nothing."""
    ran = _use(monkeypatch, ())
    # The equals form is needed for a name that starts with a dash.
    out = tmp_path / "scan.jsonl"
    argv = [f"--root={tmp_path}", f"--repo={repo}", f"--commit={commit}", f"--out={out}"]
    assert scan_cli.main(argv, now=lambda: NOON) == 2
    assert ran == []
    assert not out.exists()


def test_the_longest_name_is_accepted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A repository name of 64 characters works."""
    _use(monkeypatch, ())
    assert _scan(tmp_path, NOON, repo="a" * 64) == 0


def test_the_time_is_converted_to_utc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A start time eight hours behind UTC is written as UTC."""
    _use(monkeypatch, ())
    west = timezone(timedelta(hours=-8))
    assert _scan(tmp_path, datetime(2026, 1, 15, 20, 30, tzinfo=west)) == 0
    assert _export(tmp_path).scanned == "2026-01-16T04:30:00Z"


def test_equal_priorities_are_ordered_by_fingerprint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Findings of the same priority always come in the same order."""
    records = tuple(_record(f"r{n}") for n in range(6))
    expected = sorted(r.fingerprint for r in records)
    _use(monkeypatch, tuple(sorted(records, key=lambda r: r.fingerprint, reverse=True)))
    assert _scan(tmp_path, NOON) == 0
    assert [r.fingerprint for r in _export(tmp_path).records] == expected
```

## Read only these
- `cat src/aiplatform/jobs/scan_cli.py`

## Boundaries
Only the listed paths. Change nothing beyond the two steps. No network, no new packages.

## Done when
All checks pass.
