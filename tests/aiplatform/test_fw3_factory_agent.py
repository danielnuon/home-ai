"""The factory pass's LaunchAgent is installed switched off (fw3)."""

import os
import plistlib
import re
import subprocess
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
LABEL = "com.aiplatform.factory"
INSTALLER = LOCAL_CODER / "install-factory.sh"

MAC_TOOLS = """
launchctl() {
  echo "$1" >> "$HOME/calls"
  case "$1" in
    bootout) rm -f "$HOME/loaded" ;;
    bootstrap) touch "$HOME/loaded" ;;
    print) [[ -f "$HOME/loaded" ]] ;;
  esac
}
plutil() { test -s "$2"; }
"""
"""Stand-ins for the Mac's own tools, as functions: the sandbox's /tmp runs no programs."""


def agent(home: str) -> dict[str, object]:
    """The LaunchAgent that belongs in this home folder."""
    log = f"{home}/home-ai/queue/logs/factory.log"
    return {
        "Label": LABEL,
        "ProgramArguments": [
            f"{home}/home-ai/local-coder/.venv/bin/python",
            f"{home}/home-ai/wt-queue/scripts/local-coder/factory_pass.py",
            f"{home}/home-ai/queue",
            f"{home}/home-ai/wt-queue",
        ],
        "StartInterval": 600,
        "RunAtLoad": False,
        "ProcessType": "Background",
        "LowPriorityIO": True,
        "Nice": 5,
        "EnvironmentVariables": {
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        },
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A home folder with stand-ins for the Mac's own tools."""
    (tmp_path / "mac-tools").write_text(MAC_TOOLS)
    return tmp_path


def install(home: Path) -> str:
    """Run the installer in that home folder; its output."""
    env = {"HOME": str(home), "BASH_ENV": str(home / "mac-tools"), "PATH": os.environ["PATH"]}
    done = subprocess.run(
        ["bash", str(INSTALLER)], env=env, capture_output=True, text=True, check=True, timeout=60
    )
    return done.stdout


def test_the_agent_as_it_ships() -> None:
    """Exactly these keys: no shell, no folder to watch, nothing at load."""
    plist = plistlib.loads((LOCAL_CODER / f"{LABEL}.plist").read_bytes())
    assert plist == agent("OWNER_HOME")


def test_installing_leaves_it_switched_off(home: Path) -> None:
    """The agent is loaded, and only the Owner can make the switch."""
    switch = home / "home-ai" / "queue" / "factory.enabled"
    expected = f"loaded {LABEL}, switched off; it merges nothing until you create {switch}\n"
    assert install(home) == expected
    agents = home / "Library" / "LaunchAgents"
    assert [path.name for path in agents.iterdir()] == [f"{LABEL}.plist"]
    assert plistlib.loads((agents / f"{LABEL}.plist").read_bytes()) == agent(str(home))
    assert (home / "loaded").exists()
    assert not switch.exists()


def test_installing_again_replaces_the_agent(home: Path) -> None:
    """The old one is unloaded first, and a switch that is there stays."""
    install(home)
    switch = home / "home-ai" / "queue" / "factory.enabled"
    switch.touch()
    (home / "calls").unlink()
    assert install(home) == f"loaded {LABEL}, switched on by {switch}\n"
    calls = (home / "calls").read_text().split()
    assert calls.index("bootout") < calls.index("bootstrap")
    assert switch.exists()


def test_the_installer_needs_no_special_rights() -> None:
    """It stops at the first error and asks for nothing."""
    lines = INSTALLER.read_text().splitlines()
    code = "\n".join(line for line in lines if not line.startswith("#"))
    assert "set -euo pipefail" in lines
    assert not re.search(r"\b(sudo|touch|tee)\b", code)
