---
id: md3-picture-routes
kind: feature
risk: R2
priority: 40
steps: 60
minutes: 45
data_class: public
depends_on: [md2-picture-desk]
allowed_paths:
  - src/aiplatform/inference/service.py
  - tests/aiplatform/test_md3_picture_routes.py
checks:
  - python -m pytest -q tests/aiplatform/test_md3_picture_routes.py tests/aiplatform/test_rfg3_worker_images.py
  - ruff check src/aiplatform/inference/service.py tests/aiplatform/test_md3_picture_routes.py
  - ruff format --check src/aiplatform/inference/service.py tests/aiplatform/test_md3_picture_routes.py
  - mypy --follow-imports=silent src/aiplatform/inference/service.py
  - pydoclint src/aiplatform/inference/service.py
---
# Pictures: worker routes for the Media page

## Goal
The model worker serves the image desk's new calls, with the same token check as its other routes.

In src/aiplatform/inference/service.py:
1. `do_GET`: move the `/v1/images` branch into `_images_get(self, service: WorkerService) -> None` and call it when `self.path == "/v1/images"` or the path starts with `"/v1/images/"`. In it: 404 `{"error": "not_found"}` when `service.images is None`; `/v1/images` answers `listing()`; `/v1/images/library` answers `library()`; a path that starts with `/v1/images/file/` answers the bytes of `picture(<the rest of the path>)`; anything else is 404. An `ImageError` from `listing` or `library` is 400 as today; from `picture` it is 404 `{"error": "not_found"}`.
2. The picture is sent with status 200 and the headers `Content-Type: image/png`, `Content-Length`, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
3. `_handle_images_cancel` becomes `_handle_images_change(self, service: WorkerService, change: str) -> None`, which serves `/v1/images/cancel`, `/v1/images/delete` and `/v1/images/restore`: it reads the body as today, takes the id and calls the desk method of that name. Choose the method with a dict of the three names, never with `getattr`. A body that isn't an object is 400, as today.
4. `main`: add `--images-dir` (type Path, default None, help "folder the finished pictures are in") and pass it as the desk's third argument.
5. Name the new routes in the module docstring where it lists the image routes.

The token check stays before all of this: no image route may answer without it.

## Tests
Create tests/aiplatform/test_md3_picture_routes.py. Copy `script_worker`, `_make_service`, `_serve` and `_post` from tests/aiplatform/test_rfg3_worker_images.py and stop each server at the end of its test (`server.shutdown()`, `server.server_close()`).
- Without the token every new route answers 401, also `/v1/images/file/x`.
- Without a desk every new route answers 404 with the token.
- A finished picture comes back byte for byte with the four headers.
- An unknown id, `/v1/images/file/`, `/v1/images/file/../library` (sent as written with `http.client`) and `/v1/images/other` give 404.
- `library` holds the picture and its prompt; `/v1/images` still has no prompt.
- delete, then library, then restore: `{"changed": true}` twice and the row moves both times; a second restore gives false. cancel still answers `{"cancelled": true}` for a queued one.
- A POST body of `[1]` gives 400.

## Read only these
- `sed -n 1,30p src/aiplatform/inference/service.py`
- `sed -n 222,316p src/aiplatform/inference/service.py`
- `sed -n 445,478p src/aiplatform/inference/service.py`
- `sed -n 1,110p tests/aiplatform/test_rfg3_worker_images.py`
- `grep -n "    def " -A14 src/aiplatform/inference/image_service.py`

## Boundaries
Change existing files in place with small replacements; never rewrite one you have only partly read. Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
