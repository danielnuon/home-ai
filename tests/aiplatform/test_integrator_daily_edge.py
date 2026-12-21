"""Edge-case tests for the integrator's daily cap and red_main path.

Verifies that the 10th merge on a day succeeds, the 11th is held, and that
red_main returns ([], False) when the main check is not failure.
"""

from datetime import timedelta
from unittest.mock import MagicMock

from tests.aiplatform.test_factory_step import SEED, TODAY, FakeGitHub, Task, _empty_ledger, ig


def _make_task(
    risk: str = "R0",
    sha: str = "a" * 40,
    branch: str = "local/final",
    task_id: str = "t1",
) -> Task:
    return Task(id=task_id, title="T", branch=branch, sha=sha, risk=risk)


def _build_ledger_with_merges(today_merges: int, yesterday_merges: int) -> dict:
    """Build a ledger with *today_merges* for today and *yesterday_merges* for yesterday."""
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]
    yesterday = TODAY - timedelta(days=1)
    for i in range(yesterday_merges):
        ledger["merges"].append(
            {
                "sha": f"y{i:02d}{'a' * 38}",
                "item": f"yesterday{i}",
                "risk": "R0",
                "owner_tapped": False,
                "reverted": False,
                "escape": False,
                "date": yesterday.isoformat(),
            }
        )
    for i in range(today_merges):
        ledger["merges"].append(
            {
                "sha": f"t{i:02d}{'b' * 38}",
                "item": f"today{i}",
                "risk": "R0",
                "owner_tapped": False,
                "reverted": False,
                "escape": False,
                "date": TODAY.isoformat(),
            }
        )
    return ledger


def test_tenth_merge_succeeds() -> None:
    """Test: 9 merges today + 2 yesterday -> 10th merge succeeds, reverted and escape are False."""
    ledger = _build_ledger_with_merges(today_merges=9, yesterday_merges=2)
    gh = FakeGitHub()
    task = _make_task(risk="R0", task_id="t1", sha="a" * 40, branch="local/t1")

    result = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )

    assert result.action == "merge"
    assert result.reason == "all checks passed"
    assert gh.merge_calls == [(1, "a" * 40)]
    assert len(ledger["merges"]) == 12  # 9 + 2 + 1
    new_record = ledger["merges"][-1]
    assert new_record["sha"] == gh.merge_val
    assert new_record["item"] == "t1"
    assert new_record["risk"] == "R0"
    assert new_record["owner_tapped"] is False
    assert new_record["reverted"] is False
    assert new_record["escape"] is False
    assert new_record["date"] == TODAY.isoformat()


def test_eleventh_merge_held() -> None:
    """Test: 10 merges today + 2 yesterday -> 11th merge is held for daily cap."""
    ledger = _build_ledger_with_merges(today_merges=10, yesterday_merges=2)
    gh = FakeGitHub(pr_head_val="b" * 40)
    task = _make_task(risk="R0", task_id="t2", sha="b" * 40, branch="local/t2")

    result = ig.step(
        task,
        gh,
        ledger,
        patterns=["scripts/local-coder/integrator.py"],
        today=TODAY,
        allow_r1=True,
    )

    assert result.action == "hold"
    assert result.reason == "daily merge cap reached"
    assert gh.merge_calls == []
    assert len(ledger["merges"]) == 12  # no new merge


def test_red_main_success() -> None:
    """Test: red_main returns ([], False) when main check is success."""
    gh = MagicMock()
    gh.main_sha.return_value = "c" * 40
    gh.check_state.return_value = "success"
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    result = ig.red_main(gh, ledger, since_green=[])
    assert result == ([], False)


def test_red_main_pending() -> None:
    """Test: red_main returns ([], False) when main check is pending."""
    gh = MagicMock()
    gh.main_sha.return_value = "c" * 40
    gh.check_state.return_value = "pending"
    ledger = _empty_ledger()
    ledger["seeded"] = SEED[:]

    result = ig.red_main(gh, ledger, since_green=[])
    assert result == ([], False)
