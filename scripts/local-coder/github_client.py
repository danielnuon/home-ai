"""GitHub REST client for the integrator (spec v2 9.3.2, decision 259).

The integrator opens PRs, reads their files and head, checks the required ``ci`` run, and
squash-merges factory branches to ``main`` without Claude. Every call goes through an injected
:data:`Transport`, so tests pass a fake and nothing here opens a socket. The token is sent only
in the ``Authorization`` header and never appears in an error, a log line or a return value.

The local agent implemented the client. The reviewer owns the HTTPS transport,
credential lookup and response checks. The public docstrings and constants
are the contract (pinned in ``test_factory_contracts.py``). This file is a protected path.
"""

import base64
import json
import re
import subprocess
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, cast
from urllib.parse import quote, urlsplit

import diffcheck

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


_MAX_BYTES = 8 * 1024 * 1024
_RULES_PATH = "config/factory/protected_paths.txt"
_RULES_MAX = 65536
_REPO = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect must never forward a credential, even on the same host."""

    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        """Let urllib return an HTTP error instead of following the redirect."""


def _response(raw: bytes) -> Any:
    """Parse one bounded response without echoing its contents on errors."""
    if len(raw) > _MAX_BYTES:
        raise OSError("oversized GitHub response")
    try:
        return json.loads(raw) if raw else None
    except (ValueError, RecursionError):
        raise OSError("invalid GitHub JSON") from None


def urllib_transport(
    method: str, url: str, body: dict[str, Any] | None, headers: dict[str, str]
) -> tuple[int, Any]:
    """The real :data:`Transport`: one HTTPS request with ``urllib``, 30 s timeout.

    Refuses any ``url`` that does not start with :data:`API_ROOT`. An HTTP error status is
    returned, not raised; a network failure raises ``OSError``.

    Args:
        method: ``GET``, ``POST`` or ``PUT``; ``PATCH`` only for one pull request.
        url: The full URL.
        body: A JSON body, or None.
        headers: Request headers.

    Returns:
        (status, parsed JSON or None for an empty body).
    """
    _validate_target(method, url)
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=30) as reply:
            status = reply.status
            raw = reply.read(_MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        # Neither the response body nor a server-provided URL belongs in an error message.
        exc.close()
        return exc.code, None
    except (OSError, ValueError):
        raise OSError("GitHub request failed") from None
    return status, _response(raw)


def _validate_target(method: str, url: str) -> None:
    """Only the GitHub repository endpoints used by the integrator are valid."""
    closing = method == "PATCH" and re.fullmatch(r"[^?#]+/pulls/[1-9][0-9]*", url)
    if not (method in ("GET", "POST", "PUT") or closing) or not url.startswith(
        API_ROOT + "/repos/"
    ):
        raise ValueError("unexpected GitHub target")
    parts = urlsplit(url)
    if parts.fragment or "\\" in url or any(c.isspace() or ord(c) < 32 for c in url):
        raise ValueError("invalid GitHub URL")
    if any(segment in (".", "..") for segment in parts.path.split("/")):
        raise ValueError("invalid GitHub path")


def token_from_keychain() -> str:
    """The integrator's token from the login keychain item :data:`KEYCHAIN_SERVICE`.

    Returns:
        The token.
    """
    return _read_token()


def _read_token() -> str:
    """Read only the configured service, never pass a secret on the command line."""
    try:
        result = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise OSError("GitHub keychain lookup failed") from None
    token = result.stdout.removesuffix(b"\n").removesuffix(b"\r")
    if result.returncode or not re.fullmatch(rb"[!-~]+", token):
        raise OSError("GitHub token unavailable")
    return token.decode("ascii")


def _validate_client(repo: str, token: str) -> None:
    """Keep the client scoped to one repository with a single printable token."""
    if not _REPO.fullmatch(repo) or ".." in repo or not re.fullmatch(r"[!-~]+", token):
        raise ValueError("invalid GitHub client configuration")


def _number(value: object) -> int:
    """Refuse booleans, nonpositive numbers and path components."""
    if type(value) is not int or value <= 0:
        raise GitHubError(200, "invalid pull request number")
    return value


def _sha(value: object) -> str:
    """Reject absent, non-hexadecimal and blank object ids."""
    if not isinstance(value, str) or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", value):
        raise GitHubError(200, "invalid commit id")
    return value


def _is_failed_run(run: dict[str, Any], sha: str) -> bool:
    """Return True if the run is a failed github-actions check for sha."""
    app = run.get("app")
    if not isinstance(app, dict) or app.get("slug") != "github-actions":
        return False
    if run.get("head_sha") != sha:
        return False
    if run.get("status") != "completed":
        return False
    conclusion = run.get("conclusion")
    return conclusion not in ("success", "skipped", "neutral")


def _unfinished(run: dict[str, Any]) -> bool:
    """Whether this is a CI job that has not finished."""
    app = run.get("app")
    ours = isinstance(app, dict) and app.get("slug") == "github-actions"
    return ours and run.get("status") != "completed"


def _job_name(run: dict[str, Any]) -> str | None:
    """Return the job name if valid and not excluded, else None."""
    name = run.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9 _().-]{1,60}", name):
        name = "other"
    if name in ("ci", "dependency audit"):
        return None
    return name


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
        _validate_client(repo, token)
        self._sizes: dict[int, int] = {}
        self._heads: dict[int, str] = {}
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
            safe_path = path.replace(self.token, "[redacted]")
            raise GitHubError(status, f"{method} {safe_path} {status}")
        listing = method == "GET" and (
            path.partition("?")[0].endswith("/files")
            or "/pulls?state=" in path
            or "/commits?sha=" in path
        )
        if listing:
            _objects(data)
        elif not isinstance(data, dict):
            raise GitHubError(status, "invalid GitHub response")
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
        list_path = f"/repos/{self.repo}/pulls?state=open&head={owner}:{quote(head, safe='/')}"
        data = self._request("GET", list_path, None, 200)
        for entry in data:
            if _field(entry, "base").get("ref") == "main":
                number = _number(entry.get("number"))
                self._heads[number] = head
                return number
        create_body = {"head": head, "base": "main", "title": title, "body": body}
        data = self._request("POST", f"/repos/{self.repo}/pulls", create_body, 201)
        number = _number(data.get("number"))
        self._heads[number] = head
        return number

    def pr_head(self, number: int) -> str:
        """The head commit of PR ``number``: ``GET /pulls/<n>`` (200), its ``head.sha``.

        Args:
            number: The PR number.

        Returns:
            The full head sha.
        """
        path = f"/repos/{self.repo}/pulls/{_number(number)}"
        data = self._request("GET", path, None, 200)
        self._sizes.pop(number, None)
        if number in self._heads:
            _review_target(data, self.repo, self._heads[number])
        count = data.get("changed_files")
        if type(count) is not int or not 0 < count <= MAX_PAGES * PAGE_SIZE:
            raise GitHubError(200, "cannot verify all changed files")
        self._sizes[number] = count
        return _sha(_field(data, "head").get("sha"))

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
        number = _number(number)
        result: list[str] = []
        seen: set[str] = set()
        for page in range(1, MAX_PAGES + 1):
            path = f"/repos/{self.repo}/pulls/{number}/files?per_page={PAGE_SIZE}&page={page}"
            data = self._request("GET", path, None, 200)
            if len(data) > PAGE_SIZE:
                raise GitHubError(200, "invalid file page")
            for entry in data:
                name = _filename(entry.get("filename"))
                if number in self._sizes and name in seen:
                    raise GitHubError(200, "duplicate file in paginated response")
                seen.add(name)
                result.append(name)
                if "previous_filename" in entry or entry.get("status") == "renamed":
                    result.append(_filename(entry.get("previous_filename")))
            if len(data) < PAGE_SIZE:
                break
        if number in self._sizes and len(seen) != self._sizes[number]:
            raise GitHubError(200, "incomplete changed file list")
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
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", sha):
            raise ValueError("invalid commit")
        data = self._request(
            "GET",
            f"/repos/{self.repo}/commits/{quote(sha, safe='')}/check-runs"
            f"?check_name={quote(name, safe='')}&per_page={PAGE_SIZE}",
            None,
            200,
        )
        runs = _checks(data, name)
        if not runs:
            return "missing"
        best = max(runs, key=lambda r: r["id"])
        if best.get("status") != "completed":
            return "pending"
        app = best.get("app")
        if (
            best.get("head_sha") != sha
            or not isinstance(app, dict)
            or app.get("slug") != "github-actions"
        ):
            return "failure"
        if best.get("conclusion") == "success":
            return "success"
        return "failure"

    def _runs(self, sha: str) -> list[dict[str, Any]]:
        """Return the check runs for commit ``sha``.

        ``GET /commits/<sha>/check-runs?filter=latest&per_page=100`` (200).

        Args:
            sha: The commit.

        Returns:
            The list of check runs.
        """
        sha = _sha(sha)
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

    def failed_jobs(self, sha: str) -> list[str]:
        """List the names of the check runs that failed on commit ``sha``.

        ``GET /commits/<sha>/check-runs?filter=latest&per_page=100`` (200). Of the runs
        whose ``app`` slug is ``"github-actions"``, ``head_sha`` matches ``sha``,
        ``status`` is ``"completed"`` and ``conclusion`` is not ``"success"``,
        ``"skipped"`` or ``"neutral"``, return their names sorted and unique,
        excluding ``"ci"`` and ``"dependency audit"``. A name that is not a string
        matching ``[A-Za-z0-9 _().-]{1,60}`` becomes ``"other"``.

        Args:
            sha: The commit.

        Returns:
            Sorted list of failed job names.
        """
        check_runs = self._runs(sha)
        names: set[str] = set()
        for run in check_runs:
            if not _is_failed_run(run, sha):
                continue
            name = _job_name(run)
            if name is not None:
                names.add(name)
        return sorted(names)

    def rerun_failed(self, sha: str) -> None:
        """Rerun the failed jobs of commit ``sha``.

        ``GET /commits/<sha>/check-runs?filter=latest&per_page=100`` (200). Of the runs
        whose ``app`` slug is ``"github-actions"``, ``head_sha`` matches ``sha``,
        ``status`` is ``"completed"`` and ``conclusion`` is not ``"success"``,
        ``"skipped"`` or ``"neutral"``, collect their run ids from ``details_url``.
        ``POST /repos/<repo>/actions/runs/<id>/rerun-failed-jobs`` (201) for each
        unique id in ascending order.

        Args:
            sha: The commit.

        Raises:
            GitHubError: If no failed runs are found or a URL is invalid.
        """
        sha = _sha(sha)
        check_runs = self._runs(sha)
        ids: set[int] = set()
        for run in check_runs:
            if not _is_failed_run(run, sha):
                continue
            url = run.get("details_url")
            if not isinstance(url, str):
                raise GitHubError(200, "invalid check run link")
            m = re.fullmatch(
                re.escape(f"https://github.com/{self.repo}/actions/runs/")
                + r"([0-9]{1,20})/job/[0-9]{1,20}",
                url,
            )
            if m is None:
                raise GitHubError(200, "invalid check run link")
            ids.add(int(m.group(1)))
        if not ids:
            raise GitHubError(200, "no failed run")
        for run_id in sorted(ids):
            self._request(
                "POST",
                f"/repos/{self.repo}/actions/runs/{run_id}/rerun-failed-jobs",
                None,
                201,
            )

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
        self._guard_merge(number, sha)
        return self._put_merge(number, sha)

    def merged_commit(self, number: int, branch: str, sha: str) -> str | None:
        """Find the merge commit sha for a PR whose reply was lost.

        ``GET /pulls/<n>`` (200). Returns the merge commit sha if the PR is merged
        with the expected base and head, or ``None`` if not merged.

        Args:
            number: The PR number.
            branch: The expected head branch.
            sha: The expected head commit.

        Returns:
            The merge commit sha, or ``None`` if not merged.
        """
        data = self._request("GET", f"/repos/{self.repo}/pulls/{_number(number)}", None, 200)
        merged = data.get("merged")
        if merged is False:
            return None
        if merged is not True:
            raise GitHubError(200, "unexpected merged pull request")
        base = _field(data, "base")
        head = _field(data, "head")
        if base.get("ref") != "main" or head.get("ref") != branch or head.get("sha") != sha:
            raise GitHubError(200, "unexpected merged pull request")
        return _sha(data.get("merge_commit_sha"))

    def _guard_merge(self, number: int, sha: str) -> None:
        if _number(number) not in self._heads:
            raise GitHubError(200, "pull request was not opened by this client")
        base = self.main_sha()
        patterns = self._main_patterns(base)
        if self.pr_head(number) != sha:
            raise GitHubError(200, "head changed before merge")
        if diffcheck.protected_hits(self.pr_files(number), patterns):
            raise GitHubError(200, "protected path in pull request")
        if self.pr_head(number) != sha or self.main_sha() != base:
            raise GitHubError(200, "main or head changed before merge")

    def _put_merge(self, number: int, sha: str) -> str:
        data = self._request(
            "PUT",
            f"/repos/{self.repo}/pulls/{_number(number)}/merge",
            {"sha": _sha(sha), "merge_method": "squash"},
            200,
        )
        if data.get("merged") is not True:
            raise GitHubError(200, "merge not confirmed")
        return _sha(data.get("sha"))

    def pr_open(self, number: int) -> bool:
        """Whether PR ``number`` is still open: ``GET /pulls/<n>`` (200), its ``state``.

        Args:
            number: The PR number.

        Returns:
            False when somebody closed it, or it is merged.
        """
        data = self._request("GET", f"/repos/{self.repo}/pulls/{_number(number)}", None, 200)
        if data.get("state") not in ("open", "closed"):
            raise GitHubError(200, "invalid pull request state")
        return bool(data["state"] == "open")

    def ci_ended(self, sha: str) -> str:
        """When the newest ``ci`` check of commit ``sha`` ended, or ``""``.

        The ``completed_at`` of the one with the highest ``id`` among all check runs. The check of
        a second run is a new one, so its time tells whether a rerun took place.

        Args:
            sha: The full commit sha.

        Returns:
            An ISO 8601 time, or ``""`` when there is no finished check.
        """
        runs = [run for run in self._runs(sha) if run.get("name") == "ci"]
        ended = max(runs, key=lambda run: int(run["id"])).get("completed_at") if runs else ""
        return ended if isinstance(ended, str) else ""

    def branch_commit(self, branch: str) -> str | None:
        """The commit ``branch`` points at: ``GET /git/ref/heads/<branch>``, None for a 404.

        Args:
            branch: The branch, of the form :meth:`undo_branch` takes.

        Returns:
            The full sha, or None when there is no such branch.

        Raises:
            ValueError: Another kind of name.
        """
        if not re.fullmatch(r"local/recover-[0-9a-f]{40}", branch):
            raise ValueError("not an undo branch")
        try:
            path = f"/repos/{self.repo}/git/ref/heads/{branch}"
            data = self._request("GET", path, None, 200)
        except GitHubError as err:
            if err.status == 404:
                return None
            raise
        return _sha(_field(data, "object").get("sha"))

    def close_pr(self, number: int) -> None:
        """Close PR ``number`` without merging: ``PATCH /pulls/<n>``, ``state`` ``"closed"`` (200).

        Args:
            number: The PR number.
        """
        path = f"/repos/{self.repo}/pulls/{_number(number)}"
        if self._request("PATCH", path, {"state": "closed"}, 200).get("state") != "closed":
            raise GitHubError(200, "pull request not closed")

    def tree_of(self, commit: str) -> str:
        """The id of all of ``commit``'s files: ``GET /git/commits/<sha>`` (200), its ``tree.sha``.

        Two commits with the same id hold exactly the same files.

        Args:
            commit: The full commit sha.

        Returns:
            The tree's sha.
        """
        data = self._request("GET", f"/repos/{self.repo}/git/commits/{_sha(commit)}", None, 200)
        if data.get("sha") != commit:
            raise GitHubError(200, "unexpected commit")
        return _sha(_field(data, "tree").get("sha"))

    def commit_tree(self, tree: str, parent: str, message: str) -> str:
        """Make a commit with the files ``tree`` on top of ``parent``; nothing points at it yet.

        ``POST /git/commits`` with ``message``, ``tree`` and ``parents`` (201). A reply with other
        files or parents raises :class:`GitHubError`.

        Args:
            tree: The files, from :meth:`tree_of`.
            parent: The full sha of the commit it follows.
            message: The commit message.

        Returns:
            The new commit's sha.
        """
        body = {"message": message, "tree": _sha(tree), "parents": [_sha(parent)]}
        data = self._request("POST", f"/repos/{self.repo}/git/commits", body, 201)
        parents = data.get("parents")
        _objects(parents)
        if _field(data, "tree").get("sha") != tree or [p.get("sha") for p in parents] != [parent]:
            raise GitHubError(201, "unexpected commit")
        return _sha(data.get("sha"))

    def undo_branch(self, branch: str, commit: str) -> None:
        """Make ``branch`` point at ``commit``; it may already do so, but is never moved.

        Only names of the form ``local/recover-<full commit id>``, so this can't create or touch
        any other branch. ``GET /git/ref/heads/<branch>``: 200 with ``commit`` is done, 200 with
        another commit raises :class:`GitHubError`, and 404 leads to ``POST /git/refs`` (201).

        Args:
            branch: The branch, from ``recovery_plan.request_text``.
            commit: The full sha.

        Raises:
            ValueError: Another kind of name.
        """
        there = self.branch_commit(branch)
        if there is None:
            body = {"ref": f"refs/heads/{branch}", "sha": _sha(commit)}
            data = self._request("POST", f"/repos/{self.repo}/git/refs", body, 201)
            there = _field(data, "object").get("sha")
        if there != commit:
            raise GitHubError(200, "the undo branch holds another commit")

    def main_sha(self) -> str:
        """The commit ``main`` points at: ``GET /git/ref/heads/main`` (200), its ``object.sha``.

        Returns:
            The full sha.
        """
        data = self._request("GET", f"/repos/{self.repo}/git/ref/heads/main", None, 200)
        return _sha(_field(data, "object").get("sha"))

    def _main_history(self) -> list[tuple[str, str, str]]:
        """Main's commits, newest first, down to the first green one."""
        main = self.main_sha()
        data = self._request("GET", f"/repos/{self.repo}/commits?sha={main}&per_page=30", None, 200)
        if (
            not isinstance(data, list)
            or not (1 <= len(data) <= 30)
            or not all(isinstance(d, dict) for d in data)
        ):
            raise GitHubError(200, "invalid commit list")
        if _sha(data[0].get("sha")) != main:
            raise GitHubError(200, "main changed while reading")
        result: list[tuple[str, str, str]] = []
        for i, entry in enumerate(data):
            sha = _sha(entry.get("sha"))
            first_parent = self._first_parent(entry)
            state = self._map_state(self.check_state(sha))
            # While failed jobs run again, "ci" keeps its old failure until all of them are done.
            if state == "red" and any(_unfinished(r) for r in self._runs(sha)):
                state = "pending"
            result.append((sha, first_parent, state))
            if state == "green":
                break
            if i < len(data) - 1 and first_parent != _sha(data[i + 1].get("sha")):
                break
        return result

    def _first_parent(self, entry: dict[str, Any]) -> str:
        """Return the first parent sha or empty string for root commits."""
        parents = entry.get("parents")
        if not isinstance(parents, list):
            raise GitHubError(200, "invalid commit list")
        if len(parents) == 0:
            return ""
        if isinstance(parents[0], dict):
            return _sha(parents[0].get("sha"))
        raise GitHubError(200, "invalid commit list")

    def _map_state(self, raw: str) -> str:
        """Map check_state output to green/red/pending."""
        if raw == "success":
            return "green"
        if raw == "failure":
            return "red"
        return "pending"

    def _main_patterns(self, base: str) -> list[str]:
        """Read the protected path patterns of commit base."""
        data = self._request(
            "GET", f"/repos/{self.repo}/contents/{_RULES_PATH}?ref={_sha(base)}", None, 200
        )
        size = data.get("size")
        content = data.get("content")
        if not (
            data.get("type") == "file"
            and data.get("path") == _RULES_PATH
            and data.get("encoding") == "base64"
            and type(size) is int
            and 0 < size <= _RULES_MAX
            and isinstance(content, str)
        ):
            raise GitHubError(200, "invalid protected path list")
        try:
            raw = base64.b64decode(content.replace("\n", ""), validate=True)
            patterns = diffcheck.load_patterns(raw.decode("utf-8"))
        except ValueError:
            raise GitHubError(200, "invalid protected path list") from None
        if len(raw) != size or not patterns:
            raise GitHubError(200, "invalid protected path list")
        return patterns


def _review_target(data: dict[str, Any], repo: str, branch: str) -> None:
    """Refuse a draft, a fork or a branch retargeted since the first request."""
    base, head = _field(data, "base"), _field(data, "head")
    if (
        base.get("ref") != "main"
        or head.get("ref") != branch
        or str(_field(head, "repo").get("full_name")).lower() != repo.lower()
        or str(_field(base, "repo").get("full_name")).lower() != repo.lower()
        or data.get("state") != "open"
        or data.get("draft") is not False
    ):
        raise GitHubError(200, "unexpected pull request target")


def _field(data: dict[str, Any], key: str) -> dict[str, Any]:
    """Reject absent or malformed nested response fields with a safe message."""
    field = data.get(key)
    if not isinstance(field, dict):
        raise GitHubError(200, "invalid GitHub object")
    return field


def _filename(value: object) -> str:
    """Require a nonempty repo-relative path, including the old side of a rename."""
    if not isinstance(value, str) or not value or set(value.split("/")) & {".", "..", ""}:
        raise GitHubError(200, "invalid changed path")
    return value


def _objects(rows: Any) -> None:
    """Only accept a list of actual objects from a list endpoint."""
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise GitHubError(200, "invalid GitHub list")


def _checks(data: dict[str, Any], name: str) -> list[dict[str, Any]]:
    """Never interpret a truncated or ambiguous result as the latest check."""
    rows = data.get("check_runs")
    _objects(rows)
    rows = cast("list[dict[str, Any]]", rows)
    count = data.get("total_count")
    if type(count) is not int or count != len(rows):
        raise GitHubError(200, "incomplete check runs")
    matches = [r for r in rows if r.get("name") == name]
    ids = [r.get("id") for r in matches]
    if any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise GitHubError(200, "invalid check runs")
    return matches
