"""Image job endpoints: submit, list and cancel through the service (spec 8.2, 8.3).

Tests that ``ImageDesk`` exposes token-protected endpoints for image jobs, that the
``WorkerService`` routes them correctly, and that a missing desk returns 404.
"""

import json
import time
from pathlib import Path
from typing import Any

from aiplatform.inference.arbiter import Arbiter
from aiplatform.inference.image_jobs import (
    MAX_QUEUED,
    ImageQueue,
    parse_request,
)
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


class TestImageSubmitListCancel:
    """Submit, list and cancel work with the token; each gives 401 without it."""

    def test_submit_with_token(self, tmp_path: Path) -> None:
        """A valid submit returns an id."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, body = _post(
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
            assert status == 200
            assert "id" in body
            assert body["id"].startswith("img_")
        finally:
            server.shutdown()

    def test_submit_without_token(self, tmp_path: Path) -> None:
        """Submit without token gives 401 and nothing was queued."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _post(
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
            )
            assert status == 401
            # Verify nothing was queued
            listing = desk.listing()
            assert listing["jobs"] == []
        finally:
            server.shutdown()

    def test_list_with_token(self, tmp_path: Path) -> None:
        """List with token returns jobs."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            # Submit a job first
            _post(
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
            status, body = _get(server, "/v1/images", TOKEN)
            assert status == 200
            assert "jobs" in body
            assert len(body["jobs"]) == 1
        finally:
            server.shutdown()

    def test_list_without_token(self, tmp_path: Path) -> None:
        """List without token gives 401 and nothing was queued."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images")
            assert status == 401
            listing = desk.listing()
            assert listing["jobs"] == []
        finally:
            server.shutdown()

    def test_cancel_with_token(self, tmp_path: Path) -> None:
        """Cancel with token returns cancelled bool."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            # Submit a job first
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
            status, body = _post(server, "/v1/images/cancel", {"id": job_id}, TOKEN)
            assert status == 200
            assert body["cancelled"] is True
        finally:
            server.shutdown()

    def test_cancel_without_token(self, tmp_path: Path) -> None:
        """Cancel without token gives 401 and nothing was queued."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            status, _body = _post(
                server,
                "/v1/images/cancel",
                {"id": "img_0000000000000000"},
            )
            assert status == 401
            listing = desk.listing()
            assert listing["jobs"] == []
        finally:
            server.shutdown()


class TestWithoutDesk:
    """Without a desk all three give 404, and /v1/status still works."""

    def test_submit_without_desk(self) -> None:
        """Submit without desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _post(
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
            assert status == 404
        finally:
            server.shutdown()

    def test_list_without_desk(self) -> None:
        """List without desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _get(server, "/v1/images", TOKEN)
            assert status == 404
        finally:
            server.shutdown()

    def test_cancel_without_desk(self) -> None:
        """Cancel without desk gives 404."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, _body = _post(
                server,
                "/v1/images/cancel",
                {"id": "img_0000000000000000"},
                TOKEN,
            )
            assert status == 404
        finally:
            server.shutdown()

    def test_status_still_works(self) -> None:
        """GET /v1/status still works even without a desk."""
        service = _make_service(None)
        server = _serve(service)
        try:
            status, body = _get(server, "/v1/status", TOKEN)
            assert status == 200
            assert "mode" in body
        finally:
            server.shutdown()


class TestListingKeys:
    """The listing has exactly the seven keys and holds neither the prompt nor the workspace."""

    def test_listing_has_seven_keys(self, tmp_path: Path) -> None:
        """Each job has exactly id, status, width, height, created, started, finished."""
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        try:
            _post(
                server,
                "/v1/images",
                {
                    "args": {
                        "prompt": "a cat",
                        "width": 512,
                        "height": 768,
                        "steps": 4,
                        "workspace": "test_ws",
                        "data_class": "public",
                    },
                    "requested_by": "alice",
                },
                TOKEN,
            )
            status, body = _get(server, "/v1/images", TOKEN)
            assert status == 200
            assert len(body["jobs"]) == 1
            job = body["jobs"][0]
            expected_keys = {"id", "status", "width", "height", "created", "started", "finished"}
            assert set(job.keys()) == expected_keys
            # The prompt should not be present
            assert "prompt" not in job
            # The workspace should not be present
            assert "workspace" not in job
        finally:
            server.shutdown()


class TestBadRequest:
    """A restricted data class, an extra argument, an extra body key,
    args as a list and a bad requester give 400; the 21st waiting job gives 400.
    """

    def _make_submitter(self, tmp_path: Path) -> tuple[ImageDesk, WorkerService, Any]:
        db = tmp_path / "images.db"
        desk = _make_desk(db)
        service = _make_service(desk)
        server = _serve(service)
        return desk, service, server

    def _teardown(self, server: Any) -> None:
        server.shutdown()

    def test_restricted_data_class(self, tmp_path: Path) -> None:
        """A data_class not in DATA_CLASSES gives 400."""
        _desk, _service, server = self._make_submitter(tmp_path)
        try:
            status, _body = _post(
                server,
                "/v1/images",
                {
                    "args": {
                        "prompt": "a cat",
                        "width": 512,
                        "height": 512,
                        "steps": 4,
                        "workspace": "test_ws",
                        "data_class": "restricted",
                    },
                    "requested_by": "alice",
                },
                TOKEN,
            )
            assert status == 400
        finally:
            self._teardown(server)

    def test_extra_argument(self, tmp_path: Path) -> None:
        """An extra argument in args gives 400."""
        _desk, _service, server = self._make_submitter(tmp_path)
        try:
            status, _body = _post(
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
                        "extra_field": "nope",
                    },
                    "requested_by": "alice",
                },
                TOKEN,
            )
            assert status == 400
        finally:
            self._teardown(server)

    def test_extra_body_key(self, tmp_path: Path) -> None:
        """An extra key in the body gives 400."""
        _desk, _service, server = self._make_submitter(tmp_path)
        try:
            status, _body = _post(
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
                    "extra_key": "nope",
                },
                TOKEN,
            )
            assert status == 400
        finally:
            self._teardown(server)

    def test_args_as_list(self, tmp_path: Path) -> None:
        """args as a list gives 400."""
        _desk, _service, server = self._make_submitter(tmp_path)
        try:
            status, _body = _post(
                server,
                "/v1/images",
                {
                    "args": ["not", "a", "dict"],
                    "requested_by": "alice",
                },
                TOKEN,
            )
            assert status == 400
        finally:
            self._teardown(server)

    def test_bad_requester(self, tmp_path: Path) -> None:
        """A bad requester (uppercase) gives 400."""
        _desk, _service, server = self._make_submitter(tmp_path)
        try:
            status, _body = _post(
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
                    "requested_by": "Alice",
                },
                TOKEN,
            )
            assert status == 400
        finally:
            self._teardown(server)

    def test_21st_waiting_job(self, tmp_path: Path) -> None:
        """The 21st waiting job gives 400."""
        _desk, _service, server = self._make_submitter(tmp_path)
        try:
            for i in range(MAX_QUEUED):
                _post(
                    server,
                    "/v1/images",
                    {
                        "args": {
                            "prompt": f"image {i}",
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
            status, _body = _post(
                server,
                "/v1/images",
                {
                    "args": {
                        "prompt": "image 21",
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
            assert status == 400
        finally:
            self._teardown(server)


class TestRequeueRunning:
    """A job left 'running' in the file is 'queued' after a new ImageDesk opens it."""

    def test_requeue_running(self, tmp_path: Path) -> None:
        """A running job becomes queued when a new ImageDesk opens the database."""
        db = tmp_path / "images.db"

        # Create desk, submit a job, then manually set it to running
        desk1 = _make_desk(db)
        queue1: ImageQueue = desk1._queue

        # Submit a job
        request = parse_request(
            {
                "prompt": "a cat",
                "width": 512,
                "height": 512,
                "steps": 4,
                "workspace": "test_ws",
                "data_class": "public",
            },
            "alice",
        )
        job_id = queue1.enqueue(request)

        # Manually set to running
        desk1._conn.execute(
            "UPDATE image_jobs SET status = 'running', started = ? WHERE id = ?",
            (time.time(), job_id),
        )

        # Now create a new desk - it should requeue the running job
        desk2 = _make_desk(db)
        listing = desk2.listing()
        assert len(listing["jobs"]) == 1
        assert listing["jobs"][0]["status"] == "queued"
