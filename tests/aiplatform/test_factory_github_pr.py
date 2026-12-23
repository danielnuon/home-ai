"""Tests for GitHub.open_pr, GitHub.pr_head and GitHub.pr_files."""

import importlib.util
import sys
from pathlib import Path

import pytest

# Load the module under test
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "github_client.py"
sys.path.insert(0, str(_PATH.parent))
_SPEC = importlib.util.spec_from_file_location("github_client_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ghc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ghc
_SPEC.loader.exec_module(ghc)

GitHub = ghc.GitHub
GitHubError = ghc.GitHubError
API_ROOT = ghc.API_ROOT
PAGE_SIZE = ghc.PAGE_SIZE
MAX_PAGES = ghc.MAX_PAGES


class FakeTransport:
    """A fake transport that pops the next (status, json) from a list and records each call."""

    def __init__(self, responses: list[tuple[int, dict | list]]) -> None:
        """Initialize with a list of (status, json) responses."""
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict | None, dict]] = []

    def __call__(
        self, method: str, url: str, body: dict | None, headers: dict[str, str]
    ) -> tuple[int, dict | list]:
        """Record the call and pop the next response."""
        self.calls.append((method, url, body, headers))
        status, json_data = self.responses.pop(0)
        return status, json_data


def _make_github(responses: list[tuple[int, dict | list]]) -> tuple[GitHub, FakeTransport]:
    """Create a GitHub client with a fake transport."""
    transport = FakeTransport(responses)
    gh = GitHub("owner/repo", "tok", transport)
    return gh, transport


def test_open_pr_creates() -> None:
    """open_pr when list returns empty, creates PR."""
    gh, transport = _make_github(
        [
            (200, []),
            (201, {"number": 42}),
        ]
    )
    result = gh.open_pr("local/x", "T", "B")
    assert result == 42
    assert len(transport.calls) == 2
    # First call: GET list
    method1, url1, body1, headers1 = transport.calls[0]
    assert method1 == "GET"
    assert url1 == f"{API_ROOT}/repos/owner/repo/pulls?state=open&head=owner:local/x"
    assert body1 is None
    assert headers1["Authorization"] == "Bearer tok"
    assert headers1["Accept"] == "application/vnd.github+json"
    assert headers1["X-GitHub-Api-Version"] == "2022-11-28"
    # Second call: POST create
    method2, url2, body2, _headers2 = transport.calls[1]
    assert method2 == "POST"
    assert url2 == f"{API_ROOT}/repos/owner/repo/pulls"
    assert body2 == {"head": "local/x", "base": "main", "title": "T", "body": "B"}


def test_open_pr_existing() -> None:
    """open_pr when list returns existing PR."""
    gh, transport = _make_github(
        [
            (200, [{"number": 7, "base": {"ref": "main"}}]),
        ]
    )
    result = gh.open_pr("local/x", "T", "B")
    assert result == 7
    assert len(transport.calls) == 1
    method, url, body, _headers = transport.calls[0]
    assert method == "GET"
    assert url == f"{API_ROOT}/repos/owner/repo/pulls?state=open&head=owner:local/x"
    assert body is None


def test_headers_present() -> None:
    """Every request carries the required headers."""
    gh, transport = _make_github(
        [
            (200, []),
            (201, {"number": 1}),
        ]
    )
    gh.open_pr("local/x", "T", "B")
    for _method, _url, _body, headers in transport.calls:
        assert headers["Authorization"] == "Bearer tok"
        assert headers["Accept"] == "application/vnd.github+json"
        assert headers["X-GitHub-Api-Version"] == "2022-11-28"


def test_pr_head() -> None:
    """pr_head returns the head sha."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (200, {"head": {"sha": sha}, "changed_files": 1}),
        ]
    )
    result = gh.pr_head(5)
    assert result == sha
    assert len(transport.calls) == 1
    method, url, _body, _headers = transport.calls[0]
    assert method == "GET"
    assert url == f"{API_ROOT}/repos/owner/repo/pulls/5"


def test_pr_files_one_page() -> None:
    """pr_files one page of 2 entries."""
    gh, transport = _make_github(
        [
            (
                200,
                [
                    {"filename": "a.py"},
                    {"filename": "b.py"},
                ],
            ),
        ]
    )
    result = gh.pr_files(5)
    assert result == ["a.py", "b.py"]
    assert len(transport.calls) == 1
    method, url, _body, _headers = transport.calls[0]
    assert method == "GET"
    assert f"per_page={PAGE_SIZE}" in url
    assert "page=1" in url


def test_pr_files_renamed() -> None:
    """pr_files with renamed entry."""
    gh, _transport = _make_github(
        [
            (
                200,
                [
                    {"filename": "b.py", "previous_filename": "a.py"},
                ],
            ),
        ]
    )
    result = gh.pr_files(5)
    assert result == ["b.py", "a.py"]


def test_pr_files_pagination() -> None:
    """pr_files pagination: 100 + 100 + 3 = 203 entries across 3 pages."""
    page1 = [{"filename": f"file{i}.py"} for i in range(100)]
    page2 = [{"filename": f"file{i}.py"} for i in range(100, 200)]
    page3 = [{"filename": f"file{i}.py"} for i in range(200, 203)]
    gh, transport = _make_github(
        [
            (200, page1),
            (200, page2),
            (200, page3),
        ]
    )
    result = gh.pr_files(5)
    assert len(result) == 203
    assert len(transport.calls) == 3
    # Verify URLs
    assert "page=1" in transport.calls[0][1]
    assert "page=2" in transport.calls[1][1]
    assert "page=3" in transport.calls[2][1]


def test_pr_files_max_pages() -> None:
    """31 full pages should stop after MAX_PAGES calls."""
    full_page = [{"filename": f"file{i}.py"} for i in range(PAGE_SIZE)]
    responses = [(200, full_page)] * MAX_PAGES
    gh, _transport = _make_github(responses)
    result = gh.pr_files(5)
    assert len(result) == PAGE_SIZE * MAX_PAGES
    assert len(gh.transport.calls) == MAX_PAGES


def test_pr_head_error() -> None:
    """GitHubError on unexpected status."""
    gh, _transport = _make_github(
        [
            (404, {"message": "Not Found"}),
        ]
    )
    with pytest.raises(GitHubError) as exc_info:
        gh.pr_head(5)
    err = exc_info.value
    assert err.status == 404
    assert "tok" not in str(err)
