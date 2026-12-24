---
id: mh5-rerun-failed
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
gates: [done:wp7b-history-faults]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_mh5_rerun_failed.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh5_rerun_failed.py tests/aiplatform/test_wp7_failed_jobs.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_mh5_rerun_failed.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_mh5_rerun_failed.py
  - mypy --follow-imports=silent scripts/local-coder/github_client.py
---
# GitHub: run the failed jobs again

## Goal
Add a public method `rerun_failed` to class `GitHub` in scripts/local-coder/github_client.py: it runs the failed jobs of a commit again. It shares one private helper, `_runs`, with `failed_jobs`, which must behave as before. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/github_client.py")
text = path.read_text()
old = """        sha = _sha(sha)
        data = self._request(
            "GET",
            f"/repos/{self.repo}/commits/{sha}/check-runs?filter=latest&per_page={PAGE_SIZE}",
"""
new = """        names: set[str] = set()
        for run in self._runs(_sha(sha)):
            if not _is_failed_run(run, sha):
                continue
            name = _job_name(run)
            if name is not None:
                names.add(name)
        return sorted(names)

    def rerun_failed(self, sha: str) -> None:
        \"\"\"Run the failed jobs of commit ``sha`` again.

        Reads the check runs as :meth:`failed_jobs` does. Each failed one's ``details_url`` names
        its workflow run; for each different run, in ascending order,
        ``POST /actions/runs/<id>/rerun-failed-jobs`` (201). A link of any other shape is refused
        before the first request that changes something, and so is a commit with no failed run.

        Args:
            sha: The commit.
        \"\"\"
        found = {
            self._run_id(run.get("details_url"))
            for run in self._runs(_sha(sha))
            if _is_failed_run(run, sha)
        }
        if not found:
            raise GitHubError(200, "no failed run")
        for number in sorted(found):
            path = f"/repos/{self.repo}/actions/runs/{number}/rerun-failed-jobs"
            self._request("POST", path, None, 201)

    def _run_id(self, url: object) -> int:
        \"\"\"The workflow run a check run's link names; the link is outside text.\"\"\"
        link = re.escape(f"https://github.com/{self.repo}/actions/runs/")
        match = re.fullmatch(link + r"([0-9]{1,20})/job/[0-9]{1,20}", str(url))
        if match is None:
            raise GitHubError(200, "invalid check run link")
        return int(match[1])

    def _runs(self, sha: str) -> list[dict[str, Any]]:
        \"\"\"Every latest check run of commit ``sha``; a partial list is refused.\"\"\"
        data = self._request(
            "GET",
            f"/repos/{self.repo}/commits/{sha}/check-runs?filter=latest&per_page={PAGE_SIZE}",
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        if total_count != len(check_runs):
            raise GitHubError(200, "incomplete check runs")
        names: set[str] = set()
        for run in check_runs:
            if not _is_failed_run(run, sha):
                continue
            name = _job_name(run)
            if name is not None:
                names.add(name)
        return sorted(names)
"""
new = """        if total_count != len(check_runs):
            raise GitHubError(200, "incomplete check runs")
        return check_runs
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_mh5_rerun_failed.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_mh5_rerun_failed.py
"""Tests for running the failed jobs of a commit again."""

from typing import Any

import pytest

from tests.aiplatform.test_factory_github_pr import GitHub, GitHubError

SHA = "a" * 40
LINK = "https://github.com/owner/repo/actions/runs/"


def failed(run: int, job: int, **changes: Any) -> dict[str, Any]:
    """One failed check run; ``changes`` replaces its fields."""
    found: dict[str, Any] = {
        "name": f"job {job}",
        "app": {"slug": "github-actions"},
        "head_sha": SHA,
        "status": "completed",
        "conclusion": "failure",
        "details_url": f"{LINK}{run}/job/{job}",
    }
    return found | changes


def client(runs: list[Any], post: int = 201) -> tuple[Any, list[tuple[str, str, Any]]]:
    """A client over a fake GitHub with these check runs, and the requests it receives."""
    calls: list[tuple[str, str, Any]] = []

    def transport(method: str, url: str, body: Any, headers: dict[str, str]) -> tuple[int, Any]:
        calls.append((method, url.removeprefix("https://api.github.com/repos/owner/repo"), body))
        if method == "GET":
            return 200, {"total_count": len(runs), "check_runs": runs}
        return post, {}

    return GitHub("owner/repo", "tok", transport), calls


def posts(calls: list[tuple[str, str, Any]]) -> list[tuple[str, str, Any]]:
    """The requests that change something."""
    return [call for call in calls if call[0] != "GET"]


def test_each_failed_run_is_repeated_once() -> None:
    """Two failed jobs of one run need one request, and the runs go in number order."""
    github, calls = client([failed(12, 1), failed(7, 2), failed(7, 3)])
    assert github.rerun_failed(SHA) is None
    assert calls == [
        ("GET", f"/commits/{SHA}/check-runs?filter=latest&per_page=100", None),
        ("POST", "/actions/runs/7/rerun-failed-jobs", None),
        ("POST", "/actions/runs/12/rerun-failed-jobs", None),
    ]


OTHERS = [
    failed(3, 1, status="in_progress", conclusion=None),
    failed(4, 1, conclusion="success"),
    failed(4, 2, conclusion="skipped"),
    failed(4, 3, conclusion="neutral"),
    failed(5, 1, app={"slug": "other-app"}),
    failed(5, 2, app=None),
    failed(6, 1, head_sha="b" * 40),
]


def test_other_runs_are_left_alone() -> None:
    """Only a failed job of this commit, run by GitHub Actions, is repeated."""
    github, calls = client([*OTHERS, failed(7, 1)])
    github.rerun_failed(SHA)
    assert [path for _, path, _ in posts(calls)] == ["/actions/runs/7/rerun-failed-jobs"]


@pytest.mark.parametrize("runs", [[], OTHERS])
def test_nothing_failed(runs: list[Any]) -> None:
    """With no failed run there is nothing to repeat, and that is an error."""
    github, calls = client(runs)
    with pytest.raises(GitHubError, match=r"^no failed run$"):
        github.rerun_failed(SHA)
    assert posts(calls) == []


@pytest.mark.parametrize(
    "link",
    [
        None,
        7,
        "",
        "https://github.com/owner/other/actions/runs/7/job/1",
        "https://github.com/owner/repo/actions/runs/7",
        "http://github.com/owner/repo/actions/runs/7/job/1",
        f"{LINK}7/../8/job/1",
        f"{LINK}7/job/1?check=1",
        f"{LINK}7/job/1\n",
        f"{LINK}{'7' * 21}/job/1",
        f"{LINK}/job/1",
        f"{LINK}\u0667/job/1",
    ],
)
def test_a_strange_link_stops_everything(link: object) -> None:
    """A link is outside text: one bad link means that no run is repeated."""
    github, calls = client([failed(3, 1), failed(7, 1, details_url=link)])
    with pytest.raises(GitHubError, match=r"^invalid check run link$"):
        github.rerun_failed(SHA)
    assert posts(calls) == []


def test_a_missing_link_stops_everything() -> None:
    """A failed run without a link is refused as well."""
    run = failed(7, 1)
    del run["details_url"]
    github, calls = client([run])
    with pytest.raises(GitHubError, match=r"^invalid check run link$"):
        github.rerun_failed(SHA)
    assert posts(calls) == []


def test_a_partial_list_is_refused() -> None:
    """An entry that is no object means that the list cannot be trusted."""
    github, calls = client([failed(7, 1), "text"])
    with pytest.raises(GitHubError, match=r"^incomplete check runs$"):
        github.rerun_failed(SHA)
    assert posts(calls) == []


def test_a_token_without_the_right() -> None:
    """GitHub's refusal comes out with its status and never shows the token."""
    github, _ = client([failed(7, 1)], post=403)
    with pytest.raises(GitHubError) as caught:
        github.rerun_failed(SHA)
    assert caught.value.status == 403
    assert github.token not in str(caught.value)


def test_a_short_commit_id_asks_nothing() -> None:
    """The commit must be a full id before any request."""
    github, calls = client([failed(7, 1)])
    with pytest.raises(GitHubError, match=r"^invalid commit id$"):
        github.rerun_failed("a" * 7)
    assert calls == []
```

## Read only these
- `sed -n '/^def _is_failed_run(/,/^def _job_name(/p' scripts/local-coder/github_client.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
