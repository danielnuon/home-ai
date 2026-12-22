"""Hold remote merges when the checked base or reviewed head changes."""

import base64
import importlib
import sys
from pathlib import Path

import pytest

BASE = "a" * 40
HEAD = "b" * 40
MERGED = "c" * 40

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
ig = importlib.import_module("integrator")
ghc = importlib.import_module("github_client")


class Remote:
    """In-memory fake transport for GitHub API calls."""

    def __init__(self) -> None:
        """Initialize the fake transport with default values."""
        self.calls: list[tuple[str, str, dict | None]] = []
        self.files: list[dict[str, str]] = [{"filename": "docs/plain.md"}]
        self.base: str = BASE
        self.head: str = HEAD
        self.rules: bytes = b"config/\n"
        self.policy: dict | None = None

    def __call__(self, method: str, url: str, body: dict | None, headers: dict) -> tuple[int, dict]:
        """Handle the call and return (200, data)."""
        self.calls.append((method, url, body))
        if method == "GET" and url.endswith("/git/ref/heads/main"):
            return (200, {"object": {"sha": self.base}})
        if (
            method == "GET"
            and "/contents/config/factory/protected_paths.txt" in url
            and f"ref={self.base}" in url
        ):
            if self.policy is not None:
                return (200, self.policy)
            return (
                200,
                {
                    "type": "file",
                    "path": "config/factory/protected_paths.txt",
                    "encoding": "base64",
                    "size": len(self.rules),
                    "content": base64.b64encode(self.rules).decode(),
                },
            )
        if method == "GET" and url.endswith("/pulls/7"):
            return (
                200,
                {
                    "number": 7,
                    "state": "open",
                    "draft": False,
                    "base": {
                        "ref": "main",
                        "sha": self.base,
                        "repo": {"full_name": "org/repo"},
                    },
                    "head": {
                        "ref": "local/t7",
                        "sha": self.head,
                        "repo": {"full_name": "org/repo"},
                    },
                },
            )
        if method == "GET" and url.endswith("/pulls/7/files"):
            return (200, self.files)
        if method == "PUT" and url.endswith("/pulls/7/merge"):
            return (200, {"merged": True, "sha": MERGED})
        raise RuntimeError(f"Unexpected call: {method} {url}")


def client(remote: Remote) -> ig.GitHub:
    """Return a GitHub instance with _heads[7]='local/t7'."""
    gh = ig.GitHub("org/repo", "synthetic", remote)
    gh._heads[7] = "local/t7"
    return gh


def test_head_drift_raises_no_put() -> None:
    """Merge raises GitHubError when head is different, no PUT is made."""
    remote = Remote()
    remote.head = "d" * 40
    gh = client(remote)
    with pytest.raises(ghc.GitHubError):
        gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 0


class BaseDriftRemote(Remote):
    """Remote that changes self.base after the files request."""

    def __call__(self, method: str, url: str, body: dict | None, headers: dict) -> tuple[int, dict]:
        """Handle the call, mutating base after the files request."""
        result = super().__call__(method, url, body, headers)
        if method == "GET" and url.endswith("/pulls/7/files"):
            self.base = "d" * 40
        return result


def test_base_drift_raises_no_put() -> None:
    """Merge raises GitHubError when base changes after files request, no PUT is made."""
    remote = BaseDriftRemote()
    gh = client(remote)
    with pytest.raises(ghc.GitHubError):
        gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 0


class HeadDriftRemote(Remote):
    """Remote that changes self.head after the files request."""

    def __call__(self, method: str, url: str, body: dict | None, headers: dict) -> tuple[int, dict]:
        """Handle the call, mutating head after the files request."""
        result = super().__call__(method, url, body, headers)
        if method == "GET" and url.endswith("/pulls/7/files"):
            self.head = "e" * 40
        return result


def test_head_drift_after_files_raises_no_put() -> None:
    """Merge raises GitHubError when head changes after files request, no PUT is made."""
    remote = HeadDriftRemote()
    gh = client(remote)
    with pytest.raises(ghc.GitHubError):
        gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 0


def test_cleared_heads_raises_no_put() -> None:
    """Merge raises GitHubError when _heads is cleared, no PUT is made."""
    remote = Remote()
    gh = client(remote)
    gh._heads.clear()
    with pytest.raises(ghc.GitHubError):
        gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 0
