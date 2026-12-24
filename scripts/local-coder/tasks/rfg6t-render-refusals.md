---
id: rfg6t-render-refusals
kind: fix
risk: R1
priority: 62
steps: 60
minutes: 40
data_class: public
depends_on: [rfg5-render-process]
allowed_paths:
  - tests/aiplatform/test_rfg1_mflux_render.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfg1_mflux_render.py
  - ruff check tests/aiplatform/test_rfg1_mflux_render.py
  - ruff format --check tests/aiplatform/test_rfg1_mflux_render.py
---
# Images: make the empty render tests check something

## Why
Five tests in tests/aiplatform/test_rfg1_mflux_render.py pass whatever the code does. The code is right; change only these tests.

## Do
1. `test_relative_binary_refused` passes an absolute binary. Use `Path("mflux-generate")` as the binary, with `monkeypatch.chdir(tmp_path)` so that it exists, and `match="not absolute"`.
2. `test_relative_model_dir_refused`: use the script of `_make_fake_mflux(tmp_path)` and `Path("models")` as the model folder, with `monkeypatch.chdir(tmp_path)` and `match="not absolute"`.
3. `test_prompt_file_permissions` ends in `pass`. In the script that `_make_fake_mflux` writes, also write `oct(os.stat(prompt_file).st_mode & 0o777)` to `mode.txt` in `tmp_path`, and assert it is "0o600".
4. `test_environment_has_offline_vars`: call `monkeypatch.setenv("SECRET_TOKEN", "x")` before the render.
5. `test_no_temp_folder_left_after_success` and `..._after_failure` look in the wrong folder. Create `tmp_path / "scratch"`, call `monkeypatch.setattr(tempfile, "tempdir", str(scratch))` before the render, and assert `list(scratch.iterdir()) == []` after it. Also assert that the `--prompt-file` value in `argv.json` starts with `str(scratch)`.

## Read only these
- `sed -n 1,120p tests/aiplatform/test_rfg1_mflux_render.py`
- `sed -n '/def test_environment_has/,/def test_seed_used/p;/def test_relative_binary/,/def test_missing_model/p;/def test_no_temp_folder_left_after_success/,/def test_binary_not_file/p' tests/aiplatform/test_rfg1_mflux_render.py`


## Boundaries
Edit in place; never rewrite a file you have only partly read. Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
