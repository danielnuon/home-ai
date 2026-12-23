"""Tests for GitHub._main_patterns(base)."""

import base64

import pytest

from tests.aiplatform.test_remote_merge_guard import BASE, Remote, client, ghc


def _policy() -> dict:
    """Return a valid policy dict for the protected paths file."""
    return {
        "type": "file",
        "path": "config/factory/protected_paths.txt",
        "encoding": "base64",
        "size": 8,
        "content": base64.b64encode(b"config/\n").decode(),
    }


def test_rules_return_patterns() -> None:
    """Rules with two entries return both patterns."""
    remote = Remote()
    remote.rules = b"config/\nMakefile\n"
    result = client(remote)._main_patterns(BASE)
    assert result == ["config/", "Makefile"]
    assert len(remote.calls) == 1
    assert remote.calls[0][1].endswith("?ref=" + BASE)


def test_policy_with_wrapped_base64() -> None:
    """A policy whose base64 text has newlines after every 4 chars returns the pattern."""
    remote = Remote()
    raw = base64.b64encode(b"config/\n").decode()
    wrapped = "\n".join(raw[i : i + 4] for i in range(0, len(raw), 4))
    remote.policy = {
        "type": "file",
        "path": "config/factory/protected_paths.txt",
        "encoding": "base64",
        "size": 8,
        "content": wrapped,
    }
    result = client(remote)._main_patterns(BASE)
    assert result == ["config/"]


def test_rules_max_size_ok() -> None:
    """Rules at the max size of 65536 bytes return the single pattern."""
    remote = Remote()
    remote.rules = b"a/\n" + b"#" * 65533
    result = client(remote)._main_patterns(BASE)
    assert result == ["a/"]


def test_rules_too_large_raises() -> None:
    """With 65534 instead, GitHubError is raised."""
    remote = Remote()
    remote.rules = b"a/\n" + b"#" * 65534
    with pytest.raises(ghc.GitHubError):
        client(remote)._main_patterns(BASE)


@pytest.mark.parametrize(
    "rules",
    [b"", b"# only\n", b"**", b"../x", b"\xff"],
)
def test_invalid_rules_raise(rules: bytes) -> None:
    """Parametrized: each invalid rules value raises GitHubError."""
    remote = Remote()
    remote.rules = rules
    with pytest.raises(ghc.GitHubError):
        client(remote)._main_patterns(BASE)


@pytest.mark.parametrize(
    "key,value",
    [
        ("type", "symlink"),
        ("path", "x"),
        ("encoding", "utf8"),
        ("content", "!!!!"),
        ("content", None),
        ("size", True),
        ("size", 9),
    ],
)
def test_invalid_policy_fields_raise(key: str, value) -> None:
    """Parametrized over (key, value): each invalid field raises GitHubError."""
    remote = Remote()
    pol = _policy()
    pol[key] = value
    remote.policy = pol
    with pytest.raises(ghc.GitHubError):
        client(remote)._main_patterns(BASE)
