"""Tests for vault_mounts in containers.py (spec v2 7.1)."""

from pathlib import Path

import pytest

from aiplatform.tool_server.containers import (
    VAULT_DRAFTS_TARGET,
    VAULT_TARGET,
    vault_mounts,
)
from aiplatform.tool_server.identity import DataClass


@pytest.fixture()
def root() -> Path:
    """Vault root path for tests."""
    return Path("/vault/root")


def test_internal_two_mounts(root: Path) -> None:
    """INTERNAL: two mounts, exact sources, targets and read_only flags."""
    mounts = vault_mounts(root, DataClass.INTERNAL, "my-job")
    assert len(mounts) == 2

    assert mounts[0].source == root / "internal"
    assert mounts[0].target == VAULT_TARGET
    assert mounts[0].read_only is True

    assert mounts[1].source == root / "internal" / "drafts" / "my-job"
    assert mounts[1].target == VAULT_DRAFTS_TARGET
    assert mounts[1].read_only is False


def test_public_one_mount(root: Path) -> None:
    """PUBLIC: one read-only mount."""
    mounts = vault_mounts(root, DataClass.PUBLIC, "my-job")
    assert len(mounts) == 1

    assert mounts[0].source == root / "public"
    assert mounts[0].target == VAULT_TARGET
    assert mounts[0].read_only is True


def test_restricted_raises(root: Path) -> None:
    """RESTRICTED raises ValueError."""
    with pytest.raises(ValueError, match="restricted"):
        vault_mounts(root, DataClass.RESTRICTED, "my-job")


@pytest.mark.parametrize(
    "job",
    [
        "",
        "../x",
        "A",
        "a/b",
        "a" * 65,
        "job\n",
        ".x",
    ],
)
def test_invalid_job_ids(root: Path, job: str) -> None:
    """Job ids that don't match JOB_NAME_RE each raise ValueError."""
    with pytest.raises(ValueError, match="invalid job id"):
        vault_mounts(root, DataClass.INTERNAL, job)


def test_sources_under_root(root: Path) -> None:
    """Every source is under root, and the drafts source is under the class folder."""
    for cls in (DataClass.INTERNAL, DataClass.PUBLIC):
        mounts = vault_mounts(root, cls, "test-job")
        for m in mounts:
            assert m.source.is_relative_to(root)
            if m.target == VAULT_DRAFTS_TARGET:
                class_dir = m.source.parent.parent
                assert class_dir.is_relative_to(root)
