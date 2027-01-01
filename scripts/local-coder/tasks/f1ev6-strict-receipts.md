---
id: f1ev6-strict-receipts
kind: rework
risk: R2
priority: 2
steps: 25
minutes: 25
data_class: public
depends_on: [f1ev4-counts-command]
allowed_paths:
  - scripts/local-coder/trial_evidence.py
  - tests/aiplatform/test_f1ev1_eligible_receipts.py
  - tests/aiplatform/test_f1ev6_strict_receipts.py
checks:
  - python -m pytest -q tests/aiplatform/test_f1ev1_eligible_receipts.py tests/aiplatform/test_f1ev2_verified_progress.py tests/aiplatform/test_f1ev3_receipt_snapshot.py tests/aiplatform/test_f1ev4_counts_command.py tests/aiplatform/test_f1ev6_strict_receipts.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/trial_evidence.py tests/aiplatform/test_f1ev1_eligible_receipts.py tests/aiplatform/test_f1ev6_strict_receipts.py
  - ruff format --check scripts/local-coder/trial_evidence.py tests/aiplatform/test_f1ev1_eligible_receipts.py tests/aiplatform/test_f1ev6_strict_receipts.py
---
# Refuse unclear trial evidence instead of skipping it

## Goal
Review found that the trial count skips a trial merge whose commit or pull request is missing, takes `0` for `false`, accepts unknown ledger fields and a commit of zeros, and ends in a traceback on deeply nested JSON. All of these must be refused. The older tests that expected the skipping are corrected.

## Step 1
Replace or create `scripts/local-coder/trial_evidence.py` with exactly this text, without its first line (`# FILE ...`):

```python
# FILE scripts/local-coder/trial_evidence.py
"""Count the first factory trial's merges from the ledger and from checks made by hand.

Offline accounting only: it reads two files and prints three numbers. It approves, merges and
marks nothing, and its totals are only as good as the checks they were given.
"""

import json
import math
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import integrator
from work_items import read_file

NEEDED = 10
"""Merges the trial needs."""

_FINAL_TASK = re.compile(r"(trial-(?:0[1-9]|1[0-2]))(?:-(?:note|fix1|fix2))?")
"""The task that is merged for a trial item: its last one, or a fix after its review."""
_SHA = re.compile(r"(?!0{40})[0-9a-f]{40}")
_FLAGS = ("owner_tapped", "reverted", "escape")


def _is_sha(value: object) -> bool:
    """Whether ``value`` is a full commit id that is not all zeros."""
    return isinstance(value, str) and _SHA.fullmatch(value) is not None


def _trial(row: Mapping[str, object]) -> str | None:
    """The trial a merge counts for; None for other work, another risk or a set flag."""
    item = row.get("item")
    match = _FINAL_TASK.fullmatch(item) if isinstance(item, str) else None
    if match is None or row.get("risk") != "R0" or any(row.get(k) is not False for k in _FLAGS):
        return None
    return match[1]


def candidates(
    merges: Iterable[Mapping[str, object]],
    prs: Mapping[str, int],
) -> tuple[tuple[str, str, str, int], ...]:
    """The trial's low-risk merges that nobody tapped, reverted or found a fault in.

    Args:
        merges: The ledger's merges, oldest first.
        prs: Task id to pull request number.

    Returns:
        ``(trial id, task id, commit, pull request)`` for each, in the given order.

    Raises:
        ValueError: A row is not a mapping, or such a merge has no valid commit or pull request,
            or shares its trial, commit or pull request with another.
    """
    seen: set[object] = set()
    found: list[tuple[str, str, str, int]] = []
    for row in merges:
        if not isinstance(row, Mapping):
            raise ValueError("invalid trial receipts")
        trial = _trial(row)
        if trial is None:
            continue
        task, sha = str(row["item"]), row.get("sha")
        number = prs.get(task)
        if not _is_sha(sha) or type(number) is not int or number < 1:
            raise ValueError("invalid trial receipts")
        if seen & {trial, sha, number}:
            raise ValueError("invalid trial receipts")
        seen |= {trial, sha, number}
        found.append((trial, task, str(sha), number))
    return tuple(found)


def progress(
    merges: Iterable[Mapping[str, object]],
    prs: Mapping[str, int],
    confirmations: Mapping[int, tuple[str, bool, bool]],
) -> dict[str, int]:
    """How many of the trial's merges somebody has checked.

    Args:
        merges: The ledger's merges, oldest first.
        prs: Task id to pull request number.
        confirmations: Pull request number to ``(merged commit, its CI passed, no frontier model
            helped)``.

    Returns:
        ``candidates``, ``confirmed`` (same commit, both answers true) and ``remaining``.

    Raises:
        ValueError: A confirmation has another shape, or :func:`candidates` refuses the merges.
    """
    for number, check in confirmations.items():
        if type(number) is not int or number < 1 or not isinstance(check, tuple) or len(check) != 3:
            raise ValueError("invalid trial confirmation")
        if not _is_sha(check[0]) or any(type(answer) is not bool for answer in check[1:]):
            raise ValueError("invalid trial confirmation")
    found = candidates(merges, prs)
    confirmed = sum(confirmations.get(number) == (sha, True, True) for _, _, sha, number in found)
    return {
        "candidates": len(found),
        "confirmed": confirmed,
        "remaining": max(0, NEEDED - confirmed),
    }


def _finite(text: str) -> float:
    """Refuse NaN, Infinity and a number too large for a float."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not a finite number")
    return value


def _decode(text: object) -> Any:
    """Decode JSON that repeats no field and holds only finite numbers."""
    if not isinstance(text, str):
        raise ValueError("not text")
    return json.loads(
        text,
        object_pairs_hook=integrator._unique_fields,
        parse_float=_finite,
        parse_constant=_finite,
    )


def _check_ledger(ledger: object) -> None:
    """Hold the ledger to the rules of ``integrator.load_ledger``, and to exactly its fields."""
    if not isinstance(ledger, dict) or set(ledger) != {"version", "merges", "prs", "seeded"}:
        raise ValueError("invalid ledger")
    merges, prs, seeded = ledger["merges"], ledger["prs"], ledger["seeded"]
    if type(ledger["version"]) is not int or ledger["version"] != integrator.LEDGER_VERSION:
        raise ValueError("unknown ledger version")
    if (
        not isinstance(merges, list)
        or not isinstance(prs, dict)
        or not isinstance(seeded, list)
        or any(not isinstance(row, dict) for row in merges)
        or any(type(number) is not int or number < 1 for number in prs.values())
        or any(type(result) is not bool for result in seeded)
    ):
        raise ValueError("invalid ledger fields")
    integrator._check_history(merges)


def _confirmations(checks: object) -> dict[int, tuple[str, bool, bool]]:
    """The checks by pull request; :func:`progress` looks at the values."""
    if not isinstance(checks, list):
        raise ValueError("not a list")
    found: dict[int, tuple[str, bool, bool]] = {}
    for check in checks:
        if not isinstance(check, dict) or set(check) != {"pr", "sha", "ci", "unassisted"}:
            raise ValueError("invalid check")
        if type(check["pr"]) is not int or check["pr"] in found:
            raise ValueError("invalid pull request")
        found[check["pr"]] = (check["sha"], check["ci"], check["unassisted"])
    return found


def snapshot(ledger_text: str, checks_text: str | None = None) -> dict[str, int]:
    """The same counts from the text of the two files.

    Args:
        ledger_text: The factory's ledger, as JSON.
        checks_text: A JSON list of ``{"pr", "sha", "ci", "unassisted"}``; None for no checks.

    Returns:
        The result of :func:`progress`.

    Raises:
        ValueError: Either text is not acceptable. The message never quotes it.
    """
    try:
        ledger = _decode(ledger_text)
        _check_ledger(ledger)
        checks = {} if checks_text is None else _confirmations(_decode(checks_text))
        return progress(ledger["merges"], ledger["prs"], checks)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("invalid trial snapshot") from None


def _read(argv: Sequence[str]) -> list[str]:
    """The text of the one or two files named."""
    if not 1 <= len(argv) <= 2 or any(not name or name.startswith("-") for name in argv):
        raise ValueError("expected LEDGER [CHECKS]")
    texts = [read_file(Path(name)) for name in argv]
    if None in texts:
        raise ValueError("unreadable file")
    return [text for text in texts if text is not None]


def main(argv: Sequence[str] | None = None) -> int:
    """Print the counts as one line of JSON.

    Args:
        argv: ``LEDGER [CHECKS]``; the command line when None.

    Returns:
        0, or 2 when a file is missing or not acceptable.
    """
    try:
        counts = snapshot(*_read(sys.argv[1:] if argv is None else argv))
    except (ValueError, OSError):
        sys.stderr.write("Trial evidence unavailable.\n")
        return 2
    sys.stdout.write(json.dumps(counts, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

## Step 2
Save this script in /tmp and run it from /work with `python3`, exactly as it is:

```python
"""Expect a refusal, not a silent gap, in the older tests of a missing commit or pull request."""

from pathlib import Path

path = Path("tests/aiplatform/test_f1ev1_eligible_receipts.py")
text = path.read_text()
start = text.index("class TestSha:")
end = text.index("    def test_valid_pr_accepted(")
part = text[start:end]
old, new = "        assert trial_evidence.candidates(", "            trial_evidence.candidates("
raises = '        with pytest.raises(ValueError, match=r"^invalid trial receipts$"):\n'
assert part.count(old) == part.count(") == ()\n") == 10
part = part.replace(old, raises + new).replace(") == ()\n", ")\n")
part = part.replace("_excluded(", "_refused(").replace("excluded", "refused")
part = part.replace("Missing PR excludes the row.", "Missing PR is refused.")
path.write_text(text[:start] + part + text[end:])
```

## Step 3
Replace or create `tests/aiplatform/test_f1ev6_strict_receipts.py` with exactly this text, without its first line (`# FILE ...`):

```python
# FILE tests/aiplatform/test_f1ev6_strict_receipts.py
"""The trial count refuses unclear evidence with one fixed message, and counts exact matches."""

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
evidence = importlib.import_module("trial_evidence")

SHA = "a" * 40


def _merge(**changes: Any) -> dict[str, Any]:
    """A made-up merge of the first trial item."""
    row = {
        "item": "trial-01-note",
        "sha": SHA,
        "risk": "R0",
        "owner_tapped": False,
        "reverted": False,
        "escape": False,
        "date": "2026-12-31",
    }
    return row | changes


def _ledger(*merges: dict[str, Any], **changes: Any) -> str:
    """A ledger with these merges, whose pull requests are numbered from 5."""
    prs = {row["item"]: number for number, row in enumerate(merges, start=5)}
    ledger = {"version": 1, "merges": list(merges), "prs": prs, "seeded": []}
    return json.dumps(ledger | changes)


def _check(**changes: Any) -> str:
    """The checks file with one check of pull request 5."""
    return json.dumps([{"pr": 5, "sha": SHA, "ci": True, "unassisted": True} | changes])


@pytest.mark.parametrize("flag", ["owner_tapped", "reverted", "escape"])
def test_a_zero_is_not_the_answer_no(flag: str) -> None:
    """A flag counts as unset only when it is exactly false."""
    assert evidence.candidates([_merge(**{flag: 0})], {"trial-01-note": 5}) == ()


@pytest.mark.parametrize("sha", ["0" * 40, SHA + "\n", None])
def test_a_trial_merge_without_a_real_commit_stops_the_count(sha: object) -> None:
    """It is never left out silently."""
    with pytest.raises(ValueError, match=r"^invalid trial receipts$"):
        evidence.candidates([_merge(sha=sha)], {"trial-01-note": 5})


@pytest.mark.parametrize(
    "ledger",
    [
        _ledger(_merge(), extra="marker"),
        _ledger(_merge(), version=1.0),
        _ledger(_merge(), prs={}),
        _ledger(_merge(), _merge(item="trial-01-fix1", sha="b" * 40)),
        _ledger(_merge(risk=["marker"])),
        _ledger(_merge(note=float("nan"))),
        _ledger(_merge(note=12345)).replace("12345", "1e999"),
        "[" * 100_000,
        None,
    ],
)
def test_an_unclear_ledger_gives_the_fixed_message(ledger: object) -> None:
    """The message quotes nothing, whichever function refused it."""
    with pytest.raises(ValueError, match=r"^invalid trial snapshot$"):
        evidence.snapshot(ledger)


@pytest.mark.parametrize(
    "changes",
    [{"sha": "0" * 40}, {"pr": True}, {"pr": 0}, {"ci": 1}, {"unassisted": None}, {"x": "marker"}],
)
def test_an_unclear_check_gives_the_fixed_message(changes: dict[str, Any]) -> None:
    """Also when the check is about a pull request that is not in the ledger."""
    with pytest.raises(ValueError, match=r"^invalid trial snapshot$"):
        evidence.snapshot(_ledger(), _check(**changes))


@pytest.mark.parametrize(
    ("changes", "confirmed"),
    [
        ({}, 1),
        ({"sha": "b" * 40}, 0),
        ({"ci": False}, 0),
        ({"unassisted": False}, 0),
        ({"pr": 6}, 0),
    ],
)
def test_only_an_exact_check_confirms(changes: dict[str, Any], confirmed: int) -> None:
    """The same commit and pull request, green CI and no help."""
    counts = evidence.snapshot(_ledger(_merge()), _check(**changes))
    assert counts == {"candidates": 1, "confirmed": confirmed, "remaining": 10 - confirmed}


def test_the_command_survives_deep_nesting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command says one fixed line and shows no traceback."""
    path = tmp_path / "marker.json"
    path.write_text("[" * 100_000)
    assert evidence.main([str(path)]) == 2
    assert capsys.readouterr() == ("", "Trial evidence unavailable.\n")
```

## Read only these
- `sed -n 150,205p tests/aiplatform/test_f1ev1_eligible_receipts.py`

## Boundaries
Only the listed paths. Change nothing beyond the steps. No network, no new packages, only made-up values.

## Done when
All checks pass.
