---
id: rfg1-mflux-render
kind: feature
risk: R1
priority: 64
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/inference/mflux_render.py
  - tests/aiplatform/test_rfg1_mflux_render.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfg1_mflux_render.py
  - ruff check src/aiplatform/inference/mflux_render.py tests/aiplatform/test_rfg1_mflux_render.py
  - ruff format --check src/aiplatform/inference/mflux_render.py tests/aiplatform/test_rfg1_mflux_render.py
  - mypy --follow-imports=silent src/aiplatform/inference/mflux_render.py
  - pydoclint src/aiplatform/inference/mflux_render.py
---
# Images: run mflux as its own offline process

## Goal
Create src/aiplatform/inference/mflux_render.py. It gives `MfluxEngine` its `render` function: one `mflux-generate` process per image. It downloads nothing.
- `TIMEOUT_S = 900.0`, `MAX_PNG = 50_000_000`, `class RenderFailed(RuntimeError)`.
- `mflux_argv(binary: Path, model_dir: Path, request: ImageRequest, prompt_file: Path, out_path: Path, seed: int) -> list[str]` returns exactly `[binary, "--model", model_dir, "--base-model", "schnell", "--prompt-file", prompt_file, "--width", w, "--height", h, "--steps", n, "--seed", seed, "--output", out_path]`, all strings. The prompt goes through a file because arguments are visible to every user in `ps`. There is no quantize flag: the local folder already holds the 4-bit weights.
- `mflux_render(binary: Path, model_dir: Path, new_seed: Callable[[], int]) -> Callable[[ImageRequest, Path], None]`. The returned function:
  - raises `RenderFailed` when `binary` or `model_dir` is not absolute, `binary` is not a file or `model_dir` not a folder (so mflux can never read the name as something to download), or `out_path` exists (mflux would pick another name);
  - writes the prompt to a file with mode 0o600 in a private temporary folder, and uses `request.seed` or `new_seed()`;
  - runs without a shell, in its own session, stdin DEVNULL, output to a temporary file, with an environment of only PATH and HOME plus `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and `HF_HUB_DISABLE_TELEMETRY=1`;
  - after TIMEOUT_S kills the process group and raises; a non-zero exit raises with the exit code only, because the output can repeat the prompt;
  - afterwards `out_path` must be a regular file that starts with the PNG signature and is at most MAX_PNG, else it is removed and `RenderFailed` raised. The prompt folder is always deleted.

## Tests
Create tests/aiplatform/test_rfg1_mflux_render.py:
Use a small fake `mflux-generate` script (a Python file with `sys.executable` in its first line) in `tmp_path`.
- The argv is exact, holds no prompt, and the script saw the prompt file's exact text.
- The environment has the offline variables and lacks a monkeypatched `SECRET_TOKEN`.
- A given seed is used; None uses `new_seed`.
- Exit 3 with the prompt on stderr: the message has 3 and not the prompt. A hang with a short timeout (monkeypatch) is killed. Text instead of a PNG is refused and removed.
- Relative paths, a missing model folder and an existing output are refused before anything runs.
- No temporary folder is left after success or failure.

## Read only these
- `sed -n '/^class ImageRequest/,/^def _int/p;/^class ImageEngine/,/^class MockImageEngine/p' src/aiplatform/inference/image_jobs.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
