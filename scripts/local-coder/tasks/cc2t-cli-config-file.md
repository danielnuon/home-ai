---
id: cc2t-cli-config-file
kind: tests
risk: R0
priority: 15
steps: 45
minutes: 30
data_class: public
gates: [cli-config-merged]
allowed_paths:
  - tests/aiplatform/test_cli_image_config.py
checks:
  - python -m pytest -q tests/aiplatform/test_cli_image_config.py
  - ruff check tests/aiplatform/test_cli_image_config.py
  - ruff format --check tests/aiplatform/test_cli_image_config.py
---
# Test the image's CLI config writer

## Goal
Create tests/aiplatform/test_cli_image_config.py for scripts/local-coder/image/write_cli_config.py. Load the script with `importlib.util.spec_from_file_location("write_cli_config", <repo>/scripts/local-coder/image/write_cli_config.py)`. Write about 8 tests:

- `expected()` equals `aiplatform.isolation.cli_config.generate("mini-swe-agent", model_endpoint=mod.ENDPOINT, model=mod.MODEL, grants=())` byte for byte, and ends with exactly one newline.
- The parsed JSON has `mcp == {"tool-server": {"grants": []}}`, all three permissions false, and empty `plugins` and `skills`.
- `main([str(tmp_path / "c.json")])` writes the same text as `expected()`.
- `main([])` prints `expected()` to stdout (use capsys).
- `main(["--model", "other-model", str(out)])` writes text whose `model.name` is "other-model". That text differs from `expected()`, and `cli_config.check(text, mod.expected())` raises `ConfigMismatchError`.
- `MODEL` equals the `MODEL` string in scripts/local-coder/run.py. Read that file as text and find the line `MODEL = "..."`. Do not import run.py, because it needs mini-swe-agent.
- `IMAGE_PATH` appears in scripts/local-coder/image/Dockerfile as the target of a `COPY cli-config.json` line.

Use only tmp_path for files. No network or docker.

## Read only these
- `cat scripts/local-coder/image/write_cli_config.py`
- `sed -n 20,80p src/aiplatform/isolation/cli_config.py`
- `cat scripts/local-coder/image/Dockerfile`

## Boundaries
Only the listed path. No new packages, no network, no private data.

## Done when
Every check above passes in /work. Then submit.
