#!/bin/bash
# 25.4 'Working drive', 'Network and power' and session checks. Read-only; run as the Owner.
# Usage: ./system_checks.sh [volume]   (default: /Volumes/Data if mounted, else the internal SSD)
if [[ -d /Volumes/Data ]]; then DEFAULT_VOL=/Volumes/Data; else DEFAULT_VOL=/; fi
VOL="${1:-${DEFAULT_VOL}}"
OUT="$(dirname "$0")/results/system_checks.txt"
mkdir -p "$(dirname "$OUT")"
{
  echo "== $(date) =="
  sw_vers
  echo "-- power settings (expect sleep 0, disksleep 0, autorestart 1, womp 1)"; pmset -g
  echo "-- FileVault"; fdesetup status
  echo "-- data volume (${VOL})"; diskutil info "$VOL" | grep -E "Volume Name|File System|Encrypted|Owners|Protocol|Solid State|TRIM"
  echo "-- NVMe / TRIM"; system_profiler SPNVMeDataType 2>/dev/null | grep -E "Model|TRIM|Link Speed"
  echo "-- SMART (needs smartmontools: brew install smartmontools)"
  command -v smartctl >/dev/null && smartctl -H -A "$(diskutil info "$VOL" | awk -F': *' '/Part of Whole/{print "/dev/"$2}')" || echo "smartctl not installed"
  echo "-- Tailscale"; command -v tailscale >/dev/null && tailscale status || echo "tailscale CLI not found"
  echo "-- recent reboots"; last reboot | head -5
} | tee -a "$OUT"
