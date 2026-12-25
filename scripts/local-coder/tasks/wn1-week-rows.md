---
id: wn1-week-rows
kind: feature
risk: R2
priority: 5
steps: 20
minutes: 20
data_class: public
allowed_paths:
  - scripts/local-coder/weekly_numbers.py
  - tests/aiplatform/test_wn1_week_rows.py
checks:
  - python -m pytest -q tests/aiplatform/test_wn1_week_rows.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn1_week_rows.py
  - ruff format --check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn1_week_rows.py
  - mypy --follow-imports=silent scripts/local-coder/weekly_numbers.py
  - pydoclint scripts/local-coder/weekly_numbers.py
---
# Weekly numbers: read the rows

## Goal
Write the bodies of `tail_rows` and `week_rows` in scripts/local-coder/weekly_numbers.py. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
""",
        r"""import json
import os
import stat
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
""",
    ),
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""    _ = path
    _not_written("wn1-week-rows")
""",
        r'''    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(handle, "rb") as file:
            facts = os.fstat(handle)
            if not stat.S_ISREG(facts.st_mode):
                return []
            cut = facts.st_size > MAX_BYTES
            file.seek(max(0, facts.st_size - MAX_BYTES))
            lines = file.read(MAX_BYTES).split(b"\n")
    except OSError:
        return []
    found = (_object(line) for line in (lines[1:] if cut else lines))
    return [row for row in found if row is not None]


def _object(line: bytes) -> dict[str, Any] | None:
    """The JSON object on one line, or None."""
    try:
        value = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None
''',
    ),
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""    _ = rows, key, start, end
    _not_written("wn1-week-rows")
""",
        r'''    timed = ((row, _moment(row.get(key))) for row in rows)
    return [row for row, time in timed if time is not None and start <= time < end]


def _moment(value: object) -> datetime | None:
    """An ISO 8601 time with its zone, or None."""
    try:
        time = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return time if time is not None and time.utcoffset() is not None else None
''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_wn1_week_rows.py with this text.
```python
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
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
