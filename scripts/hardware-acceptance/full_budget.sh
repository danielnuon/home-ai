#!/bin/bash
# 25.4 'Full-budget memory' (decision 207): fill every zone, then swap models and run a 32k generation.
# Usage: ./full_budget.sh <conversation-model> <coding-model>   (run as the Owner, venv active, HF_HOME set)
# Needs Colima and Docker. The VM load uses plain alpine (busybox dd into /dev/shm plus six `yes` loops)
# because Colima containers on this mini could not resolve DNS for `apk add stress-ng` (first run, 2026-12-03).
# Pass: pressure level never 4 (critical), swap used < 2GB, 20/20 swap cycles, 32k generation completes, no panic.
set -u
CONV=$1; CODE=$2
cd "$(dirname "$0")" || exit 1
OUT=results/full_budget; mkdir -p "$OUT"
colima start --memory 8 --cpu 8 || exit 1
docker run -d --rm --name stress --shm-size 7g alpine sh -c \
  'dd if=/dev/zero of=/dev/shm/fill bs=1M count=6144 2>/dev/null; for i in 1 2 3 4 5 6; do yes > /dev/null & done; sleep 7200' || exit 1
python3 -c 'import time; b=bytearray(11*1024**3); [b.__setitem__(i,1) for i in range(0,len(b),4096)]; time.sleep(7200)' &
BAL=$!
sleep 60
docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' > "$OUT/vm_load.txt"
( while true; do echo "$(date '+%T') level=$(sysctl -n kern.memorystatus_vm_pressure_level) $(sysctl -n vm.swapusage)"; sleep 10; done ) > "$OUT/pressure.log" &
MP=$!
HW_RESULTS_DIR="$OUT" python3 swap_stability.py "$CONV" "$CODE" --cycles 20 > "$OUT/swap20.log" 2>&1
echo "swap20 rc=$?" >> "$OUT/summary.txt"
printf '%s\n' "$CONV" > "$OUT/models.txt"
HW_RESULTS_DIR="$OUT" python3 bench_models.py "$OUT/models.txt" --contexts 32768 > "$OUT/gen32k.log" 2>&1
echo "gen32k rc=$?" >> "$OUT/summary.txt"
docker ps --filter name=stress --format 'stress still running: {{.Status}}' >> "$OUT/summary.txt"
kill $MP $BAL
docker stop stress >/dev/null 2>&1; colima stop
{
  echo "max pressure level: $(awk '{print $2}' "$OUT/pressure.log" | sort -t= -k2 -n | tail -1)  (1 normal, 2 warning, 4 critical)"
  echo "max swap used: $(grep -o 'used = [0-9.]*M' "$OUT/pressure.log" | awk '{print $3}' | sort -n | tail -1)"
  echo "samples: $(wc -l < "$OUT/pressure.log")"
} >> "$OUT/summary.txt"
cat "$OUT/summary.txt"
