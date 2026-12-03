"""Shared helpers for the Phase 0a hardware acceptance scripts (spec 25.4).

Runs on the Mac mini only, with stock MLX and mlx-lm (pip install mlx mlx-lm).
Results are appended as JSON lines to results/<script>.jsonl.
"""
import datetime
import gc
import json
import os
import platform

import mlx.core as mx

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def device_info():
    # Newer MLX exposes mx.device_info(); older releases use mx.metal.device_info().
    if hasattr(mx, "device_info"):
        return mx.device_info()
    return mx.metal.device_info()


def clear_cache():
    if hasattr(mx, "clear_cache"):
        mx.clear_cache()
    else:
        mx.metal.clear_cache()


def release_memory():
    """Call after `del model, tokenizer` in the caller, so the weights are actually freed."""
    gc.collect()
    clear_cache()


def record(script, payload):
    os.makedirs(RESULTS_DIR, exist_ok=True)
    payload = {
        "time": datetime.datetime.now().isoformat(timespec="seconds"),
        "host": platform.node(),
        "macos": platform.mac_ver()[0],
        "mlx": getattr(mx, "__version__", "unknown"),
        **payload,
    }
    path = os.path.join(RESULTS_DIR, f"{script}.jsonl")
    with open(path, "a") as f:
        f.write(json.dumps(payload) + "\n")
    print(json.dumps(payload, indent=2))


def synthetic_prompt(tokenizer, n_tokens):
    """A prompt of exactly n_tokens tokens, ending in a question so the model generates."""
    filler = (
        "The household assistant keeps calendars, bills, leases and maintenance "
        "schedules in order, and writes short, accurate summaries. "
    )
    ids = []
    while len(ids) < n_tokens:
        ids += tokenizer.encode(filler)
    tail = tokenizer.encode("\nSummarize the text above in three sentences.")
    return ids[: max(0, n_tokens - len(tail))] + tail


def load_models_file(path):
    with open(path) as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]
