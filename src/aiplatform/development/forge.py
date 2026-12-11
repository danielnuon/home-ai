"""Project slugs and the mock forge the GitHub mirror is built against (spec 17.19; decision 235).

The local repository is authoritative; the forge only mirrors it, and nothing on it is ever an
approval. ``may_push`` is the class check every push passes first: a restricted workspace never
has a remote (fail closed). ``MockForge`` stands in for GitHub until OI-25 is done, holding
state in memory so the mirror suite runs offline.
"""

import re
from dataclasses import dataclass, field

SLUG = re.compile(r"^[a-z][a-z0-9-]{2,31}$")
"""A project slug: lower-case letters, digits and hyphens, 3-32 long, starting with a letter."""

STATUS_STATES: frozenset[str] = frozenset({"pending", "success", "failure", "error"})
"""Commit status states the mirror posts for ``make ci`` (17.5)."""

UNPUSHED_PREFIXES: tuple[str, ...] = ("refs/snapshots/", "spike/", "work/.scratch/")
"""Refs never pushed: snapshots (13.4) and spikes (17.17)."""


class ForgeError(RuntimeError):
    """A forge call the mirror rules or the mock refuse."""


def valid_slug(slug: str, retired: frozenset[str] = frozenset()) -> bool:
    """Whether ``slug`` matches ``SLUG``, has no ``--``, no trailing ``-``, and is not retired."""
    if slug in retired or "--" in slug or slug.endswith("-"):
        return False
    return SLUG.fullmatch(slug) is not None


def may_push(data_class: str, ref: str) -> bool:
    """Whether a ref of a workspace of ``data_class`` may be pushed to its mirror.

    Only ``public`` and ``internal`` workspaces push (an unknown class does not), and never a
    ref starting with one of ``UNPUSHED_PREFIXES`` (after removing a leading ``refs/heads/``).
    """
    branch = ref.removeprefix("refs/heads/")
    if data_class not in {"public", "internal"}:
        return False
    return not any(branch.startswith(p) or ref.startswith(p) for p in UNPUSHED_PREFIXES)


@dataclass
class PullRequest:
    """A mirrored pull request: shown on the forge, with no authority."""

    number: int
    head: str
    base: str
    title: str
    head_commit: str
    state: str = "open"
    statuses: dict[str, str] = field(default_factory=dict)


@dataclass
class MockRepo:
    """One mock repository: branches to commits and its pull requests."""

    slug: str
    private: bool
    branches: dict[str, str] = field(default_factory=dict)
    pulls: dict[int, PullRequest] = field(default_factory=dict)
    archived: bool = False


class MockForge:
    """An in-memory forge with the calls ``repo.create``, ``git.push`` and ``forge.sync`` make."""

    def __init__(self) -> None:
        """Start with no repositories."""
        self.repos: dict[str, MockRepo] = {}

    def create_repo(self, slug: str, *, private: bool = True) -> MockRepo:
        """Create a repository; refuse an invalid slug, an existing one, or ``private=False``.

        Args:
            slug: The project slug (``valid_slug``).
            private: Must be True; mirrors are always private.

        Returns:
            The new repository, with no branches.

        Raises:
            ForgeError: The slug is invalid or taken, or the repository would be public.
        """
        if not valid_slug(slug):
            raise ForgeError(f"Invalid slug: {slug}")
        if slug in self.repos:
            raise ForgeError(f"Repository already exists: {slug}")
        if not private:
            raise ForgeError("Repositories must be private")
        repo = MockRepo(slug=slug, private=True)
        self.repos[slug] = repo
        return repo

    def push(self, slug: str, branch: str, commit: str) -> None:
        """Point ``branch`` at ``commit``, and every open pull request from it at the new head.

        Args:
            slug: The repository.
            branch: The branch name.
            commit: A full 40-hex-digit commit id.

        Raises:
            ForgeError: No such repository, it is archived, or ``commit`` is not 40 hex digits.
        """
        if slug not in self.repos:
            raise ForgeError(f"No such repository: {slug}")
        repo = self.repos[slug]
        if repo.archived:
            raise ForgeError(f"Repository is archived: {slug}")
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ForgeError(f"Invalid commit: {commit}")
        repo.branches[branch] = commit
        for pr in repo.pulls.values():
            if pr.head == branch and pr.state == "open":
                pr.head_commit = commit

    def open_pull(self, slug: str, head: str, base: str, title: str) -> int:
        """Open a pull request from ``head`` to ``base``; numbers start at 1 per repository.

        Args:
            slug: The repository.
            head: The source branch (its commit becomes ``head_commit``).
            base: The target branch.
            title: The pull request's title.

        Returns:
            The pull request number.

        Raises:
            ForgeError: No such repository, either branch missing, ``head == base``, or an open
                pull request from ``head`` already exists.
        """
        if slug not in self.repos:
            raise ForgeError(f"No such repository: {slug}")
        repo = self.repos[slug]
        if head not in repo.branches:
            raise ForgeError(f"Branch not found: {head}")
        if base not in repo.branches:
            raise ForgeError(f"Branch not found: {base}")
        if head == base:
            raise ForgeError("head and base must differ")
        for pr in repo.pulls.values():
            if pr.head == head and pr.state == "open":
                raise ForgeError(f"Open pull from {head} already exists")
        number = max(repo.pulls, default=0) + 1
        pr = PullRequest(
            number=number,
            head=head,
            base=base,
            title=title,
            head_commit=repo.branches[head],
        )
        repo.pulls[number] = pr
        return number

    def set_status(self, slug: str, number: int, context: str, state: str) -> None:
        """Record a commit status (``make ci``) on an open pull request's head.

        Args:
            slug: The repository.
            number: The pull request.
            context: The status name, such as ``make ci``.
            state: One of ``STATUS_STATES``.

        Raises:
            ForgeError: No such repository or pull request, it is not open, or the state is not
                in ``STATUS_STATES``.
        """
        if slug not in self.repos:
            raise ForgeError(f"No such repository: {slug}")
        repo = self.repos[slug]
        if number not in repo.pulls:
            raise ForgeError(f"No such pull request: {number}")
        pr = repo.pulls[number]
        if pr.state != "open":
            raise ForgeError(f"Pull request {number} is not open")
        if state not in STATUS_STATES:
            raise ForgeError(f"Invalid state: {state}")
        pr.statuses[context] = state

    def mirror_merged(self, slug: str, number: int, merged_commit: str) -> None:
        """Show a local merge on the mirror; it only mirrors ``git.merge_main`` and decides nothing.

        The pull request becomes ``merged`` and its base branch points at ``merged_commit``.

        Args:
            slug: The repository.
            number: The pull request.
            merged_commit: The local merge commit, 40 hex digits.

        Raises:
            ForgeError: No such repository or pull request, or it is not open.
        """
        if slug not in self.repos:
            raise ForgeError(f"No such repository: {slug}")
        repo = self.repos[slug]
        if number not in repo.pulls:
            raise ForgeError(f"No such pull request: {number}")
        pr = repo.pulls[number]
        if pr.state != "open":
            raise ForgeError(f"Pull request {number} is not open")
        if not re.fullmatch(r"[0-9a-f]{40}", merged_commit):
            raise ForgeError(f"Invalid commit: {merged_commit}")
        pr.state = "merged"
        repo.branches[pr.base] = merged_commit

    def archive(self, slug: str) -> None:
        """Archive a repository at retirement (17.21); later pushes are refused.

        Args:
            slug: The repository.

        Raises:
            ForgeError: No such repository.
        """
        if slug not in self.repos:
            raise ForgeError(f"No such repository: {slug}")
        self.repos[slug].archived = True
