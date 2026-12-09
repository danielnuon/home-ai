#!/bin/bash
# Install or refresh the local task queue's LaunchAgent for the Owner (decision 230). No sudo.
# Run as the Owner on the mini: scripts/local-coder/install-queue.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
label=com.aiplatform.local-queue
dst="$HOME/Library/LaunchAgents/$label.plist"
mkdir -p "$HOME/home-ai/queue/inbox" "$HOME/home-ai/queue/control" "$HOME/home-ai/queue/logs" \
  "$HOME/Library/LaunchAgents"
# The supervisor runs from its own detached worktree of the mini's repo, kept at origin/main.
if [[ ! -d "$HOME/home-ai/wt-queue" ]]; then
  git -C "$HOME/home-ai/repo" fetch -q origin +refs/heads/main:refs/remotes/origin/main
  git -C "$HOME/home-ai/repo" worktree add -q --detach "$HOME/home-ai/wt-queue" origin/main
fi
sed "s|OWNER_HOME|$HOME|g" "$here/$label.plist" > "$dst.new"
plutil -lint "$dst.new" >/dev/null
mv "$dst.new" "$dst"
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$dst"
echo "loaded $label; status: $HOME/home-ai/queue/STATUS.md"
