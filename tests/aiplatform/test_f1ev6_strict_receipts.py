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
