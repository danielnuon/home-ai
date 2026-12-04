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

# HW_RESULTS_DIR lets a wrapper such as full_budget.sh keep its records apart from the main run.
RESULTS_DIR = os.environ.get("HW_RESULTS_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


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
    """A prompt of about n_tokens tokens, ending in a question so the model generates.

    The text is wrapped in the model's chat template when it has one. Without it, some models
    (Gemma 4, Qwen3-VL at long contexts) emit end-of-turn at once and report a meaningless
    tokens/s figure for a one-token reply (found in the first run, 2026-12-03).
    """
    filler = (
        "The household assistant keeps calendars, bills, leases and maintenance "
        "schedules in order, and writes short, accurate summaries. "
    )
    question = "\nSummarize the text above in three sentences."
    template = getattr(tokenizer, "chat_template", None)
    overhead = 0
    if template:
        overhead = len(tokenizer.apply_chat_template(
            [{"role": "user", "content": question}], add_generation_prompt=True)) - len(tokenizer.encode(question))
    def build(n_body):
        ids = []
        while len(ids) < n_body:
            ids += tokenizer.encode(filler)
        text = tokenizer.decode(ids[:n_body]) + question
        if template:
            return tokenizer.apply_chat_template([{"role": "user", "content": text}], add_generation_prompt=True)
        return tokenizer.encode(text)

    n_body = max(0, n_tokens - overhead - len(tokenizer.encode(question)))
    prompt = build(n_body)
    # Decoding and re-encoding merges some tokens, so top up once to land near n_tokens.
    prompt = build(n_body + max(0, n_tokens - len(prompt)))
    return prompt[-n_tokens:] if not template and len(prompt) > n_tokens else prompt


def reset_peak():
    """Reset MLX's peak-memory counter, so each measurement reports its own peak, not the run's."""
    if hasattr(mx, "reset_peak_memory"):
        mx.reset_peak_memory()
    else:
        mx.metal.reset_peak_memory()


def generation_fields(last, requested):
    """Common fields for a finished stream_generate call; flags replies too short to time."""
    n = getattr(last, "generation_tokens", None)
    return {
        "generated": n,
        "finish_reason": getattr(last, "finish_reason", None),
        "early_stop": n is not None and n < min(16, requested),
    }


def load_models_file(path):
    with open(path) as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]
