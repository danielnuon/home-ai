---
id: md4-picture-client
kind: feature
risk: R2
priority: 40
steps: 60
minutes: 45
data_class: public
depends_on: []
allowed_paths:
  - src/aiplatform/inference/image_client.py
  - tests/aiplatform/test_md4_picture_client.py
checks:
  - python -m pytest -q tests/aiplatform/test_md4_picture_client.py
  - ruff check src/aiplatform/inference/image_client.py tests/aiplatform/test_md4_picture_client.py
  - ruff format --check src/aiplatform/inference/image_client.py tests/aiplatform/test_md4_picture_client.py
  - mypy --follow-imports=silent src/aiplatform/inference/image_client.py
  - pydoclint src/aiplatform/inference/image_client.py
---
# Pictures: Brain's client for the model worker's image routes

## Goal
Create src/aiplatform/inference/image_client.py. It speaks to the model worker on 127.0.0.1 only, with `http.client` (so no proxy variable applies and no redirect is followed).

- `class ImagesUnavailable(ConnectionError)`: the worker didn't give a usable answer.
- `class ImagesRefused(ValueError)`: the worker refused the request.
- `MAX_JSON = 4 * 1024 * 1024`, `MAX_PICTURE = 32 * 1024 * 1024`, `JOB_ID = re.compile(r"img_[0-9a-f]{16}")`, `CHANGES = frozenset({"cancel", "delete", "restore"})`.
- `class ImageClient` with `__init__(self, token: str, port: int = PORT, timeout_s: float = 10.0)`; import `PORT` from `aiplatform.inference.service`.
  - `library(self) -> dict[str, Any]`: GET `/v1/images/library`.
  - `submit(self, args: dict[str, Any]) -> str`: POST `/v1/images` with `{"args": args, "requested_by": "owner"}`; returns the answer's `id`.
  - `change(self, what: str, job_id: str) -> bool`: POST `/v1/images/<what>` with `{"id": job_id}`; returns the answer's `cancelled` for cancel and `changed` for the others. `what` outside `CHANGES` raises ValueError.
  - `picture(self, job_id: str) -> bytes`: GET `/v1/images/file/<job_id>`.
- `change` and `picture` raise `ImagesRefused("no such picture")` without connecting when `JOB_ID.fullmatch(job_id)` is None.
- One private method makes every request: header `Authorization: Bearer <token>`, `Content-Type: application/json`; it reads at most the limit plus one byte and closes the connection in `finally`. Status 400 gives `ImagesRefused` with the answer's `message` when that is a string (first 200 characters), else "refused". Status 404 gives `ImagesRefused("no such picture")` for `picture` and `ImagesUnavailable` for the rest (the worker has no image service). Any other status than 200, an answer over the limit, one that isn't a JSON object, a missing or wrongly typed `id`, `cancelled` or `changed`, `OSError` and `http.client.HTTPException` give `ImagesUnavailable`. Raise these with `from None`. No message holds the token, the prompt or the id.

The worker's answer to `library` holds the Owner's prompts: log nothing.

## Tests
Create tests/aiplatform/test_md4_picture_client.py with a small `http.server` on port 0 in a daemon thread that records method, path, headers and body and gives a scripted answer. Shut it down in the fixture.
- Each method sends the right method, path, token header and body, and returns the answer's value.
- 400 with `{"message": "20 image jobs are already waiting"}` gives `ImagesRefused` with those words; 400 with `[]` gives "refused".
- 401, 404 on library, 500, a redirect (302, and no second request is made), `[]`, broken JSON, `{"id": 5}` on submit, `{"changed": "yes"}` on delete, and one byte over the limit (lower it with monkeypatch) give `ImagesUnavailable`.
- 404 on `picture` gives `ImagesRefused`.
- Ids "../x", "img_0" and a valid id plus a newline never reach the server.
- A closed port gives `ImagesUnavailable`, and its text doesn't hold the token.

## Read only these
- `sed -n 1,30p src/aiplatform/inference/client.py`
- `sed -n 78,125p src/aiplatform/inference/client.py`

## Boundaries
Change existing files in place with small replacements; never rewrite one you have only partly read. Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
