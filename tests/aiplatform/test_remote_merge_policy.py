"""Refuse a remote factory merge when the main policy is unavailable or malformed."""

import base64

import pytest

from tests.aiplatform.test_remote_merge_guard import (
    HEAD,
    Remote,
    client,
    ghc,
)


def _valid_policy(rules: bytes) -> dict:
    """Return a valid policy dict for the given rules bytes."""
    return {
        "type": "file",
        "path": "config/factory/protected_paths.txt",
        "encoding": "base64",
        "size": len(rules),
        "content": base64.b64encode(rules).decode(),
    }


@pytest.mark.parametrize(
    "rules",
    [
        b"",
        b"# comments only\n",
        b"../outside",
        b"**",
        b"\xff\xfe",
        b"x" * 65537,
    ],
    ids=[
        "empty",
        "comments_only",
        "outside_ref",
        "wildcard",
        "invalid_utf8",
        "over_65536_bytes",
    ],
)
def test_malformed_rules_refuse_merge(rules: bytes) -> None:
    """Malformed rules stop the factory without a PUT."""
    remote = Remote()
    remote.rules = rules
    gh = client(remote)
    with pytest.raises(ghc.GitHubError):
        gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 0


@pytest.mark.parametrize(
    "policy",
    [
        {
            "type": "symlink",
            "path": "config/factory/protected_paths.txt",
            "encoding": "base64",
            "size": 10,
            "content": base64.b64encode(b"config/\n").decode(),
        },
        {
            "type": "file",
            "path": "wrong/path.txt",
            "encoding": "base64",
            "size": 10,
            "content": base64.b64encode(b"config/\n").decode(),
        },
        {
            "type": "file",
            "path": "config/factory/protected_paths.txt",
            "encoding": "utf8",
            "size": 10,
            "content": base64.b64encode(b"config/\n").decode(),
        },
        {
            "type": "file",
            "path": "config/factory/protected_paths.txt",
            "encoding": "base64",
            "size": 10,
            "content": "!!!invalid base64!!!",
        },
        {
            "type": "file",
            "path": "config/factory/protected_paths.txt",
            "encoding": "base64",
            "size": True,
            "content": base64.b64encode(b"config/\n").decode(),
        },
        {
            "type": "file",
            "path": "config/factory/protected_paths.txt",
            "encoding": "base64",
            "size": 999,
            "content": base64.b64encode(b"config/\n").decode(),
        },
    ],
    ids=[
        "type_symlink",
        "wrong_path",
        "encoding_utf8",
        "content_invalid_base64",
        "size_true",
        "size_not_equal_decoded_length",
    ],
)
def test_malformed_policy_refuse_merge(policy: dict) -> None:
    """Malformed policy overrides stop the factory without a PUT."""
    remote = Remote()
    remote.policy = policy
    gh = client(remote)
    with pytest.raises(ghc.GitHubError):
        gh.merge(7, HEAD)
    put_calls = [c for c in remote.calls if c[0] == "PUT"]
    assert len(put_calls) == 0
