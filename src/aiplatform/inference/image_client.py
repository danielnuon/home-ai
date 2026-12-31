"""Client for the model worker's image routes.

Speaks to the worker on 127.0.0.1 only, using ``http.client``.
"""

import http.client
import json
import re
from typing import Any, cast

from aiplatform.inference.service import PORT

MAX_JSON = 4 * 1024 * 1024
MAX_PICTURE = 32 * 1024 * 1024
JOB_ID = re.compile(r"img_[0-9a-f]{16}")
CHANGES = frozenset({"cancel", "delete", "restore"})


class ImagesUnavailable(ConnectionError):
    """The worker didn't give a usable answer."""


class ImagesRefused(ValueError):
    """The worker refused the request."""


class ImageClient:
    """Client for the model worker's image routes."""

    def __init__(self, token: str, port: int = PORT, timeout_s: float = 10.0) -> None:
        """Call the service on 127.0.0.1:``port``."""
        self._token = token
        self._port = port
        self._timeout_s = timeout_s

    def _make_headers(self) -> dict[str, str]:
        """Build the request headers."""
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def _read_response(self, response: http.client.HTTPResponse, is_picture: bool) -> bytes:
        """Read the response body, enforcing the size limit.

        Args:
            response: The HTTP response.
            is_picture: Whether this is a picture request.

        Returns:
            The response body bytes.

        Raises:
            ImagesUnavailable: Body exceeds the limit.
        """
        limit = MAX_PICTURE if is_picture else MAX_JSON
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ImagesUnavailable("response over limit") from None
        return raw

    def _handle_400(self, raw: bytes) -> None:
        """Handle a 400 response.

        Args:
            raw: The raw response body.

        Raises:
            ImagesRefused: With the message or "refused".
        """
        try:
            data = json.loads(raw) if raw else {}
        except (json.JSONDecodeError, ValueError):
            raise ImagesRefused("refused") from None
        if isinstance(data, dict) and "message" in data and isinstance(data["message"], str):
            msg = data["message"][:200]
            raise ImagesRefused(msg) from None
        raise ImagesRefused("refused") from None

    def _handle_json_response(self, raw: bytes) -> dict[str, Any]:
        """Parse and validate a JSON response.

        Args:
            raw: The raw response body.

        Returns:
            The parsed dict.

        Raises:
            ImagesUnavailable: Not valid JSON or not a dict.
        """
        try:
            result = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            raise ImagesUnavailable("not a JSON object") from None
        if not isinstance(result, dict):
            raise ImagesUnavailable("not a JSON object") from None
        return result

    def _handle_status(self, status: int, raw: bytes, is_picture: bool) -> None:
        """Validate the HTTP status and handle error codes.

        Args:
            status: The HTTP status code.
            raw: The raw response body.
            is_picture: Whether this is a picture request.

        Raises:
            ImagesRefused: On 400 status.
            ImagesUnavailable: On 404 or other non-200 status.
        """
        if status == 400:
            self._handle_400(raw)
        if status == 404:
            if is_picture:
                raise ImagesRefused("no such picture") from None
            raise ImagesUnavailable("worker has no image service") from None
        if status != 200:
            raise ImagesUnavailable(f"unexpected status {status}") from None

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        is_picture: bool = False,
    ) -> dict[str, Any] | bytes:
        """Make an HTTP request to the worker.

        Args:
            method: HTTP method.
            path: Request path.
            body: Optional JSON body.
            is_picture: Whether this is a picture request.

        Returns:
            The parsed response (dict for JSON, bytes for picture).

        Raises:
            ImagesUnavailable: On unexpected status, over-limit body, bad JSON,
                missing/wrong fields, OSError, or HTTPException.
            ImagesRefused: On 400 status.
        """
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=self._timeout_s)
        headers = self._make_headers()
        try:
            if body is not None:
                conn.request(method, path, body=json.dumps(body).encode(), headers=headers)
            else:
                conn.request(method, path, headers=headers)
            response = conn.getresponse()
            status = response.status
            raw = self._read_response(response, is_picture)
            self._handle_status(status, raw, is_picture)
            if is_picture:
                return raw
            return self._handle_json_response(raw)
        except ImagesUnavailable:
            raise
        except ImagesRefused:
            raise
        except OSError as exc:
            raise ImagesUnavailable(f"connection failed ({exc})") from None
        except http.client.HTTPException as exc:
            raise ImagesUnavailable(f"HTTP error ({exc})") from None
        finally:
            conn.close()

    def library(self) -> dict[str, Any]:
        """GET /v1/images/library.

        Returns:
            The library data as a dict.
        """
        return cast(dict[str, Any], self._request("GET", "/v1/images/library"))

    def submit(self, args: dict[str, Any]) -> str:
        """POST /v1/images with args.

        Args:
            args: The submission arguments.

        Returns:
            The job id from the response.

        Raises:
            ImagesUnavailable: On error or unexpected response.
        """
        body = {"args": args, "requested_by": "owner"}
        result = cast(dict[str, Any], self._request("POST", "/v1/images", body=body))
        job_id = result.get("id")
        if not isinstance(job_id, str):
            raise ImagesUnavailable("missing or wrong id") from None
        return job_id

    def change(self, what: str, job_id: str) -> bool:
        """POST /v1/images/<what> with job_id.

        Args:
            what: The change type (cancel, delete, or restore).
            job_id: The job id to change.

        Returns:
            The cancelled/changed boolean from the response.

        Raises:
            ImagesRefused: If job_id is invalid.
            ImagesUnavailable: On error or unexpected response.
            ValueError: If what is not in CHANGES.
        """
        if JOB_ID.fullmatch(job_id) is None:
            raise ImagesRefused("no such picture") from None
        if what not in CHANGES:
            raise ValueError(f"unknown change type: {what}")
        body = {"id": job_id}
        result = cast(dict[str, Any], self._request("POST", f"/v1/images/{what}", body=body))
        if what == "cancel":
            cancelled = result.get("cancelled")
            if not isinstance(cancelled, bool):
                raise ImagesUnavailable("missing or wrong cancelled") from None
            return cancelled
        else:
            changed = result.get("changed")
            if not isinstance(changed, bool):
                raise ImagesUnavailable("missing or wrong changed") from None
            return changed

    def picture(self, job_id: str) -> bytes:
        """GET /v1/images/file/<job_id>.

        Args:
            job_id: The job id to fetch.

        Returns:
            The picture bytes.

        Raises:
            ImagesRefused: If job_id is invalid.
        """
        if JOB_ID.fullmatch(job_id) is None:
            raise ImagesRefused("no such picture") from None
        return cast(bytes, self._request("GET", f"/v1/images/file/{job_id}", is_picture=True))
