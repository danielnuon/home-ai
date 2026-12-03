"""25.4 'Swap stability': repeatedly load and unload two models with a short generation each.

Usage: python3 swap_stability.py <conversation-model> <specialist-model> [--cycles 50]
Afterwards run `last reboot | head` and check Console for GPU or kernel panics.
Pass: every cycle succeeds, no reboot, no panic report.
"""
import argparse
import time

from mlx_lm import load, stream_generate

from common import record, release_memory

ap = argparse.ArgumentParser()
ap.add_argument("model_a")
ap.add_argument("model_b")
ap.add_argument("--cycles", type=int, default=50)
args = ap.parse_args()

ok = 0
loads = []
for i in range(args.cycles):
    repo = args.model_a if i % 2 == 0 else args.model_b
    try:
        t0 = time.time()
        model, tokenizer = load(repo)
        loads.append(time.time() - t0)
        for _ in stream_generate(model, tokenizer, "Say hello in five words.", max_tokens=32):
            pass
        del model, tokenizer
        release_memory()
        ok += 1
        print(f"cycle {i + 1}/{args.cycles} ok ({repo}, load {loads[-1]:.1f}s)")
    except Exception as e:
        record("swap_stability", {"cycle": i + 1, "model": repo, "error": repr(e)})
        break

record("swap_stability", {
    "cycles_requested": args.cycles, "cycles_ok": ok,
    "load_s_min": round(min(loads), 1) if loads else None,
    "load_s_max": round(max(loads), 1) if loads else None,
    "pass_so_far": ok == args.cycles,
    "next": "check `last reboot` and Console > Crash Reports before marking pass",
})
