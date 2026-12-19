---
id: bm1-media-page
kind: feature
priority: 35
steps: 50
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/inference/media_page.py
  - tests/aiplatform/test_media_page.py
checks:
  - python -m pytest -q tests/aiplatform/test_media_page.py
  - ruff check src/aiplatform/inference/media_page.py tests/aiplatform/test_media_page.py
  - ruff format --check src/aiplatform/inference/media_page.py tests/aiplatform/test_media_page.py
---
# Brain Media page: list, preview, delete

## Goal
Write the stub for the Brain Media page in ``src/aiplatform/inference/media_page.py``.
The page provides ``list_images``, ``preview_image``, and ``delete_image`` functions
that operate on the media drive and vault notes, following existing Brain patterns.

## Read only these
- `sed -n '1,/^def /p' src/aiplatform/inference/media_page.py` (the stubs to fill).
- `sed -n '/^#### 8.3/,/^#### 8.4/p' docs/spec/build-spec-v2.md | head -c 3000` (Brain page patterns).

## Rules
- ``list_images(root: Path) -> list[dict]``: returns a list of image metadata dicts from
  the media drive folder at ``root``, each with ``id``, ``path``, ``width``, ``height``,
  ``created_at``.
- ``preview_image(path: Path) -> bytes``: reads and returns the PNG bytes at ``path``.
- ``delete_image(path: Path) -> None``: removes the PNG file at ``path``.
- All functions follow existing Brain patterns for file operations.
- ``list_images`` sorts results by ``created_at`` descending.

## Tests to write
Build ``tests/aiplatform/test_media_page.py`` with these concrete tests:
1. ``list_images`` on an empty folder returns ``[]``.
2. ``list_images`` on a folder with 2 PNG files returns 2 dicts with correct paths.
3. ``list_images`` results are sorted by ``created_at`` descending.
4. ``preview_image`` on a valid PNG file returns the file bytes.
5. ``preview_image`` on a non-existent path raises ``FileNotFoundError``.
6. ``delete_image`` on an existing file removes it from disk.
7. ``delete_image`` on a non-existent path raises ``FileNotFoundError``.
8. ``list_images`` with a folder containing non-PNG files: only PNGs are listed.
9. ``list_images`` with a folder containing 1 PNG: the dict has all 5 required keys.
10. Property test with Hypothesis: for any folder path, ``list_images`` returns a list
    of dicts where each dict has exactly the 5 required keys. ``max_examples`` at most 200.
