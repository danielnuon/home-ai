---
id: vl15-readable-export
kind: fix
risk: R1
priority: 40
steps: 40
minutes: 25
data_class: public
depends_on: []
gates: [done:vl14-close-before-publish]
allowed_paths:
  - src/control_center/build_export.py
  - tests/control_center/test_build_export_writer.py
checks:
  - python -m pytest -q tests/control_center/test_build_export_writer.py
  - mypy src/control_center/build_export.py
  - pydoclint src/control_center/build_export.py
  - ruff check src/control_center/build_export.py tests/control_center/test_build_export_writer.py
  - ruff format --check src/control_center/build_export.py tests/control_center/test_build_export_writer.py
---
# Let the release check read Brain's page states

## Finding from review
`publish_build` creates its file with `tempfile`, so the file is readable only by the user that wrote
it. Brain runs as its own service user and the release check (`scripts/local-coder/validator.py`) runs
as the Owner, so the check could never read it and would report every page as missing. The file holds
only page paths, their states and the release's commit id, so other users on the Mac may read it.

## Read only these
- `src/control_center/build_export.py`
- `sed -n 1,45p tests/control_center/test_build_export_writer.py`

## Do
1. build_export.py: after `staged.close()` and before the replace, set the temporary file's mode to
   exactly `0o644` with `Path(staged.name).chmod(0o644)`. Add a comment that says why.
2. New tests in test_build_export_writer.py:
   - after a successful publish, `stat.S_IMODE(export.stat().st_mode) == 0o644`;
   - the same holds when the process umask is `0o077` (set it with `os.umask` and restore it in
     `finally`);
   - when `Path.chmod` raises `OSError("chmod failed")`, that error comes out, the previous file's
     bytes are unchanged and no `*.tmp` file is left.

## Boundaries
Change nothing else in either file.

## Done when
Every check above passes in /work. Then submit.
