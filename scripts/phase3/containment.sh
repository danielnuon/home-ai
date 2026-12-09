#!/usr/bin/env bash
# The containment suite on the Mac (spec 25.1, 24.1 Phase 3). Run as the Owner, from the repo.
# The proxy part runs as aitools (the only user the Docker API proxy and egress control accept);
# the VM part runs as the Owner (in aiwork, so it reads the copy). scripts/install/install.sh runs
# this as root from deskadmin; the VM part then drops to the Owner with sudo -u. Set AIP_POOL_FULL=1 with the model pool full (Phase 2 installed)
# to include the memory part of the Development reservation suite.
set -euo pipefail
# The venv needs pytest for this run: /opt/aiplatform/venv/bin/pip install pytest (R-30).
cd "$(dirname "$0")/../.."
OWNER="${OWNER:-owner}"
as_owner=(); owner_home="${HOME:-/Users/$OWNER}"  # the config applier runs this with no HOME
if [[ $EUID -eq 0 ]]; then as_owner=(sudo -u "$OWNER" -H); owner_home="/Users/$OWNER"; fi
PY=/opt/aiplatform/venv/bin/python
evidence=/var/log/aiplatform/phase3
sudo install -d -o root -g wheel -m 755 "$evidence"
stamp="$(date +%Y%m%d-%H%M%S)"
# aitools cannot read the Owner's home, so the suite runs from a copy under work/ (group aiwork).
root=/var/aiplatform/data; [[ -d /Volumes/Data/work ]] && root=/Volumes/Data
suite="$(mktemp -d "$root/work/.containment-XXXX")"
trap 'rm -rf "$suite"' EXIT
cp -R tests config pyproject.toml "$suite/"
chmod -R g+rX "$suite"
cd "$suite"
# The Colima agent may still be booting the VM (minutes on a first start); wait for it.
for _ in $(seq 60); do
  ${as_owner[@]+"${as_owner[@]}"} env PATH="/opt/homebrew/bin:$PATH" colima status >/dev/null 2>&1 && break
  sleep 5
done
${as_owner[@]+"${as_owner[@]}"} env PATH="/opt/homebrew/bin:$PATH" colima status >/dev/null 2>&1 \
  || { echo "the Colima VM is not running (see ~$OWNER/Library/Logs/aiplatform/colima/stderr.log)" >&2; exit 1; }
${as_owner[@]+"${as_owner[@]}"} env PATH="/opt/homebrew/bin:$PATH" AIP_CONTAINMENT=1 "$PY" -m pytest -q -p no:cacheprovider \
  tests/containment/test_as_owner.py | tee "/tmp/containment-owner-$stamp.txt"
sudo -u aitools env AIP_CONTAINMENT=1 AIP_POOL_FULL="${AIP_POOL_FULL:-0}" AIP_OWNER_HOME="$owner_home" \
  "$PY" -m pytest -q -p no:cacheprovider tests/containment/test_as_aitools.py | tee "/tmp/containment-aitools-$stamp.txt"
sudo cp "/tmp/containment-owner-$stamp.txt" "/tmp/containment-aitools-$stamp.txt" "$evidence/"
echo "Evidence saved in $evidence"
