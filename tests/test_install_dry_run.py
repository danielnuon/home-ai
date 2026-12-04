"""The Phase 1-8 installer's dry run plans every phase and changes nothing (decision 219)."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install" / "install.sh"


def test_dry_run_plans_every_phase_and_changes_nothing() -> None:
    """Off the Mac and without root, the dry run reaches the summary for all eight phases."""
    result = subprocess.run(
        ["bash", str(SCRIPT), "--dry-run"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    for phase in range(1, 9):
        assert f"Phase {phase}: planned" in result.stdout
    assert "Dry run: nothing was changed." in result.stdout
    assert "\n  changed " not in result.stdout


def test_bad_phase_range_is_refused() -> None:
    """A backwards range is a usage error, before anything runs."""
    result = subprocess.run(
        ["bash", str(SCRIPT), "--dry-run", "--phases", "4-2"], capture_output=True, check=False
    )
    assert result.returncode == 2


def test_apply_release_is_only_for_the_config_applier() -> None:
    """`--apply-release` without the applier's flag is a usage error (decision 225)."""
    result = subprocess.run(
        ["bash", str(SCRIPT), "--dry-run", "--apply-release"], capture_output=True, check=False
    )
    assert result.returncode == 2
    assert b"config applier" in result.stderr
