"""25.4 'Context memory' and 'Decode speed': peak memory and tokens/s per model per context.

Usage: python3 bench_models.py models.txt [--contexts 4096 16384 32768 65536 131072] [--gen 256] [--kv-bits 8]
Pass criteria are checked by hand against the family gates in spec 8.2. prompt_tps is the prefill
speed, which sets how long a long-context read takes (decision 87).
"""
import argparse
import time

from mlx_lm import load, stream_generate

from common import generation_fields, load_models_file, record, release_memory, reset_peak, synthetic_prompt

ap = argparse.ArgumentParser()
ap.add_argument("models_file")
ap.add_argument("--contexts", type=int, nargs="+", default=[4096, 16384, 32768, 65536, 131072])
ap.add_argument("--gen", type=int, default=256)
# Spec 8.5 plans an 8-bit KV cache; run once without and once with it to see the memory it saves.
ap.add_argument("--kv-bits", type=int, default=None)
args = ap.parse_args()
kv_kwargs = {"kv_bits": args.kv_bits} if args.kv_bits else {}

for repo in load_models_file(args.models_file):
    t0 = time.time()
    model, tokenizer = load(repo)
    load_s = time.time() - t0
    for ctx in args.contexts:
        last = None
        reset_peak()
        try:
            for last in stream_generate(model, tokenizer, synthetic_prompt(tokenizer, ctx), max_tokens=args.gen, **kv_kwargs):
                pass
            record("bench_models", {
                "model": repo, "context": ctx, "kv_bits": args.kv_bits, "load_s": round(load_s, 1),
                "prompt_tps": round(last.prompt_tps, 1),
                "generation_tps": round(last.generation_tps, 1),
                "peak_memory_gb": round(last.peak_memory, 2),
                **generation_fields(last, args.gen),
            })
        except Exception as e:  # out-of-memory or other MLX error is a result, not a crash
            record("bench_models", {"model": repo, "context": ctx, "kv_bits": args.kv_bits, "error": repr(e)})
    del model, tokenizer
    release_memory()
