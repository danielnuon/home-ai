"""GitHub REST client for the integrator (spec v2 9.3.2, decision 259).

The integrator opens PRs, reads their files and head, checks the required ``ci`` run, and
squash-merges factory branches to ``main`` without Claude. Every call goes through an injected
:data:`Transport`, so tests pass a fake and nothing here opens a socket. The token is sent only
in the ``Authorization`` header and never appears in an error, a log line or a return value.

Queue tasks ig1-ig3 write the bodies; :func:`urllib_transport` and :func:`token_from_keychain`
are written by Claude (they hold the network call and the secret). The docstrings and constants
are the contract (pinned in ``test_factory_contracts.py``). This file is a protected path.
"""

from collections.abc import Callable
from typing import Any, NoReturn

Transport = Callable[[str, str, dict[str, Any] | None, dict[str, str]], tuple[int, Any]]
"""``(method, url, json_body_or_None, headers) -> (status, parsed_json_or_None)``."""

API_ROOT = "https://api.github.com"
"""Base URL; every request URL starts with it."""
PAGE_SIZE = 100
"""``per_page`` for paginated lists; a page shorter than this is the last one."""
MAX_PAGES = 30
"""Stop paging after this many pages (3,000 files), whatever the last page held."""
KEYCHAIN_SERVICE = "home-ai-integrator"
"""Keychain item that holds the fine-grained token (contents and pull requests, this repo)."""


class GitHubError(Exception):
    """A GitHub call answered with an unexpected status.

    ``status`` is the HTTP status. The message names the method, the path after
    :data:`API_ROOT` and the status, never the token or the response body.
    """

    def __init__(self, status: int, message: str) -> None:
        """Keep the status beside the message.

        Args:
            status: The HTTP status.
            message: The message (method, path, status).
        """
        super().__init__(message)
        self.status = status


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def urllib_transport(
    method: str, url: str, body: dict[str, Any] | None, headers: dict[str, str]
) -> tuple[int, Any]:
    """The real :data:`Transport`: one HTTPS request with ``urllib``, 30 s timeout.

    Refuses any ``url`` that does not start with :data:`API_ROOT`. An HTTP error status is
    returned, not raised; a network failure raises ``OSError``.

    Args:
        method: ``GET``, ``POST`` or ``PUT``.
        url: The full URL.
        body: A JSON body, or None.
        headers: Request headers.

    Returns:
        (status, parsed JSON or None for an empty body).
    """
    _ = (method, url, body, headers)
    _not_written("claude")


def token_from_keychain() -> str:
    """The integrator's token from the login keychain item :data:`KEYCHAIN_SERVICE`.

    Returns:
        The token.
    """
    _not_written("claude")


class GitHub:
    """The integrator's view of one repository.

    Each request sends ``Authorization: Bearer <token>``,
    ``Accept: application/vnd.github+json`` and ``X-GitHub-Api-Version: 2022-11-28``, to
    ``API_ROOT + "/repos/" + repo + <path>``. A status other than the one each method expects
    raises :class:`GitHubError`.
    """

    def __init__(self, repo: str, token: str, transport: Transport) -> None:
        """Bind the client to ``repo`` (``owner/name``).

        Args:
            repo: The ``owner/name`` string.
            token: The fine-grained token.
            transport: The :data:`Transport` to send requests with.
        """
        self.repo = repo
        self.token = token
        self.transport = transport

    def _request(self, method: str, path: str, body: dict[str, Any] | None, expect: int) -> Any:
        """Build the URL and headers, call the transport, raise GitHubError on wrong status.

        Args:
            method: HTTP method.
            path: Path after API_ROOT.
            body: JSON body or None.
            expect: Expected HTTP status.

        Returns:
            The parsed JSON body.

        Raises:
            GitHubError: If the status does not match ``expect``.
        """
        url = API_ROOT + path
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        status, data = self.transport(method, url, body, headers)
        if status != expect:
            raise GitHubError(status, f"{method} {path} {status}")
        return data

    def open_pr(self, head: str, title: str, body: str) -> int:
        """The number of the open PR from branch ``head`` into ``main``, opening one if none.

        First ``GET /pulls?state=open&head=<owner>:<head>`` (200); if it lists a PR, return
        the first one's number. Otherwise ``POST /pulls`` with ``head``, ``base`` ``"main"``,
        ``title`` and ``body`` (201) and return the new number.

        Args:
            head: The branch to merge from.
            title: The PR title.
            body: The PR body.

        Returns:
            The PR number.
        """
        owner, _ = self.repo.split("/")
        list_path = f"/repos/{self.repo}/pulls?state=open&head={owner}:{head}"
        data = self._request("GET", list_path, None, 200)
        if data and len(data) > 0:
            return data[0]["number"]
        create_body = {"head": head, "base": "main", "title": title, "body": body}
        data = self._request("POST", f"/repos/{self.repo}/pulls", create_body, 201)
        return data["number"]

    def pr_head(self, number: int) -> str:
        """The head commit of PR ``number``: ``GET /pulls/<n>`` (200), its ``head.sha``.

        Args:
            number: The PR number.

        Returns:
            The full head sha.
        """
        path = f"/repos/{self.repo}/pulls/{number}"
        data = self._request("GET", path, None, 200)
        return data["head"]["sha"]

    def pr_files(self, number: int) -> list[str]:
        """Every path PR ``number`` changes, in GitHub's order.

        ``GET /pulls/<n>/files?per_page=<PAGE_SIZE>&page=<p>`` (200) for p = 1, 2, ... until a
        page holds fewer than :data:`PAGE_SIZE` entries or :data:`MAX_PAGES` pages were read.
        Each entry gives its ``filename``, and also its ``previous_filename`` when renamed.

        Args:
            number: The PR number.

        Returns:
            The paths.
        """
        result: list[str] = []
        for page in range(1, MAX_PAGES + 1):
            path = f"/repos/{self.repo}/pulls/{number}/files?per_page={PAGE_SIZE}&page={page}"
            data = self._request("GET", path, None, 200)
            for entry in data:
                result.append(entry["filename"])
                if "previous_filename" in entry:
                    result.append(entry["previous_filename"])
            if len(data) < PAGE_SIZE:
                break
        return result

    def check_state(self, sha: str, name: str = "ci") -> str:
        """The state of check run ``name`` on commit ``sha``.

        ``GET /commits/<sha>/check-runs?check_name=<name>&per_page=100`` (200). Of the runs
        named ``name``, the one with the highest ``id`` counts. No such run: ``"missing"``.
        ``status`` not ``"completed"``: ``"pending"``. ``conclusion`` ``"success"``:
        ``"success"``. Any other conclusion (including skipped and neutral): ``"failure"``.

        Args:
            sha: The commit.
            name: The check-run name.

        Returns:
            ``"success"``, ``"failure"``, ``"pending"`` or ``"missing"``.
        """
        data = self._request(
            "GET",
            f"/repos/{self.repo}/commits/{sha}/check-runs?check_name={name}&per_page={PAGE_SIZE}",
            None,
            200,
        )
        runs = [r for r in data.get("check_runs", []) if r["name"] == name]
        if not runs:
            return "missing"
        best = max(runs, key=lambda r: r["id"])
        if best["status"] != "completed":
            return "pending"
        if best["conclusion"] == "success":
            return "success"
        return "failure"

    def merge(self, number: int, sha: str) -> str:
        """Squash-merge PR ``number`` only if its head is still ``sha``.

        ``PUT /pulls/<n>/merge`` with ``sha`` and ``merge_method`` ``"squash"`` (200). GitHub
        refuses with 409 when the head moved and 405 when the PR can't merge; both raise
        :class:`GitHubError` like any other status.

        Args:
            number: The PR number.
            sha: The head commit that was reviewed and passed ``ci``.

        Returns:
            The merge commit sha.
        """
        data = self._request(
            "PUT",
            f"/repos/{self.repo}/pulls/{number}/merge",
            {"sha": sha, "merge_method": "squash"},
            200,
        )
        return data["sha"]

    def main_sha(self) -> str:
        """The commit ``main`` points at: ``GET /git/ref/heads/main`` (200), its ``object.sha``.

        Returns:
            The full sha.
        """
        data = self._request("GET", f"/repos/{self.repo}/git/ref/heads/main", None, 200)
        return data["object"]["sha"]
