"""Test matrix for rules.check_create vault mount refusals (spec 10.5).

Uses good_body and POLICY with a separate temporary vault root.  Verifies a
normal work bind is accepted first, then asserts problems for every vault
mount scenario listed in the spec.  Exercises both Binds and structured
Mounts.  No Docker service or real vault is used.
"""

from pathlib import Path
from typing import Any

import pytest

from aiplatform.docker_api_proxy import rules
from aiplatform.isolation.paths import DataRoot
from aiplatform.policy import Policy
from tests.aiplatform.isolation_world import template_policy

POLICY: Policy = template_policy()


@pytest.fixture
def root(tmp_path: Path) -> DataRoot:
    """A data root with work/ and cache/."""
    data = DataRoot(tmp_path / "data")
    data.work.mkdir(parents=True)
    data.cache.mkdir()
    (data.work / "repo").mkdir()
    return data


def good_body(root: DataRoot, **host: Any) -> dict[str, Any]:
    """A body exactly as the tool server builds it, with HostConfig overrides."""
    from aiplatform.tool_server.containers import (
        Mount,
        RunSpec,
        container_body,
    )

    spec = RunSpec(
        "t1", "python:3.12", ["true"], "test", "development", [Mount(root.work / "repo", "/work")]
    )
    body = container_body(spec, POLICY)
    body["HostConfig"].update(host)
    return body


def _add_vault_bind(body: dict[str, Any], source: str, target: str) -> None:
    """Add a single bind mount to the body's HostConfig.Binds."""
    binds = list(body["HostConfig"].get("Binds") or [])
    binds.append(f"{source}:{target}:ro")
    body["HostConfig"]["Binds"] = binds


def _add_vault_mount(body: dict[str, Any], source: str, target: str) -> None:
    """Add a single structured Mount to the body's HostConfig.Mounts."""
    mounts = list(body["HostConfig"].get("Mounts") or [])
    mounts.append({"Type": "bind", "Source": source, "Target": target, "ReadOnly": True})
    body["HostConfig"]["Mounts"] = mounts


def _check_vault_mounts(
    root: DataRoot, vault_root: Path, mounts: list[tuple[Path | str, str]]
) -> list[str]:
    """Build a body with the given vault mounts and run check_create."""
    body = good_body(root)
    for source, target in mounts:
        _add_vault_bind(body, str(source), target)
    return rules.check_create(body, POLICY, root)


def _check_vault_mounts_structured(
    root: DataRoot, vault_root: Path, mounts: list[tuple[Path | str, str]]
) -> list[str]:
    """Build a body with structured Mounts and run check_create."""
    body = good_body(root)
    for source, target in mounts:
        _add_vault_mount(body, str(source), target)
    return rules.check_create(body, POLICY, root)


class TestNormalWorkBindAccepted:
    """A normal work bind is accepted first (baseline)."""

    def test_work_bind_accepted(self, root: DataRoot) -> None:
        """A bind inside work/ is accepted."""
        problems = rules.check_create(good_body(root), POLICY, root)
        assert problems == []


class TestVaultMountRefusals:
    """Every vault mount outside work/ and cache/ is refused."""

    @pytest.fixture
    def vault_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        """A temporary vault root with class directories."""
        vault = tmp_path / "vault"
        vault.mkdir()
        (vault / "restricted").mkdir()
        (vault / "internal").mkdir()
        (vault / "internal" / "notes").mkdir()
        (vault / "internal" / "drafts").mkdir()
        (vault / "internal" / "drafts" / "Bad_Job").mkdir()
        (vault / "public").mkdir()
        (vault / "public" / "drafts").mkdir()
        (vault / "public" / "drafts" / "my-job").mkdir()
        (vault / "inbox-untrusted").mkdir()
        (vault / "_system").mkdir()
        monkeypatch.setattr(rules, "VAULT_ROOT", vault, raising=False)
        return vault

    def _assert_refused(self, problems: list[str], reason: str) -> None:
        """Assert that problems contains a message mentioning reason."""
        assert any(reason in p for p in problems), f"Expected '{reason}' in {problems}"

    # --- restricted class ---
    def test_restricted_class_bind(self, root: DataRoot, vault_root: Path) -> None:
        """RESTRICTED vault mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "restricted", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_restricted_class_mount(self, root: DataRoot, vault_root: Path) -> None:
        """RESTRICTED vault mount via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "restricted", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- inbox-untrusted ---
    def test_inbox_untrusted_bind(self, root: DataRoot, vault_root: Path) -> None:
        """inbox-untrusted vault mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "inbox-untrusted", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_inbox_untrusted_mount(self, root: DataRoot, vault_root: Path) -> None:
        """inbox-untrusted vault mount via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "inbox-untrusted", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- _system ---
    def test_system_bind(self, root: DataRoot, vault_root: Path) -> None:
        """_system vault mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "_system", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_system_mount(self, root: DataRoot, vault_root: Path) -> None:
        """_system vault mount via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "_system", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- bare vault ---
    def test_bare_vault_bind(self, root: DataRoot, vault_root: Path) -> None:
        """Bare vault root mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root, "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_bare_vault_mount(self, root: DataRoot, vault_root: Path) -> None:
        """Bare vault root mount via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root, "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- internal/notes ---
    def test_internal_notes_bind(self, root: DataRoot, vault_root: Path) -> None:
        """internal/notes vault mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "internal" / "notes", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_internal_notes_mount(self, root: DataRoot, vault_root: Path) -> None:
        """internal/notes vault mount via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "internal" / "notes", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- drafts without job ---
    def test_drafts_without_job_bind(self, root: DataRoot, vault_root: Path) -> None:
        """internal/drafts without a job subfolder is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "internal" / "drafts", "/vault-drafts"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_drafts_without_job_mount(self, root: DataRoot, vault_root: Path) -> None:
        """internal/drafts without a job subfolder via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "internal" / "drafts", "/vault-drafts"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- public/drafts/job ---
    def test_public_drafts_job_bind(self, root: DataRoot, vault_root: Path) -> None:
        """public/drafts/job vault mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "public" / "drafts" / "my-job", "/vault-drafts"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_public_drafts_job_mount(self, root: DataRoot, vault_root: Path) -> None:
        """public/drafts/job vault mount via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "public" / "drafts" / "my-job", "/vault-drafts"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- internal/drafts/Bad_Job ---
    def test_internal_drafts_bad_job_bind(self, root: DataRoot, vault_root: Path) -> None:
        """internal/drafts/Bad_Job vault mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "internal" / "drafts" / "Bad_Job", "/vault-drafts"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_internal_drafts_bad_job_mount(self, root: DataRoot, vault_root: Path) -> None:
        """internal/drafts/Bad_Job vault mount via structured Mount is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "internal" / "drafts" / "Bad_Job", "/vault-drafts"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- writable internal root ---
    def test_writable_internal_root_bind(self, root: DataRoot, vault_root: Path) -> None:
        """Writable internal root mount is refused."""
        body = good_body(root)
        _add_vault_bind(body, str(vault_root / "internal"), "/vault")
        body["HostConfig"]["Binds"][-1] = body["HostConfig"]["Binds"][-1].replace(":ro", ":rw")
        problems = rules.check_create(body, POLICY, root)
        self._assert_refused(problems, "outside work/ and cache/")

    def test_writable_internal_root_mount(self, root: DataRoot, vault_root: Path) -> None:
        """Writable internal root mount via structured Mount is refused."""
        body = good_body(root)
        _add_vault_mount(body, str(vault_root / "internal"), "/vault")
        body["HostConfig"]["Mounts"][-1]["ReadOnly"] = False
        problems = rules.check_create(body, POLICY, root)
        self._assert_refused(problems, "outside work/ and cache/")

    # --- two class roots ---
    def test_two_class_roots_bind(self, root: DataRoot, vault_root: Path) -> None:
        """Two class roots mounted together is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                (vault_root / "internal", "/vault"),
                (vault_root / "public", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    def test_two_class_roots_mount(self, root: DataRoot, vault_root: Path) -> None:
        """Two class roots via structured Mounts is refused."""
        problems = _check_vault_mounts_structured(
            root,
            vault_root,
            [
                (vault_root / "internal", "/vault"),
                (vault_root / "public", "/vault"),
            ],
        )
        self._assert_refused(problems, "outside work/ and cache/")

    # --- volume ---
    def test_volume_bind(self, root: DataRoot, vault_root: Path) -> None:
        """A named volume mount is refused."""
        problems = _check_vault_mounts(
            root,
            vault_root,
            [
                ("sampledata", "/vault"),
            ],
        )
        self._assert_refused(problems, "mount of type bind (sampledata) is refused")

    def test_volume_mount(self, root: DataRoot, vault_root: Path) -> None:
        """A named volume via structured Mount is refused."""
        body = good_body(root)
        body["HostConfig"]["Mounts"] = [
            {"Type": "volume", "Source": "sampledata", "Target": "/vault", "ReadOnly": True}
        ]
        problems = rules.check_create(body, POLICY, root)
        self._assert_refused(problems, "mount of type volume (sampledata) is refused")
