---
id: ms1b-decode-usage
kind: feature
risk: R1
priority: 0
steps: 30
minutes: 20
data_class: public
replaces: [ms1-decode-usage]
allowed_paths:
  - scripts/local-coder/job_usage.py
  - tests/aiplatform/test_ju1_shim_totals.py
  - tests/aiplatform/test_ju2_attempt_usage.py
  - tests/aiplatform/test_ju9_usage_never_raises.py
  - tests/aiplatform/test_ms1_decode_usage.py
tests:
  - tests/aiplatform/test_ms1_decode_usage.py
checks:
  - python -m pytest -q -p no:cacheprovider tests/aiplatform/test_ms1_decode_usage.py tests/aiplatform/test_ju1_shim_totals.py tests/aiplatform/test_ju2_attempt_usage.py tests/aiplatform/test_ju9_usage_never_raises.py
  - ruff check scripts/local-coder/job_usage.py tests/aiplatform/test_ms1_decode_usage.py tests/aiplatform/test_ju1_shim_totals.py tests/aiplatform/test_ju2_attempt_usage.py tests/aiplatform/test_ju9_usage_never_raises.py
  - ruff format --check scripts/local-coder/job_usage.py tests/aiplatform/test_ms1_decode_usage.py
  - mypy --follow-imports=silent scripts/local-coder/job_usage.py
  - 'grep -q "def latest_speed" scripts/local-coder/job_usage.py'
  - 'grep -q "fh.read(4_000_001)" scripts/local-coder/job_usage.py'
---
# Per-attempt decode time and batch size (finished edit, apply as a patch)

## Why
ms1-decode-usage returned with the right new keys, but it rewrote job_usage.py and deleted
`latest_speed`, `_find_last_record` and `_compute_speed`, and weakened `usage_for_run` (whole-file
read, PermissionError no longer caught). This is the finished change: apply the diff below with
`git apply` (or by hand, exactly), run the checks and submit. Do NOT rewrite job_usage.py; only the
lines in the diff change. Replayed on main: 22 tests, ruff and mypy pass.

```diff
diff --git a/scripts/local-coder/job_usage.py b/scripts/local-coder/job_usage.py
index 863663a..cdc8b4b 100644
--- a/scripts/local-coder/job_usage.py
+++ b/scripts/local-coder/job_usage.py
@@ -19,8 +19,9 @@ def local_usage(lines: Iterable[str]) -> dict[str, int | None]:
 
     Returns:
         A dict with keys ``calls``, ``tokens_in``, ``cached_tokens``,
-        and ``tokens_out``.  When no valid line is found, ``calls`` is
-        ``0`` and the three token values are ``None``.
+        ``tokens_out``, ``prefill_ms``, ``decode_ms`` and ``max_streams``.
+        When no valid line is found, ``calls`` is ``0`` and the other six
+        values are ``None``.
 
     Raises:
         ValueError: When a line contains excessive digits that overflow
@@ -30,6 +31,9 @@ def local_usage(lines: Iterable[str]) -> dict[str, int | None]:
     tokens_in: int | None = None
     cached_tokens: int | None = None
     tokens_out: int | None = None
+    prefill_ms: int | None = None
+    decode_ms: int | None = None
+    max_streams: int | None = None
 
     for line in lines:
         record = parse_shim_line(line)
@@ -40,6 +44,10 @@ def local_usage(lines: Iterable[str]) -> dict[str, int | None]:
         cached = record["cached"]
         think = record["think"]
         answer = record["answer"]
+        pre, dec, streams = record["prefill_ms"], record["decode_ms"], record["streams"]
+        prefill_ms = pre if prefill_ms is None else prefill_ms + pre
+        decode_ms = dec if decode_ms is None else decode_ms + dec
+        max_streams = streams if max_streams is None else max(max_streams, streams)
         if tokens_in is None:
             tokens_in = prompt
             cached_tokens = cached
@@ -55,6 +63,9 @@ def local_usage(lines: Iterable[str]) -> dict[str, int | None]:
             "tokens_in": None,
             "cached_tokens": None,
             "tokens_out": None,
+            "prefill_ms": None,
+            "decode_ms": None,
+            "max_streams": None,
         }
 
     return {
@@ -62,6 +73,9 @@ def local_usage(lines: Iterable[str]) -> dict[str, int | None]:
         "tokens_in": tokens_in,
         "cached_tokens": cached_tokens,
         "tokens_out": tokens_out,
+        "prefill_ms": prefill_ms,
+        "decode_ms": decode_ms,
+        "max_streams": max_streams,
     }
 
 
diff --git a/tests/aiplatform/test_ju1_shim_totals.py b/tests/aiplatform/test_ju1_shim_totals.py
index 5e65319..3b49a2e 100644
--- a/tests/aiplatform/test_ju1_shim_totals.py
+++ b/tests/aiplatform/test_ju1_shim_totals.py
@@ -11,12 +11,22 @@ import importlib
 job_usage = importlib.import_module("job_usage")
 
 
-def _shim_line(run: str, prompt: int, cached: int, think: int, answer: int) -> str:
+def _shim_line(  # noqa: PLR0913
+    run: str,
+    prompt: int,
+    cached: int,
+    think: int,
+    answer: int,
+    *,
+    prefill_ms: int = 10,
+    decode_ms: int = 20,
+    streams: int = 1,
+) -> str:
     """Build a synthetic shim call line."""
     return (
         f"shim: call {run} prompt {prompt} cached {cached} "
-        f"prefill 100 in 10 ms, think {think} answer {answer} "
-        f"in 20 ms, streams 1, stop eos"
+        f"prefill 100 in {prefill_ms} ms, think {think} answer {answer} "
+        f"in {decode_ms} ms, streams {streams}, stop eos"
     )
 
 
@@ -29,6 +39,9 @@ def test_one_formatted_line():
         "tokens_in": 100,
         "cached_tokens": 20,
         "tokens_out": 70,
+        "prefill_ms": 10,
+        "decode_ms": 20,
+        "max_streams": 1,
     }
 
 
@@ -44,6 +57,9 @@ def test_two_calls_including_cached_and_reasoning():
         "tokens_in": 300,
         "cached_tokens": 70,
         "tokens_out": 210,
+        "prefill_ms": 20,
+        "decode_ms": 40,
+        "max_streams": 1,
     }
 
 
@@ -56,6 +72,9 @@ def test_no_matching_lines():
         "tokens_in": None,
         "cached_tokens": None,
         "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
     }
 
 
@@ -68,6 +87,9 @@ def test_malformed_input():
         "tokens_in": None,
         "cached_tokens": None,
         "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
     }
 
 
@@ -90,6 +112,9 @@ def test_zero_token_records():
         "tokens_in": 0,
         "cached_tokens": 0,
         "tokens_out": 0,
+        "prefill_ms": 10,
+        "decode_ms": 20,
+        "max_streams": 1,
     }
 
 
@@ -106,6 +131,9 @@ def test_generator_input():
         "tokens_in": 40,
         "cached_tokens": 30,
         "tokens_out": 115,
+        "prefill_ms": 20,
+        "decode_ms": 40,
+        "max_streams": 1,
     }
 
 
@@ -113,7 +141,15 @@ def test_no_private_marker_in_output():
     """Output dict must not contain private markers or extra keys."""
     lines = [_shim_line("r1", 100, 20, 30, 40)]
     result = job_usage.local_usage(lines)
-    allowed_keys = {"calls", "tokens_in", "cached_tokens", "tokens_out"}
+    allowed_keys = {
+        "calls",
+        "tokens_in",
+        "cached_tokens",
+        "tokens_out",
+        "prefill_ms",
+        "decode_ms",
+        "max_streams",
+    }
     assert set(result.keys()) == allowed_keys
     for key in result:
         assert not key.startswith("_"), f"Private key found: {key}"
diff --git a/tests/aiplatform/test_ju2_attempt_usage.py b/tests/aiplatform/test_ju2_attempt_usage.py
index 6de613b..25a7725 100644
--- a/tests/aiplatform/test_ju2_attempt_usage.py
+++ b/tests/aiplatform/test_ju2_attempt_usage.py
@@ -28,6 +28,9 @@ def test_single_call_log_with_noisy_bytes(tmp_path: Path) -> None:
         "tokens_in": 100,
         "cached_tokens": 50,
         "tokens_out": 500,
+        "prefill_ms": 5,
+        "decode_ms": 10,
+        "max_streams": 1,
     }
 
 
@@ -40,6 +43,9 @@ def test_missing_log(tmp_path: Path) -> None:
         "tokens_in": None,
         "cached_tokens": None,
         "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
     }
 
 
@@ -51,6 +57,9 @@ def test_directory_path(tmp_path: Path) -> None:
         "tokens_in": None,
         "cached_tokens": None,
         "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
     }
 
 
@@ -70,6 +79,9 @@ def test_boundary_exactly_4_million_bytes(tmp_path: Path) -> None:
         "tokens_in": 10,
         "cached_tokens": 5,
         "tokens_out": 5,
+        "prefill_ms": 1,
+        "decode_ms": 1,
+        "max_streams": 1,
     }
 
 
@@ -89,6 +101,9 @@ def test_boundary_limit_plus_one(tmp_path: Path) -> None:
         "tokens_in": None,
         "cached_tokens": None,
         "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
     }
 
 
diff --git a/tests/aiplatform/test_ju9_usage_never_raises.py b/tests/aiplatform/test_ju9_usage_never_raises.py
index 7342d67..db183a7 100644
--- a/tests/aiplatform/test_ju9_usage_never_raises.py
+++ b/tests/aiplatform/test_ju9_usage_never_raises.py
@@ -34,6 +34,9 @@ def test_oversized_prompt_returns_empty_result(tmp_path: Path) -> None:
         "tokens_in": None,
         "cached_tokens": None,
         "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
     }
 
 
@@ -59,4 +62,7 @@ def test_missing_path_returns_empty_result(tmp_path: Path) -> None:
         "tokens_in": None,
         "cached_tokens": None,
         "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
     }
diff --git a/tests/aiplatform/test_ms1_decode_usage.py b/tests/aiplatform/test_ms1_decode_usage.py
new file mode 100644
index 0000000..7f3bb13
--- /dev/null
+++ b/tests/aiplatform/test_ms1_decode_usage.py
@@ -0,0 +1,90 @@
+"""Tests for decode_ms, prefill_ms, and max_streams in local_usage."""
+
+import sys
+from pathlib import Path
+
+import pytest
+
+sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
+import importlib
+
+job_usage = importlib.import_module("job_usage")
+
+
+def _shim_line(  # noqa: PLR0913
+    run: str,
+    prompt: int,
+    cached: int,
+    think: int,
+    answer: int,
+    *,
+    prefill_ms: int = 10,
+    decode_ms: int = 20,
+    streams: int = 1,
+) -> str:
+    """Build a synthetic shim call line."""
+    return (
+        f"shim: call {run} prompt {prompt} cached {cached} "
+        f"prefill 100 in {prefill_ms} ms, think {think} answer {answer} "
+        f"in {decode_ms} ms, streams {streams}, stop eos"
+    )
+
+
+def test_two_calls_decode_and_prefill_summed():
+    """Two calls: decode_ms 400+600=1000, prefill_ms 50+70=120, max_streams max(2,4)=4."""
+    lines = [
+        _shim_line("r1", 100, 20, 30, 40, prefill_ms=50, decode_ms=400, streams=2),
+        _shim_line("r2", 200, 50, 60, 80, prefill_ms=70, decode_ms=600, streams=4),
+    ]
+    result = job_usage.local_usage(lines)
+    assert result["decode_ms"] == 1000
+    assert result["prefill_ms"] == 120
+    assert result["max_streams"] == 4
+
+
+def test_one_call_max_streams():
+    """One call with streams 1 -> max_streams 1."""
+    lines = [_shim_line("r1", 100, 20, 30, 40, streams=1)]
+    result = job_usage.local_usage(lines)
+    assert result["max_streams"] == 1
+
+
+def test_unrelated_lines_all_none():
+    """Unrelated lines only -> all three None."""
+    lines = ["some random text", "another unrelated line"]
+    result = job_usage.local_usage(lines)
+    assert result["prefill_ms"] is None
+    assert result["decode_ms"] is None
+    assert result["max_streams"] is None
+
+
+def test_oversized_decode_ms_raises_valueerror():
+    """A line with 5000 digits in decode_ms raises ValueError from local_usage."""
+    huge = "9" * 5000
+    line = (
+        f"shim: call r1 prompt 100 cached 50 prefill 10 in 5 ms, "
+        f"think 200 answer 300 in {huge} ms, streams 1, stop eos"
+    )
+    with pytest.raises(ValueError):
+        job_usage.local_usage([line])
+
+
+def test_oversized_decode_ms_usage_for_run_returns_all_none(tmp_path: Path) -> None:
+    """usage_for_run on a file with that line returns the all-None result without raising."""
+    log = tmp_path / "log.txt"
+    huge = "9" * 5000
+    line = (
+        f"shim: call r1 prompt 100 cached 50 prefill 10 in 5 ms, "
+        f"think 200 answer 300 in {huge} ms, streams 1, stop eos\n"
+    )
+    log.write_text(line)
+    result = job_usage.usage_for_run(log)
+    assert result == {
+        "calls": 0,
+        "tokens_in": None,
+        "cached_tokens": None,
+        "tokens_out": None,
+        "prefill_ms": None,
+        "decode_ms": None,
+        "max_streams": None,
+    }
```
