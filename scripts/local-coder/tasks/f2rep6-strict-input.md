---
id: f2rep6-strict-input
kind: rework
risk: R2
priority: 2
steps: 25
minutes: 25
data_class: public
depends_on: [f2rep3-local-report]
allowed_paths:
  - scripts/local-coder/comparison_report.py
  - tests/aiplatform/test_f2rep6_strict_input.py
checks:
  - python -m pytest -q tests/aiplatform/test_f2rep1_all_attempts.py tests/aiplatform/test_f2rep2_joined_audit.py tests/aiplatform/test_f2rep3_local_report.py tests/aiplatform/test_f2rep6_strict_input.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/comparison_report.py tests/aiplatform/test_f2rep6_strict_input.py
  - ruff format --check scripts/local-coder/comparison_report.py tests/aiplatform/test_f2rep6_strict_input.py
---
# Refuse unclear comparison evidence instead of skipping it

## Goal
Review found that the comparison report skips rows without an id, accepts `1.0` as the version, a mapping as a task list and NaN in unused fields, and ends in a traceback on a row that is no object and on deeply nested JSON. All of these must be refused with the fixed message.

## Step 1
Save this script in /tmp and run it from /work with `python3`, exactly as it is:

```python
"""Apply the reviewed edits to the comparison report."""

from pathlib import Path

path = Path("scripts/local-coder/comparison_report.py")
text = path.read_text()
edits = [
    ('__all__ = ["measured"]\n', '__all__ = ["main", "measured", "summarize"]\n'),
    (
        "        if isinstance(vals, str):\n            raise ValueError(_ERR)\n",
        "        if not isinstance(vals, (list, tuple)):\n            raise ValueError(_ERR)\n",
    ),
    (
        "    if set(attempts.keys()) != all_ids:\n",
        "    if not isinstance(attempts, Mapping) or set(attempts) != all_ids:\n",
    ),
    (
        '        rid = row.get("id")\n'
        "        if rid is None or not isinstance(rid, str) or rid not in all_ids:\n"
        "            continue\n",
        '        if not isinstance(row, Mapping) or not isinstance(row.get("id"), str):\n'
        "            raise ValueError(_ERR)\n"
        '        if row["id"] not in all_ids:\n'
        "            continue\n",
    ),
    (
        "    for tid, count in attempts.items():\n"
        "        if len({p for p in seen if p[0] == tid}) != count:\n"
        "            raise ValueError(_ERR)\n",
        "    # Every pair is distinct and within its task's count, so equal totals mean no gap.\n"
        "    if len(seen) != sum(attempts.values()):\n"
        "        raise ValueError(_ERR)\n",
    ),
    (
        "def _parse_json(text: str) -> dict:\n"
        '    """Parse JSON with duplicate-key detection via object_pairs_hook."""\n',
        "def _finite(text: str) -> float:\n"
        '    """Refuse NaN, Infinity and a number too large for a float, in any field."""\n'
        "    value = float(text)\n"
        "    if not math.isfinite(value):\n"
        '        raise ValueError("not a finite number")\n'
        "    return value\n\n\n"
        "def _parse_json(text: str) -> dict:\n"
        '    """Parse JSON that repeats no key and holds only finite numbers."""\n',
    ),
    (
        "    return json.loads(text, object_pairs_hook=_hook)\n",
        "    return json.loads(text, object_pairs_hook=_hook, "
        "parse_float=_finite, parse_constant=_finite)\n",
    ),
    (
        "    except (ValueError, TypeError, OverflowError, json.JSONDecodeError, KeyError):\n",
        "    except (ValueError, TypeError, OverflowError, KeyError, RecursionError):\n",
    ),
    (
        "    if isinstance(version, bool) or version != 1:\n",
        "    if type(version) is not int or version != 1:\n",
    ),
]
for old, new in edits:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

## Step 2
Replace or create `tests/aiplatform/test_f2rep6_strict_input.py` with exactly this text, without its first line (`# FILE ...`):

```python
# FILE tests/aiplatform/test_f2rep6_strict_input.py
"""The comparison report refuses unclear evidence instead of skipping it."""

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
report = importlib.import_module("comparison_report")


def _data(**changes: Any) -> dict[str, Any]:
    """A complete made-up snapshot of twenty slices with one task and one attempt each."""
    data: dict[str, Any] = {
        "version": 1,
        "seed": 7,
        "groups": {f"slice-{n:02d}": [f"task-{n:02d}"] for n in range(20)},
        "attempts": {f"task-{n:02d}": 1 for n in range(20)},
        "rows": [
            {
                "id": f"task-{n:02d}",
                "attempt": 1,
                "prefill_ms": 1.0,
                "decode_ms": 1.0,
                "wall_s": 1.0,
            }
            for n in range(20)
        ],
        "findings": {
            f"case-{n:02d}": {"blocking": 1, "fixes": 1, "survived": 1} for n in range(1, 21)
        },
    }
    return data | changes


def _more_rows(row: object) -> list[object]:
    """The complete rows and one more."""
    return [*_data()["rows"], row]


def test_a_complete_snapshot_is_accepted_with_unrelated_rows() -> None:
    """Rows of other work are left out of the figures."""
    other = {"id": "marker", "attempt": 1, "prefill_ms": 9e6, "decode_ms": 0.0, "wall_s": 9e6}
    plain = report.summarize(json.dumps(_data()))
    assert plain["lean"]["blocking"] == plain["lifecycle"]["blocking"] == 10
    assert report.summarize(json.dumps(_data(rows=_more_rows(other)))) == plain


@pytest.mark.parametrize(
    "changes",
    [
        {"version": 1.0},
        {"version": True},
        {"rows": _more_rows(3)},
        {"rows": _more_rows({"attempt": 1, "note": "marker"})},
        {"rows": _more_rows({"id": 5, "note": "marker"})},
        {"rows": _more_rows({"id": "marker", "note": float("nan")})},
        {"rows": _more_rows({"id": "marker", "note": float("inf")})},
        {"rows": _data()["rows"][:-1]},
        {"rows": _more_rows(_data()["rows"][0])},
        {"groups": _data()["groups"] | {"slice-00": {"task-00": "marker"}}},
        {"attempts": _data()["attempts"] | {"task-00": 10**15}},
    ],
)
def test_unclear_evidence_is_refused_without_quoting_it(changes: dict[str, Any]) -> None:
    """Each fault gives the same fixed message."""
    with pytest.raises(ValueError, match=r"^invalid comparison report$"):
        report.summarize(json.dumps(_data(**changes)))


@pytest.mark.parametrize("text", ["[" * 100_000, '{"version": 1e999}', "", None])
def test_text_that_is_not_a_snapshot_is_refused(text: object) -> None:
    """Deep nesting, a number too large, nothing at all."""
    with pytest.raises(ValueError, match=r"^invalid comparison report$"):
        report.summarize(text)


def test_a_number_too_large_is_refused_in_a_field_that_is_not_used() -> None:
    """JSON can write a number that Python reads as infinity."""
    text = json.dumps(_data(rows=_more_rows({"id": "other", "note": 12345})))
    with pytest.raises(ValueError, match=r"^invalid comparison report$"):
        report.summarize(text.replace("12345", "1e999"))


@pytest.mark.parametrize("attempts", [[1], None, "marker"])
def test_attempts_must_be_a_mapping(attempts: object) -> None:
    """The lower function gives its own fixed message."""
    data = _data()
    with pytest.raises(ValueError, match=r"^incomplete comparison evidence$"):
        report.measured(data["groups"], attempts, data["rows"])


def test_the_command_survives_deep_nesting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command says one fixed line and shows no traceback."""
    path = tmp_path / "marker.json"
    path.write_text("[" * 100_000)
    assert report.main([str(path)]) == 2
    assert capsys.readouterr() == ("", "Comparison unavailable.\n")
```

## Read only these
- `sed -n 85,120p scripts/local-coder/comparison_report.py`

## Boundaries
Only the listed paths. Change nothing beyond the steps. No network, no new packages, only made-up values.

## Done when
All checks pass.
