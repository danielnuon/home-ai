"""Phase 2 of install.sh loads the MLX worker without racing launchd's bootout."""

import re
from pathlib import Path

INSTALL = Path(__file__).resolve().parents[2] / "scripts" / "install" / "install.sh"


def _phase2_install() -> str:
    """The body of ``phase2_install`` in install.sh."""
    text = INSTALL.read_text()
    match = re.search(r"^phase2_install\(\) \{\n(.*?)^\}", text, re.DOTALL | re.MULTILINE)
    assert match, "phase2_install not found"
    return match.group(1)


def test_no_bare_bootstrap_of_the_worker() -> None:
    """A bare bootstrap fails with 'Input/output error' while the old job is still going."""
    body = _phase2_install()
    assert "launchctl bootstrap" not in body
    assert body.count('bootstrap_job "gui/$uid" "$dst"') == 2


def test_waits_for_the_old_worker_after_bootout() -> None:
    """After bootout the installer waits for launchd to drop the job before loading it again."""
    body = _phase2_install()
    bootout = body.index('launchctl bootout "gui/$uid/$P2_AGENT"')
    wait = body.index('wait_unloaded "gui/$uid/$P2_AGENT"', bootout)
    load = body.index('bootstrap_job "gui/$uid" "$dst"', wait)
    assert bootout < wait < load
