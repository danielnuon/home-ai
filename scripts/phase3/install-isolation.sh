#!/usr/bin/env bash
# Phase 3 install (spec 24.1; R-30). Run as: sudo ./install-isolation.sh   (from deskadmin)
# Only after Phase 0a passes and the Phase 1 services are installed (R-27). Idempotent.
# It makes the folders the isolation layer needs, installs policy.yaml and the rendered Colima
# config, and loads the five services. It never mounts the Owner's home into the VM.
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
mkdirp /var/aiplatform/web       aiegress aiegress 755
mkdirp /var/aiplatform/tools     aitools aitools  700
mkdirp /var/aiplatform/docker    "$OWNER" aidocker 750
mkdirp /var/log/aiplatform/tool-server  aitools  aitools  700
mkdirp /var/log/aiplatform/egress-proxy aiegress aiegress 700
mkdirp /var/log/aiplatform/web-lookup   aiegress aiegress 700

if [[ ! -f /etc/aiplatform/policy.yaml ]]; then
  install -o root -g wheel -m 644 "$REPO/config/policy.yaml" /etc/aiplatform/policy.yaml
  echo "installed /etc/aiplatform/policy.yaml from the template"
fi

colima_dir="/Users/$OWNER/.colima/default"
install -d -o "$OWNER" -g staff -m 700 "$colima_dir"
"$PY" -I -m aiplatform.isolation render --data-root "$DATA_ROOT" > "$colima_dir/colima.yaml"
chown "$OWNER":staff "$colima_dir/colima.yaml"
"$PY" -I -m aiplatform.isolation check "$colima_dir/colima.yaml" --data-root "$DATA_ROOT"
# install.sh restarts Colima only when its config changed (a restart kills agent containers).
if ! cmp -s "$colima_dir/colima.yaml" /etc/aiplatform/colima.yaml; then
  install -d -o root -g wheel -m 755 /var/aiplatform/release
  touch /var/aiplatform/release/colima-config-changed
fi
install -o root -g wheel -m 644 "$colima_dir/colima.yaml" /etc/aiplatform/colima.yaml

# A loaded job keeps its old definition until it is booted out, so a changed property list is
# reloaded; an unchanged one is only bootstrapped (a no-op when it is already loaded).
load_job() {  # domain source-plist installed-plist owner group
  local label; label="$(basename "$3" .plist)"
  if [[ -f "$3" ]] && cmp -s "$2" "$3"; then
    launchctl bootstrap "$1" "$3" 2>/dev/null || true
    return
  fi
  install -o "$4" -g "$5" -m 644 "$2" "$3"
  # Stop the VM cleanly first: bootout kills Colima after the OLD definition's exit timeout,
  # which can be shorter than a stop and leave the VM running outside launchd.
  if [[ "$label" == com.aiplatform.colima ]]; then
    sudo -u "$OWNER" -H env PATH="/opt/homebrew/bin:/usr/bin:/bin" colima stop >/dev/null 2>&1 || true
  fi
  launchctl bootout "$1/$label" 2>/dev/null || true
  # bootout returns before the job is gone; bootstrapping too soon fails with error 5.
  for _ in $(seq 20); do launchctl print "$1/$label" >/dev/null 2>&1 || break; sleep 0.5; done
  for _ in 1 2 3 4; do launchctl bootstrap "$1" "$3" 2>/dev/null && break; sleep 2; done
  launchctl print "$1/$label" >/dev/null 2>&1 || launchctl bootstrap "$1" "$3"
  echo "loaded $label"
}
for daemon in egress-proxy web-lookup tool-server; do
  load_job system "$REPO/launchd/com.aiplatform.$daemon.plist" \
    "/Library/LaunchDaemons/com.aiplatform.$daemon.plist" root wheel
done
agents="/Users/$OWNER/Library/LaunchAgents"
install -d -o "$OWNER" -g staff -m 755 "$agents" "/Users/$OWNER/Library/Logs/aiplatform/colima" \
  "/Users/$OWNER/Library/Logs/aiplatform/docker-api-proxy"
uid="$(id -u "$OWNER")"
for agent in colima docker-api-proxy; do
  load_job "gui/$uid" "$REPO/launchd/com.aiplatform.$agent.plist" \
    "$agents/com.aiplatform.$agent.plist" "$OWNER" staff
done
echo "Phase 3 services loaded. Next: scripts/phase3/containment.sh"
