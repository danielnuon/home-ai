---
id: mh5-rerun-failed
kind: feature
risk: R2
priority: 7
steps: 20
minutes: 20
data_class: public
gates: [done:wp7-failed-jobs]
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
When main turns red, its failed jobs run once more before anything else happens. `GitHub.rerun_failed` asks GitHub for that, and shares the reading of check runs with `failed_jobs`. The work below is finished and tested: apply it exactly and change nothing else. Never write github_client.py as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/github_client.py",
        r'''        data = self._request(
            "GET",
            f"/repos/{self.repo}/commits/{sha}/check-runs?filter=latest&per_page={PAGE_SIZE}",
            None,
            200,
        )
        if not isinstance(data, dict):
            raise GitHubError(200, "incomplete check runs")
        check_runs = data.get("check_runs")
        if not isinstance(check_runs, list) or not all(isinstance(r, dict) for r in check_runs):
            raise GitHubError(200, "incomplete check runs")
        total_count = data.get("total_count")
        if type(total_count) is not int:
            raise GitHubError(200, "incomplete check runs")
        if total_count != len(check_runs):
            raise GitHubError(200, "incomplete check runs")
        names: set[str] = set()
        for run in check_runs:
''',
        r'''        names: set[str] = set()
        for run in self._runs(sha):
''',
    ),
    (
        "scripts/local-coder/github_client.py",
        r'''        return sorted(names)

    def merge(''',
        r'''        return sorted(names)

    def rerun_failed(self, sha: str) -> None:
        """Run the failed jobs of commit ``sha`` once more.

        Reads the check runs as :meth:`failed_jobs` does. For each workflow run with a failed
        ``"github-actions"`` job, in ascending order of its id, one
        ``POST /actions/runs/<id>/rerun-failed-jobs`` (201). The id comes from the job's
        ``details_url``, which must be this repository's.

        Args:
            sha: The commit.

        Raises:
            GitHubError: No job failed, a link has another shape, or GitHub refused.
        """
        sha = _sha(sha)
        link = re.compile(
            re.escape(f"https://github.com/{self.repo}/actions/runs/")
            + r"([0-9]{1,20})/job/[0-9]{1,20}"
        )
        ids: set[int] = set()
        for run in self._runs(sha):
            if not _is_failed_run(run, sha):
                continue
            url = run.get("details_url")
            found = link.fullmatch(url) if isinstance(url, str) else None
            if found is None:  # Outside text: it must never reach a request.
                raise GitHubError(200, "invalid check run link")
            ids.add(int(found[1]))
        if not ids:
            raise GitHubError(200, "no failed run")
        for run_id in sorted(ids):
            path = f"/repos/{self.repo}/actions/runs/{run_id}/rerun-failed-jobs"
            self._request("POST", path, None, 201)

    def _runs(self, sha: str) -> list[dict[str, Any]]:
        """The latest check runs of a checked commit id, or a refusal when some are missing."""
        data = self._request(
            "GET",
            f"/repos/{self.repo}/commits/{sha}/check-runs?filter=latest&per_page={PAGE_SIZE}",
            None,
            200,
        )
        if not isinstance(data, dict):
            raise GitHubError(200, "incomplete check runs")
        check_runs = data.get("check_runs")
        if not isinstance(check_runs, list) or not all(isinstance(r, dict) for r in check_runs):
            raise GitHubError(200, "incomplete check runs")
        total_count = data.get("total_count")
        if type(total_count) is not int:
            raise GitHubError(200, "incomplete check runs")
        if total_count != len(check_runs):
            raise GitHubError(200, "incomplete check runs")
        return check_runs

    def merge(''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_mh5_rerun_failed.py with this text.
```python
"""GitHub runs the failed jobs of a commit once more (mh5)."""

from typing import Any

import pytest

from tests.aiplatform.test_factory_github_pr import API_ROOT, GitHubError, _make_github

SHA = "a" * 40
RUNS = "https://github.com/owner/repo/actions/runs"


def _run(run_id: int = 7, job: int = 1, **changes: Any) -> dict[str, Any]:
    """A failed job of workflow run ``run_id``, with any field changed."""
    run = {
        "name": "test",
        "status": "completed",
        "conclusion": "failure",
        "head_sha": SHA,
        "app": {"slug": "github-actions"},
        "details_url": f"{RUNS}/{run_id}/job/{job}",
    }
    return run | changes


def _answer(*runs: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """GitHub's list of check runs."""
    return 200, {"check_runs": list(runs), "total_count": len(runs)}


def test_each_workflow_run_starts_once_in_order() -> None:
    """Two failed jobs of one run need one request."""
    github, transport = _make_github(
        [_answer(_run(12), _run(7), _run(7, job=2)), (201, {}), (201, {})]
    )
    github.rerun_failed(SHA)
    assert [(method, url, body) for method, url, body, _headers in transport.calls] == [
        (
            "GET",
            f"{API_ROOT}/repos/owner/repo/commits/{SHA}/check-runs?filter=latest&per_page=100",
            None,
        ),
        ("POST", f"{API_ROOT}/repos/owner/repo/actions/runs/7/rerun-failed-jobs", None),
        ("POST", f"{API_ROOT}/repos/owner/repo/actions/runs/12/rerun-failed-jobs", None),
    ]


def test_only_failed_jobs_of_this_commit_count() -> None:
    """A job that runs, passed, or belongs to another app or commit is left out."""
    others = [
        _run(1, status="in_progress", conclusion=None),
        _run(2, conclusion="success"),
        _run(3, app={"slug": "other"}),
        _run(4, head_sha="b" * 40),
    ]
    github, transport = _make_github([_answer(*others)])
    with pytest.raises(GitHubError, match="no failed run"):
        github.rerun_failed(SHA)
    assert len(transport.calls) == 1

    github, transport = _make_github([_answer(*others, _run(5)), (201, {})])
    github.rerun_failed(SHA)
    assert [call[1].rsplit("/", 2)[1] for call in transport.calls[1:]] == ["5"]


@pytest.mark.parametrize(
    "link",
    [
        None,
        7,
        "",
        "https://github.com/owner/other/actions/runs/7/job/1",
        "http://github.com/owner/repo/actions/runs/7/job/1",
        f"{RUNS}/../7/job/1",
        f"{RUNS}/7/job/1?x=1",
        f"{RUNS}/7/job/1\n",
        f"{RUNS}/7",
        f"{RUNS}/{'7' * 21}/job/1",
    ],
)
def test_another_link_is_refused_before_any_rerun(link: object) -> None:
    """One bad link stops them all, also when a good one came first."""
    github, transport = _make_github([_answer(_run(3), _run(details_url=link))])
    with pytest.raises(GitHubError, match="invalid check run link"):
        github.rerun_failed(SHA)
    assert len(transport.calls) == 1


def test_an_incomplete_list_is_refused() -> None:
    """A list that is longer than one page can hide a failed job."""
    github, transport = _make_github([(200, {"check_runs": [_run()], "total_count": 2})])
    with pytest.raises(GitHubError, match="incomplete check runs"):
        github.rerun_failed(SHA)
    assert len(transport.calls) == 1


def test_a_missing_right_comes_out_without_the_token() -> None:
    """The token may not be allowed to start jobs."""
    github, _transport = _make_github([_answer(_run()), (403, {"message": "tok"})])
    with pytest.raises(GitHubError) as caught:
        github.rerun_failed(SHA)
    assert caught.value.status == 403
    assert str(caught.value) == "POST /repos/owner/repo/actions/runs/7/rerun-failed-jobs 403"


def test_a_short_commit_id_sends_nothing() -> None:
    """Only a full commit id reaches GitHub."""
    github, transport = _make_github([])
    with pytest.raises(GitHubError, match="invalid commit id"):
        github.rerun_failed("abc1234")
    assert transport.calls == []
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
