"""Hold remote merges when the checked base or reviewed head changes."""

import pytest

from tests.aiplatform.test_remote_merge_guard import HEAD, Remote, client, ghc


def test_head_drift_raises_no_put() -> None:
    """Merge raises GitHubError when head is stale before merge, no PUT is made."""
    remote = Remote()
    remote.head = "d" * 40
    gh = client(remote)
    with pytest.raises(ghc.GitHubError):
        gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 0


def test_unchanged_head_merges() -> None:
    """Merge succeeds when head is unchanged, exactly one PUT is made."""
    remote = Remote()
    gh = client(remote)
    gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 1


class BaseDriftRemote(Remote):
    """Remote that changes self.base after the files request."""

    def __call__(self, method: str, url: str, body: dict | None, headers: dict) -> tuple[int, dict]:
        """Handle the call, mutating base after the files request."""
        result = super().__call__(method, url, body, headers)
        if method == "GET" and url.partition("?")[0].endswith("/pulls/7/files"):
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
        if method == "GET" and url.partition("?")[0].endswith("/pulls/7/files"):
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
