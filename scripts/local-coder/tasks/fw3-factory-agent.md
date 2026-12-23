---
id: fw3-factory-agent
kind: feature
risk: R2
priority: 7
steps: 70
minutes: 45
data_class: public
depends_on: [fw2-run]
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
1. Create scripts/local-coder/com.aiplatform.factory.plist, copied from com.aiplatform.local-queue.plist in shape. Label com.aiplatform.factory; ProgramArguments are four strings and no shell: OWNER_HOME/home-ai/local-coder/.venv/bin/python, OWNER_HOME/home-ai/wt-queue/scripts/local-coder/factory_pass.py, OWNER_HOME/home-ai/queue and OWNER_HOME/home-ai/wt-queue. StartInterval 600, RunAtLoad false, no WatchPaths, no KeepAlive; the same PATH, ProcessType, Nice and LowPriorityIO; logs to OWNER_HOME/home-ai/queue/logs/factory.log. The checkout is the queue's own, which the queue keeps at main. Its first comment says it does nothing until the Owner creates queue/factory.enabled.
2. Create scripts/local-coder/install-factory.sh, copied from install-queue.sh in shape: no sudo, renders the plist, lints it, loads it. It never creates queue/factory.enabled. When that file is missing its last line is `echo "loaded $label, switched off; it merges nothing until you create $HOME/home-ai/queue/factory.enabled"`.

## Tests
Create tests/aiplatform/test_fw3_factory_agent.py.
- The plist parses with plistlib after OWNER_HOME is replaced; check every key above, and that no argument is a shell.
- The installer has `set -euo pipefail`, no "sudo", and no command that creates factory.enabled (no `touch`, and no redirect into it).
- Run the installer with bash in a temporary HOME with stub `launchctl` and `plutil` on PATH: it writes the plist with no OWNER_HOME left in it, prints the switched-off line, and queue/factory.enabled does not exist.

## Read only these
- `cat scripts/local-coder/com.aiplatform.local-queue.plist`
- `cat scripts/local-coder/install-queue.sh`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
