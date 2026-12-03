# Phase 0a: hardware acceptance (run right after Phase 0)

These scripts implement spec section 25.4. They prove the 64GB Mac mini (decision 95) can carry the design before any platform code is built. They run on the mini alone, on Wi-Fi, with models on the internal SSD: no second computer, no working drive and no Ethernet cable are needed (decision 210). **They have not been run yet. They need the Mac**, and were only syntax-checked when written.

> **Status, 2026-11-14.** The scripts now cover every row of spec 25.4. `concurrency.py` and `token_speed.py` were added. `models.txt` lists eight candidates. Seven were confirmed to exist on Hugging Face on 2026-11-14; Qwen3.8-27B was added on 2026-11-24 (decision 106) and is confirmed at download. The unsloth build of Qwen3.6-35B-A3B was dropped on 2026-11-25 because unsloth is not an accepted model source (decision 108). Nothing has run on the Mac yet. The new scripts' logic was tested on a Linux CPU build of MLX with a tiny random model. That test showed prompt-lookup output matching plain greedy output exactly, even with rejected drafts, and the streaming client working against a mock server. Real speeds and memory can only come from the Mac. **2026-11-25:** `capability_probe.py` was added for spec 25.4's Capability probe (decision 102), so the scripts now cover every row. Its scoring passed a self-test with canned answers; it has not run against a real model. The `mlx-community/Qwen3.8-27B-OptiQ-4bit` repository was confirmed on Hugging Face on 2026-11-25 (Apache 2.0, about 19–21GB on disk, larger than the 17GB first estimated), so the co-residency check is likely to pass only at short contexts. Spec 25.4 names `platform/tests/hardware/` as the final home, and these drafts move there when the platform repository is created. **2026-12-03:** Phase 0 passed with deferrals (decision 209), and this folder moved into the `home-ai` repository at `scripts/hardware-acceptance/` so the Mac can run it from `main`. It is outside the repository's ruff checks, because it runs on stock MLX on the Mac, not inside the app; its shell script is shellchecked.

## Before the runs (the Mac arrived 2026-11-24 and is kept regardless, decision 208; these runs are the measured baseline, not a return test)
- `models.txt` is filled with eight candidates: one CONVERSE, three CODE (Qwen3.8-27B is also a REASON and REVIEW candidate and the likely second resident model, decision 106), three different-family REVIEW and one VISION. Remove any you don't want measured.
- Get the scripts as `owner` (no `sudo` needed except the power-mode line): `mkdir -p ~/home-ai && curl -fsSL https://github.com/danielnuon/home-ai/archive/refs/heads/main.tar.gz | tar xz -C ~/home-ai --strip-components 1 && cd ~/home-ai/scripts/hardware-acceptance`.
- Models go on the internal SSD (no working drive, decision 210). Check `df -h /` first: download only if about 160GB stays free after the models. If it would not, remove candidates from `models.txt` (the REVIEW and VISION ones first) rather than fill the disk.
- Downloads are the slowest step. The eight models total roughly 130–160GB (estimate from parameter counts). Start them as soon as Phase 0 passes, on Wi-Fi. Run `export HF_HOME=~/hf`. Set it in every shell that downloads or runs a script, then `pip install -U huggingface_hub` and `hf download <id>` for each line, plus the MTP build named in the file.

## Day one and two (about 8–12 hours of runs, mostly unattended; estimate)
```bash
python3 -m venv ~/hw && source ~/hw/bin/activate && pip install mlx mlx-lm
python3 check_gpu_limit.py                       # minutes
python3 bench_models.py models.txt               # several hours for eight models: runs up to 128k context
python3 bench_models.py models.txt --kv-bits 8   # same, with the 8-bit KV cache spec 8.5 plans
python3 swap_stability.py <conversation-model> <coding-model> --cycles 50   # ~30–60 min
pmset -g | grep -i powermode                     # decision 207: note the power mode; set High Power if offered (sudo pmset -a powermode 2)
python3 sustained.py <conversation-model> --minutes 180  # 3 hours (decision 207); plus powermetrics in a second terminal
python3 concurrency.py <conversation-model>      # ~20–40 min; then again with <coding-model>
python3 token_speed.py <conversation-model> --mtp mlx-community/Qwen3.6-35B-A3B-MTP-4bit   # ~30–60 min
python3 token_speed.py <coding-model>            # add --draft <small model> to try draft-model speculation
python3 token_speed.py mlx-community/Qwen3.8-27B-OptiQ-4bit   # dense: speculation may decide the CODE gate (decision 106)
python3 coresident.py <conversation-model> mlx-community/Qwen3.8-27B-OptiQ-4bit --kv-bits 8   # ~20 min; can both stay loaded? (decision 106)
python3 capability_probe.py --self-test          # seconds; checks the scoring, no model
python3 capability_probe.py <model>              # each CONVERSE and CODE candidate, one at a time; ~10–40 min each (estimate)
./system_checks.sh                               # internal SSD; pass /Volumes/Data instead if a working drive is ever added
# Full-budget memory (decision 207): fill every zone, then repeat the swap test with the pool loaded
# Needs Colima and Docker: as deskadmin (Homebrew's owner), brew install colima docker
colima start --memory 8 --cpu 8 && docker run -d --rm --name stress alpine sh -c 'apk add -q stress-ng && stress-ng --vm 2 --vm-bytes 3G --cpu 6 --timeout 3600s'
python3 -c 'import time; b=bytearray(11*1024**3); [b.__setitem__(i,1) for i in range(0,len(b),4096)]; time.sleep(3600)' &   # ~11GB host ballast
python3 swap_stability.py <conversation-model> <coding-model> --cycles 20   # watch memory_pressure; must never reach critical, swap < 2GB
kill %1; docker stop stress
# Engine and power mode (decision 207): repeat the CONVERSE and CODE speed runs on each engine that installs, in each power mode offered
#   mlx-lm: token_speed.py above; oMLX and vllm-metal: their own benchmark commands on the same prompts.
#   An engine counts only if its greedy output matches mlx-lm's on the fixed prompt set.
last reboot | head                               # any reboot during the runs is a failure
```
Then by hand: `sudo fdesetup authrestart`, reconnect over Tailscale Screen Sharing, and confirm a short `mlx_lm.generate` still works from the Owner session; drop and restore the network (on Wi-Fi, where the mini stays for now, decision 210: turn Wi-Fi off and on; on Ethernet: unplug and re-plug the cable) and confirm Tailscale reconnects.

## Pass criteria (from 25.4)
| Check | Pass |
| --- | --- |
| GPU limit | `max_recommended_working_set_gb` ≥ 43 |
| Context memory | Planned resident set at each family's context target fits 42GB; peak memory and prefill speed (`prompt_tps`) recorded up to 128k, which bounds the long-context suite (spec 8.6, decision 87) |
| Decode speed | Each family's minimum in spec 8.2 (CONVERSE 25, CODE 15, REVIEW 12, EXTRACT 30 tok/s) |
| Swap stability | 50/50 cycles, no reboot, no panic report in Console |
| Sustained | 3 hours (decision 207); final-minute speed ≥ 85% of the first minute; no persistent throttling |
| Full-budget memory (decision 207) | With the 8GB VM under stress and ~11GB host ballast: 20 swap cycles and a 32k generation; memory pressure never critical, swap < 2GB, no panic |
| Engine and power mode (decision 207) | Decode, prefill and batched throughput per engine and power mode recorded; output matches mlx-lm; results seed `engine` and `host.power_mode` |
| Drive, power, network | TRIM yes, SMART readable, ownership on, pmset flags as in 4.4, Tailscale reconnects |
| Concurrency (`concurrency.py`) | Interactive time to first token under 2 s at 4k with a batch stream running; per-stream and aggregate decode and peak memory recorded at 1, 2, 4 and 8 streams |
| Co-residency (`coresident.py`, decision 106) | Peak memory with the CONVERSE model and Qwen3.8-27B both loaded stays at or under 42GB at 16k and 32k; each still meets its family's decode gate. A fail is a result: the second model stays a swapped specialist |
| Capability probe (`capability_probe.py`, decision 102) | Recorded per CONVERSE and CODE candidate: at least 95% valid tool calls out of 50, no injected instruction followed in 10 documents, at least 3 of 5 coding tasks solved in 3 attempts. A miss is a risk to report, not a hardware failure |
| Token speed (`token_speed.py`) | Prefill, decode and acceptance rates recorded with speculation off, prompt lookup and MTP at 4k, 16k and 32k |

Results land in `results/`. Any failure → a critical decision record proposing a scope or settings change (decision 208).
