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
