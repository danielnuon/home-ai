---
id: mi4-engine-docstrings
kind: fix
risk: R1
priority: 62
steps: 25
minutes: 20
data_class: public
depends_on: [mi1-image-invocation]
allowed_paths:
  - src/aiplatform/inference/mflux_engine.py
checks:
  - pydoclint src/aiplatform/inference/mflux_engine.py
  - python -m pytest -q tests/aiplatform/test_mi1_image_invocation.py
  - ruff check src/aiplatform/inference/mflux_engine.py
  - ruff format --check src/aiplatform/inference/mflux_engine.py
---
# Image engine: docstrings that pass the lint

## Why
The code is right, but `pydoclint` refuses three docstring sections in src/aiplatform/inference/mflux_engine.py, so CI would fail.

## Do
1. Make the docstring of the class `MfluxEngine` this one line: `"""Wraps an injected render callable to produce images from requests."""`. Its Args and Raises sections go.
2. In the docstring of `generate`, delete the line that starts with `RuntimeError:` and add, after "forwards it once to the injected render function.", the line `An exception from the render function is passed on unchanged.`

## Read only these
- `cat src/aiplatform/inference/mflux_engine.py`

## Boundaries
Change only docstrings, in place; no code. Never rewrite a file you have only partly read. Only the listed path. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages.

## Done when
All checks pass.
