---
id: nw1-image-notes
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/inference/image_note.py
  - tests/aiplatform/test_image_note.py
checks:
  - python -m pytest -q tests/aiplatform/test_image_note.py
  - ruff check src/aiplatform/inference/image_note.py tests/aiplatform/test_image_note.py
  - ruff format --check src/aiplatform/inference/image_note.py tests/aiplatform/test_image_note.py
---
# Image note writer: vault note fields from spec v2 7.2

## Goal
Write the stub for the image note writer in ``src/aiplatform/inference/image_note.py``.
For each generated image, the note writer produces a vault note with fields from spec v2 7.2:
the image id, prompt, dimensions, steps, seed, workspace, data_class, output path, and
timestamp. The note is written to the aivault store.

## Read only these
- `sed -n '1,/^def /p' src/aiplatform/inference/image_note.py` (the stubs to fill).
- `sed -n '/^#### 7.2/,/^#### 7.3/p' docs/spec/build-spec-v2.md | head -c 3000` (vault note fields).

## Rules
- ``write_note(request: ImageRequest, out_path: Path, job_id: str, clock: Callable[[], float])``
  creates the vault note dict with all required fields.
- Fields: ``id``, ``prompt``, ``width``, ``height``, ``steps``, ``seed``, ``workspace``,
  ``data_class``, ``output_path``, ``created_at`` (float timestamp).
- The note dict is returned; the caller writes it to the vault.
- ``seed`` is ``None`` when not set in the request.
- ``output_path`` is the string representation of the path.

## Tests to write
Build ``tests/aiplatform/test_image_note.py`` with these concrete tests:
1. ``write_note`` with a full ``ImageRequest``: returns dict with all 10 fields.
2. ``write_note`` with ``seed=None``: the ``seed`` key is ``None`` in the result.
3. ``write_note`` with ``seed=42``: the ``seed`` key is ``42`` in the result.
4. ``write_note`` with ``data_class="public"``: the ``data_class`` key is ``"public"``.
5. ``write_note`` with ``data_class="internal"``: the ``data_class`` key is ``"internal"``.
6. ``write_note`` with ``steps=4``: the ``steps`` key is ``4``.
7. ``write_note`` with ``width=1024, height=768``: both dimensions are correct.
8. ``write_note`` with ``workspace="test-ws"``: the ``workspace`` key is ``"test-ws"``.
9. ``write_note`` with ``clock`` returning ``1000.0``: ``created_at`` is ``1000.0``.
10. Property test with Hypothesis: for any valid ``ImageRequest``, ``write_note`` returns
    a dict with exactly the 10 required keys. ``max_examples`` at most 200.
