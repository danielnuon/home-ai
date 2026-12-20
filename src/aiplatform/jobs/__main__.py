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

The entry point checks the entire request before any private data is read.
"""

import argparse
import http.client
import json
import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from aiplatform import personas
from aiplatform.aivault.client import AivaultClient, AivaultDraftWriter, VaultCallError
from aiplatform.jobs import draft_runner
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout

DEFAULT_PERSONAS = Path("/opt/aiplatform/current/src/personas")
MODEL_KEY_ENV = "AIPLATFORM_SHIM_KEY"
"""The environment variable holding the worker shim's key (never a command-line argument)."""
MODEL_TIMEOUT_S = 600.0
INPUT_CLASSES = {"public": DataClass.PUBLIC, "internal": DataClass.INTERNAL}
"""Input classes a job may name; ``restricted`` inputs are refused before any call."""


class _InvalidJob(ValueError):
    """A diagnostic with fixed vocabulary, safe to show in the queue."""


def _metadata(front: str) -> dict[str, str]:
    """Read the single-value job fields in the queue's front-matter dialect."""
    fields = {}
    required = ("id", "job", "persona", "data_class")
    for line in front.splitlines():
        key, sep, raw = line.partition(":")
        if not sep or key not in (*required, "title"):
            continue
        if key in fields:
            raise _InvalidJob(f"Duplicate job field {key}")
        value = re.sub(r"\s+#.*$", "", raw).strip()
        if value.startswith("[") and value.endswith("]"):
            raise _InvalidJob(f"Expected a single {key}")
        if len(value) >= 2 and value[0] in ("'", '"') and value[0] == value[-1]:
            value = value[1:-1]
        fields[key] = value
    for key in required:
        if not fields.get(key, "").strip():
            raise _InvalidJob(f"Missing job field {key}")
    for key in ("id", "persona"):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", fields[key]):
            raise _InvalidJob(f"Invalid job field {key}")
    return fields


def _sections(body: str) -> dict[str, list[str]]:
    """Collect just the two recognized sections and refuse ambiguous duplicates."""
    sections: dict[str, list[str]] = {}
    section = ""
    for line in body.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            if section in sections:
                raise _InvalidJob("Duplicate job section")
            if section in ("Instructions", "Inputs"):
                sections[section] = []
        elif section in sections:
            sections[section].append(line)
    return sections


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
    """  # noqa: DOC503 _InvalidJob is a ValueError subclass
    front = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not front:
        raise _InvalidJob("Missing front matter")
    fields = _metadata(front.group(1))
    sections = _sections(text[front.end() :])
    instructions = "\n".join(sections.get("Instructions", [])).strip()
    if not instructions:
        raise _InvalidJob("Missing job instructions")
    inputs = []
    for line in sections.get("Inputs", []):
        if line.startswith("- "):
            cls, _, rel = line[2:].partition(":")
            if cls not in (*INPUT_CLASSES, "restricted") or not rel.strip():
                raise _InvalidJob("Invalid input class or path")
            inputs.append((cls, rel.strip()))
    return JobSpec(
        fields["id"],
        fields["job"],
        fields["persona"],
        fields["data_class"],
        fields.get("title") or fields["id"],
        instructions,
        tuple(inputs),
    )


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
    """
    if job_cls not in INPUT_CLASSES.values() or len(inputs) > draft_runner.MAX_INPUTS:
        raise ValueError("Invalid job class or number of inputs")
    checked = []
    for name, rel in inputs:
        cls = INPUT_CLASSES.get(name)
        if cls is None or cls > job_cls:
            raise ValueError("Input exceeds job class")
        layout.parts(rel, cls)
        checked.append((cls, rel))

    values = []
    for cls, rel in checked:
        answer = client.read(cls, rel)
        text = answer.get("text")
        if not isinstance(text, str) or answer.get("rel", rel) != rel:
            raise ValueError("Invalid vault reply")
        values.append(text)
    return tuple(values)


def _port(url: str) -> int:
    """Accept the exact origin of a local worker shim without URL reinterpretation."""
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", url)
    if not match or int(match[1]) > 65535:
        raise _InvalidJob("Invalid local worker address")
    return int(match[1])


def _answer(response: http.client.HTTPResponse) -> str:
    """Only a bounded structured answer can become a draft."""
    if response.status != 200:
        raise RuntimeError("Worker request failed")
    raw = response.read(2_097_153)
    if len(raw) > 2_097_152:
        raise RuntimeError("Worker reply too large")
    try:
        data = json.loads(raw)
        choices = data["choices"]
        if not isinstance(choices, list):
            raise ValueError
        content = choices[0]["message"]["content"]
    except (ValueError, TypeError, IndexError, KeyError, RecursionError):
        raise RuntimeError("Invalid worker response") from None
    if not isinstance(content, str):
        raise RuntimeError("Missing worker answer")
    text = content.strip()
    while text.startswith("<think>"):
        _, end, text = text.partition("</think>")
        if not end:
            raise RuntimeError("Incomplete worker response")
        text = text.strip()
    return text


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
        port = _port(self.url)
        if not re.fullmatch(r"[!-~]+", self.key):
            raise _InvalidJob("Invalid local worker key")
        body = json.dumps(
            {
                "model": self.model,
                "messages": list(messages),
                "max_tokens": max_tokens,
                "stream": False,
            }
        ).encode()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=MODEL_TIMEOUT_S)
        try:
            conn.request(
                "POST",
                "/v1/chat/completions",
                body=body,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"},
            )
            return _answer(conn.getresponse())
        except (http.client.HTTPException, OSError):
            raise RuntimeError("Local worker unavailable") from None
        finally:
            conn.close()


def _prepare(spec: JobSpec, directory: Path) -> draft_runner.DraftJob:
    """Check class, identity, grants and input count without contacting the vault."""
    cls = INPUT_CLASSES.get(spec.cls)
    if cls is None:
        raise _InvalidJob("Unknown or restricted job class")
    if spec.kind not in draft_runner.JOB_KINDS:
        raise _InvalidJob("Unknown job kind")
    path = directory / f"{spec.persona}.md"
    if path.is_symlink() or not path.is_file():
        raise _InvalidJob("Missing or invalid persona")
    persona = personas.load(path)
    if "notes.draft" not in persona.grants or (spec.inputs and "notes.read" not in persona.grants):
        raise _InvalidJob("Missing persona note grants")
    job = draft_runner.DraftJob(spec.id, spec.kind, persona, cls, spec.title, spec.instructions)
    draft_runner.check_job(job)
    if len(spec.inputs) > draft_runner.MAX_INPUTS:
        raise _InvalidJob("Too many inputs")
    return job


def _run(args: argparse.Namespace) -> dict[str, object]:
    """Run the approved request with a local model and report only the expected draft path."""
    key = os.environ.get(MODEL_KEY_ENV, "")
    if not re.fullmatch(r"[!-~]+", key):
        raise _InvalidJob("Missing or invalid local worker key")
    _port(args.model_url)
    spec = parse_spec(args.spec.read_text(encoding="utf-8"))
    job = _prepare(spec, args.personas)
    today = date.today()
    expected = draft_runner.draft_name(job, today)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}\.md", expected):
        raise _InvalidJob("Draft name too long")
    client = AivaultClient(args.socket) if args.socket else AivaultClient()
    job = replace(job, inputs=fetch_inputs(client, job.cls, spec.inputs))
    path = draft_runner.run(job, ShimModel(args.model_url, key), AivaultDraftWriter(client), today)
    if path != f"drafts/{expected}":
        raise _InvalidJob("Unexpected vault draft path")
    return {"ok": True, "draft": path, "cls": spec.cls}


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
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--model-url", required=True)
    parser.add_argument("--personas", type=Path, default=DEFAULT_PERSONAS)
    parser.add_argument("--socket", type=Path)
    try:
        result = _run(parser.parse_args(argv))
    except _InvalidJob as exc:
        result = {"ok": False, "error": str(exc)}
    except (ValueError, VaultCallError, RuntimeError, OSError):
        # Services and parser errors can include note text, keys and private paths.
        result = {"ok": False, "error": "Job failed. Check the persona, inputs and local services."}
    sys.stdout.write(json.dumps(result) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
