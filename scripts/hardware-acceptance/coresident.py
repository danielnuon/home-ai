"""25.4 'Co-residency' (decision 106): can two models stay loaded together inside the 42GB pool?

Loads both models at once, then runs each at the given contexts while the other stays loaded,
recording decode speed and peak memory. The planned pair is the CONVERSE model plus Qwen3.8-27B.

Usage: python3 coresident.py <conversation-model> <second-model> [--contexts 4096 16384 32768] [--kv-bits 8]
Pass: peak memory stays at or under 42GB at the planned context targets (spec 8.2, 8.3), and each
model still meets its family's decode gate. A failure is a result: the second model is then a
swapped specialist, as before decision 106.
"""
import argparse
import time

import mlx.core as mx
from mlx_lm import load, stream_generate

from common import generation_fields, record, reset_peak, synthetic_prompt

ap = argparse.ArgumentParser()
ap.add_argument("model_a")
ap.add_argument("model_b")
ap.add_argument("--contexts", type=int, nargs="+", default=[4096, 16384, 32768])
ap.add_argument("--gen", type=int, default=256)
ap.add_argument("--kv-bits", type=int, default=None)
ap.add_argument("--pool-gb", type=float, default=42.0)
args = ap.parse_args()
kv_kwargs = {"kv_bits": args.kv_bits} if args.kv_bits else {}

loaded = {}
for repo in (args.model_a, args.model_b):
    t0 = time.time()
    loaded[repo] = load(repo)
    print(f"loaded {repo} in {time.time() - t0:.1f}s")

resident_gb = mx.get_active_memory() / 1e9 if hasattr(mx, "get_active_memory") else None
record("coresident", {"models": [args.model_a, args.model_b], "resident_weights_gb": round(resident_gb, 2) if resident_gb else None})

for repo, (model, tokenizer) in loaded.items():
    for ctx in args.contexts:
        last = None
        reset_peak()
        try:
            for last in stream_generate(model, tokenizer, synthetic_prompt(tokenizer, ctx), max_tokens=args.gen, **kv_kwargs):
                pass
            record("coresident", {
                "model": repo, "other_loaded": [r for r in loaded if r != repo][0], "context": ctx,
                "kv_bits": args.kv_bits, "prompt_tps": round(last.prompt_tps, 1),
                "generation_tps": round(last.generation_tps, 1),
                "peak_memory_gb": round(last.peak_memory, 2),
                **generation_fields(last, args.gen),
                "fits_pool": last.peak_memory <= args.pool_gb,
            })
        except Exception as e:  # out-of-memory is a result, not a crash
            record("coresident", {"model": repo, "context": ctx, "kv_bits": args.kv_bits, "error": repr(e)})
