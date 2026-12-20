#!/usr/bin/env bash
# The vault service (spec v2 7.1, aivault design §2). Run as root by install.sh Phase 3, or by
# hand: sudo ./install-aivault.sh. Idempotent: it checks each item and changes only what differs.
#
# Makes the aivault user (no shell, no password, hidden) and the vault groups, gives the Vault
# folder its class folders and modes, blocks the user's network in pf, and loads the service.
# It never changes the files inside the class folders: notes the Owner made keep their own modes.
set -euo pipefail
# shellcheck source=../phase0/lib.sh
source "$(dirname "$0")/../phase0/lib.sh"

OWNER="${OWNER:-owner}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
VAULT="${VAULT:-/Users/$OWNER/Vault}"
DAEMONS=/Library/LaunchDaemons
LABEL=com.aiplatform.aivault
ANCHOR=/etc/aiplatform/pf/aiplatform.anchor
PF_RULE="block drop out quick proto { tcp udp } user ${AIVAULT_UID}"
[[ $EUID -eq 0 ]] || die "run with sudo"
id "$OWNER" >/dev/null 2>&1 || die "no $OWNER account"

group() {  # name gid members...
  local name="$1" gid="$2" member holder; shift 2
  holder="$(dscl . -search /Groups PrimaryGroupID "$gid" 2>/dev/null | awk 'NR==1{print $1}')"
  [[ -z "$holder" || "$holder" == "$name" ]] || die "gid $gid is used by $holder"
  if dscl . -read "/Groups/$name" >/dev/null 2>&1; then ok "group $name"; else
    dscl . -create "/Groups/$name"; dscl . -create "/Groups/$name" PrimaryGroupID "$gid"
    dscl . -create "/Groups/$name" Password '*'; did "group $name ($gid)"
  fi
  for member in "$@"; do
    if dseditgroup -o checkmember -m "$member" "$name" >/dev/null 2>&1; then ok "$member in $name"
    elif dseditgroup -o edit -a "$member" -t user "$name"; then did "$member added to $name"
    else warn "could not add $member to $name here; run sudo /Users/owner/home-ai/repo/scripts/install/install.sh --phases 3 at the desk"; fi
  done
}

step "User aivault ($AIVAULT_UID)"
group aivault "$AIVAULT_UID"
holder="$(dscl . -search /Users UniqueID "$AIVAULT_UID" 2>/dev/null | awk 'NR==1{print $1}')"
[[ -z "$holder" || "$holder" == aivault ]] || die "uid $AIVAULT_UID is used by $holder"
if ! dscl . -read /Users/aivault >/dev/null 2>&1; then
  dscl . -create /Users/aivault
  dscl . -create /Users/aivault UniqueID "$AIVAULT_UID"
  dscl . -create /Users/aivault PrimaryGroupID "$AIVAULT_UID"
  dscl . -create /Users/aivault RealName "AI platform aivault"
  did "user aivault"
else ok "user aivault"; fi
# Write a setting only when it differs: macOS refuses some account writes from the background
# installer that Brain's Install button runs, even as root and even when nothing would change.
user_attr() {  # key value
  if [[ "$(dscl . -read /Users/aivault "$1" 2>/dev/null)" == "$1: $2" ]]; then ok "aivault $1"
  else dscl . -create /Users/aivault "$1" "$2"; did "aivault $1 set"; fi
}
user_attr UserShell /usr/bin/false
user_attr NFSHomeDirectory /var/empty
user_attr Password '*'
user_attr IsHidden 1
dseditgroup -o checkmember -m aivault admin >/dev/null 2>&1 && die "aivault is an administrator"

step "Vault groups"
for entry in "${VAULT_GROUPS[@]}"; do
  IFS=: read -r name gid members <<<"$entry"
  # shellcheck disable=SC2086 # members is a space-separated list
  group "$name" "$gid" $members
done

step "Vault folders ($VAULT)"
ensure_dir "$VAULT" "$OWNER" staff 700
# aivault may pass through the Owner's home and list the Vault folder, nothing more.
acl() {  # path rights
  local listing
  # shellcheck disable=SC2012 # ls -le is the only way to read an ACL in a shell
  listing="$(ls -led "$1")"
  if grep -q "user:aivault allow $2\$" <<<"$listing"; then ok "$1 ACL aivault $2"
  else chmod +a "aivault allow $2" "$1"; did "$1 ACL aivault $2"; fi
}
acl "/Users/$OWNER" search
acl "$VAULT" list,search
for cls in public internal restricted; do ensure_dir "$VAULT/$cls" "$OWNER" "vault-$cls" 2770; done
ensure_dir "$VAULT/inbox-untrusted" "$OWNER" vault-inbox 2770
for sub in areas projects notes; do
  for cls in public internal restricted; do ensure_dir "$VAULT/$cls/$sub" "$OWNER" "vault-$cls" 2770; done
done
ensure_dir "$VAULT/internal/drafts" "$OWNER" vault-internal 2770
ensure_dir "$VAULT/internal/captures" "$OWNER" vault-internal 2770
ensure_dir "$VAULT/restricted/drafts" "$OWNER" vault-restricted 2770
ensure_dir "$VAULT/restricted/documents" "$OWNER" vault-restricted 2770
# Indexes and rollups hold restricted text: aivault only, and never in the vault's git.
ensure_dir "$VAULT/_system" aivault aivault 700
if grep -qx '_system/' "$VAULT/.gitignore" 2>/dev/null; then ok "$VAULT/.gitignore"
else
  printf '_system/\n' >>"$VAULT/.gitignore"
  chown "$OWNER":staff "$VAULT/.gitignore"
  did "$VAULT/.gitignore leaves out _system/"
fi

step "No network for aivault (pf)"
if [[ -f "$ANCHOR" ]]; then
  if grep -qxF "$PF_RULE" "$ANCHOR"; then ok "pf rule in $ANCHOR"
  else printf '%s\n' "$PF_RULE" >>"$ANCHOR"; did "pf rule added to $ANCHOR"; fi
  pfctl -a aiplatform -f "$ANCHOR" 2>/dev/null && ok "aiplatform anchor reloaded"
else
  warn "no $ANCHOR: run scripts/phase0/20-pf-anchor.sh at the desk; aivault is not yet blocked"
fi

step "Service"
ensure_dir /var/aiplatform/aivault aivault aivault-clients 750
ensure_dir /var/log/aiplatform/aivault aivault aivault 700
src="$REPO/launchd/$LABEL.plist"; dst="$DAEMONS/$LABEL.plist"
if cmp -s "$src" "$dst" 2>/dev/null && launchctl print "system/$LABEL" >/dev/null 2>&1; then
  ok "$LABEL loaded"
else
  launchctl bootout "system/$LABEL" 2>/dev/null || true
  for _ in $(seq 10); do launchctl print "system/$LABEL" >/dev/null 2>&1 || break; sleep 1; done
  install -o root -g wheel -m 644 "$src" "$dst"
  launchctl bootstrap system "$dst"
  did "loaded $LABEL"
fi
