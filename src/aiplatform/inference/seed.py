r"""Write the first ``models.lock`` from a plan and the models on disk (R-28, CDR-0002; spec 22.5).

The plan (``config/models.plan.json``) holds what the selector would decide: the catalog with
sizes and KV per token, the assignments, the resident set, the specialists and the fallback.
This module pins each catalog model to what is actually downloaded on the Mac: the Hugging Face
cache's ``refs/main`` gives the revision and the snapshot folder the path, and the cache's blob
names, which are the SHA-256 of each file, give a hash over the model's files without reading
20GB. The lock is checked (8.2, 8.3) before it is written; a missing model or a failed check
writes nothing.

Run on the Mac, as root, by ``scripts/install/install.sh`` (Phase 2)::

    python -m aiplatform.inference.seed --plan config/models.plan.json \
        --hf-home /Users/owner/hf --out /etc/aiplatform/models.lock
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from aiplatform.inference import lock as lockfile

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class MissingModel(LookupError):
    """A model in the plan is not in the Hugging Face cache."""


def snapshot(hf_home: Path, repo: str) -> tuple[str, Path]:
    """The revision and snapshot folder of ``repo`` in the cache under ``hf_home``.

    Args:
        hf_home: The ``HF_HOME`` the models were downloaded with.
        repo: ``org/name``.

    Returns:
        The commit the cache's ``main`` points at, and its snapshot folder.

    Raises:
        MissingModel: The model is not downloaded.
    """
    folder = hf_home / "hub" / ("models--" + repo.replace("/", "--"))
    ref = folder / "refs" / "main"
    if not ref.is_file():
        raise MissingModel(f"{repo} is not downloaded under {hf_home}")
    revision = ref.read_text().strip()
    path = folder / "snapshots" / revision
    if not (path / "config.json").exists():
        raise MissingModel(f"{repo} at {revision} is incomplete under {hf_home}")
    return revision, path


def files_sha256(path: Path) -> str:
    """One SHA-256 over the snapshot's files, from the cache's content-addressed blob names.

    A file that is not a link to a SHA-256-named blob (a small file stored by its git hash) is
    hashed directly.
    """
    digest = hashlib.sha256()
    for item in sorted(p for p in path.rglob("*") if p.is_file()):
        blob = item.resolve().name
        file_hash = blob if _SHA256.match(blob) else hashlib.sha256(item.read_bytes()).hexdigest()
        digest.update(f"{item.relative_to(path)}:{file_hash}\n".encode())
    return digest.hexdigest()


def seed(plan: dict[str, Any], hf_homes: list[Path]) -> lockfile.ModelsLock:
    """The lock for ``plan``, pinned to the downloaded models.

    Args:
        plan: The plan's JSON object.
        hf_homes: Caches to look in, first match wins.

    Returns:
        The checked lock.

    Raises:
        MissingModel: A model is not downloaded in any of the caches.
        ValueError: The lock fails a check of 8.2 or 8.3.
    """
    catalog = {}
    for name, entry in plan["catalog"].items():
        found = None
        for home in hf_homes:
            try:
                found = snapshot(home, entry["repo"])
                break
            except MissingModel:
                continue
        if found is None:
            raise MissingModel(f"{entry['repo']} ({name}) is not downloaded")
        revision, path = found
        catalog[name] = entry | {
            "revision": revision,
            "sha256": files_sha256(path),
            "path": str(path),
        }
    data = {key: value for key, value in plan.items() if not key.startswith("_")}
    data["catalog"] = catalog
    data["fallback"] = {"model": plan["fallback"], "path": catalog[plan["fallback"]]["path"]}
    result = lockfile.from_json(data)
    problems = lockfile.check(result)
    if problems:
        raise ValueError("; ".join(problems))
    return result


def main(argv: list[str] | None = None) -> int:
    """Write the lock; exit 1 with the reason when a model is missing or a check fails."""
    parser = argparse.ArgumentParser(prog="python -m aiplatform.inference.seed")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--hf-home", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = seed(json.loads(args.plan.read_text()), args.hf_home)
    except (MissingModel, ValueError) as exc:
        sys.stderr.write(f"models.lock not written: {exc}\n")
        return 1
    lockfile.dump(result, args.out)
    sys.stdout.write(f"wrote {args.out} ({len(result.catalog)} models, {result.plan.cdr_id})\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
