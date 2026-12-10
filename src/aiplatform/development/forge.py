"""Project slugs and the mock forge the GitHub mirror is built against (spec 17.19; decision 235).

The local repository is authoritative; the forge only mirrors it, and nothing on it is ever an
approval. ``may_push`` is the class check every push passes first: a restricted workspace never
has a remote (fail closed). ``MockForge`` stands in for GitHub until OI-25 is done, holding
state in memory.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from aiplatform.development._stub import not_written

SLUG = re.compile(r"^[a-z][a-z0-9-]{2,31}$")


STATUS_STATES: frozenset[str] = frozenset({"pending", "success", "failure", "error"})

UNPUSHED_PREFIXES: tuple[str, ...] = ("refs/snapshots/", "spike/", "work/.scratch/")


class ForgeError(RuntimeError):
    """Error raised by the forge."""

    pass


def valid_slug(slug: str, retired: frozenset[str] = frozenset()) -> bool:
    """Whether ``slug`` matches ``SLUG``, has no ``--``, no trailing ``-``, and is not retired."""
    if slug in retired:
        return False
    if not SLUG.fullmatch(slug):
        return False
    if "--" in slug:
        return False
    return not slug.endswith("-")


def may_push(data_class: str, ref: str) -> bool:
    """Whether a push to the given ref is allowed for the data class."""
    _ = (data_class, ref)
    not_written("fg1")


@dataclass
class PullRequest:
    """A pull request record."""

    number: int
    title: str
    head: str
    base: str
    merged: bool = False
    head_commit: str | None = None


@dataclass
class MockRepo:
    """A mock repository."""

    name: str
    remote: str | None = None
    archived: bool = False
    head_commit: str | None = None


@dataclass
class MockForge:
    """A mock forge holding state in memory."""

    repos: dict[str, MockRepo] = field(default_factory=dict)
    prs: dict[int, PullRequest] = field(default_factory=dict)
    statuses: dict[tuple[str, int, str], str] = field(default_factory=dict)
    _next_pr: int = 0

    def create_repo(self, slug: str, *, private: bool = True) -> MockRepo:
        """Create a new repository."""
        if not valid_slug(slug):
            raise ForgeError(f"invalid slug {slug}")
        if slug in self.repos:
            raise ForgeError(f"repo {slug} already exists")
        if not private:
            raise ForgeError("private repos only")
        self.repos[slug] = MockRepo(name=slug)
        return self.repos[slug]

    def push(self, slug: str, branch: str, commit: str) -> None:
        """Push a commit to a branch."""
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ForgeError(f"invalid commit {commit}")
        if slug not in self.repos:
            raise ForgeError(f"repo {slug} not found")
        repo = self.repos[slug]
        if repo.archived:
            raise ForgeError(f"repo {slug} is archived")
        repo.remote = f"refs/heads/{branch}"
        repo.head_commit = commit
        for pr in self.prs.values():
            if pr.head == branch and not pr.merged:
                pr.head_commit = commit

    def open_pull(self, slug: str, head: str, base: str, title: str) -> int:
        """Open a new pull request."""
        self._next_pr += 1
        pr = PullRequest(number=self._next_pr, title=title, head=head, base=base)
        self.prs[self._next_pr] = pr
        return self._next_pr

    def set_status(self, slug: str, number: int, context: str, state: str) -> None:
        """Set the status of a pull request."""
        if state not in STATUS_STATES:
            raise ValueError(f"invalid state {state}")
        self.statuses[(slug, number, context)] = state

    def mirror_merged(self, slug: str, number: int, merged_commit: str) -> None:
        """Mark a pull request as merged."""
        _ = merged_commit
        if number not in self.prs:
            raise ForgeError(f"PR {number} not found")
        self.prs[number].merged = True

    def archive(self, slug: str) -> None:
        """Archive a repository."""
        if slug not in self.repos:
            raise ForgeError(f"repo {slug} not found")
        del self.repos[slug]
