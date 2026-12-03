"""25.4 'Token speed': prefill and decode with speculation off, prompt lookup, a draft model, and MTP.

Usage: python3 token_speed.py <model> [--contexts 4096 16384 32768] [--gen 256]
                              [--draft <small-model>] [--mtp <mtp-build>]
Run it for the CONVERSE and CODE candidates. The results seed the first plan's token settings (spec 8.8.4).

Modes, each on a fixed chat prompt and a fixed coding prompt at every context length:
- off:           stock mlx-lm stream_generate (what production uses), plus a plain greedy loop
                 that is the fair baseline for the lookup mode.
- prompt_lookup: greedy n-gram lookup written here (mlx-lm had none built in when checked): draft
                 tokens are copied from earlier in the prompt and output, the model verifies them in
                 one forward pass, and rejected ones are trimmed from the KV cache. Greedy decoding
                 makes the output identical to the baseline in exact arithmetic, so the share of
                 matching tokens is recorded as a correctness check.
- draft:         mlx-lm's own speculative decoding with a small draft model (--draft), only if given.
- mtp:           the MTP build (--mtp) is loaded and run like "off"; stock mlx-lm did not use MTP
                 heads when checked (spec 8.8.4), so a speedup needs the reference implementation
                 [CHECK at build]. The record says which code path ran.

Models whose cache cannot be trimmed (for example hybrid linear-attention layers) cannot run prompt
lookup or a draft model; that is recorded as a result, not a failure.
Recorded: prefill tokens/s, decode tokens/s, speedup against the baseline, acceptance rate and peak memory.
"""
import argparse
import glob
import os
import time

import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.models.cache import can_trim_prompt_cache, make_prompt_cache, trim_prompt_cache

from common import record, release_memory

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("--contexts", type=int, nargs="+", default=[4096, 16384, 32768])
ap.add_argument("--gen", type=int, default=256)
ap.add_argument("--ngram", type=int, default=3, help="n-gram length matched for prompt lookup")
ap.add_argument("--lookahead", type=int, default=8, help="draft tokens proposed per step")
ap.add_argument("--draft", default=None, help="small model for draft-model speculation")
ap.add_argument("--num-draft", type=int, default=3)
ap.add_argument("--mtp", default=None, help="MTP build of the same model, if one exists")
args = ap.parse_args()

HERE = os.path.dirname(os.path.abspath(__file__))
PREFILL_STEP = 2048


def chat_text():
    return ("The household assistant keeps calendars, bills, leases and maintenance schedules in order, "
            "and writes short, accurate summaries of what changed and what is due next. ")


def code_text():
    """The acceptance scripts themselves: real Python, with the repetition that coding turns have."""
    parts = []
    for path in sorted(glob.glob(os.path.join(HERE, "*.py"))):
        with open(path) as f:
            parts.append(f"# file: {os.path.basename(path)}\n{f.read()}\n")
    return "".join(parts)


TASKS = {
    "chat": (chat_text, "\n\nSummarize the notes above in detail, quoting the most important lines."),
    "code": (code_text, "\n\nRewrite the last function above with full type hints and a docstring, "
                        "and repeat the rest of that file unchanged."),
}


def build_prompt(tokenizer, task, n_tokens):
    body_fn, ask = TASKS[task]
    unit = body_fn()
    body = unit
    while len(tokenizer.encode(body)) < n_tokens:
        body += unit
    budget = n_tokens - len(tokenizer.encode(ask)) - 64  # room for the chat template
    body = tokenizer.decode(tokenizer.encode(body)[:budget])
    messages = [{"role": "user", "content": body + ask}]
    if getattr(tokenizer, "chat_template", None):
        return list(tokenizer.apply_chat_template(messages, add_generation_prompt=True))
    return tokenizer.encode(body + ask)


def eos_ids(tokenizer):
    ids = getattr(tokenizer, "eos_token_ids", None)
    if ids:
        return set(ids)
    return {tokenizer.eos_token_id} if tokenizer.eos_token_id is not None else set()


def prefill(model, prompt_ids):
    """Fill a fresh cache with all but the last prompt token, in chunks; returns (cache, seconds)."""
    cache = make_prompt_cache(model)
    t0 = time.perf_counter()
    for i in range(0, len(prompt_ids) - 1, PREFILL_STEP):
        chunk = mx.array(prompt_ids[i: min(i + PREFILL_STEP, len(prompt_ids) - 1)])[None]
        model(chunk, cache=cache)
        mx.eval([c.state for c in cache])
    return cache, time.perf_counter() - t0


def lookup(history, ngram, k):
    """Draft up to k tokens: find the latest earlier occurrence of the last ngram and copy what followed it."""
    if len(history) <= ngram:
        return []
    key = history[-ngram:]
    for start in range(len(history) - ngram - 1, -1, -1):
        if history[start: start + ngram] == key:
            follow = history[start + ngram: start + ngram + k]
            if follow:
                return follow
    return []


def greedy_loop(model, tokenizer, prompt_ids, max_tokens, use_lookup):
    """Greedy decode; with use_lookup, verify n-gram drafts in one pass. Returns tokens and stats."""
    cache, prefill_s = prefill(model, prompt_ids)
    stop = eos_ids(tokenizer)
    history = list(prompt_ids)
    tok = prompt_ids[-1]
    out, proposed, accepted = [], 0, 0
    t0 = time.perf_counter()
    while len(out) < max_tokens:
        draft = lookup(history, args.ngram, args.lookahead) if use_lookup else []
        draft = draft[: max(0, max_tokens - len(out) - 1)]
        logits = model(mx.array([tok] + draft)[None], cache=cache)
        preds = mx.argmax(logits[0], axis=-1).tolist()
        n_ok = 0
        while n_ok < len(draft) and draft[n_ok] == preds[n_ok]:
            n_ok += 1
        new = draft[:n_ok] + [preds[n_ok]]
        if len(draft) - n_ok:
            trim_prompt_cache(cache, len(draft) - n_ok)
        proposed += len(draft)
        accepted += n_ok
        for t in new:
            out.append(t)
            history.append(t)
            if t in stop:
                break
        if out[-1] in stop:
            break
        tok = out[-1]
    decode_s = time.perf_counter() - t0
    return out, {
        "prefill_tps": round((len(prompt_ids) - 1) / prefill_s, 1) if prefill_s else None,
        "decode_tps": round(len(out) / decode_s, 1) if decode_s else None,
        "generated": len(out),
        "acceptance_rate": round(accepted / proposed, 3) if proposed else None,
        "draft_tokens_proposed": proposed,
    }


def stock_run(model, tokenizer, prompt_ids, **kw):
    last, from_draft, n = None, 0, 0
    for last in stream_generate(model, tokenizer, prompt_ids, max_tokens=args.gen, **kw):
        n += 1
        from_draft += int(getattr(last, "from_draft", False))
    return {
        "prefill_tps": round(last.prompt_tps, 1), "decode_tps": round(last.generation_tps, 1),
        "generated": n, "peak_memory_gb": round(last.peak_memory, 2),
        "acceptance_rate": round(from_draft / n, 3) if kw.get("draft_model") is not None and n else None,
    }


def run_model(repo, mode_label, draft_model=None):
    model, tokenizer = load(repo)
    trimmable = can_trim_prompt_cache(make_prompt_cache(model))
    for task in TASKS:
        for ctx in args.contexts:
            base = {"model": repo, "task": task, "context": ctx}
            try:
                prompt_ids = build_prompt(tokenizer, task, ctx)
                stock = stock_run(model, tokenizer, prompt_ids)
                record("token_speed", {**base, "mode": mode_label, "path": "mlx_lm.stream_generate", **stock})
                if mode_label != "off":
                    continue
                if not trimmable:
                    record("token_speed", {**base, "mode": "prompt_lookup",
                                           "skipped": "cache not trimmable; speculation unsupported for this model"})
                    continue
                ref, ref_stats = greedy_loop(model, tokenizer, prompt_ids, args.gen, use_lookup=False)
                if hasattr(mx, "reset_peak_memory"):
                    mx.reset_peak_memory()
                pl, pl_stats = greedy_loop(model, tokenizer, prompt_ids, args.gen, use_lookup=True)
                same = sum(a == b for a, b in zip(ref, pl)) / max(1, min(len(ref), len(pl)))
                record("token_speed", {**base, "mode": "greedy_baseline", **ref_stats})
                record("token_speed", {
                    **base, "mode": "prompt_lookup", "ngram": args.ngram, "lookahead": args.lookahead, **pl_stats,
                    "speedup": round(pl_stats["decode_tps"] / ref_stats["decode_tps"], 2)
                    if pl_stats["decode_tps"] and ref_stats["decode_tps"] else None,
                    "tokens_matching_baseline": round(same, 3),
                    "peak_memory_gb": round(mx.get_peak_memory() / 1024 ** 3, 2) if hasattr(mx, "get_peak_memory") else None,
                })
                if draft_model is not None:
                    spec = stock_run(model, tokenizer, prompt_ids, draft_model=draft_model,
                                     num_draft_tokens=args.num_draft)
                    record("token_speed", {
                        **base, "mode": "draft", "draft": args.draft, "num_draft": args.num_draft, **spec,
                        "speedup": round(spec["decode_tps"] / stock["decode_tps"], 2) if stock["decode_tps"] else None,
                    })
            except Exception as e:  # out-of-memory or an unsupported path is a result, not a crash
                record("token_speed", {**base, "mode": mode_label, "error": repr(e)})
    del model, tokenizer
    release_memory()


draft = None
if args.draft:
    draft, _ = load(args.draft)
run_model(args.model, "off", draft_model=draft)
if draft is not None:
    del draft
    release_memory()
if args.mtp:
    run_model(args.mtp, "mtp")
