#!/usr/bin/env bash
# Fails a pull request that changes what is built (src/, scripts/, config/, personas/, launchd/)
# without updating docs/STATUS.md, unless a commit in it carries a "Status-Unchanged:" trailer. A
# new note in docs/changes/ counts too: the local factory adds one per change, so changes built
# side by side don't all edit the same file.
# Usage: scripts/check_status_doc.sh <base-sha> <head-sha>. Run by CI's "status doc" job.
set -euo pipefail
base="$1"
head="$2"
changed=$(git diff --name-only "$base...$head")
if ! grep -qE '^(src|scripts|config|personas|launchd)/' <<<"$changed"; then
  echo "No code, config, script or persona changes: nothing to check."
  exit 0
fi
if grep -qx 'docs/STATUS.md' <<<"$changed"; then
  echo "docs/STATUS.md is updated."
  exit 0
fi
if git diff --name-only --diff-filter=A "$base...$head" | grep -qE '^docs/changes/[a-z0-9-]+\.md$'; then
  echo "The change has its own note in docs/changes/."
  exit 0
fi
if git log --format=%B "$base..$head" | grep -qiE '^Status-Unchanged: *[^ ]'; then
  echo "A commit says the build status is unchanged."
  exit 0
fi
echo "::error file=docs/STATUS.md::This pull request changes what is built but not docs/STATUS.md." \
  "Update the lines it affects, or add 'Status-Unchanged: <reason>' to a commit message."
exit 1
