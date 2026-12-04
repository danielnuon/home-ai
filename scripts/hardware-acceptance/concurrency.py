"""25.4 'Concurrency': an interactive stream beside a batch stream, then 1, 2, 4 and 8 parallel streams.

Usage: python3 concurrency.py <model> [--streams 1 2 4 8] [--context 4096] [--gen 256] [--port 8090]
Run it once for the CONVERSE candidate and once for the CODE candidate.

How it measures: it starts the stock `mlx_lm.server` for the model and sends OpenAI-style streaming
requests from parallel client threads, timing each stream from the client side. If the server
handles requests one at a time, aggregate throughput will not rise with the stream count; that is
a valid result, and it tells the selector to use a batching server (spec 8.8.5) [CHECK which
mlx-lm server options enable batching on the version installed].

Pass (spec 25.4): interactive time to first token under 2 s at 4k context while a batch stream runs.
Recorded at each stream count: per-stream and aggregate decode tokens/s, time to first token, and
peak system memory in use (from vm_stat; approximate, because unified memory has no per-process GPU figure).
Tokens are counted as streamed content and reasoning chunks, which mlx_lm.server sends about one per token [CHECK].
"""
import argparse
import json
import subprocess
import sys
import threading
import time
import urllib.request

from transformers import AutoTokenizer  # installed with mlx-lm; loads the tokenizer only, not the weights

from common import record

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("--streams", type=int, nargs="+", default=[1, 2, 4, 8])
ap.add_argument("--context", type=int, default=4096)
ap.add_argument("--gen", type=int, default=256)
ap.add_argument("--batch-gen", type=int, default=1024, help="tokens for the background batch stream")
ap.add_argument("--port", type=int, default=8090)
args = ap.parse_args()
BASE = f"http://127.0.0.1:{args.port}"

tokenizer = AutoTokenizer.from_pretrained(args.model)


def prompt_text(n_tokens, variant):
    """Plain text of about n_tokens tokens; the variant number keeps prompts distinct so no cache is shared."""
    filler = (f"Note {variant}. The household assistant keeps calendars, bills, leases and maintenance "
              "schedules in order, and writes short, accurate summaries. ")
    text = ""
    while len(tokenizer.encode(text)) < n_tokens - 40:
        text += filler * 20
    ids = tokenizer.encode(text)[: n_tokens - 40]
    return tokenizer.decode(ids) + "\nSummarize the text above in detail."


def vm_used_gb():
    """Active + wired + compressed pages from vm_stat, in GB."""
    out = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
    page = 16384
    vals = {}
    for line in out.splitlines():
        if "page size of" in line:
            page = int(line.split("page size of")[1].split()[0])
        elif ":" in line:
            k, v = line.split(":", 1)
            try:
                vals[k.strip()] = int(v.strip().rstrip("."))
            except ValueError:
                pass
    pages = (vals.get("Pages active", 0) + vals.get("Pages wired down", 0)
             + vals.get("Pages occupied by compressor", 0))
    return pages * page / 1024 ** 3


class MemorySampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.peak = 0.0
        self.running = True

    def run(self):
        while self.running:
            self.peak = max(self.peak, vm_used_gb())
            time.sleep(0.5)


def stream_request(prompt, max_tokens, result):
    """One streaming chat request; fills result with ttft_s, tokens, decode_tps, total_s or error."""
    body = json.dumps({
        "model": args.model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": True,
    }).encode()
    req = urllib.request.Request(f"{BASE}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    first = None
    tokens = 0
    try:
        with urllib.request.urlopen(req, timeout=1800) as resp:
            for raw in resp:
                line = raw.decode().strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                delta = chunk.get("choices", [{}])[0].get("delta", {})
                # Thinking models (Qwen3.6) stream their reasoning in a separate field before any
                # content; both are decoded tokens, so both count (first run counted content only).
                piece = delta.get("content") or delta.get("reasoning") or delta.get("reasoning_content")
                if piece:
                    tokens += 1
                    if first is None:
                        first = time.time()
        end = time.time()
        result.update({
            "ttft_s": round(first - t0, 2) if first else None,
            "tokens": tokens,
            "decode_tps": round((tokens - 1) / (end - first), 1) if first and tokens > 1 and end > first else None,
            "total_s": round(end - t0, 1),
        })
    except Exception as e:  # a refused or failed stream is a result, not a crash
        result["error"] = repr(e)


def run_parallel(prompts, max_tokens):
    results = [{} for _ in prompts]
    threads = [threading.Thread(target=stream_request, args=(p, max_tokens, r)) for p, r in zip(prompts, results)]
    t0 = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results, time.time() - t0


def wait_for_server(proc, timeout_s=900):
    end = time.time() + timeout_s
    while time.time() < end:
        if proc.poll() is not None:
            sys.exit(f"mlx_lm.server exited with code {proc.returncode}")
        try:
            urllib.request.urlopen(f"{BASE}/v1/models", timeout=5)
            return
        except Exception:
            time.sleep(3)
    sys.exit("mlx_lm.server did not answer in time")


server = subprocess.Popen([sys.executable, "-m", "mlx_lm.server", "--model", args.model,
                           "--host", "127.0.0.1", "--port", str(args.port)])
try:
    wait_for_server(server)
    # Warm-up so the first measured request does not include one-time compilation.
    run_parallel([prompt_text(256, 0)], 16)

    # Part 1: one batch stream running, then an interactive request arrives.
    sampler = MemorySampler()
    sampler.start()
    batch_result, inter_result = {}, {}
    bt = threading.Thread(target=stream_request, args=(prompt_text(args.context, 1), args.batch_gen, batch_result))
    bt.start()
    time.sleep(5)  # let the batch stream reach steady decode
    stream_request(prompt_text(args.context, 2), args.gen, inter_result)
    bt.join()
    sampler.running = False
    ttft = inter_result.get("ttft_s")
    record("concurrency", {
        "model": args.model, "part": "interactive_beside_batch", "context": args.context,
        "interactive": inter_result, "batch": batch_result,
        "peak_system_memory_gb": round(sampler.peak, 1),
        "pass": ttft is not None and ttft < 2.0,
        "criterion": "interactive time to first token under 2 s at 4k context",
    })

    # Part 2: N parallel streams of the same size.
    for n in args.streams:
        sampler = MemorySampler()
        sampler.start()
        prompts = [prompt_text(args.context, 100 * n + i) for i in range(n)]
        results, wall = run_parallel(prompts, args.gen)
        sampler.running = False
        ok = [r for r in results if "error" not in r]
        total_tokens = sum(r["tokens"] for r in ok)
        rates = [r["decode_tps"] for r in ok if r.get("decode_tps")]
        record("concurrency", {
            "model": args.model, "part": "parallel_streams", "streams": n, "context": args.context,
            "streams_ok": len(ok),
            "per_stream_decode_tps_min": min(rates) if rates else None,
            "per_stream_decode_tps_mean": round(sum(rates) / len(rates), 1) if rates else None,
            "aggregate_tps": round(total_tokens / wall, 1) if wall > 0 else None,
            "ttft_s_max": max((r["ttft_s"] for r in ok if r.get("ttft_s") is not None), default=None),
            "peak_system_memory_gb": round(sampler.peak, 1),
            "errors": [r["error"] for r in results if "error" in r],
        })
finally:
    server.terminate()
    try:
        server.wait(timeout=30)
    except subprocess.TimeoutExpired:
        server.kill()
