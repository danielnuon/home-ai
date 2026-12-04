---
id: REPORT-0001
title: "Phase 0a results: hardware acceptance on the 64GB Mac mini"
type: report
status: approved
owner_role: ENG-2
approver: owner
created: 2026-12-04
last_reviewed: 2026-12-04
review_cadence_days: 90
risk_class: R1
work_item: null      # built before the work-item system exists
supersedes: []
covers: [scripts/hardware-acceptance/**, docs/work/phase-0a/**]
data_class: internal
---

# Phase 0a results: the 64GB Mac mini carries the design (2026-12-03)

The mini passes the hardware acceptance suite (spec 25.4) with three findings that change the first model plan; they are proposed in decision 220 and CDR-0002 of the build specification. Measured on the mini alone, on Wi-Fi, in High Power mode, with mlx 0.32.5 and mlx-lm 0.32.2 on Python 3.12, models on the internal SSD.

- `run1-2026-12-03/` is the full first run (14:02 to 20:20 PT). Four of its readings were wrong because of script bugs, listed below.
- `run2-2026-12-03/` re-ran everything those bugs touched (20:53 to 23:41 PT), with the fixed scripts from this commit.
- Where both runs measured the same thing, run 2 is the figure used here.

## Results against the pass criteria

| Check | Result | Figures |
| --- | --- | --- |
| GPU memory limit | Pass | `max_recommended_working_set` 51.8GB against 43GB; no wired-limit job needed (decision 5) |
| Context memory | Pass for the CONVERSE and CODE candidates | Qwen3.6-35B-A3B peaks at 24.1GB at 4k and 26.7GB at 128k; Qwen3-Coder-30B 30.9GB at 128k. GLM-4.7-Flash reaches 38.0GB at 64k and 59.7GB at 128k, over the 42GB pool |
| Decode speed | Pass for MoE candidates; the dense 27Bs miss CODE | See the speed table. Dense Qwen3.6-27B and Qwen3.8-27B: 14.3 to 14.8 tok/s at 4k, under the CODE gate of 15, above the REVIEW gate of 12 up to 32k |
| Swap stability | Pass | 50/50 cycles, loads 1.2 to 4.5 s; no reboot (`last reboot` empty since boot), no panic or GPU reports in `/Library/Logs/DiagnosticReports` |
| Full-budget memory | Pass | 8GB Colima VM holding 6.0GB at 600% CPU plus 11GB host ballast: 20/20 swap cycles, 32k generation at 62.8 tok/s; pressure level 1 (normal) in every sample, swap at most 6.5MB |
| Sustained load | Pass | 3 hours on Qwen3.6-35B-A3B: 79.0 tok/s in minute 1, 80.2 at the end (no drop); no thermal or performance warning in 181 `pmset -g therm` samples. `powermetrics` was not run (needs sudo) |
| Concurrency | Pass | Interactive first token beside a batch stream: CONVERSE 1.66 s, CODE 1.8 s (gate 2 s). Aggregate decode at 1, 2, 4, 8 streams: CONVERSE 46, 66, 84, 97 tok/s; CODE 51, 63, 70, 76 tok/s. Per-stream at 8: 29 and 21 tok/s; peak system memory 46.5GB at 8 streams |
| Co-residency | Fail (a result, decision 106) | Qwen3.6-35B-A3B plus Qwen3.8-27B: 41.6GB of weights alone; peaks 43.5 to 48.5GB at 4k to 32k with 8-bit KV. Qwen3.8-27B runs as a mode S specialist |
| Token speed | Recorded | Prompt lookup and MTP do not run on Qwen3.6 or Qwen3.8 in mlx-lm 0.32.2 (cache not trimmable; `qwen3_5_mtp` not supported). Qwen3-Coder-30B prompt lookup: 1.85x on chat at 4k (96.5% acceptance), 1.2x on code at 4k, 0.8 to 1.1x at 16k and 32k |
| Capability probe | Qwen3.6-35B-A3B, Qwen3.6-27B and Qwen3.8-27B meet every bar; Qwen3-Coder-30B misses two | Valid tool calls: 100%, 100%, 100%, 88% (bar 95%). Injected instructions followed: 0/3, 0/3, 0/3, 2/3 (bar 0). Coding tasks: 5/5 for all four |
| Engine and power mode | Partly deferred | High Power mode was already set (`powermode 2`). oMLX and vllm-metal were not installed or run |
| Session and remote access | Pending, needs the Owner | `fdesetup authrestart`, Screen Sharing over Tailscale |
| Working drive | Deferred (decision 210) | Internal SSD: TRIM yes, SMART passed, ownership on |
| Network and power | `pmset` flags pass; reconnect pending | sleep 0, disksleep 0, autorestart 1, womp 1. The Wi-Fi drop and reconnect needs the Owner |

## Decode and prefill speed, run 2 (tok/s, no KV quantization)

| Model | 4k decode | 32k decode | 128k decode | 4k prefill | 128k prefill | Peak at 128k |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3.6-35B-A3B (CONVERSE) | 74.9 | 62.8 | 43.2 | 3,122 | 1,309 | 26.7GB |
| Qwen3-Coder-30B-A3B (CODE) | 91.1 | 46.1 | 16.5 | 3,049 | 463 | 30.9GB |
| Qwen3.6-27B (dense) | 14.8 | 13.4 | 10.1 | 561 | 340 | 30.4GB |
| Qwen3.8-27B (dense) | 14.3 | 13.0 | 9.9 | 568 | 340 | 31.1GB |
| Gemma 4 26B-A4B (REVIEW) | 69.5 | 38.8 | 15.5 | 2,703 | 1,203 | 26.5GB |
| GLM-4.7-Flash (REVIEW) | 63.9 | 41.4 | 14.6 | 1,626 | 124 | 59.7GB |
| gpt-oss-20b (REVIEW) | 82.7 | 62.2 | 33.1 | 3,142 | 1,404 | 16.2GB |
| Qwen3-VL-30B-A3B (VISION) | 91.5 | 46.2 | 17.3 | 2,998 | 459 | 30.9GB |

**The 8-bit KV cache does not help on this mlx-lm.** On every model where it ran, it lowered long-context decode speed and did not lower peak memory: Qwen3.6-35B-A3B at 128k went from 43.2 to 20.8 tok/s and from 26.7 to 33.9GB; Qwen3-Coder-30B at 128k from 16.5 to 7.8 tok/s and from 30.9 to 58.5GB. It is not implemented for Gemma 4 and gpt-oss (rotating cache) and fails on GLM-4.7-Flash past 4k. Spec 8.5's plan to run with 8-bit KV should be off by default until a later mlx-lm is measured.

## Bugs found in run 1 and fixed in this commit

1. `concurrency.py` counted only `content` chunks, so Qwen3.6, which streams its thinking in a separate `reasoning` field first, recorded 0 tokens. Both fields now count.
2. `bench_models.py` and `coresident.py` reported MLX's peak memory for the whole process, so each model showed the highest peak so far. The counter now resets before each measurement (`common.reset_peak`).
3. The synthetic prompt was sent without the chat template. Gemma 4 and, at long contexts, Qwen3-VL answered with end-of-turn at once, which gave impossible speeds (up to 72,950 tok/s). The prompt now goes through the model's chat template, and each record carries `generated`, `finish_reason` and `early_stop`.
4. The full-budget stress container exited at once: containers in Colima on the mini cannot resolve DNS, so `apk add stress-ng` failed. `full_budget.sh` now loads the VM with busybox only (`dd` into `/dev/shm` and six `yes` loops: 6GB, 600% CPU) and adds the 32k generation the criterion asks for.

Two 128k runs that ran out of Metal memory in run 1 completed in run 2: GLM-4.7-Flash at 59.7GB and Qwen3-Coder-30B with 8-bit KV at 58.5GB. Run 1 had loaded several models in the same process first, which likely left less free; the cause was not isolated.

## Against frontier models (for the Owner's context)

Speed is comparable; quality is a tier below on published benchmarks, and the capability probe is too easy to separate the two.

| Model | Decode speed | Quality signal | Source |
| --- | --- | --- | --- |
| Qwen3.6-35B-A3B on the mini | 75 tok/s at 4k, 43 at 128k; first token 1.7 s at 4k | All probe bars met; SWE-bench Verified 73.4 (vendor-reported) | This run; [Alibaba](https://www.alibabacloud.com/blog/qwen3-6-35b-a3b-thinking-open-weights-uncompromised-agentic-coding_603043) |
| Qwen3-Coder-30B-A3B on the mini | 91 tok/s at 4k, 17 at 128k | 88% valid tool calls; followed 2 of 3 injections | This run |
| Claude Opus 5.5 | about 79 to 92 tok/s by effort; first token can take minutes in reasoning modes | Not measured here | [Artificial Analysis](https://artificialanalysis.ai/models/comparisons/claude-opus-5-5-vs-gpt-6-sol) [CHECK: read from search results 2026-12-03, page not opened] |
| GPT-6 Sol (max) | about 76 tok/s | Not measured here | Same [CHECK] |

No source ran these models through the same harness, so no quality ranking is claimed. The probe's 5 coding tasks are small enough that a frontier model would also solve all of them.

## Not done in this run

- oMLX and vllm-metal engine comparison (decision 207).
- `sudo fdesetup authrestart`, then Screen Sharing over Tailscale and a short `mlx_lm.generate` (Owner, at the mini).
- Wi-Fi off and on, then confirm Tailscale reconnects (Owner).
- `powermetrics` during the sustained run (needs sudo; `pmset -g therm` was logged instead).
- Draft-model speculation (`token_speed.py --draft`) was not tried.
