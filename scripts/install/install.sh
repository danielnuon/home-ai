#!/bin/bash
# One-step install of Phases 1 to 8 on the Mac mini (spec 24.1; R-27, R-28, R-30, R-35, R-48;
# decision 219). Runbook: scripts/install/RUNBOOK.md.
#
# Run from deskadmin, in the repository checkout (the Owner's clone is fine; root reads it):
#   scripts/install/install.sh --dry-run          # prints every step; changes nothing; no sudo
#   sudo scripts/install/install.sh               # install Phases 1-8 (6 and 7 are optional and stay off) in order, then check each
#
# Options:
#   --dry-run          print what would change and run no command that changes anything
#   --phases A-B|N     only these phases (default 1-8); phases always run in ascending order
#   --checks-only      run each phase's checks against what is installed, install nothing
#   --no-checks        install only
#   --rollback         point /opt/aiplatform at the previous release and restart the services
#   --apply-release    used by the config applier (decision 225), never by hand: build this
#                      checkout's release, switch to it, install and check only the phases in
#                      AIP_PHASES, and restart only the labels in AIP_RESTART
#   --uninstall N      unload and remove the services of phases N to 8 (newest first); keeps data
#
# Idempotent: every step checks the current state first, and a rerun after a failure continues.
# A failed phase stops the run: later phases depend on it. Nothing here erases data: gate.db,
# tasks.db, the audit log and the keychain items survive --rollback and --uninstall.
# Environment: OWNER (default owner), BRAIN_OWNER_LOGIN (default: the Mac's Tailscale login),
# ASSUME_YES=1 (skip the confirmation), AIP_POOL_FULL=1 (passed to the containment suite).
# Set by the config applier only: AIP_APPLIER=1, AIP_PHASES ("1 4"), AIP_RESTART (labels).
# With the applier, each step is also written to $AIP_PROGRESS (default
# /var/aiplatform/release/progress.json), which Brain shows as the install's progress.
set -Eeuo pipefail
umask 022

OWNER="${OWNER:-owner}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
BASE=/opt/aiplatform
PY="$BASE/venv/bin/python"
DAEMONS=/Library/LaunchDaemons
BRAIN_PORT=8406
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG_DIR=/var/log/aiplatform/install

DRY_RUN=0; CHECKS=1; INSTALL=1; FIRST=1; LAST=8; ACTION=install; UNINSTALL_FROM=0
while (($#)); do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --checks-only) INSTALL=0 ;;
    --no-checks) CHECKS=0 ;;
    --phases) shift; FIRST="${1%-*}"; LAST="${1#*-}" ;;
    --rollback) ACTION=rollback ;;
    --apply-release) ACTION=apply ;;
    --uninstall) shift; ACTION=uninstall; UNINSTALL_FROM="$1" ;;
    -h|--help) sed -n '2,30p' "$0"; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done
[[ "$FIRST" =~ ^[1-8]$ && "$LAST" =~ ^[1-8]$ && "$FIRST" -le "$LAST" ]] || { echo "--phases takes 1-8, 3 or 2-4" >&2; exit 2; }
APPLIER="${AIP_APPLIER:-0}"
RESTART_ONLY="${AIP_RESTART-__all__}"
if [[ "$ACTION" == apply || "$APPLIER" == 1 ]]; then
  [[ "$ACTION" =~ ^(apply|rollback)$ && "$APPLIER" == 1 ]] || { echo "--apply-release is the config applier's (AIP_APPLIER=1)" >&2; exit 2; }
fi
export DRY_RUN OWNER REPO PY

# --- output and the dry-run wrapper -----------------------------------------------------------
ok()   { printf '  ok      %s\n' "$*"; }
did()  { ((DRY_RUN)) || printf '  changed %s\n' "$*"; }
warn() { printf '  WARN    %s\n' "$*" >&2; }
fail() { printf '  FAIL    %s\n' "$*" >&2; }
step() { printf '\n== %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }
# Every command that changes the Mac goes through run: printed under --dry-run, run otherwise.
run() {
  if ((DRY_RUN)); then printf '  would   %s\n' "$*"; else "$@"; fi
}
# Whether an update may restart this label: always at the desk; from the applier only when the
# release touched it (decision 225).
may_restart() { [[ "$RESTART_ONLY" == __all__ || " $RESTART_ONLY " == *" $1 "* ]]; }
# Read-only probes run even under --dry-run, but never fail it off the Mac.
have() { command -v "$1" >/dev/null 2>&1; }
on_mac() { [[ "$(uname -s)" == Darwin ]]; }

# --- preconditions ----------------------------------------------------------------------------
preflight() {
  step "Preflight"
  if ((DRY_RUN)); then
    on_mac || warn "not a Mac: the dry run shows the plan only"
  else
    on_mac || die "run this on the Mac mini"
    [[ $EUID -eq 0 ]] || die "run with sudo from deskadmin (or add --dry-run)"
    # The config applier is root already (a LaunchDaemon), with no sudo in between.
    [[ "$APPLIER" == 1 || "${SUDO_USER:-root}" == deskadmin ]] || die "run from deskadmin, not ${SUDO_USER:-root}"
  fi
  [[ -f "$REPO/pyproject.toml" && -d "$REPO/src/aiplatform" ]] || die "not a home-ai checkout: $REPO"
  # Phase 0a must have passed (R-27): its record is the hardware acceptance CDR in INFRASTRUCTURE.md.
  if grep -qi 'phase 0a.*\(passed\|complete\)' "$REPO/docs/INFRASTRUCTURE.md" 2>/dev/null; then
    ok "Phase 0a recorded as passed"
  else
    warn "INFRASTRUCTURE.md does not record Phase 0a as passed; install only once it has (R-27)"
  fi
  local missing=()
  for tool in uv colima docker node pnpm tailscale; do
    have "$tool" || [[ -x "/opt/homebrew/bin/$tool" ]] || missing+=("$tool")
  done
  python_bin >/dev/null || missing+=("python@3.13")
  if ((${#missing[@]})); then
    warn "missing: ${missing[*]}. As deskadmin, without sudo: brew install ${missing[*]}"
    ((DRY_RUN)) || die "install the missing tools first"
  else
    ok "tools present: uv colima docker node pnpm tailscale python"
  fi
  if on_mac && ! launchctl print "gui/$(id -u "$OWNER" 2>/dev/null || echo 0)" >/dev/null 2>&1; then
    warn "$OWNER is not logged in: Colima (Phase 3) runs in $OWNER's session. Log $OWNER in (Fast User Switching) first"
  fi
}

python_bin() {
  local p
  for p in /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12; do
    [[ -x "$p" ]] && { echo "$p"; return 0; }
  done
  return 1
}

# --- launchd helpers --------------------------------------------------------------------------
# Install a property list (with @KEY@ style placeholders already filled) and load or restart it.
load_daemon() {  # label source-plist [sed-expression]
  local label="$1" src="$2" expr="${3:-}" dst="$DAEMONS/$1.plist" tmp
  tmp="$(mktemp)"
  if [[ -n "$expr" ]]; then sed "$expr" "$src" >"$tmp"; else cp "$src" "$tmp"; fi
  # Placeholders are anchored to their <string> values: BRAIN_OWNER_LOGIN contains OWNER_LOGIN.
  if grep -qE '<string>(OWNER_ACCOUNT|RP_ID|OWNER_LOGIN)</string>' "$tmp"; then
    die "$label: a placeholder was left unfilled in $src"
  fi
  local changed=0
  if [[ -f "$dst" ]] && cmp -s "$tmp" "$dst"; then
    ok "$dst unchanged"
  else
    run install -o root -g wheel -m 644 "$tmp" "$dst"; did "$dst"
    run launchctl bootout "system/$label" 2>/dev/null || true
    ((DRY_RUN)) || wait_unloaded "system/$label"
    changed=1
  fi
  rm -f "$tmp"
  if launchctl print "system/$label" >/dev/null 2>&1; then
    if ((changed)) || may_restart "$label"; then
      run launchctl kickstart -k "system/$label"; did "restarted $label (new code)"
    else
      ok "$label left running (this release does not change it)"
    fi
  else
    run bootstrap_job system "$dst"; did "loaded $label"
  fi
}

# bootout returns before launchd has torn the job down; a bootstrap then fails with
# "Bootstrap failed: 5: Input/output error". Wait for the job to go, then retry briefly.
wait_unloaded() {  # domain/label
  local _
  for _ in $(seq 20); do launchctl print "$1" >/dev/null 2>&1 || return 0; sleep 0.5; done
  warn "$1 still loaded 10 seconds after bootout"
}
bootstrap_job() {  # domain plist
  local _
  for _ in 1 2 3 4 5; do launchctl bootstrap "$1" "$2" 2>/dev/null && return 0; sleep 2; done
  launchctl bootstrap "$1" "$2"
}

unload_daemon() {  # label
  local dst="$DAEMONS/$1.plist"
  run launchctl bootout "system/$1" 2>/dev/null || true
  if [[ -f "$dst" ]]; then run mkdir -p "$BASE/removed/$STAMP"; run mv "$dst" "$BASE/removed/$STAMP/"; did "removed $1 (plist kept in $BASE/removed/$STAMP)"; fi
}

running() {  # label [domain]
  local out
  out="$(launchctl print "${2:-system}/$1" 2>/dev/null)" || return 1
  grep -q 'state = running' <<<"$out"
}

check_running() {  # label [domain]
  if ((DRY_RUN)); then printf '  would   check %s is running\n' "$1"; return 0; fi
  if running "$@"; then ok "$1 running"; else fail "$1 not running (launchctl print ${2:-system}/$1)"; return 1; fi
}

ensure_dir() {  # path owner group mode
  if [[ -d "$1" ]] && [[ "$(stat -f '%Su:%Sg:%Lp' "$1" 2>/dev/null)" == "$2:$3:${4: -3}" ]]; then
    ok "$1"
  else
    run install -d -o "$2" -g "$3" -m "$4" "$1"; did "$1 $2:$3 $4"
  fi
}

# Copy a config file into /etc/aiplatform; an edited copy there is kept, never overwritten.
install_config() {  # source name
  local dst="/etc/aiplatform/$2"
  if [[ ! -f "$dst" ]]; then run install -o root -g wheel -m 644 "$1" "$dst"; did "$dst"
  elif cmp -s "$1" "$dst"; then ok "$dst"
  else warn "$dst differs from the repository copy; kept as is (diff $1 $dst)"; fi
}

# Run test files on the Mac as root, from a copy (tests need the repo layout, not the Owner's home;
# src/ is there for tests that read the source tree, such as the release impact map).
mac_tests() {  # test-file-glob...
  local files=() f suite
  for f in "$@"; do [[ -e "$CURRENT/src/$f" ]] && files+=("$f"); done
  ((${#files[@]})) || { ok "no tests for this phase in this release"; return 0; }
  if ((DRY_RUN)); then printf '  would   run pytest on the Mac as root: %s\n' "${files[*]}"; return 0; fi
  suite="$(mktemp -d /tmp/aip-tests.XXXX)"
  cp -R "$CURRENT/src/tests" "$CURRENT/src/src" "$CURRENT/src/config" "$CURRENT/src/pyproject.toml" "$suite/"
  if (cd "$suite" && "$PY" -m pytest -q -p no:cacheprovider "${files[@]}") >"$suite.log" 2>&1; then
    ok "tests passed: $(tail -1 "$suite.log")"
    rm -rf "$suite" "$suite.log"
  else
    fail "tests failed; output in $suite.log"; tail -20 "$suite.log" >&2; rm -rf "$suite"; return 1
  fi
}

# --- the release: code, venv and the built web front end, one folder per commit -----------------
# /opt/aiplatform/{venv,web,current} are links into releases/<commit>, so --rollback is one relink.
release_id() {
  local id
  id="$(git -c safe.directory="$REPO" -C "$REPO" rev-parse --short=12 HEAD)"
  [[ -z "$(git -c safe.directory="$REPO" -C "$REPO" status --porcelain --untracked-files=no)" ]] || id="$id-dirty"
  echo "$id"
}

build_release() {
  step "Release $RELEASE"
  local dir="$BASE/releases/$RELEASE"
  if [[ "$RELEASE" == *-dirty ]]; then
    warn "the checkout has uncommitted changes; the release is built from the last commit only"
  fi
  if [[ -f "$dir/.complete" ]]; then ok "$dir already built"; write_commit "$dir"; else
    local py; py="$(python_bin || echo /opt/homebrew/bin/python3.13)"
    # Built in place (a venv cannot be moved); .complete marks a finished build.
    run rm -rf "$dir"
    run install -d -o root -g wheel -m 755 "$dir/src" "$dir/web"
    if ((DRY_RUN)); then
      printf '  would   git archive HEAD | tar -x -C %s\n' "$dir/src"
    else
      git -c safe.directory="$REPO" -C "$REPO" archive HEAD | tar -x -C "$dir/src"
    fi
    # Locked, hashed dependencies from uv.lock (dev group included: the on-Mac tests need pytest).
    run env UV_CACHE_DIR=/var/cache/aiplatform/uv UV_PYTHON_DOWNLOADS=never \
      uv venv --quiet --python "$py" "$dir/venv"
    if ((DRY_RUN)); then
      printf '  would   uv export --frozen --no-emit-project | uv pip install --require-hashes\n'
    else
      (cd "$dir/src" && uv export --quiet --frozen --no-emit-project --format requirements-txt >"$dir/requirements.txt")
      UV_CACHE_DIR=/var/cache/aiplatform/uv uv pip install --quiet --python "$dir/venv/bin/python" \
        --require-hashes -r "$dir/requirements.txt"
    fi
    run env UV_CACHE_DIR=/var/cache/aiplatform/uv uv pip install --quiet \
      --python "$dir/venv/bin/python" --no-deps "$dir/src"
    build_web "$dir"
    write_commit "$dir"
    run touch "$dir/.complete"
    did "built $dir"
  fi
  # Point the links at this release, keeping the old target as the rollback point.
  local now=""; [[ -L "$BASE/current" ]] && now="$(readlink "$BASE/current")"
  if [[ "$now" == "$dir" ]]; then ok "current -> $dir"; else
    [[ -n "$now" ]] && run ln -sfn "$now" "$BASE/previous"
    relink "$dir"
  fi
  CURRENT="$dir"
}

# The full commit id, read by the update watcher and the config applier (decision 225).
write_commit() {  # release-dir
  [[ -f "$1/COMMIT" ]] && return 0
  if ((DRY_RUN)); then printf '  would   write %s/COMMIT\n' "$1"; return 0; fi
  git -c safe.directory="$REPO" -C "$REPO" rev-parse HEAD >"$1/COMMIT"; chmod 644 "$1/COMMIT"
}

relink() {
  [[ -e "$BASE/venv" && ! -L "$BASE/venv" ]] && die "$BASE/venv is a real folder; move it aside first"
  run ln -sfn "$1/venv" "$BASE/venv"
  run ln -sfn "$1/web" "$BASE/web"
  run ln -sfn "$1" "$BASE/current"
  did "current -> $1"
}

# The front end is built as the Owner in a scratch copy, so no npm script ever runs as root.
build_web() {  # release-dir
  local stage
  if ((DRY_RUN)); then
    printf '  would   build the web front end as %s (pnpm install --frozen-lockfile && pnpm build)\n' "$OWNER"
    return 0
  fi
  stage="$(mktemp -d /tmp/aip-web.XXXX)"; chown "$OWNER" "$stage"
  git -c safe.directory="$REPO" -C "$REPO" archive HEAD src/control_center/web | sudo -u "$OWNER" tar -x -C "$stage"
  # shellcheck disable=SC2024  # the log is root's on purpose
  sudo -u "$OWNER" -H env PATH="/opt/homebrew/bin:/usr/bin:/bin" bash -c \
    "cd '$stage/src/control_center/web' && pnpm install --frozen-lockfile --silent && pnpm build" \
    >"$stage.log" 2>&1 || { tail -20 "$stage.log" >&2; die "web build failed; log in $stage.log"; }
  cp -R "$stage/src/control_center/web/dist/." "$1/web/"
  chmod -R a+rX "$1/web"
  rm -rf "$stage" "$stage.log"
}

# --- Phase 1: secrets broker, audit logger, watchdog, task store (R-27, R-16) -------------------
P1_LABELS=(com.aiplatform.audit-logger com.aiplatform.secrets-broker com.aiplatform.watchdog)
phase1_install() {
  ensure_dir /etc/aiplatform root wheel 755
  ensure_dir /var/aiplatform root wheel 755
  ensure_dir /var/aiplatform/run root wheel 755
  ensure_dir /var/lib/aiplatform root wheel 755
  ensure_dir /var/lib/aiplatform/tasks root wheel 700
  ensure_dir /var/log/aiplatform/audit root wheel 700
  local svc
  for svc in audit-logger secrets-broker watchdog; do ensure_dir "/var/log/aiplatform/$svc" root wheel 755; done
  install_config "$CURRENT/src/config/watchdog.json" watchdog.json
  # R-16: the starter backup now copies databases with SQLite's online backup.
  if cmp -s "$CURRENT/src/scripts/phase0/starter-backup.sh" "$BASE/bin/starter-backup.sh" 2>/dev/null; then
    ok "$BASE/bin/starter-backup.sh"
  else
    run install -o root -g wheel -m 755 "$CURRENT/src/scripts/phase0/starter-backup.sh" "$BASE/bin/starter-backup.sh"
    did "$BASE/bin/starter-backup.sh (SQLite online copies, R-16)"
  fi
  load_daemon com.aiplatform.audit-logger "$CURRENT/src/launchd/com.aiplatform.audit-logger.plist"
  load_daemon com.aiplatform.secrets-broker "$CURRENT/src/launchd/com.aiplatform.secrets-broker.plist" \
    "s|<string>OWNER_ACCOUNT</string>|<string>$OWNER</string>|"
  load_daemon com.aiplatform.watchdog "$CURRENT/src/launchd/com.aiplatform.watchdog.plist"
}
phase1_check() {
  local rc=0 label
  ((DRY_RUN)) || sleep 3
  for label in "${P1_LABELS[@]}"; do check_running "$label" || rc=1; done
  for s in audit secrets; do
    ((DRY_RUN)) && { printf '  would   check /var/aiplatform/run/%s.sock\n' "$s"; continue; }
    if [[ -S "/var/aiplatform/run/$s.sock" ]]; then ok "/var/aiplatform/run/$s.sock"; else fail "no $s.sock"; rc=1; fi
  done
  # The three [CHECK]s of R-27 (LOCAL_PEERCRED, security exit 44, launchctl print) are in these.
  mac_tests tests/aiplatform/test_audit_logger.py tests/aiplatform/test_secrets_broker.py \
    tests/aiplatform/test_watchdog.py tests/aiplatform/test_task_store.py \
    tests/aiplatform/test_mount_wrapper.py || rc=1
  return $rc
}

# --- Phase 2: inference layer and the MLX worker (R-28, decision 224) ---------------------------------------
# The worker is an Owner LaunchAgent (MLX needs the GUI session's GPU, spec 5.3). The first
# models.lock is written from config/models.plan.json (CDR-0002) and the models in the Owner's
# Hugging Face cache; any plan model not there yet is downloaded as the Owner first.
P2_AGENT=com.aiplatform.mlx-worker
ENGINE_DIR=/var/lib/aiplatform/portal   # Brain's data (Phase 0): tasks.db, ledger.db, the token
OWNER_HF="/Users/$OWNER/hf"
owner_support() { echo "/Users/$OWNER/Library/Application Support/aiplatform"; }

phase2_token() {  # one token, two copies: the worker's (Owner) and the router's (Brain's user)
  local support; support="$(owner_support)"
  if ((DRY_RUN)); then printf '  would   write the worker token to %s and %s\n' "$support" "$ENGINE_DIR"; return 0; fi
  if [[ -s "$ENGINE_DIR/worker.token" ]] && cmp -s "$ENGINE_DIR/worker.token" "$support/worker.token"; then
    ok "worker token"; return 0
  fi
  local token; token="$(openssl rand -hex 32)"
  (umask 077; printf '%s\n' "$token" >"$support/worker.token"; printf '%s\n' "$token" >"$ENGINE_DIR/worker.token")
  chown "$OWNER":staff "$support/worker.token"; chown aiportal:aiportal "$ENGINE_DIR/worker.token"
  did "worker token (new)"
}

phase2_models() {  # download any plan model missing from the Owner's cache, as the Owner
  local repo hf="$BASE/venv/bin/hf"
  while read -r repo; do
    if [[ -f "$OWNER_HF/hub/models--${repo//\//--}/refs/main" ]]; then ok "$repo"; continue; fi
    if ((DRY_RUN)); then printf '  would   hf download %s (as %s)\n' "$repo" "$OWNER"; continue; fi
    sudo -u "$OWNER" -H env HF_HOME="$OWNER_HF" "$hf" download "$repo" >/dev/null \
      || { fail "could not download $repo"; return 1; }
    did "downloaded $repo"
  done < <(grep -o '"repo": *"[^"]*"' "$CURRENT/src/config/models.plan.json" | sed 's/.*"\([^"]*\)"$/\1/')
}

phase2_install() {
  ensure_dir "$ENGINE_DIR" aiportal aiportal 700
  ensure_dir "/Users/$OWNER/Library/Application Support/aiplatform" "$OWNER" staff 700
  ensure_dir "/Users/$OWNER/Library/Logs/aiplatform/mlx-worker" "$OWNER" staff 755
  ensure_dir "/Users/$OWNER/Library/LaunchAgents" "$OWNER" staff 755
  phase2_token
  phase2_models
  if ((DRY_RUN)); then printf '  would   write /etc/aiplatform/models.lock from config/models.plan.json\n'
  else
    local tmp; tmp="$(mktemp)"
    "$PY" -I -m aiplatform.inference.seed --plan "$CURRENT/src/config/models.plan.json" \
      --hf-home "$OWNER_HF" --out "$tmp"
    if cmp -s "$tmp" /etc/aiplatform/models.lock; then ok "/etc/aiplatform/models.lock"; rm -f "$tmp"
    else run install -o root -g wheel -m 644 "$tmp" /etc/aiplatform/models.lock; rm -f "$tmp"; did "/etc/aiplatform/models.lock"; fi
  fi
  local uid src dst; uid="$(id -u "$OWNER" 2>/dev/null || echo 0)"
  src="$CURRENT/src/launchd/$P2_AGENT.plist"; dst="/Users/$OWNER/Library/LaunchAgents/$P2_AGENT.plist"
  if [[ -f "$dst" ]] && cmp -s "$src" "$dst"; then
    ok "$dst unchanged"
    # New code or a new lock: restart, so the worker loads them.
    if running "$P2_AGENT" "gui/$uid"; then
      if may_restart "$P2_AGENT"; then run launchctl kickstart -k "gui/$uid/$P2_AGENT"; did "restarted $P2_AGENT"; fi
    else run bootstrap_job "gui/$uid" "$dst"; did "loaded $P2_AGENT"; fi
  else
    run install -o "$OWNER" -g staff -m 644 "$src" "$dst"; did "$dst"
    run launchctl bootout "gui/$uid/$P2_AGENT" 2>/dev/null || true
    ((DRY_RUN)) || wait_unloaded "gui/$uid/$P2_AGENT"
    run bootstrap_job "gui/$uid" "$dst"; did "loaded $P2_AGENT"
  fi
}
phase2_check() {
  local rc=0 uid; uid="$(id -u "$OWNER" 2>/dev/null || echo 0)"
  mac_tests tests/aiplatform/test_inference_lock_arbiter.py tests/aiplatform/test_inference_selector.py \
    tests/aiplatform/test_inference_worker_router.py tests/aiplatform/test_inference_engine_service.py || rc=1
  check_running "$P2_AGENT" "gui/$uid" || rc=1
  # One plain answer and one parsed tool call from the real model, through Brain's own path.
  if ((DRY_RUN)); then printf '  would   run python -m aiplatform.pipeline_engine.smoke\n'
  elif "$PY" -I -m aiplatform.pipeline_engine.smoke --token-file "$ENGINE_DIR/worker.token"; then
    ok "chat reaches the local model (words and a tool call)"
  else fail "the local model check failed; log in /Users/$OWNER/Library/Logs/aiplatform/mlx-worker"; rc=1; fi
  return $rc
}

# --- Phase 3: isolation layer (R-30, R-31, R-33) ----------------------------------------------
P3_LABELS=(com.aiplatform.egress-proxy com.aiplatform.web-lookup com.aiplatform.tool-server com.aiplatform.aivault)
P3_AGENTS=(com.aiplatform.colima com.aiplatform.docker-api-proxy)
COLIMA_CHANGED=/var/aiplatform/release/colima-config-changed
phase3_install() {
  run env OWNER="$OWNER" "$CURRENT/src/scripts/phase3/install-isolation.sh"
  # The vault service (spec v2 7.1): its user, groups, Vault folder modes, pf rule and daemon.
  run env OWNER="$OWNER" "$CURRENT/src/scripts/phase3/install-aivault.sh"
  # install-isolation.sh loads new services; restart running ones so they pick up the release.
  local label uid; uid="$(id -u "$OWNER" 2>/dev/null || echo 0)"
  for label in "${P3_LABELS[@]}"; do
    may_restart "$label" || continue
    running "$label" && { run launchctl kickstart -k "system/$label"; did "restarted $label"; }
  done
  for label in "${P3_AGENTS[@]}"; do
    # Colima runs no release code, and a restart kills running agent containers and, past
    # launchd's exit timeout, orphans the VM (the 2026.12.99 rollback). Restart it only when the
    # rendered config changed; the install-isolation step reports that by touching this file.
    if [[ "$label" == com.aiplatform.colima && ! -e "$COLIMA_CHANGED" ]]; then continue; fi
    may_restart "$label" || continue
    running "$label" "gui/$uid" && { run launchctl kickstart -k "gui/$uid/$label"; did "restarted $label"; }
  done
  run rm -f "$COLIMA_CHANGED"
  return 0
}
# The Colima VM is up: launchd holds it, or it runs on its own (a VM orphaned by an older
# install). The second case warns instead of rolling the release back; the containment suite
# still proves Docker works.
colima_up() {  # uid
  if running com.aiplatform.colima "gui/$1"; then ok "com.aiplatform.colima running"; return 0; fi
  if ((DRY_RUN)); then return 0; fi
  if sudo -u "$OWNER" -H env PATH="/opt/homebrew/bin:/usr/bin:/bin" colima status >/dev/null 2>&1; then
    warn "the Colima VM runs outside launchd (com.aiplatform.colima keeps restarting); run colima stop once when no agent container is busy"
    return 0
  fi
  fail "com.aiplatform.colima not running and the VM is down (see /Users/$OWNER/Library/Logs/aiplatform/colima/stderr.log)"
  return 1
}
phase3_check() {
  local rc=0 label uid; uid="$(id -u "$OWNER" 2>/dev/null || echo 0)"
  for label in "${P3_LABELS[@]}"; do check_running "$label" || rc=1; done
  colima_up "$uid" || rc=1
  check_running com.aiplatform.docker-api-proxy "gui/$uid" || rc=1
  if ((DRY_RUN)); then printf '  would   check the aivault socket and pf rule\n'
  else
    if [[ -S /var/aiplatform/aivault/aivault.sock ]]; then ok "aivault.sock"
    else fail "no aivault.sock (see /var/log/aiplatform/aivault/stderr.log)"; rc=1; fi
    if pfctl -a aiplatform -s rules 2>/dev/null | grep -Eq "user = (467|aivault)"; then ok "pf blocks aivault's network"
    else fail "pf has no aivault rule"; rc=1; fi
  fi
  mac_tests tests/aiplatform/test_isolation_config.py tests/aiplatform/test_isolation_docker_proxy.py \
    tests/aiplatform/test_isolation_egress.py tests/aiplatform/test_isolation_tool_server.py || rc=1
  # make containment, as root: the VM part drops to the Owner (R-30, R-31's [CHECK]s).
  if ((DRY_RUN)); then printf '  would   run scripts/phase3/containment.sh (make containment)\n'
  elif env OWNER="$OWNER" AIP_POOL_FULL="${AIP_POOL_FULL:-0}" "$CURRENT/src/scripts/phase3/containment.sh"; then
    ok "containment suite passed; evidence in /var/log/aiplatform/phase3"
  else fail "containment suite failed"; rc=1; fi
  return $rc
}

# --- Phase 4: approval gate and Brain on the real gate (R-35) ---------------------------------
P4_LABELS=(com.aiplatform.approval-gate com.aiplatform.brain com.aiplatform.config-applier)
P4_AGENTS=(com.aiplatform.release-watcher)
tailnet_name() {  # Brain's tailnet host name, e.g. mini.tail1234.ts.net
  tailscale status --json 2>/dev/null | /usr/bin/python3 -c \
    'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null
}
tailnet_login() {
  tailscale status --json 2>/dev/null | /usr/bin/python3 -c \
    'import json,sys; s=json.load(sys.stdin); print(s["User"][str(s["Self"]["UserID"])]["LoginName"])' 2>/dev/null
}
phase4_install() {
  if [[ ! -d "$CURRENT/src/src/aiplatform/approval_gate" ]]; then
    warn "this release has no approval gate (PR 63 not merged): Phase 4 skipped"; return 0
  fi
  local rp login
  rp="$(tailnet_name || true)"; login="${BRAIN_OWNER_LOGIN:-$(tailnet_login || true)}"
  if ((DRY_RUN)); then rp="${rp:-mini.TAILNET.ts.net}"; login="${login:-OWNER@LOGIN}"; fi
  [[ -n "$rp" ]] || die "no tailnet name: is Tailscale up? (tailscale status)"
  [[ -n "$login" ]] || die "no Tailscale login; set BRAIN_OWNER_LOGIN"
  ok "relying party $rp, Owner login $login"
  ensure_dir /var/aiplatform/gate aigate aigate 700
  ensure_dir /var/aiplatform/gate/control aigate aigate 755
  # The gate runs as aigate, which cannot write the root-owned run/ folder; its socket gets a
  # folder of its own that Brain (aiportal) can reach. The socket itself is mode 666 (ipc.py).
  ensure_dir /var/aiplatform/run/gate aigate aigate 755
  ensure_dir /var/log/aiplatform/approval-gate aigate aigate 700
  ensure_dir /var/log/aiplatform/brain aiportal aiportal 700
  # Passkey-approved updates (C18, R-37; decision 225): the applier's inbox, its own state and
  # repository, and the folder the Owner's update watcher writes for Brain.
  ensure_dir /var/aiplatform/gate/control/release aigate aigate 755
  ensure_dir /var/aiplatform/release root wheel 755
  ensure_dir /var/aiplatform/updates "$OWNER" staff 755
  # The local task queue (Owner) exports a read-only copy of its state for Brain's Local agents
  # page (decision 230): the Owner writes, aiportal reads, nobody else sees it.
  ensure_dir /var/aiplatform/localqueue "$OWNER" aiportal 750
  # Brain (aiportal) adds the Owner's confirmed requests and approvals, the local queue (the Owner)
  # checks and removes them, and nobody else can open the folder.
  ensure_dir /var/aiplatform/requests "$OWNER" aiportal 770
  # Jobs the Owner starts in Brain (draft, triage, summary) wait here for the local queue.
  ensure_dir /var/aiplatform/job-requests "$OWNER" aiportal 770
  ensure_dir /var/log/aiplatform/config-applier root wheel 755
  install_config "$CURRENT/src/config/settings.defaults.yaml" settings.defaults.yaml
  # The desk CLI: sudo aigate <command>.
  local wrapper=/usr/local/bin/aigate
  if [[ -x "$wrapper" ]] && grep -q aiplatform.approval_gate "$wrapper"; then ok "$wrapper"; else
    run install -d -m 755 /usr/local/bin
    if ((DRY_RUN)); then printf '  would   write %s\n' "$wrapper"; else
      printf '#!/bin/sh\nexec %s -I -m aiplatform.approval_gate "$@"\n' "$PY" >"$wrapper"; chmod 755 "$wrapper"
    fi
    did "$wrapper"
  fi
  # The control-record signing key, once: keys-init replaces the key, so a rerun must skip it.
  if [[ -f /etc/aiplatform/gate-signing.pub ]]; then ok "signing key exists"; else
    run "$PY" -I -m aiplatform.approval_gate keys-init; did "signing key made (System keychain)"
  fi
  load_daemon com.aiplatform.approval-gate "$CURRENT/src/launchd/com.aiplatform.approval-gate.plist" "s|<string>RP_ID</string>|<string>$rp</string>|"
  load_daemon com.aiplatform.brain "$CURRENT/src/launchd/com.aiplatform.brain.plist" "s|<string>OWNER_LOGIN</string>|<string>$login</string>|"
  install_updates "$rp"
  # Brain on the tailnet over HTTPS. An existing, different serve setup is left alone.
  local serve; serve="$(tailscale serve status 2>/dev/null || true)"
  if grep -q "127.0.0.1:$BRAIN_PORT" <<<"$serve"; then ok "tailscale serve -> Brain"
  elif [[ -z "$serve" || "$serve" == *"No serve config"* ]]; then
    run tailscale serve --bg --https=443 "http://127.0.0.1:$BRAIN_PORT"; did "tailscale serve https://$rp -> Brain"
  else
    warn "tailscale serve already serves something else; left as is. Brain: tailscale serve --bg --https=443 http://127.0.0.1:$BRAIN_PORT"
  fi
}
# The config applier, its desk command, the pinned passkeys and the Owner's update watcher.
install_updates() {  # relying-party
  local wrapper=/usr/local/bin/aiapply
  if [[ -x "$wrapper" ]] && grep -q aiplatform.release "$wrapper"; then ok "$wrapper"; else
    if ((DRY_RUN)); then printf '  would   write %s\n' "$wrapper"; else
      printf '#!/bin/sh\nexec %s -I -m aiplatform.release "$@"\n' "$PY" >"$wrapper"; chmod 755 "$wrapper"
    fi
    did "$wrapper"
  fi
  # Pinning happens at the desk only: an update run by the applier must never widen the keys
  # that approve updates (decision 225). Rerun after adding a passkey: sudo aiapply pin-passkeys.
  if [[ "$APPLIER" == 1 ]]; then ok "passkeys stay as pinned at the desk"
  else run "$PY" -I -m aiplatform.release pin-passkeys --rp-id "$1"; did "pinned the gate's passkeys for installs"; fi
  load_daemon com.aiplatform.config-applier "$CURRENT/src/launchd/com.aiplatform.config-applier.plist" \
    "s|<string>OWNER_ACCOUNT</string>|<string>$OWNER</string>|"
  local uid agents label dst
  uid="$(id -u "$OWNER" 2>/dev/null || echo 0)"; agents="/Users/$OWNER/Library/LaunchAgents"
  run install -d -o "$OWNER" -g staff -m 755 "$agents" "/Users/$OWNER/Library/Logs/aiplatform/release-watcher"
  for label in "${P4_AGENTS[@]}"; do
    dst="$agents/$label.plist"
    if [[ -f "$dst" ]] && cmp -s "$CURRENT/src/launchd/$label.plist" "$dst"; then
      if running "$label" "gui/$uid"; then
        if may_restart "$label"; then run launchctl kickstart -k "gui/$uid/$label"; did "restarted $label"; fi
      else run launchctl bootstrap "gui/$uid" "$dst" 2>/dev/null || true; fi
    else
      run install -o "$OWNER" -g staff -m 644 "$CURRENT/src/launchd/$label.plist" "$dst"
      run launchctl bootout "gui/$uid/$label" 2>/dev/null || true
      ((DRY_RUN)) || wait_unloaded "gui/$uid/$label"
      run bootstrap_job "gui/$uid" "$dst" || warn "$label: log $OWNER in, then rerun"
      did "loaded $label"
    fi
  done
}

phase4_check() {
  [[ -d "$CURRENT/src/src/aiplatform/approval_gate" ]] || { ok "skipped (no gate in this release)"; return 0; }
  local rc=0 label
  ((DRY_RUN)) || sleep 3
  for label in "${P4_LABELS[@]}"; do check_running "$label" || rc=1; done
  local uid; uid="$(id -u "$OWNER" 2>/dev/null || echo 0)"
  for label in "${P4_AGENTS[@]}"; do check_running "$label" "gui/$uid" || rc=1; done
  if ((DRY_RUN)); then printf '  would   check /var/aiplatform/run/gate/gate.sock\n'
  elif [[ -S /var/aiplatform/run/gate/gate.sock ]]; then ok "/var/aiplatform/run/gate/gate.sock"
  else fail "no gate.sock (see /var/log/aiplatform/approval-gate/stderr.log)"; rc=1; fi
  if ((DRY_RUN)); then printf '  would   curl http://127.0.0.1:%s/health\n' "$BRAIN_PORT"
  elif for _ in $(seq 15); do curl -sf "http://127.0.0.1:$BRAIN_PORT/health" >/dev/null && break; sleep 1; done
    curl -sf "http://127.0.0.1:$BRAIN_PORT/health" >/dev/null; then ok "Brain answers /health"
  else fail "Brain does not answer /health (see /var/log/aiplatform/brain/stderr.log)"; rc=1; fi
  mac_tests tests/aiplatform/test_approval_gate_approvals.py tests/aiplatform/test_approval_gate_settings.py \
    tests/aiplatform/test_approval_gate_step_up.py tests/aiplatform/test_control_records.py \
    tests/control_center/test_gate_bridge.py tests/aiplatform/test_release.py || rc=1
  return $rc
}

# --- Phase 5: hooks, filled in when Phase 5 has something to install (R-40) ---------------------
phase5_install() {
  local hook="$CURRENT/src/scripts/phase5/install.sh"
  if [[ -x "$hook" ]]; then run env DRY_RUN="$DRY_RUN" OWNER="$OWNER" REPO="$CURRENT/src" PY="$PY" "$hook"
  else ok "nothing to install: Phase 5 runs inside Brain until R-40 adds scripts/phase5/install.sh"; fi
}
phase5_check() {
  local hook="$CURRENT/src/scripts/phase5/check.sh"
  if [[ -x "$hook" ]]; then
    if ((DRY_RUN)); then printf '  would   run %s\n' "$hook"; else env OWNER="$OWNER" PY="$PY" "$hook"; fi
  else ok "no Phase 5 checks yet (R-40)"; fi
}
phase5_labels() { cat "$CURRENT/src/scripts/phase5/labels.txt" 2>/dev/null || true; }

# --- Phases 6 and 7: optional and off (24.1); nothing is installed ------------------------------
phase6_install() { ok "Phase 6 (optional cloud and spend) is not built and stays off"; }
phase6_check() { ok "nothing to check: Phase 6 is off"; }
phase7_install() { ok "Phase 7 (optional voice) is not built and stays off"; }
phase7_check() { ok "nothing to check: Phase 7 is off"; }

# --- Phase 8: operations (decision 223) --------------------------------------------------------
# The scheduler takes the nightly backup over from the Phase 0 starter LaunchDaemon, so that
# daemon is unloaded once the scheduler runs. The watchdog gains the operations monitor (new code
# in the release) and watches the Phase 3 to 8 services too.
P8_LABELS=(com.aiplatform.scheduler)
phase8_install() {
  ensure_dir /var/log/aiplatform/scheduler root wheel 755
  install_config "$CURRENT/src/config/schedule.yaml" schedule.yaml
  if grep -q com.aiplatform.scheduler /etc/aiplatform/watchdog.json 2>/dev/null; then ok "/etc/aiplatform/watchdog.json"
  else run install -o root -g wheel -m 644 "$CURRENT/src/config/watchdog.json" /etc/aiplatform/watchdog.json; did "/etc/aiplatform/watchdog.json (Phase 3-8 services)"; fi
  load_daemon com.aiplatform.scheduler "$CURRENT/src/launchd/com.aiplatform.scheduler.plist"
  if may_restart com.aiplatform.watchdog; then
    running com.aiplatform.watchdog && { run launchctl kickstart -k system/com.aiplatform.watchdog; did "restarted the watchdog (operations monitor)"; }
  fi
  ((DRY_RUN)) || sleep 3
  if ((DRY_RUN)) || running com.aiplatform.scheduler; then
    if [[ -f "$DAEMONS/com.aiplatform.starter-backup.plist" ]]; then unload_daemon com.aiplatform.starter-backup
    else ok "starter-backup LaunchDaemon already handed over"; fi
  else
    warn "the scheduler is not running, so the starter backup keeps its own LaunchDaemon"
  fi
}
phase8_check() {
  local rc=0
  check_running com.aiplatform.scheduler || rc=1
  if ((DRY_RUN)); then printf '  would   check ops.sock and the watchdog status operations section
'
  else
    if [[ -S /var/aiplatform/run/ops.sock ]]; then ok "/var/aiplatform/run/ops.sock"; else fail "no ops.sock"; rc=1; fi
    sleep 25
    if grep -q '"operations"' /var/aiplatform/run/watchdog-status.json 2>/dev/null; then ok "watchdog writes its operations section"
    else fail "no operations section in watchdog-status.json yet"; rc=1; fi
    if launchctl print system/com.aiplatform.starter-backup >/dev/null 2>&1; then fail "the starter-backup daemon is still loaded beside the scheduler"; rc=1
    else ok "the scheduler runs the nightly backup"; fi
  fi
  mac_tests tests/aiplatform/test_operations_schedule.py tests/aiplatform/test_operations_scheduler.py \
    tests/aiplatform/test_operations_monitor.py tests/aiplatform/test_operations_service.py || rc=1
  return $rc
}

# --- rollback and uninstall -------------------------------------------------------------------
do_rollback() {
  step "Rollback"
  progress 1 1 rollback 0
  local prev; prev="$(readlink "$BASE/previous" 2>/dev/null || true)"
  [[ -n "$prev" && -d "$prev" ]] || die "no previous release to go back to"
  local cur; cur="$(readlink "$BASE/current")"
  relink "$prev"
  run ln -sfn "$cur" "$BASE/previous"
  local label uid; uid="$(id -u "$OWNER")"
  for label in "${P1_LABELS[@]}" "${P3_LABELS[@]}" "${P4_LABELS[@]}" "${P8_LABELS[@]}"; do
    # The applier restarts itself after the rollback, once its status is written.
    [[ "$APPLIER" == 1 && "$label" == com.aiplatform.config-applier ]] && continue
    may_restart "$label" || continue
    running "$label" && { run launchctl kickstart -k "system/$label"; did "restarted $label"; }
  done
  for label in com.aiplatform.docker-api-proxy "$P2_AGENT" "${P4_AGENTS[@]}"; do
    may_restart "$label" || continue
    running "$label" "gui/$uid" && run launchctl kickstart -k "gui/$uid/$label"
  done
  echo "Rolled back to $prev. Run with --checks-only to check it."
}

do_uninstall() {
  [[ "$UNINSTALL_FROM" =~ ^[1-8]$ ]] || die "--uninstall takes a phase number, 1 to 8"
  step "Uninstall phases $UNINSTALL_FROM to 8 (services only; data, keys and config stay)"
  local p label uid; uid="$(id -u "$OWNER" 2>/dev/null || echo 0)"
  for ((p = 8; p >= UNINSTALL_FROM; p--)); do
    case $p in
      8) unload_daemon com.aiplatform.scheduler
         local kept; kept="$(ls -t "$BASE"/removed/*/com.aiplatform.starter-backup.plist 2>/dev/null | head -1)"
         if [[ -n "$kept" ]]; then run install -o root -g wheel -m 644 "$kept" "$DAEMONS/"; run launchctl bootstrap system "$DAEMONS/com.aiplatform.starter-backup.plist"; did "starter-backup LaunchDaemon back"; fi ;;
      6|7) ok "Phase $p has no services" ;;
      5) while read -r label; do [[ -n "$label" ]] && unload_daemon "$label"; done < <(phase5_labels) ;;
      4) for label in "${P4_AGENTS[@]}"; do
           run launchctl bootout "gui/$uid/$label" 2>/dev/null || true
           run rm -f "/Users/$OWNER/Library/LaunchAgents/$label.plist"; did "removed $label"
         done
         for label in com.aiplatform.config-applier com.aiplatform.brain com.aiplatform.approval-gate; do unload_daemon "$label"; done
         run tailscale serve --https=443 off 2>/dev/null || true ;;
      3) for label in "${P3_AGENTS[@]}"; do
           run launchctl bootout "gui/$uid/$label" 2>/dev/null || true
           run rm -f "/Users/$OWNER/Library/LaunchAgents/$label.plist"; did "removed $label"
         done
         for label in "${P3_LABELS[@]}"; do unload_daemon "$label"; done ;;
      2) run launchctl bootout "gui/$uid/$P2_AGENT" 2>/dev/null || true
         run rm -f "/Users/$OWNER/Library/LaunchAgents/$P2_AGENT.plist"; did "removed $P2_AGENT" ;;
      1) for label in com.aiplatform.watchdog com.aiplatform.secrets-broker com.aiplatform.audit-logger; do unload_daemon "$label"; done ;;
    esac
  done
}

# --- an approved update, run by the config applier (decision 225) ---------------------------
PROGRESS="${AIP_PROGRESS:-/var/aiplatform/release/progress.json}"

# progress STEP TOTAL KIND PHASE: the step now running, for Brain (decision 228). KIND is build,
# install, check or rollback; PHASE is 0 for build and rollback. Written whole and renamed into
# place, so Brain never reads half a file; a failure to write it never stops the install.
progress() {
  ((DRY_RUN)) && return 0
  [[ "$APPLIER" == 1 ]] || return 0
  { printf '{"release":"%s","step":%d,"total":%d,"kind":"%s","phase":%d,"updated_at":%s}\n' \
      "${RELEASE:-}" "$1" "$2" "$3" "$4" "$(date +%s)" >"$PROGRESS.tmp" &&
    mv -f "$PROGRESS.tmp" "$PROGRESS"; } 2>/dev/null || true
}

# Build and switch to this checkout's release, then install and check only the phases the
# release touches. Any failure exits non-zero, and the applier runs --rollback.
do_apply() {
  RELEASE="$(release_id)"
  [[ "$RELEASE" != *-dirty ]] || die "the applier's checkout is not clean"
  local p n=1 total=1
  for p in ${AIP_PHASES:-}; do total=$((total + 2)); done
  progress "$n" "$total" build 0
  build_release
  for p in ${AIP_PHASES:-}; do
    [[ "$p" =~ ^[1-8]$ ]] || die "AIP_PHASES holds $p"
    n=$((n + 1)); progress "$n" "$total" install "$p"
    step "Phase $p: install"; "phase${p}_install"
    n=$((n + 1)); progress "$n" "$total" check "$p"
    step "Phase $p: checks"; "phase${p}_check"
  done
  [[ -n "${AIP_PHASES:-}" ]] || ok "no service changes; the release is switched in"
  echo "Applied release $RELEASE."
}

# --- main -------------------------------------------------------------------------------------
main() {
  if ! ((DRY_RUN)); then
    mkdir -p "$LOG_DIR"; exec > >(tee -a "$LOG_DIR/install-$STAMP.log") 2>&1
  fi
  echo "home-ai install: action=$ACTION phases=$FIRST-$LAST dry_run=$DRY_RUN repo=$REPO"
  CURRENT="$(readlink "$BASE/current" 2>/dev/null || echo "$BASE/current")"
  case $ACTION in
    rollback) preflight; do_rollback; return ;;
    apply) preflight; do_apply; return ;;
    uninstall) preflight; do_uninstall; return ;;
  esac
  preflight
  if ((INSTALL)); then
    RELEASE="$(release_id 2>/dev/null || echo unknown)"
    if ! ((DRY_RUN)) && [[ "${ASSUME_YES:-0}" != 1 ]]; then
      local answer
      read -r -p "Install release $RELEASE, phases $FIRST-$LAST. Type yes to continue: " answer
      [[ "$answer" == yes ]] || die "stopped; nothing was changed"
    fi
    build_release
  fi
  if [[ ! -d "$CURRENT/src" ]]; then
    ((DRY_RUN)) || die "nothing is installed at $BASE/current yet; run without --checks-only"
    CURRENT="$(mktemp -d)"; ln -s "$REPO" "$CURRENT/src"   # a dry run reads the checkout instead
  fi

  local results=() p status rc
  for ((p = FIRST; p <= LAST; p++)); do
    status=pass
    # Each phase runs in a subshell with -e in force: inside `f || ...` bash would ignore -e and
    # carry on past a failed step.
    if ((INSTALL)); then
      step "Phase $p: install"
      set +e; (set -e; "phase${p}_install"); rc=$?; set -e
      ((rc == 0)) || status="FAIL (install)"
    fi
    if [[ "$status" == pass ]] && ((CHECKS)); then
      step "Phase $p: checks"
      set +e; (set -e; "phase${p}_check"); rc=$?; set -e
      ((rc == 0)) || status="FAIL (checks)"
    fi
    ((CHECKS)) || [[ "$status" != pass ]] || status="installed, not checked"
    ((DRY_RUN)) && [[ "$status" != FAIL* ]] && status="planned"
    results+=("Phase $p: $status")
    [[ "$status" == FAIL* ]] && break
  done

  step "Summary"
  printf '  %s\n' "${results[@]}"
  if printf '%s\n' "${results[@]}" | grep -q FAIL; then
    echo "  A phase failed; later phases were not run. Fix it and rerun (completed steps are skipped),"
    echo "  or go back with: sudo $0 --rollback"
    return 1
  fi
  if ((INSTALL)) && ((LAST >= 4)) && ! ((DRY_RUN)); then
    cat <<EOF

  Your steps now (R-35, OI-10), at the desk or over Screen Sharing:
    1. sudo aigate desk-code         (prints a one-time code, valid 15 minutes)
    2. On the phone: open https://$(tailnet_name || echo '<mini>.ts.net'), Security, Add a passkey, enter the code.
  TOTP (sudo aigate totp-enroll) is only for Discord, which is deferred (R-29): skip it for now.
EOF
  fi
  ((DRY_RUN)) && echo "  Dry run: nothing was changed."
  return 0
}

main
