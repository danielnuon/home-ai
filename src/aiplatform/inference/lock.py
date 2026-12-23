"""The ``models.lock`` file (spec 22.5): its format, loader, writer and checks.

The file is written in JSON. JSON is a subset of YAML 1.2, so the file is still the YAML document
22.5 describes, and the standard library reads it with no parser dependency (decision 213). The
field names follow 22.5; three fields are added because the checks need them: a catalog entry's
``kv_bytes_per_token`` and ``family_of_origin`` drive the memory and independence checks, and
``plan.status`` says whether the plan is measured or a placeholder.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from aiplatform.inference.families import GB, POOL_BYTES, SPECS, Family

PROMPT_CACHE_BYTES = 4 * GB
"""In-memory prompt caches inside the pool (``models.cache.memory_gb``, 8.5)."""

FALLBACK_MAX_BYTES = 10 * GB
"""The fallback model is the smallest that passes CONVERSE and EXTRACT within about 10GB (8.3)."""


@dataclass(frozen=True)
class CatalogEntry:
    """One candidate that passed at least one family's gates (22.5)."""

    repo: str
    revision: str
    sha256: str
    quant: str
    family_of_origin: str
    license: str
    size_gb: float
    path: str
    kv_bytes_per_token: int = 0


@dataclass(frozen=True)
class Assignment:
    """A family's model and the measured settings that justified it (22.5, 8.8, 8.9)."""

    model: str
    score: float = 0.0
    decode_tps: float = 0.0
    engine: str = "mlx-lm"
    kv_bits: int = 8
    context_target: int = 0
    reasoning: str = "off"
    speculative: str = "off"
    ttc_candidates: int = 1
    strong_model: str = ""
    """The difficulty router's T2: the best other local model that passed the gates (8.10)."""


@dataclass(frozen=True)
class PlanInfo:
    """Which selector plan the lock came from (22.5)."""

    cdr_id: str
    in_effect_at: str
    expected_switches_per_day: float
    batch_streams: int = 2
    status: str = "placeholder"


@dataclass
class ModelsLock:
    """The whole ``models.lock``."""

    catalog: dict[str, CatalogEntry]
    assignments: dict[Family, Assignment]
    resident_set: list[str]
    specialists: list[str]
    fallback: str
    plan: PlanInfo
    pins: dict[str, str] = field(default_factory=dict)
    engines: dict[str, Any] = field(default_factory=dict)
    """SPEECH, IMAGE and VIDEO name engines, not catalog models; kept as written (22.5)."""

    def model_for(self, family: Family) -> str:
        """The catalog name assigned to ``family``."""
        return self.assignments[family].model

    def context_for(self, family: Family) -> int:
        """The family's measured context target, or its floor from 8.2."""
        return self.assignments[family].context_target or SPECS[family].context_target


def to_json(lock: ModelsLock) -> dict[str, Any]:
    """The lock as the JSON object written to disk."""
    return {
        "catalog": {name: asdict(entry) for name, entry in lock.catalog.items()},
        "assignments": {str(fam): asdict(a) for fam, a in lock.assignments.items()},
        "resident_set": lock.resident_set,
        "specialists": lock.specialists,
        "fallback": {"model": lock.fallback, "path": lock.catalog[lock.fallback].path},
        "pins": lock.pins,
        "engines": lock.engines,
        "plan": asdict(lock.plan),
    }


def from_json(data: dict[str, Any]) -> ModelsLock:
    """Read a lock from its JSON object; unknown families are refused."""
    return ModelsLock(
        catalog={name: CatalogEntry(**entry) for name, entry in data["catalog"].items()},
        assignments={Family(fam): Assignment(**a) for fam, a in data["assignments"].items()},
        resident_set=list(data["resident_set"]),
        specialists=list(data["specialists"]),
        fallback=data["fallback"]["model"],
        pins=dict(data.get("pins", {})),
        engines=dict(data.get("engines", {})),
        plan=PlanInfo(**data["plan"]),
    )


def load(path: Path) -> ModelsLock:
    """Load and check ``models.lock``; a lock that fails a check is refused."""
    lock = from_json(json.loads(path.read_text()))
    problems = check(lock)
    if problems:
        raise ValueError(f"{path}: " + "; ".join(problems))
    return lock


def dump(lock: ModelsLock, path: Path) -> None:
    """Write the lock atomically, so a reader never sees half a file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(to_json(lock), indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def model_bytes(lock: ModelsLock, name: str) -> int:
    """A catalog model's weights in bytes."""
    return int(lock.catalog[name].size_gb * GB)


def kv_bytes(lock: ModelsLock, name: str) -> int:
    """The KV budget a model needs at the longest context of the families it serves.

    A model serves a family when it is its ``model`` or its ``strong_model``.
    """
    served = [fam for fam, a in lock.assignments.items() if name in (a.model, a.strong_model)]
    longest = max((lock.context_for(fam) for fam in served), default=0)
    entry = lock.catalog.get(name)
    if entry is None:
        return 0
    return longest * entry.kv_bytes_per_token


def footprint(lock: ModelsLock, names: list[str]) -> int:
    """Weights plus KV budgets for a set of models, plus the prompt-cache budget."""
    return sum(model_bytes(lock, n) + kv_bytes(lock, n) for n in set(names)) + PROMPT_CACHE_BYTES


def check(lock: ModelsLock, *, review_independent: bool = False) -> list[str]:
    """Every rule in 8.2 step 5 and 8.3 that a lock must meet; an empty list means it passes."""
    problems = _missing_names(lock)
    if problems:
        return problems
    for fam in (Family.CONVERSE, Family.EMBED):
        if lock.model_for(fam) not in lock.resident_set:
            problems.append(f"the {fam} model must be resident (8.2 step 4)")
    if footprint(lock, lock.resident_set) > POOL_BYTES:
        problems.append("the resident set and its KV budgets exceed the 42GB pool (8.3)")
    embed = lock.model_for(Family.EMBED)
    problems += [
        f"mode S with {name} exceeds the 42GB pool (8.3)"
        for name in lock.specialists
        if footprint(lock, [name, embed]) > POOL_BYTES
    ]
    if model_bytes(lock, lock.fallback) > FALLBACK_MAX_BYTES:
        problems.append("the fallback model is over about 10GB (8.3)")
    return problems + review_problems(lock, review_independent=review_independent)


def review_problems(lock: ModelsLock, *, review_independent: bool) -> list[str]:
    """REVIEW reuses CODE by default, and differs in family when the option is on (8.2 step 5)."""
    review = lock.model_for(Family.REVIEW)
    if not review_independent:
        if review != lock.model_for(Family.CODE):
            return ["REVIEW must reuse the CODE model while models.review.independent is off"]
        return []
    origin = lock.catalog[review].family_of_origin
    others = {
        lock.catalog[lock.model_for(f)].family_of_origin for f in (Family.CODE, Family.REASON)
    }
    if origin in others:
        return ["REVIEW must come from a different model family than CODE and REASON"]
    return []


def _missing_names(lock: ModelsLock) -> list[str]:
    """Every name the lock uses must be in its catalog, and the core families assigned."""
    problems = [
        f"family {fam} is not assigned"
        for fam in (Family.CONVERSE, Family.EMBED, Family.CODE, Family.REVIEW, Family.REASON)
        if fam not in lock.assignments
    ]
    used = [a.model for a in lock.assignments.values()]
    used += [a.strong_model for a in lock.assignments.values() if a.strong_model]
    used += lock.resident_set + lock.specialists + [lock.fallback] + list(lock.pins.values())
    problems += [f"{name} is not in the catalog" for name in used if name not in lock.catalog]
    return sorted(set(problems))
