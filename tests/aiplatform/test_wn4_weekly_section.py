"""Weekly numbers: reviewer section appended by write (wn4)."""

import json
from datetime import UTC, datetime
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
import sys

sys.path.insert(0, str(LOCAL_CODER))
import main_heal
import seeded_review
import weekly_numbers

WEDNESDAY = datetime(2026, 12, 23, 12, tzinfo=UTC)


def _write_root(root: Path) -> Path:
    """A queue folder with one row in each file, all in the week to 2026-12-21."""
    (root / main_heal.CLOSED).parent.mkdir(parents=True)
    day = "2026-12-20T10:00:00+00:00"
    rows: dict[str, dict[str, object]] = {
        "metrics.jsonl": {"time": day, "result": "review", "wall_s": 60},
        "occupancy.jsonl": {"time": day, "running": 1, "ready": 0, "eligible": 0},
        main_heal.CLOSED: {"closed": day, "state": "healed"},
    }
    for name, row in rows.items():
        (root / name).write_text(json.dumps(row) + "\n")
    return root


def test_write_without_seeded_file(tmp_path: Path) -> None:
    """When the seeded file is absent, reviewer is None and section says no data."""
    root = _write_root(tmp_path)
    assert weekly_numbers.write(root, WEDNESDAY) is True
    file = root / "weekly" / "2026-W51.json"
    figures = json.loads(file.read_text())
    assert figures["reviewer"] is None
    page_text = (root / weekly_numbers.PAGE).read_text()
    expected_section = "\n## Local reviewer\n\n- No data yet\n"
    assert page_text.endswith(expected_section)


def test_write_with_seeded_file(tmp_path: Path) -> None:
    """When the seeded file exists, reviewer figures are populated."""
    root = _write_root(tmp_path)
    seed_data = (
        '{"version": 1, "day": "2026-12-19", "seed": "s1", "model": "m1", '
        '"verdict": "approve", "caught": true, "sha": "abc", "time": "2026-12-19T10:00:00+00:00"}\n'
        '{"version": 1, "day": "2026-12-18", "seed": "s2", "model": "m1", '
        '"verdict": "approve", "caught": false, "sha": "def", "time": "2026-12-18T10:00:00+00:00"}\n'
    )
    (root / seeded_review.RESULTS_FILE).write_text(seed_data)
    assert weekly_numbers.write(root, WEDNESDAY) is True
    file = root / "weekly" / "2026-W51.json"
    figures = json.loads(file.read_text())
    assert figures["reviewer"] is not None
    assert figures["reviewer"]["tried"] == 2
    assert figures["reviewer"]["caught"] == 1
    page_text = (root / weekly_numbers.PAGE).read_text()
    expected_section = (
        "\n## Local reviewer\n\n- Known bugs caught: 1 of 2 (50%)\n- Too few to judge yet\n"
    )
    assert page_text.endswith(expected_section)


def test_end_day_exclusion(tmp_path: Path) -> None:
    """Rows on the end date itself are excluded from reviewer figures."""
    root = _write_root(tmp_path)
    # end = 2026-12-21, so day 2026-12-21 should be excluded
    seed_data = (
        '{"version": 1, "day": "2026-12-21", "seed": "s1", "model": "m1", '
        '"verdict": "approve", "caught": true, "sha": "abc", "time": "2026-12-21T10:00:00+00:00"}\n'
        '{"version": 1, "day": "2026-12-20", "seed": "s2", "model": "m1", '
        '"verdict": "approve", "caught": true, "sha": "def", "time": "2026-12-20T10:00:00+00:00"}\n'
    )
    (root / seeded_review.RESULTS_FILE).write_text(seed_data)
    assert weekly_numbers.write(root, WEDNESDAY) is True
    file = root / "weekly" / "2026-W51.json"
    figures = json.loads(file.read_text())
    # Only the 2026-12-20 row is kept (< end), so tried=1, caught=1
    assert figures["reviewer"] is not None
    assert figures["reviewer"]["tried"] == 1
    assert figures["reviewer"]["caught"] == 1


def test_unreadable_bytes(tmp_path: Path) -> None:
    """Unreadable bytes in the seeded file are handled via errors='replace'."""
    root = _write_root(tmp_path)
    # Write binary data that is not valid UTF-8
    (root / seeded_review.RESULTS_FILE).write_bytes(
        b'\xff\xfe{"version": 1, "day": "2026-12-19", "seed": "s1", "model": "m1", '
        b'"verdict": "approve", "caught": true, "sha": "abc", '
        b'"time": "2026-12-19T10:00:00+00:00"}\n'
    )
    assert weekly_numbers.write(root, WEDNESDAY) is True
    file = root / "weekly" / "2026-W51.json"
    figures = json.loads(file.read_text())
    # The bad line is skipped by parse_results, so no rows kept and no problems
    assert figures["reviewer"] is not None
    assert figures["reviewer"]["tried"] == 0
    assert figures["reviewer"]["unreadable"] > 0
