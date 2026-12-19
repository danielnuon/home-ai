"""Run one non-code queue job: ``python -m aiplatform.jobs --spec <file>`` (spec v2 section 9).

The local queue starts this, as the Owner, for a spec whose ``job:`` is ``draft``, ``triage``
or ``summarize`` (coding specs still go to ``run.py``). It reads the job's inputs from the vault
through ``aivault`` (the service lets the Owner's runner use the job ops for public and internal
notes only), asks the local model once through the worker shim the queue started, and writes one
draft note through ``aivault``. It never opens a vault file itself, never sends anything, and
prints exactly one JSON line as its result:

- ``{"ok": true, "draft": "drafts/<name>.md", "cls": "internal"}`` and exit status 0, or
- ``{"ok": false, "error": "<one line>"}`` and exit status 1.

A job spec is a queue spec: front matter ``id``, ``job``, ``persona``, ``data_class`` and
``title``, then a body with a ``## Instructions`` section and an optional ``## Inputs``
section. Each input line is ``- <class>:<rel>``, for example ``- internal:projects/roof.md``.

Queue task jr1 writes the bodies; the contract below is Claude's.
"""

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from aiplatform.aivault.client import AivaultClient
from aiplatform.tool_server.identity import DataClass

DEFAULT_PERSONAS = Path("/opt/aiplatform/current/src/personas")
MODEL_KEY_ENV = "AIPLATFORM_SHIM_KEY"
"""The environment variable holding the worker shim's key (never a command-line argument)."""
MODEL_TIMEOUT_S = 600.0
INPUT_CLASSES = {"public": DataClass.PUBLIC, "internal": DataClass.INTERNAL}
"""Input classes a job may name; ``restricted`` inputs are refused before any call."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


@dataclass(frozen=True)
class JobSpec:
    """A non-code job as its spec states it, before the persona is loaded or inputs are read."""

    id: str
    kind: str
    persona: str
    cls: str
    title: str
    instructions: str
    inputs: tuple[tuple[str, str], ...] = ()
    """``(class name, rel)`` pairs in the order the spec lists them."""


def parse_spec(text: str) -> JobSpec:
    """Read a job spec's front matter and its Instructions and Inputs sections.

    The front matter is the queue's subset (``key: value`` lines between ``---`` lines; use
    ``task_queue``'s rules, not PyYAML). ``title`` falls back to ``id``. Instructions are the
    text under ``## Instructions`` up to the next ``## `` heading, stripped. Inputs are the
    ``- <class>:<rel>`` lines under ``## Inputs``; other lines there are ignored.

    Args:
        text: The whole spec file.

    Returns:
        The job as stated.

    Raises:
        ValueError: No front matter; ``id``, ``job``, ``persona`` or ``data_class`` missing or
            empty; no Instructions section or an empty one; an input line whose class is not
            ``public``, ``internal`` or ``restricted``, or whose rel is empty.
    """  # noqa: DOC502 raised by the body queue task jr1 writes
    _ = text
    _not_written("jr1-job-entry")


def fetch_inputs(client: AivaultClient, job_cls: DataClass, inputs: Sequence[tuple[str, str]]
                 ) -> tuple[str, ...]:  # fmt: skip
    """Read each input through ``aivault``, in order.

    Every input is checked before the first read: its class must be in :data:`INPUT_CLASSES`
    and not above ``job_cls``; a restricted or higher input refuses the whole job. Then each
    is read with ``client.read(cls, rel)`` and its ``text`` kept. A :class:`VaultCallError`
    propagates unchanged.

    Args:
        client: The vault client.
        job_cls: The job's class.
        inputs: ``(class name, rel)`` pairs.

    Returns:
        The inputs' texts.

    Raises:
        ValueError: An input class that is restricted, unknown or above ``job_cls``.
    """  # noqa: DOC502 raised by the body queue task jr1 writes
    _ = (client, job_cls, inputs)
    _not_written("jr1-job-entry")


@dataclass(frozen=True)
class ShimModel:
    """``jobs.draft_runner.Model`` over the worker shim's OpenAI-style chat endpoint.

    ``complete(messages, max_tokens=n)`` POSTs ``{"model": model, "messages": [...],
    "max_tokens": n, "stream": false}`` as JSON to ``<url>/v1/chat/completions`` with the
    header ``Authorization: Bearer <key>``, waits at most :data:`MODEL_TIMEOUT_S`, and returns
    ``choices[0].message.content`` with any leading ``<think>...</think>`` block removed and
    the rest stripped. Any HTTP status other than 200, a non-JSON answer, or a missing or
    non-string content raises ``RuntimeError`` with a one-line message (never the key).
    ``url`` must start with ``http://127.0.0.1:``; anything else raises ``ValueError`` at
    the first call, before any connection.
    """

    url: str
    key: str
    model: str = "local"

    def complete(self, messages: Sequence[dict[str, str]], *, max_tokens: int) -> str:
        """One chat completion; the answer's text."""
        if not self.url.startswith("http://127.0.0.1:"):
            raise ValueError(f"url must start with http://127.0.0.1:, got {self.url}")
        import http.client
        import json
        from urllib.parse import urlparse

        parsed = urlparse(self.url)
        body = json.dumps(
            {
                "model": self.model,
                "messages": list(messages),
                "max_tokens": max_tokens,
                "stream": False,
            }
        ).encode()
        assert parsed.hostname is not None
        conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=MODEL_TIMEOUT_S)
        try:
            conn.request(
                "POST",
                "/v1/chat/completions",
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.key}",
                },
            )
            resp = conn.getresponse()
            if resp.status != 200:
                raise RuntimeError(f"HTTP {resp.status}")
            try:
                data = json.loads(resp.read())
            except (json.JSONDecodeError, ValueError):
                raise RuntimeError("non-JSON response") from None
            choices = data.get("choices")
            if not choices:
                raise RuntimeError("missing choices")
            content = choices[0].get("message", {}).get("content")
            if not isinstance(content, str):
                raise RuntimeError("non-string content")
            # Remove leading <think>...</think> block
            text = re.sub(r"^<think>.*?</think>\s*", "", content, flags=re.DOTALL)
            return text.strip()
        finally:
            conn.close()


def main(argv: list[str] | None = None) -> int:
    """Run the job in ``--spec`` and print its one-line JSON result.

    Arguments: ``--spec`` (path, required), ``--model-url`` (required), ``--personas``
    (default :data:`DEFAULT_PERSONAS`), ``--socket`` (the aivault socket, default the
    client's). The shim key is read from :data:`MODEL_KEY_ENV`; a missing key is an error.

    Steps: parse the spec; load ``<personas>/<persona>.md`` with ``personas.load``; build a
    ``DraftJob`` (class from ``data_class``; ``restricted`` is refused here, before any vault
    call); fetch the inputs; ``draft_runner.run(job, ShimModel(...), AivaultDraftWriter(...),
    date.today())``. Any ``ValueError``, ``JobError``, ``PersonaError``, ``VaultCallError``,
    ``RuntimeError`` or ``OSError`` becomes ``{"ok": false, "error": <message, one line, at
    most 300 characters>}`` and exit status 1; nothing else is caught.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.

    Returns:
        The exit status.
    """
    parser = argparse.ArgumentParser(prog="aiplatform.jobs")
    _ = (parser, argv)
    _not_written("jr1-job-entry")


if __name__ == "__main__":
    raise SystemExit(main())
