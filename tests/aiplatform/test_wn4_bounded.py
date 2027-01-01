"""Weekly numbers: cut-file edge cases and descriptor cleanup (wn4-bounded)."""

import json
import os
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


def test_symlink_results_file(tmp_path: Path) -> None:
    """When RESULTS_FILE is a symlink, reviewer is None and page is unchanged."""
    root = _write_root(tmp_path)
    target = root / "seeded-target.jsonl"
    target.write_text(
        '{"version": 1, "day": "2026-12-19", "seed": "s1", "model": "m1", '
        '"verdict": "approve", "caught": true, "sha": "abc", "time": "2026-12-19T10:00:00+00:00"}\n'
    )
    (root / seeded_review.RESULTS_FILE).symlink_to(target)
    assert weekly_numbers.write(root, WEDNESDAY) is True
    file = root / "weekly" / "2026-W51.json"
    figures = json.loads(file.read_text())
    assert figures["reviewer"] is None
    page_text = (root / weekly_numbers.PAGE).read_text()
    expected_section = "\n## Local reviewer\n\n- No data yet\n"
    assert page_text.endswith(expected_section)


def test_directory_results_file(tmp_path: Path) -> None:
    """When RESULTS_FILE is a directory, reviewer is None and page is unchanged."""
    root = _write_root(tmp_path)
    (root / seeded_review.RESULTS_FILE).mkdir()
    assert weekly_numbers.write(root, WEDNESDAY) is True
    file = root / "weekly" / "2026-W51.json"
    figures = json.loads(file.read_text())
    assert figures["reviewer"] is None
    page_text = (root / weekly_numbers.PAGE).read_text()
    expected_section = "\n## Local reviewer\n\n- No data yet\n"
    assert page_text.endswith(expected_section)


def test_tail_rows_directory_no_leaked_descriptors(tmp_path: Path) -> None:
    """tail_rows on a directory leaves no new file descriptors."""
    dir_path = tmp_path / "a_directory"
    dir_path.mkdir()
    opens: list[int] = []
    closes: list[int] = []

    original_open = os.open
    original_close = os.close

    def mock_open(path, flags, *a, **kw):
        fd = original_open(path, flags, *a, **kw)
        opens.append(fd)
        return fd

    def mock_close(fd):
        closes.append(fd)
        return original_close(fd)

    os.open = mock_open
    os.close = mock_close
    try:
        result = weekly_numbers.tail_rows(dir_path)
        assert result == []
    finally:
        os.open = original_open
        os.close = original_close

    # Every opened fd must be closed: no leak.
    assert opens == closes


def test_cut_file_with_bad_line(tmp_path: Path) -> None:
    """A cut file with a broken first line yields tried=2, unreadable=1."""
    root = _write_root(tmp_path)

    # Two complete valid records with DISTINCT seeds
    record1 = (
        '{"version": 1, "day": "2026-12-19", "seed": "seed_alpha", "model": "model_beta", '
        '"verdict": "approve", "caught": true, "sha": "sha1", "time": "2026-12-19T10:00:00+00:00"}'
    )
    record2 = (
        '{"version": 1, "day": "2026-12-19", "seed": "seed_gamma", "model": "model_beta", '
        '"verdict": "approve", "caught": false, "sha": "sha2", "time": "2026-12-19T10:00:00+00:00"}'
    )

    # Build keep: a broken line followed by two valid records
    keep = b"broken\n" + record1.encode() + b"\n" + record2.encode() + b"\n"

    # Set MAX_BYTES so the tail begins with two prefix bytes and a newline
    old_max = weekly_numbers.MAX_BYTES
    weekly_numbers.MAX_BYTES = len(keep) + 3

    try:
        # Prepend a long prefix line with one final newline
        prefix = "A" * 100 + "\n"
        file_content = prefix.encode() + keep

        results_path = root / seeded_review.RESULTS_FILE
        results_path.write_bytes(file_content)

        assert weekly_numbers.write(root, WEDNESDAY) is True

        file = root / "weekly" / "2026-W51.json"
        figures = json.loads(file.read_text())

        assert figures["reviewer"] is not None
        assert figures["reviewer"]["tried"] == 2
        assert figures["reviewer"]["unreadable"] == 1
        assert figures["reviewer"]["caught"] == 1

        page_text = (root / weekly_numbers.PAGE).read_text()
        assert "seed_alpha" not in page_text
        assert "seed_gamma" not in page_text
        assert "model_beta" not in page_text
    finally:
        weekly_numbers.MAX_BYTES = old_max
