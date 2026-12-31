---
id: md2-picture-desk
kind: feature
risk: R2
priority: 40
steps: 60
minutes: 45
data_class: public
depends_on: [md1-picture-library]
allowed_paths:
  - src/aiplatform/inference/image_service.py
  - tests/aiplatform/test_md2_picture_desk.py
checks:
  - python -m pytest -q tests/aiplatform/test_md2_picture_desk.py tests/aiplatform/test_rfg3_worker_images.py
  - ruff check src/aiplatform/inference/image_service.py tests/aiplatform/test_md2_picture_desk.py
  - ruff format --check src/aiplatform/inference/image_service.py tests/aiplatform/test_md2_picture_desk.py
  - mypy --follow-imports=silent src/aiplatform/inference/image_service.py
  - pydoclint src/aiplatform/inference/image_service.py
---
# Pictures: the image desk serves and deletes files

## Goal
`ImageDesk` gets the calls the Media page needs. The file is always `<out_dir>/<id>.png`: never use the path stored in a row.

1. `__init__(self, db: Path, clock: Callable[[], float], out_dir: Path | None = None)`; keep `out_dir` as `self._out_dir`.
2. Module constants with a one-line docstring each: `MAX_PICTURE = 32 * 1024 * 1024`; `PNG = b"\x89PNG\r\n\x1a\n"`; `_JOB_ID = re.compile(r"img_[0-9a-f]{16}")` (no docstring needed).
3. `submit`: when `args` has no `seed`, pass `args | {"seed": secrets.randbelow(SEED_MAX + 1)}` to `parse_request`, so every picture can be made again. Never change the caller's dict. Import `SEED_MAX` from `image_jobs`.
4. New methods, each holding `self._lock` for its whole body:
   - `library(self) -> dict[str, Any]`: for each id in `self._queue.expired()` remove the file (`unlink(missing_ok=True)`), then call `self._queue.forget(id)`; when removing raises OSError, leave the row for the next time. Without an `out_dir`, skip the removal and forget nothing. Then return `self._queue.library()` plus `used_bytes` (the sizes of the regular files directly in `out_dir` whose name is an id plus `.png`; 0 without a folder) and `free_bytes` (`shutil.disk_usage(out_dir).free`; None without a folder or on OSError).
   - `picture(self, job_id: str) -> bytes`: the PNG of a done picture that isn't deleted. Every other case raises `ImageError("no such picture")` and nothing else: an id that doesn't fully match `_JOB_ID`, no `out_dir`, a row that is missing, not done or deleted, a missing file, a link, something that isn't a regular file, more than `MAX_PICTURE` bytes, or bytes that don't start with `PNG`. Look the row up with one SELECT on `self._conn`. Open with `os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)`, check `stat.S_ISREG(os.fstat(fd).st_mode)`, and read at most `MAX_PICTURE + 1` bytes.
   - `delete(self, job_id: str) -> dict[str, Any]` and `restore(self, job_id: str) -> dict[str, Any]`: `{"changed": <what the queue method returned>}`.

Error messages never hold a path, an id or a prompt.

## Tests
Create tests/aiplatform/test_md2_picture_desk.py with a desk on `tmp_path / "jobs.db"`, `out_dir = tmp_path / "pictures"` and a clock you can set. Finish jobs through `desk._queue.start` and `desk._queue.finish`, and write the PNG yourself (`PNG + b"made up"`).
- A submit without a seed stores one from 0 to `SEED_MAX` and leaves the given dict unchanged; a given seed 7 is kept, and so is seed 0.
- `picture` gives the exact bytes for a done picture.
- `picture` raises `ImageError` with the text "no such picture" for: a queued one, a deleted one, an unknown id, "../jobs", "img_0" , a valid id followed by a newline, a missing file, a symlink to a real PNG, a folder with that name, a file without the PNG start, and one byte over the limit (set `MAX_PICTURE` to a small number with monkeypatch).
- A stored `output_path` that points to another file is not used.
- After `restore` the picture is served again.
- 30 days after `delete`, `library()` removes the file and the row; one second earlier both are there; a file already gone doesn't stop the row from going.
- `used_bytes` counts only `<id>.png` files; without an `out_dir` it is 0, `free_bytes` is None and `picture` raises.

## Read only these
- `cat src/aiplatform/inference/image_service.py`
- `grep -n "    def library\|    def delete\|    def restore\|    def expired\|    def forget" -A22 src/aiplatform/inference/image_jobs.py`

## Boundaries
Change existing files in place with small replacements; never rewrite one you have only partly read. Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
