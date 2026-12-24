---
id: rfg5-render-process
kind: fix
risk: R1
priority: 62
steps: 75
minutes: 40
data_class: public
depends_on: [rfg1-mflux-render]
allowed_paths:
  - src/aiplatform/inference/mflux_render.py
  - tests/aiplatform/test_rfg1_mflux_render.py
  - tests/aiplatform/test_rfg5_render_process.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfg5_render_process.py tests/aiplatform/test_rfg1_mflux_render.py
  - ruff check src/aiplatform/inference/mflux_render.py tests/aiplatform/test_rfg1_mflux_render.py tests/aiplatform/test_rfg5_render_process.py
  - ruff format --check src/aiplatform/inference/mflux_render.py tests/aiplatform/test_rfg1_mflux_render.py tests/aiplatform/test_rfg5_render_process.py
  - mypy --follow-imports=silent src/aiplatform/inference/mflux_render.py
  - pydoclint src/aiplatform/inference/mflux_render.py
---
# Images: fix how the mflux process is started

## Why
Every real render would fail. `_build_exec_argv` in src/aiplatform/inference/mflux_render.py returns `[str(binary), *argv]`, but `argv` already starts with the binary, so mflux gets its own path as an argument. The tests missed it because files in this sandbox's /tmp can't be executed, which takes the other branch. Also:
- stderr is a pipe nobody reads. mflux writes its progress there, so it stops once the pipe is full and is killed after 15 minutes.
- After a failure the half-written image stays, and the next try is refused because the output exists.
- A link at `out_path` counts as a regular file.

## Do in src/aiplatform/inference/mflux_render.py
1. Delete `_build_exec_argv` and `import sys`. In `render` pass `argv` straight to `_run_mflux`; rename that parameter and its docstring line from `exec_argv` to `argv`.
2. In `subprocess.Popen` use `stderr=subprocess.STDOUT`.
3. In `_validate_paths` use `os.path.lexists(out_path)` instead of `out_path.exists()`.
4. In `_validate_output` make the first check `if out_path.is_symlink() or not out_path.is_file():` followed only by its `raise`, and delete the three `out_path.unlink()` calls.
5. In `render`, move `import shutil` to the top of the file, write the prompt with `encoding="utf-8"`, set `done = False` before the `try`, set `done = True` right after `_run_mflux(...)`, and start the `finally:` block with:
```
            if not done:
                with contextlib.suppress(OSError):
                    out_path.unlink()
```

## Tests
In both test files add this fixture (import `subprocess`, `sys`, `Any`), because a script in /tmp can't be executed here:
```
@pytest.fixture(autouse=True)
def _start_with_python(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start the fake script through Python; the sandbox's /tmp is not executable."""
    real = subprocess.Popen

    def launch(argv: list[str], **options: Any) -> Any:
        return real([sys.executable, *argv], **options)

    monkeypatch.setattr(subprocess, "Popen", launch)
```
In tests/aiplatform/test_rfg1_mflux_render.py change nothing else, except that the three lines `mflux_argv = argv[1:] if argv[0] == sys.executable else argv` become `mflux_argv = argv`.
Create tests/aiplatform/test_rfg5_render_process.py. Each test writes a small fake script to `tmp_path` that finds the path after `--output` in `sys.argv`:
- `sys.argv[1:]` that the script saw starts with "--model" (let it write `json.dumps(sys.argv)` to a file).
- A script that writes 200,000 characters to stderr and then a PNG signature succeeds, with `TIMEOUT_S` patched to 10.
- A script that writes the output and exits 3, one that writes the output and sleeps for 100 s (`TIMEOUT_S` patched to 1), and one that writes text instead of a PNG each raise `RenderFailed` and leave no output.
- A script that makes the output a link to a real PNG file raises `RenderFailed`; the linked file is still there and the link is gone.
- A dangling link at `out_path` before the start raises `RenderFailed` and the script never ran.
- The prompt "caf\u00e9 \u732b" reaches the script exactly (it reads the prompt file as UTF-8).

## Read only these
- `cat src/aiplatform/inference/mflux_render.py`
- `sed -n 1,110p tests/aiplatform/test_rfg1_mflux_render.py`
- `grep -n "sys.executable" tests/aiplatform/test_rfg1_mflux_render.py`

## Boundaries
Edit in place; never rewrite a file you have only partly read. Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
