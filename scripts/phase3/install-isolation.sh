#!/usr/bin/env bash
# Phase 3 install (spec 24.1; R-30). Run as: sudo ./install-isolation.sh   (from deskadmin)
# Only after Phase 0a passes and the Phase 1 services are installed (R-27). Idempotent.
# It makes the folders the isolation layer needs, installs policy.yaml and the rendered Colima
# config, and loads the four services. It never mounts the Owner's home into the VM.
set -euo pipefail

OWNER="${OWNER:-owner}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
PY=/opt/aiplatform/venv/bin/python
DATA_ROOT="${DATA_ROOT:-}"
[[ $EUID -eq 0 ]] || { echo "run with sudo" >&2; exit 1; }
[[ -x "$PY" ]] || { echo "install the Phase 1 services first (R-27)" >&2; exit 1; }
command -v colima >/dev/null || [[ -x /opt/homebrew/bin/colima ]] || { echo "brew install colima docker first" >&2; exit 1; }

if [[ -z "$DATA_ROOT" ]]; then
  if [[ -d /Volumes/Data/work ]]; then DATA_ROOT=/Volumes/Data; else DATA_ROOT=/var/aiplatform/data; fi
fi
echo "data root: $DATA_ROOT"

mkdirp() { install -d -o "$2" -g "$3" -m "$4" "$1"; }
mkdirp "$DATA_ROOT"              root    wheel    755
mkdirp "$DATA_ROOT/work"         aitools aiwork   2770
mkdirp "$DATA_ROOT/work/.scratch" aitools aiwork  2770
mkdirp "$DATA_ROOT/cache"        aitools aiwork   2770
mkdirp /var/aiplatform/egress    aiegress aitools 2750
mkdirp /var/aiplatform/tools     aitools aitools  700
mkdirp /var/aiplatform/docker    "$OWNER" aidocker 750
mkdirp /var/log/aiplatform/tool-server  aitools  aitools  700
mkdirp /var/log/aiplatform/egress-proxy aiegress aiegress 700

if [[ ! -f /etc/aiplatform/policy.yaml ]]; then
  install -o root -g wheel -m 644 "$REPO/config/policy.yaml" /etc/aiplatform/policy.yaml
  echo "installed /etc/aiplatform/policy.yaml from the template"
fi

colima_dir="/Users/$OWNER/.colima/default"
install -d -o "$OWNER" -g staff -m 700 "$colima_dir"
"$PY" -I -m aiplatform.isolation render --data-root "$DATA_ROOT" > "$colima_dir/colima.yaml"
chown "$OWNER":staff "$colima_dir/colima.yaml"
"$PY" -I -m aiplatform.isolation check "$colima_dir/colima.yaml" --data-root "$DATA_ROOT"
install -o root -g wheel -m 644 "$colima_dir/colima.yaml" /etc/aiplatform/colima.yaml

for daemon in egress-proxy tool-server; do
  install -o root -g wheel -m 644 "$REPO/launchd/com.aiplatform.$daemon.plist" /Library/LaunchDaemons/
  launchctl bootstrap system "/Library/LaunchDaemons/com.aiplatform.$daemon.plist" 2>/dev/null || true
done
agents="/Users/$OWNER/Library/LaunchAgents"
install -d -o "$OWNER" -g staff -m 755 "$agents" "/Users/$OWNER/Library/Logs/aiplatform/colima" \
  "/Users/$OWNER/Library/Logs/aiplatform/docker-api-proxy"
uid="$(id -u "$OWNER")"
for agent in colima docker-api-proxy; do
  install -o "$OWNER" -g staff -m 644 "$REPO/launchd/com.aiplatform.$agent.plist" "$agents/"
  launchctl bootstrap "gui/$uid" "$agents/com.aiplatform.$agent.plist" 2>/dev/null || true
done
echo "Phase 3 services loaded. Next: scripts/phase3/containment.sh"
