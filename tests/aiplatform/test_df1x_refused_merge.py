"""A merge GitHub refuses for certain doesn't keep the tasks after it from merging."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tests.aiplatform import test_df1_uncertain_merge as base

ig = base.ig
client = sys.modules["github_client"]
SHAS = {"t1": "a" * 40, "t2": "b" * 40}


class Refusing(base.FakeGitHub):
    """Refuses the first task's merge with one status and merges the second."""

    def __init__(self, status: int) -> None:
        """Keep the status to answer with."""
        super().__init__()
        self.status = status

    def pr_head(self, number: int) -> str:
        """Each pull request has its own task's commit."""
        return SHAS["t1"] if number == 100 else SHAS["t2"]

    def merge(self, number: int, sha: str) -> str:
        """Refuse the first one."""
        if number == 100:
            raise client.GitHubError(self.status, "PUT merge")
        return "c" * 40


@pytest.mark.parametrize(("status", "merged"), [(405, ["t2"]), (409, ["t2"]), (500, []), (200, [])])
def test_refused_merge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: int, merged: list[str]
) -> None:
    """Only 405 and 409 say that nothing happened; after any other answer the pass stops."""
    rows = [
        {"id": i, "title": i, "branch": f"local/{i}", "sha": sha, "risk": "R0"}
        | {"state": "review", "review": "approve"}
        for i, sha in SHAS.items()
    ]
    (tmp_path / "status.json").write_text(json.dumps(rows))
    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps({"version": 1, "merges": [], "seeded": [], "prs": {}}))
    (tmp_path / "patterns.txt").write_text("config/**\n")
    monkeypatch.setattr(ig, "GitHub", lambda *a, **k: Refusing(status))
    monkeypatch.setattr(client, "token_from_keychain", MagicMock(return_value="made-up"))
    files = {"--status": "status.json", "--ledger": "ledger.json", "--patterns": "patterns.txt"}
    argv = [part for flag, name in files.items() for part in (flag, str(tmp_path / name))]
    assert ig.main(["--repo", "owner/repo", *argv, "--watch-main"]) == 1
    assert [row["item"] for row in json.loads(ledger.read_text())["merges"]] == merged
