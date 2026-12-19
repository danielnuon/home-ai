"""GitHub API client for the integrator (spec v2 9.3.2, decision 259).

The integrator opens PRs, checks CI state, and merges factory branches to ``main``
without Claude. The transport is injected so tests can pass a fake. Queue tasks
gh1-gh3 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is itself a protected path.
"""

from collections.abc import Callable
from typing import NoReturn

Transport = Callable[[str, str, dict | None], tuple[int, dict]]


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def urllib_transport(url: str, method: str, body: dict | None) -> tuple[int, dict]:
    """Send an HTTP request to ``url`` using urllib; return (status, json).

    Args:
        url: The full URL to request.
        method: HTTP method string.
        body: Optional JSON-serialisable body dict.

    Returns:
        (status code, parsed JSON dict).
    """
    _not_written("claude")


def token_from_keychain() -> str:
    """Read the GitHub fine-grained token from the OS keychain.

    Returns:
        The token string.
    """
    _not_written("claude")


class GitHub:
    """Thin wrapper around the GitHub REST API for the integrator.

    ``transport`` is injected so tests can pass a fake. The base URL is
    ``https://api.github.com/repos/<repo>``.
    """

    def __init__(self, repo: str, token: str, transport: Transport) -> None:
        """Create a GitHub client.

        Args:
            repo: The ``owner/repo`` string.
            token: A GitHub fine-grained token (contents + pull_requests scopes).
            transport: A callable ``(method, path, body) -> (status, json)``.
        """
        self.repo = repo
        self.token = token
        self.transport = transport

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Open a PR from ``head`` against ``main``; return its number.

        If a PR for ``head`` is already open, return its number instead of
        creating a new one.

        Args:
            head: The branch name to merge from.
            title: The PR title.
            body: The PR body.

        Returns:
            The PR number.
        """
        _not_written("gh1-open-pr")

    def pr_files(self, number: int) -> list[str]:
        """Return the list of file paths changed in PR ``number``.

        Paginates with page size 100.

        Args:
            number: The PR number.

        Returns:
            The file paths in the PR.
        """
        _not_written("gh1-pr-files")

    def check_state(self, sha: str, name: str = "ci") -> str:
        """Return the CI check state for commit ``sha``.

        Queries ``/commits/<sha>/check-runs`` and returns the state for the
        check named ``name``.

        Args:
            sha: The commit SHA to check.
            name: The check-run name to look for.

        Returns:
            One of ``"success"``, ``"failure"``, ``"pending"``, ``"missing"``.
        """
        _not_written("gh2-check-state")

    def merge(self, number: int, sha: str) -> str:
        """Squash-merge PR ``number`` at commit ``sha``.

        Raises on 405 (method not allowed) or 409 (conflict).

        Args:
            number: The PR number.
            sha: The commit SHA to merge.

        Returns:
            The merge commit SHA.
        """
        _not_written("gh2-merge")

    def main_sha(self) -> str:
        """Return the current HEAD SHA of ``main``.

        Returns:
            The full commit SHA of ``main``.
        """
        _not_written("gh3-main-sha")
