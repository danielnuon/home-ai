"""Image desk routes: GET /v1/images, /library, /file/<id>, POST /cancel, /delete, /restore.

Tests that the worker routes image requests through the service, with token checks,
and that picture retrieval returns the correct bytes and headers.
"""

import json
import time
from pathlib import Path
from typing import Any

from aiplatform.inference.arbiter import Arbiter
from aiplatform.inference.image_service import ImageDesk
from aiplatform.inference.service import WorkerService, serve
from aiplatform.pipeline_engine.standin import standin_lock

TOKEN = "t" * 40


def script_worker(delay: float = 0.0) -> Any:
    """A worker in mode L on the scripted engine."""
    from aiplatform.inference.engine import MockEngine, MockModel

    engine = MockEngine(
        {
            n: MockModel(int(s * 1024 * 1024 * 1024))
            for n, s in (
                ("standin-converse", 20),
                ("standin-embed", 0.5),
                ("standin-coder", 18),
                ("standin-vision", 15),
                ("standin-fallback", 5),
            )
        },
        token_delay_s=delay,
    )
    arbiter = Arbiter(standin_lock(), engine)
    arbiter.start()
    from aiplatform.inference.worker import Worker

    return Worker(arbiter)


def _make_desk(db: Path) -> ImageDesk:
    """Create an ImageDesk backed by ``db``."""
    return ImageDesk(db, time.time)


def _make_service(
    images: ImageDesk | None = None,
) -> WorkerService:
    """A ``WorkerService`` with the given optional ``images`` desk."""
    return WorkerService(script_worker(), TOKEN, images=images)


def _serve(
    service: WorkerService,
) -> Any:
    """Start the service on a free port and return the server."""
    return serve(service, port=0)


def _post(
    server: Any,
    path: str,
    body: dict[str, Any] | None = None,
    token: str | None = None,
) -> Any:
    """Send a POST request and return the response dict."""
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    headers: dict[str, str] = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Length"] = str(len(data))
    conn.request("POST", path, body=data, headers=headers)
    resp = conn.getresponse()
    result: dict[str, Any] = json.loads(resp.read().decode())
    conn.close()
    return resp.status, result


def _get(server: Any, path: str, token: str | None = None) -> Any:
    """Send a GET request and return the response dict."""
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    headers: dict[str, str] = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    conn.request("GET", path, headers=headers)
    resp = conn.getresponse()
    result: dict[str, Any] = json.loads(resp.read().decode())
    conn.close()
    return resp.status, result


def _get_raw(server: Any, path: str, token: str | None = None) -> Any:
    """Send a GET request and return status, headers, and raw body bytes."""
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    headers: dict[str, str] = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    conn.request("GET", path, headers=headers)
    resp = conn.getresponse()
    body = resp.read()
    resp_headers = resp.headers
    conn.close()
    return resp.status, resp_headers, body


class TestImageRoutesTokenCheck:
    """Every new image route returns 401 without the token."""

    def test_get_images_without_token(self, tmp_path: Path) -> None:
        """GET /v1/images without token gives 401."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images")
            assert status == 401
        finally:
            server.shutdown()
            server.server_close()

    def test_get_library_without_token(self, tmp_path: Path) -> None:
        """GET /v1/images/library without token gives 401."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images/library")
            assert status == 401
        finally:
            server.shutdown()
            server.server_close()

    def test_get_file_without_token(self, tmp_path: Path) -> None:
        """GET /v1/images/file/x without token gives 401."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images/file/x")
            assert status == 401
        finally:
            server.shutdown()
            server.server_close()

    def test_post_delete_without_token(self, tmp_path: Path) -> None:
        """POST /v1/images/delete without token gives 401."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _post(server, "/v1/images/delete", {"id": "x"}, token=None)
            assert status == 401
        finally:
            server.shutdown()
            server.server_close()

    def test_post_restore_without_token(self, tmp_path: Path) -> None:
        """POST /v1/images/restore without token gives 401."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _post(server, "/v1/images/restore", {"id": "x"}, token=None)
            assert status == 401
        finally:
            server.shutdown()
            server.server_close()


class TestImageRoutesNoDesk:
    """Without a desk every new route answers 404 with the token."""

    def test_get_images_no_desk(self) -> None:
        """GET /v1/images with token but no desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images", TOKEN)
            assert status == 404
        finally:
            server.shutdown()
            server.server_close()

    def test_get_library_no_desk(self) -> None:
        """GET /v1/images/library with token but no desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images/library", TOKEN)
            assert status == 404
        finally:
            server.shutdown()
            server.server_close()

    def test_get_file_no_desk(self) -> None:
        """GET /v1/images/file/x with token but no desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images/file/x", TOKEN)
            assert status == 404
        finally:
            server.shutdown()
            server.server_close()

    def test_post_delete_no_desk(self) -> None:
        """POST /v1/images/delete with token but no desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _post(server, "/v1/images/delete", {"id": "x"}, TOKEN)
            assert status == 404
        finally:
            server.shutdown()
            server.server_close()

    def test_post_restore_no_desk(self) -> None:
        """POST /v1/images/restore with token but no desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _post(server, "/v1/images/restore", {"id": "x"}, TOKEN)
            assert status == 404
        finally:
            server.shutdown()
            server.server_close()


class TestPictureRetrieval:
    """A finished picture comes back byte for byte with the four headers."""

    def test_picture_bytes_and_headers(self, tmp_path: Path) -> None:
        """A done picture returns its PNG bytes with the correct headers."""
        db = tmp_path / "images.db"
        out_dir = tmp_path / "pictures"
        out_dir.mkdir()
        desk = ImageDesk(db, time.time, out_dir)
        service = _make_service(desk)
        server = _serve(service)
        try:
            # Submit a job
            _, submit_body = _post(
                server,
                "/v1/images",
                {
                    "args": {
                        "prompt": "a cat",
                        "width": 512,
                        "height": 512,
                        "steps": 4,
                        "workspace": "test_ws",
                        "data_class": "public",
                    },
                    "requested_by": "alice",
                },
                TOKEN,
            )
            job_id = submit_body["id"]

            # Create the picture file
            expected_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
            (out_dir / f"{job_id}.png").write_bytes(expected_bytes)

            # Mark the job as done
            desk._conn.execute(
                "UPDATE image_jobs SET status = 'done', finished = ? WHERE id = ?",
                (time.time(), job_id),
            )

            # Fetch the picture
            status, resp_headers, body = _get_raw(server, f"/v1/images/file/{job_id}", TOKEN)
            assert status == 200
            assert body == expected_bytes
            assert resp_headers["Content-Type"] == "image/png"
            assert resp_headers["Content-Length"] == str(len(expected_bytes))
            assert resp_headers["Cache-Control"] == "no-store"
            assert resp_headers["X-Content-Type-Options"] == "nosniff"
        finally:
            server.shutdown()
            server.server_close()


class TestPictureNotFound:
    """Unknown ids, empty path, path traversal and unknown subpaths give 404."""

    def test_unknown_id(self, tmp_path: Path) -> None:
        """Unknown job id gives 404."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images/file/unknown_id", TOKEN)
            assert status == 404
        finally:
            server.shutdown()
            server.server_close()

    def test_empty_file_path(self, tmp_path: Path) -> None:
        """GET /v1/images/file/ with nothing after gives 404."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            import http.client

            conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
            headers = {"Authorization": f"Bearer {TOKEN}"}
            conn.request("GET", "/v1/images/file/", headers=headers)
            resp = conn.getresponse()
            body = json.loads(resp.read().decode())
            conn.close()
            assert resp.status == 404
            assert body["error"] == "not_found"
        finally:
            server.shutdown()
            server.server_close()

    def test_path_traversal(self, tmp_path: Path) -> None:
        """GET /v1/images/file/../library gives 404."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            import http.client

            conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
            headers = {"Authorization": f"Bearer {TOKEN}"}
            conn.request("GET", "/v1/images/file/../library", headers=headers)
            resp = conn.getresponse()
            body = json.loads(resp.read().decode())
            conn.close()
            assert resp.status == 404
            assert body["error"] == "not_found"
        finally:
            server.shutdown()
            server.server_close()

    def test_unknown_subpath(self, tmp_path: Path) -> None:
        """GET /v1/images/other gives 404."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images/other", TOKEN)
            assert status == 404
        finally:
            server.shutdown()
            server.server_close()


class TestLibraryContents:
    """library holds the picture and its prompt; /v1/images still has no prompt."""

    def test_library_has_prompt(self, tmp_path: Path) -> None:
        """Library includes the prompt; listing does not."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            # Submit a job
            _, submit_body = _post(
                server,
                "/v1/images",
                {
                    "args": {
                        "prompt": "my prompt",
                        "width": 512,
                        "height": 512,
                        "steps": 4,
                        "workspace": "test_ws",
                        "data_class": "public",
                    },
                    "requested_by": "alice",
                },
                TOKEN,
            )
            job_id = submit_body["id"]

            # Mark the job as done so it appears in library
            desk._conn.execute(
                "UPDATE image_jobs SET status = 'done', finished = ? WHERE id = ?",
                (time.time(), job_id),
            )

            # List should not have prompt
            status, listing = _get(server, "/v1/images", TOKEN)
            assert status == 200
            job = listing["jobs"][0]
            assert "prompt" not in job

            # Library should have prompt
            status, library = _get(server, "/v1/images/library", TOKEN)
            assert status == 200
            assert "pictures" in library
            pic = library["pictures"][0]
            assert pic["id"] == job_id
            assert pic["prompt"] == "my prompt"
        finally:
            server.shutdown()
            server.server_close()


class TestDeleteRestoreCancel:
    """delete, then library, then restore flow; cancel on queued job."""

    def test_delete_restore_flow(self, tmp_path: Path) -> None:
        """Delete then restore: changed true twice; second restore gives false."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            # Submit a job
            _, submit_body = _post(
                server,
                "/v1/images",
                {
                    "args": {
                        "prompt": "a dog",
                        "width": 512,
                        "height": 512,
                        "steps": 4,
                        "workspace": "test_ws",
                        "data_class": "public",
                    },
                    "requested_by": "bob",
                },
                TOKEN,
            )
            job_id = submit_body["id"]

            # Mark the job as done so delete works
            desk._conn.execute(
                "UPDATE image_jobs SET status = 'done', finished = ? WHERE id = ?",
                (time.time(), job_id),
            )

            # Delete
            status, body = _post(server, "/v1/images/delete", {"id": job_id}, TOKEN)
            assert status == 200
            assert body["changed"] is True

            # Library should not show the deleted job
            status, library = _get(server, "/v1/images/library", TOKEN)
            assert status == 200
            assert len(library["pictures"]) == 0

            # Restore
            status, body = _post(server, "/v1/images/restore", {"id": job_id}, TOKEN)
            assert status == 200
            assert body["changed"] is True

            # Library should show the restored job
            status, library = _get(server, "/v1/images/library", TOKEN)
            assert status == 200
            assert len(library["pictures"]) == 1

            # Second restore should give false
            status, body = _post(server, "/v1/images/restore", {"id": job_id}, TOKEN)
            assert status == 200
            assert body["changed"] is False
        finally:
            server.shutdown()
            server.server_close()

    def test_cancel_queued(self, tmp_path: Path) -> None:
        """Cancel still answers cancelled true for a queued job."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            # Submit a job
            _, submit_body = _post(
                server,
                "/v1/images",
                {
                    "args": {
                        "prompt": "a bird",
                        "width": 512,
                        "height": 512,
                        "steps": 4,
                        "workspace": "test_ws",
                        "data_class": "public",
                    },
                    "requested_by": "carol",
                },
                TOKEN,
            )
            job_id = submit_body["id"]

            # Cancel
            status, body = _post(server, "/v1/images/cancel", {"id": job_id}, TOKEN)
            assert status == 200
            assert body["cancelled"] is True
        finally:
            server.shutdown()
            server.server_close()


class TestBadRequest:
    """A POST body of [1] gives 400."""

    def test_array_body(self, tmp_path: Path) -> None:
        """POST with array body gives 400."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            import http.client

            conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
            headers = {
                "Authorization": f"Bearer {TOKEN}",
                "Content-Type": "application/json",
                "Content-Length": "3",
            }
            conn.request("POST", "/v1/images/delete", body=b"[1]", headers=headers)
            resp = conn.getresponse()
            body = json.loads(resp.read().decode())
            conn.close()
            assert resp.status == 400
            assert body["error"] == "bad_request"
        finally:
            server.shutdown()
            server.server_close()
