"""Weekly numbers: reading the rows (wn1)."""

import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import weekly_numbers  # noqa: E402

START, END = datetime(2026, 1, 5, tzinfo=UTC), datetime(2026, 1, 12, tzinfo=UTC)


def test_only_objects_count(tmp_path: Path) -> None:
    """In their order; anything else on a line is skipped."""
    path = tmp_path / "rows.jsonl"
    path.write_bytes(
        b'{"a": 1}\n{"a":\n[1]\n7\n\n\xff\n{"a": 2}\n' + b"[" * 100_000 + b'\n{"a": 3}'
    )
    assert weekly_numbers.tail_rows(path) == [{"a": 1}, {"a": 2}, {"a": 3}]


@pytest.mark.parametrize(
    ("size", "left"), [(36, [1, 2, 3, 4]), (35, [2, 3, 4]), (27, [3, 4]), (26, [3, 4]), (3, [])]
)
def test_only_the_end_of_a_long_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: int, left: list[int]
) -> None:
    """The first line of a cut read may be half a line, so it is dropped."""
    path = tmp_path / "rows.jsonl"
    path.write_text("".join(f'{{"a": {number}}}\n' for number in (1, 2, 3, 4)))
    monkeypatch.setattr(weekly_numbers, "MAX_BYTES", size)
    assert [row["a"] for row in weekly_numbers.tail_rows(path)] == left


@pytest.mark.parametrize("kind", ["missing", "folder", "link", "pipe"])
def test_no_file(tmp_path: Path, kind: str) -> None:
    """Nothing to read, and nothing to wait for."""
    path = tmp_path / "rows.jsonl"
    if kind == "folder":
        path.mkdir()
    elif kind == "link":
        (tmp_path / "real").write_text('{"a": 1}\n')
        path.symlink_to(tmp_path / "real")
    elif kind == "pipe":
        os.mkfifo(path)
    assert weekly_numbers.tail_rows(path) == []


@pytest.mark.parametrize(
    ("time", "inside"),
    [
        ("2026-01-05T00:00:00+00:00", True),
        ("2026-01-05T00:00:00Z", True),
        ("2026-01-04T23:59:59Z", False),
        ("2026-01-11T23:59:59.999999Z", True),
        ("2026-01-12T00:00:00Z", False),
        ("2026-01-12T01:00:00+02:00", True),
        ("2026-01-04T23:00:00-02:00", True),
        ("2026-01-07T00:00:00", False),
        ("2026-01-07", False),
        ("soon", False),
        (7, False),
        (None, False),
    ],
)
def test_the_window(time: Any, inside: bool) -> None:
    """The first moment is in, the last is out, and every zone is the same moment."""
    row = {"at": time}
    found = weekly_numbers.week_rows([row, {}, {"other": time}], "at", START, END)
    assert found == ([row] if inside else [])
