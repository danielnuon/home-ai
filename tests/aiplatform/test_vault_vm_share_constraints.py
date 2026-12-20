"""Tests for VM share constraints: reject extra mounts and path-specific writable flag changes."""

from pathlib import Path

from aiplatform.isolation.colima import (
    ColimaSettings,
    check_config,
    render_config,
)
from aiplatform.isolation.paths import DataRoot
from tests.aiplatform.isolation_world import template_policy


def test_default_render_has_exactly_two_mounts(tmp_path: Path) -> None:
    """The rendered config mounts work/ and cache/ only."""
    root = DataRoot(tmp_path)
    text = render_config(ColimaSettings(template_policy(), root))
    locations = [ln.split(":", 1)[1].strip() for ln in text.splitlines() if "location:" in ln]
    assert locations == [str(root.work), str(root.cache)]


def test_check_config_accepts_valid_defaults(tmp_path: Path) -> None:
    """A freshly rendered config passes check_config with no problems."""
    root = DataRoot(tmp_path)
    settings = ColimaSettings(template_policy(), root)
    path = tmp_path / "colima.yaml"
    path.write_text(render_config(settings))
    assert check_config(path, settings) == []


def test_check_config_rejects_restricted_share(tmp_path: Path) -> None:
    """Appending a restricted share location is reported as unauthorized."""
    root = DataRoot(tmp_path)
    settings = ColimaSettings(template_policy(), root)
    path = tmp_path / "colima.yaml"
    path.write_text(render_config(settings))
    path.write_text(path.read_text() + "  - location: /restricted\n")
    problems = check_config(path, settings)
    assert any("/restricted" in p for p in problems)


def test_check_config_rejects_inbox_untrusted_share(tmp_path: Path) -> None:
    """Appending an inbox-untrusted share location is reported as unauthorized."""
    root = DataRoot(tmp_path)
    settings = ColimaSettings(template_policy(), root)
    path = tmp_path / "colima.yaml"
    path.write_text(render_config(settings))
    path.write_text(path.read_text() + "  - location: /inbox-untrusted\n")
    problems = check_config(path, settings)
    assert any("/inbox-untrusted" in p for p in problems)


def test_check_config_rejects_vault_root_share(tmp_path: Path) -> None:
    """Appending the vault root share location is reported as unauthorized."""
    root = DataRoot(tmp_path)
    settings = ColimaSettings(template_policy(), root)
    path = tmp_path / "colima.yaml"
    path.write_text(render_config(settings))
    path.write_text(path.read_text() + "  - location: /vault/root\n")
    problems = check_config(path, settings)
    assert any("/vault/root" in p for p in problems)


def test_check_config_rejects_home_path_share(tmp_path: Path) -> None:
    """Appending a home folder share location is reported as unauthorized."""
    root = DataRoot(tmp_path)
    settings = ColimaSettings(template_policy(), root)
    path = tmp_path / "colima.yaml"
    path.write_text(render_config(settings))
    path.write_text(path.read_text() + "  - location: /home/user\n")
    problems = check_config(path, settings)
    assert any("/home/user" in p for p in problems)


def test_check_config_rejects_missing_mounts_key(tmp_path: Path) -> None:
    """A config missing the mounts key is reported as a problem."""
    root = DataRoot(tmp_path)
    settings = ColimaSettings(template_policy(), root)
    path = tmp_path / "colima.yaml"
    text = render_config(settings)
    text = text.replace("mounts:\n", "")
    path.write_text(text)
    problems = check_config(path, settings)
    assert any("no mounts key" in p for p in problems)
