---
id: md5-live-media
kind: feature
risk: R2
priority: 40
steps: 60
minutes: 45
data_class: public
depends_on: [md4-picture-client]
allowed_paths:
  - src/control_center/backends/media.py
  - tests/control_center/test_md5_live_media.py
checks:
  - python -m pytest -q tests/control_center/test_md5_live_media.py tests/control_center/test_media_finder_routes.py
  - ruff check src/control_center/backends/media.py tests/control_center/test_md5_live_media.py
  - ruff format --check src/control_center/backends/media.py tests/control_center/test_md5_live_media.py
  - mypy --follow-imports=silent src/control_center/backends/media.py
  - pydoclint src/control_center/backends/media.py
---
# Brain: the Media page on the model worker

## Goal
Create src/control_center/backends/media.py with `class LiveMedia`, which follows the `Media` protocol (src/control_center/backends/protocols.py) over an `ImageClient`. Don't wire it: that comes in the review.

`__init__(self, client: ImageClient, now: Callable[[], datetime] = lambda: datetime.now(UTC))`.

- `page()`: `client.library()` turned into `MediaPage`. When the client raises `ImagesUnavailable`, or the answer can't be read (KeyError, TypeError, ValueError, OverflowError, OSError while turning it into the page), return a page with `available=False`, `problem="The picture service isn't answering."`, empty lists, zeros, `max_waiting=MAX_QUEUED`, `waiting_for=""` and None for `seconds_left` and `free_gb`.
- Otherwise `available=True`, `problem=""`, `max_waiting=MAX_QUEUED` (from `aiplatform.inference.image_jobs`), `waiting_for=""`. The four lists, `total` and `this_week` come from the answer. `used_gb` is `used_bytes / 1e9` rounded to 1 digit, `free_gb` the same, or None.
- A row becomes a `Picture`: the three times and `deleted` become ISO text in UTC (`datetime.fromtimestamp(value, UTC).isoformat()`), None stays None; `asked_by` is `requested_by`; `seconds` is `finished - started` rounded to 1 digit for a done row with both, else None; `error` is "The picture couldn't be made." for a failed row, else "" (the worker's own words can hold a path).
- `seconds_left`: the median `seconds` of the first five `pictures` that have one, times the length of `queue`, less what the running one has already used (never less than 0 for that one); None when the queue is empty or no picture has a time.
- `make(request)`: `client.submit({"prompt": request.prompt, "width": w, "height": h, "workspace": "owner", "data_class": "internal"})` with the size from `SHAPES[request.shape]`.
- `cancel`, `delete`, `restore`: `client.change(...)`. False raises `ConflictError` with, in that order, "Only a waiting picture can be cancelled.", "Only a finished picture can be deleted." and "That picture isn't deleted."
- `file`: `client.picture(id)`.
- Errors: `ImagesUnavailable` becomes `ConflictError("The picture service isn't answering.")`. `ImagesRefused` becomes `NotFoundError("That picture isn't here any more.")` for cancel, delete, restore and file; for `make` it is `ConflictError("The picture service refused that. Check the words, or wait if many are queued.")`. Raise with `from None`.

## Tests
Create tests/control_center/test_md5_live_media.py with a fake client (plain class; `cast` it to ImageClient) that returns a made-up library and records calls.
- The page from one row of each kind: every field of the done picture, the ISO times, `seconds`, the plain error text for the failed one, and gigabytes.
- `seconds_left` for two queued ones with pictures of 10, 20 and 90 seconds is 40.0; with one running for 5 seconds of a 20-second median and nothing else it is 15.0; running longer than the median gives 0.0; no pictures gives None.
- An unavailable client, a library without "queue", and one with a text as `created` each give the unavailable page.
- `make` sends the exact dict for "wide"; each change sends its name and id; False and both errors become the errors above, and no message holds the prompt.

## Read only these
- `cat src/control_center/contract/media.py`
- `cat src/aiplatform/inference/image_client.py`
- `grep -n "^class " -A8 src/control_center/backends/errors.py`

## Boundaries
Change existing files in place with small replacements; never rewrite one you have only partly read. Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
