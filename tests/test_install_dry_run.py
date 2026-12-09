"""The Phase 1-8 installer's dry run plans every phase and changes nothing (decision 219)."""

import json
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


def _progress_function() -> str:
    """The installer's `progress` function and its PROGRESS default, cut from the script."""
    text = SCRIPT.read_text()
    start = text.index('PROGRESS="${AIP_PROGRESS')
    end = text.index("\n}\n", start) + 3
    return text[start:end]


def test_progress_is_written_whole_for_the_applier_only(tmp_path: Path) -> None:
    """Brain's progress file (decision 228) is JSON per step, and only for the applier.

    Nothing is written without the applier or on a dry run, and an unwritable path never stops
    the install.
    """
    out = tmp_path / "progress.json"
    script = (
        "set -Eeuo pipefail\n"
        f"{_progress_function()}\n"
        f'RELEASE=abc123def456; DRY_RUN=0; APPLIER=1; PROGRESS="{out}"\n'
        "progress 2 5 install 4\n"
        f'PROGRESS="{tmp_path}/missing/p.json"; progress 3 5 check 4\n'
        f'APPLIER=0; PROGRESS="{tmp_path}/off.json"; progress 1 1 rollback 0\n'
        f'APPLIER=1; DRY_RUN=1; PROGRESS="{tmp_path}/dry.json"; progress 1 1 build 0\n'
        "echo survived\n"
    )
    result = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "survived"
    data = json.loads(out.read_text())
    assert {k: data[k] for k in ("release", "step", "total", "kind", "phase")} == {
        "release": "abc123def456",
        "step": 2,
        "total": 5,
        "kind": "install",
        "phase": 4,
    }
    assert not (tmp_path / "off.json").exists() and not (tmp_path / "dry.json").exists()
