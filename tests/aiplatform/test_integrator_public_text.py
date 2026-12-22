"""Test that private request data is never exposed in public PR text."""

from datetime import date

from tests.aiplatform.test_factory_step import FakeGitHub, ig


def test_private_data_not_in_public_pr() -> None:
    """Step must keep private title out of public PR when no reviewed text exists."""
    task = ig.Task(
        "r017", "Private phrase elm-saffron user@example.invalid", "local/r017", "a" * 40, "R0"
    )
    ledger = {"version": 1, "merges": [], "seeded": [], "prs": {}}
    fake = FakeGitHub(pr_head_val="b" * 40)
    ig.step(task, fake, ledger, ["config/**"], date(2026, 1, 1), False)
    assert len(fake.open_pr_calls) == 1
    branch, title, body = fake.open_pr_calls[0]
    assert branch == task.branch
    assert task.id in title
    assert task.id in body
    assert task.sha in body
    assert task.risk in body
    for secret in ("Private", "elm-saffron", "user@example.invalid"):
        assert secret not in title, f"{secret} leaked into title"
        assert secret not in body, f"{secret} leaked into body"
    assert "Merged by" not in body, "premature merge claim in body"
    assert fake.merge_calls == [], "merge must not be called"
