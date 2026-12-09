"""Scripts the root config applier runs must not need HOME (decision 225).

The applier is a LaunchDaemon with no HOME in its environment; a script under ``set -u`` that
reads a bare ``$HOME`` dies before it checks anything, which rolled back a Brain install on
2026-12-05 (Phase 3's containment suite).
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = sorted(
    p for folder in ("scripts/install", "scripts/phase3") for p in (ROOT / folder).glob("*.sh")
)
BARE_HOME = re.compile(r"\$(HOME\b|\{HOME\})")


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.name)
def test_no_bare_home(path: Path) -> None:
    """Every HOME read has a default, such as ``${HOME:-/Users/$OWNER}``."""
    lines = [
        f"{n}: {line.strip()}"
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if BARE_HOME.search(line) and not line.lstrip().startswith("#")
    ]
    assert lines == []
