"""CLI for the scan command.

Run as ``python -m aiplatform.jobs.scan_cli --root DIR --repo NAME --commit SHA --out FILE``.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from aiplatform.jobs.scan_batch import scan_batch
from aiplatform.jobs.scan_export import MAX_RECORDS, ScanExport, write
from aiplatform.jobs.scan_run import check_runner
from aiplatform.maintenance.findings import FindingRecord, priority

_REPO_RE: re.Pattern[str] = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_COMMIT_RE: re.Pattern[str] = re.compile(r"^[0-9a-f]{40}$")


def _sort_key(rec: FindingRecord) -> tuple[float, str]:
    """Sort key: highest priority first, then fingerprint."""
    return (-priority(rec.severity, rec.confidence, rec.blast_radius, rec.effort), rec.fingerprint)


def main(argv: list[str] | None = None, now: Callable[[], datetime] | None = None) -> int:
    """Parse arguments, scan, build export, write file.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).
        now: Current time callable for testing.

    Returns:
        0 on success, 2 on failure.
    """
    parser = argparse.ArgumentParser(description="Run a scan and export results.")
    parser.add_argument("--root", required=True, help="Root directory.")
    parser.add_argument("--repo", required=True, help="Repository name.")
    parser.add_argument("--commit", required=True, help="Commit SHA (40 hex chars).")
    parser.add_argument("--out", required=True, help="Output file path.")
    args = parser.parse_args(argv)

    if not _REPO_RE.match(args.repo):
        print("error: --repo must match [a-z0-9][a-z0-9-]{0,63}", file=sys.stderr)  # noqa: T201
        return 2

    if not _COMMIT_RE.match(args.commit):
        print("error: --commit must be 40 lowercase hex characters", file=sys.stderr)  # noqa: T201
        return 2

    root = Path(args.root)
    out_path = Path(args.out)

    if not out_path.parent.exists():
        print(f"error: output directory does not exist: {out_path.parent}", file=sys.stderr)  # noqa: T201
        return 2

    now_dt = now() if now else datetime.now(UTC)

    run = check_runner(root, args.repo)
    records, incomplete = scan_batch(run)

    sorted_records = sorted(records, key=_sort_key)

    incomplete_list = list(incomplete)

    if len(sorted_records) > MAX_RECORDS:
        sorted_records = sorted_records[:MAX_RECORDS]
        incomplete_list.append("record-limit")

    scanned = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    export = ScanExport(
        repo=args.repo,
        commit=args.commit,
        scanned=scanned,
        incomplete=tuple(incomplete_list),
        records=tuple(sorted_records),
    )

    try:
        write(out_path, export)
    except (ValueError, OSError):
        print(f"error: could not write {out_path}", file=sys.stderr)  # noqa: T201
        return 2

    try:
        from aiplatform.jobs.scan_export import from_text

        with open(out_path) as f:
            text = f.read()
        from_text(text, args.repo)
    except (ValueError, OSError):
        print(f"error: could not read back {out_path}", file=sys.stderr)  # noqa: T201
        return 2

    incomplete_str = ", ".join(incomplete_list) if incomplete_list else "none"
    print(f"{len(sorted_records)} findings, incomplete: {incomplete_str}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
