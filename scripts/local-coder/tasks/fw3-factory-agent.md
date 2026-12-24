---
id: fw3-factory-agent
kind: feature
risk: R2
priority: 3
steps: 20
minutes: 20
data_class: public
allowed_paths:
  - scripts/local-coder/com.aiplatform.factory.plist
  - scripts/local-coder/install-factory.sh
  - tests/aiplatform/test_fw3_factory_agent.py
checks:
  - python -m pytest -q tests/aiplatform/test_fw3_factory_agent.py
  - ruff check tests/aiplatform/test_fw3_factory_agent.py
  - ruff format --check tests/aiplatform/test_fw3_factory_agent.py
  - bash -n scripts/local-coder/install-factory.sh
---
# Factory pass: the LaunchAgent, installed switched off

## Goal
A LaunchAgent starts one factory pass every ten minutes. It ships switched off: nothing here creates queue/factory.enabled. The three files below are finished and tested: write them exactly and change no other file.

## Step 1
Write scripts/local-coder/com.aiplatform.factory.plist with this text.
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- One factory pass every ten minutes (factory_pass.py, spec v2 9.3). It does nothing until the
     Owner creates queue/factory.enabled. install-factory.sh fills in OWNER_HOME. The checkout is
     the queue's own, which the queue keeps at main. -->
<plist version="1.0">
<dict>
  <key>Label</key><string>com.aiplatform.factory</string>
  <key>ProgramArguments</key>
  <array>
    <string>OWNER_HOME/home-ai/local-coder/.venv/bin/python</string>
    <string>OWNER_HOME/home-ai/wt-queue/scripts/local-coder/factory_pass.py</string>
    <string>OWNER_HOME/home-ai/queue</string>
    <string>OWNER_HOME/home-ai/wt-queue</string>
  </array>
  <key>StartInterval</key><integer>600</integer>
  <key>RunAtLoad</key><false/>
  <key>ProcessType</key><string>Background</string>
  <key>LowPriorityIO</key><true/>
  <key>Nice</key><integer>5</integer>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StandardOutPath</key><string>OWNER_HOME/home-ai/queue/logs/factory.log</string>
  <key>StandardErrorPath</key><string>OWNER_HOME/home-ai/queue/logs/factory.log</string>
</dict>
</plist>
```

## Step 2
Write scripts/local-coder/install-factory.sh with this text.
```bash
#!/bin/bash
# Install or refresh the factory pass's LaunchAgent for the Owner, switched off. No sudo.
# Run as the Owner on the mini, after install-queue.sh: bash scripts/local-coder/install-factory.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
label=com.aiplatform.factory
dst="$HOME/Library/LaunchAgents/$label.plist"
switch="$HOME/home-ai/queue/factory.enabled"
mkdir -p "$HOME/home-ai/queue/logs" "$HOME/Library/LaunchAgents"
sed "s|OWNER_HOME|$HOME|g" "$here/$label.plist" > "$dst.new"
plutil -lint "$dst.new" >/dev/null
mv "$dst.new" "$dst"
domain="gui/$(id -u)"
launchctl bootout "$domain/$label" 2>/dev/null || true
# bootout returns before launchd drops the job; loading too early fails with error 5.
for _ in $(seq 20); do launchctl print "$domain/$label" >/dev/null 2>&1 || break; sleep 0.5; done
for _ in 1 2 3 4 5; do launchctl bootstrap "$domain" "$dst" 2>/dev/null && break; sleep 2; done
launchctl print "$domain/$label" >/dev/null 2>&1 || launchctl bootstrap "$domain" "$dst"
if [[ -f "$switch" ]]; then
  echo "loaded $label, switched on by $switch"
else
  echo "loaded $label, switched off; it merges nothing until you create $switch"
fi
```

## Step 3
Write tests/aiplatform/test_fw3_factory_agent.py with this text.
```python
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

LAUNCHCTL = """#!/bin/bash
echo "$1" >> "$HOME/calls"
case "$1" in
  bootout) rm -f "$HOME/loaded" ;;
  bootstrap) touch "$HOME/loaded" ;;
  print) [[ -f "$HOME/loaded" ]] ;;
esac
"""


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
    tools = tmp_path / "bin"
    tools.mkdir()
    for name, text in {"launchctl": LAUNCHCTL, "plutil": '#!/bin/bash\ntest -s "$2"\n'}.items():
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    return tmp_path


def install(home: Path) -> str:
    """Run the installer in that home folder; its output."""
    env = {"HOME": str(home), "PATH": f"{home / 'bin'}:{os.environ['PATH']}"}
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
```

## Step 4
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths; never touch pyproject.toml. No network, no new packages. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
