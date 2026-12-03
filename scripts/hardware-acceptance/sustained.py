"""25.4 'Sustained load': generate continuously and log tokens/s per minute.

Usage: python3 sustained.py <model> [--minutes 60]
In another terminal: sudo powermetrics --samplers thermal,gpu_power -i 60000 > results/powermetrics.txt
Pass: last-minute decode speed within 15% of the first minute; no persistent throttling.
"""
import argparse
import time

from mlx_lm import load, stream_generate

from common import record

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("--minutes", type=int, default=60)
args = ap.parse_args()

model, tokenizer = load(args.model)
end = time.time() + args.minutes * 60
per_minute = []
while time.time() < end:
    minute_end = time.time() + 60
    rates = []
    while time.time() < minute_end:
        last = None
        for last in stream_generate(model, tokenizer, "Write a long, detailed household maintenance plan.", max_tokens=512):
            pass
        rates.append(last.generation_tps)
    per_minute.append(round(sum(rates) / len(rates), 1))
    print(f"minute {len(per_minute)}: {per_minute[-1]} tok/s")

first, final = per_minute[0], per_minute[-1]
record("sustained", {
    "model": args.model, "minutes": len(per_minute), "tps_per_minute": per_minute,
    "drop_pct": round(100 * (first - final) / first, 1),
    "pass": final >= 0.85 * first,
})
