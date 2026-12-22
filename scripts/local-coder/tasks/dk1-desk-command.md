---
id: dk1-desk-command
kind: feature
priority: 15
steps: 110
minutes: 50
data_class: public
allowed_paths:
  - src/aiplatform/release/impact.py
  - src/aiplatform/release/applier.py
  - src/control_center/contract/release.py
  - src/control_center/backends/gate/releases.py
  - src/control_center/backends/mock/releases.py
  - src/control_center/web/src/pages/Updates.tsx
  - src/control_center/web/src/api/schema.d.ts
  - scripts/install/install.sh
  - scripts/phase3/install-aivault.sh
  - scripts/install/RUNBOOK.md
  - tests/aiplatform/test_desk_command.py
checks:
  - python -m pytest -q tests/aiplatform/test_desk_command.py
  - python -m pytest -q tests/control_center -k "release or update"
  - ruff check src/aiplatform/release src/control_center tests/aiplatform/test_desk_command.py
  - mypy src/aiplatform/release src/control_center
  - bash -n scripts/install/install.sh
  - '! grep -rn "after pulling the clone" src/control_center/web/src'
  - '! grep -n "git pull --ff-only && git status" scripts/install/RUNBOOK.md'
---
# Desk installs: print the exact copy-paste command and account

## Goal
When an update needs the desk, the Owner gets told "From deskadmin, after pulling the clone:"
plus a bare install.sh command, and has to work out the pull himself. Replace that everywhere
with the exact text below: which account, one line to paste, and the fallback line.

1. `src/aiplatform/release/impact.py`: keep the name `DESK_COMMAND`, change its value and add
   two constants (keep each docstring one sentence):
   ```python
   DESK_ACCOUNT = "deskadmin, with the owner account also logged in (Fast User Switching)"
   """Where the desk command is pasted."""

   DESK_COMMAND = (
       "sudo -u owner git -C /Users/owner/home-ai/repo pull --ff-only"
       " && sudo -u owner git -C /Users/owner/home-ai/repo log --oneline -1"
       " && sudo /Users/owner/home-ai/repo/scripts/install/install.sh"
   )
   """One line: pull the Owner's clone as the Owner, show the commit, run the installer."""

   DESK_RESET_COMMAND = (
       "sudo -u owner git -C /Users/owner/home-ai/repo fetch origin"
       " && sudo -u owner git -C /Users/owner/home-ai/repo reset --hard origin/main"
   )
   """Run once, then DESK_COMMAND again, when the pull says it can't fast-forward."""
   ```
2. `applier.py` line ~398: the message becomes `f" From {DESK_ACCOUNT}, paste: {DESK_COMMAND}"`
   (import DESK_ACCOUNT).
3. Contract `src/control_center/contract/release.py`: add `desk_account: str` and
   `desk_reset_command: str` right after `desk_command`, each with a one-line field docstring
   if the other fields have them. Fill them in `backends/gate/releases.py` from the constants,
   and in `backends/mock/releases.py` import and use the same three constants (no copied
   strings).
4. `Updates.tsx` `DeskOnly`: replace "From deskadmin, after pulling the clone:" with
   `From {update.desk_account}, paste this one line, then type yes when it asks:` then the
   `<code>` of `desk_command`, then a small paragraph "If it says it can't fast-forward, run
   this, then the line above again:" and a `<code>` of `desk_reset_command`. Don't run pnpm
   (no Node here); add the two fields to `AvailableUpdate` in `schema.d.ts` by hand, next to `desk_command`; Claude regenerates it and runs the web checks at review.
5. `install-aivault.sh` warning "run install.sh --phases 3 at the desk" becomes
   "from deskadmin run: sudo /Users/owner/home-ai/repo/scripts/install/install.sh --phases 3".
6. `RUNBOOK.md` section 2: replace the `cd ~/home-ai/repo && git pull ...` block with the
   DESK_COMMAND line (from deskadmin, owner logged in) and the reset fallback, same text as
   the constants.

## Read only these
- `sed -n 55,80p src/aiplatform/release/impact.py`
- `sed -n 390,402p src/aiplatform/release/applier.py`
- `sed -n 30,60p src/control_center/contract/release.py`
- `sed -n 75,95p src/control_center/backends/gate/releases.py`
- `sed -n 50,70p src/control_center/backends/mock/releases.py`
- `sed -n 95,115p src/control_center/web/src/pages/Updates.tsx`
- `sed -n 28,42p scripts/install/RUNBOOK.md`
- `sed -n 28,36p scripts/phase3/install-aivault.sh`

## Tests (`tests/aiplatform/test_desk_command.py`, about 6)
1. `DESK_COMMAND` is one line (no newline), starts with `sudo -u owner git -C`, contains
   `pull --ff-only` before `install.sh`, and every part is joined by `&&`.
2. `DESK_RESET_COMMAND` fetches before `reset --hard origin/main` and is one line.
3. `DESK_ACCOUNT` names deskadmin and owner.
4. The gate backend's update view carries all three values (build it the way existing release
   tests do: `grep -n "needs_desk" tests/control_center/*.py | head` to find one).
5. RUNBOOK.md contains DESK_COMMAND verbatim and no line with `git pull --ff-only && git status`.
