"""A small stand-in world for the inference tests: a lock, an engine and a role table."""

from aiplatform.inference.arbiter import IMAGE, Arbiter, ArbiterSettings
from aiplatform.inference.engine import MockEngine, MockModel
from aiplatform.inference.families import GB, Family
from aiplatform.inference.lock import Assignment, CatalogEntry, ModelsLock, PlanInfo

KV = 20 * 1024

SIZES = {"conv": 20.0, "embed": 0.5, "coder": 18.0, "gemma": 15.0, "small": 5.0}
ORIGINS = {"conv": "qwen", "embed": "qwen", "coder": "qwen", "gemma": "gemma", "small": "qwen"}

ROLES = {
    "Atlas": Family.CONVERSE,
    "ENG-1": Family.CODE,
    "QA-3": Family.REVIEW,
    "ARC-1": Family.REASON,
    "triage": Family.EXTRACT,
}


def entry(name: str) -> CatalogEntry:
    """A catalog entry for a stand-in model."""
    return CatalogEntry(
        repo=f"vendor/{name}",
        revision="0" * 40,
        sha256="0" * 64,
        quant="4bit",
        family_of_origin=ORIGINS[name],
        license="apache-2.0",
        size_gb=SIZES[name],
        path=f"/Volumes/Data/models/{name}",
        kv_bytes_per_token=0 if name == "embed" else KV,
    )


def make_lock() -> ModelsLock:
    """CONVERSE on ``conv`` (resident, also REASON and EXTRACT); CODE and REVIEW on ``coder``."""
    a = Assignment
    return ModelsLock(
        catalog={n: entry(n) for n in SIZES},
        assignments={
            Family.CONVERSE: a("conv"),
            Family.EMBED: a("embed"),
            Family.REASON: a("conv", reasoning="low", strong_model="coder"),
            Family.EXTRACT: a("conv"),
            Family.WRITE: a("conv"),
            Family.CODE: a("coder"),
            Family.REVIEW: a("coder"),
            Family.VISION: a("gemma"),
        },
        resident_set=["conv", "embed"],
        specialists=["coder", "gemma"],
        fallback="small",
        plan=PlanInfo("CDR-test", "2026-12-03T00:00:00Z", 1.0),
    )


def make_engine(delay: float = 0.0, **overrides: MockModel) -> MockEngine:
    """A stand-in engine holding every model in the lock, plus the image engine."""
    models = {n: MockModel(int(s * GB), kv_bytes_per_token=KV) for n, s in SIZES.items()}
    models[IMAGE] = MockModel(int(12 * GB))
    models.update(overrides)
    return MockEngine(models, token_delay_s=delay)


class Clock:
    """A clock the tests move by hand."""

    def __init__(self) -> None:
        """Start at zero."""
        self.now = 0.0

    def __call__(self) -> float:
        """The current time."""
        return self.now


def make_arbiter(
    engine: MockEngine | None = None, settings: ArbiterSettings | None = None
) -> tuple[Arbiter, MockEngine, Clock]:
    """A started arbiter on the stand-in world."""
    eng = engine or make_engine()
    clock = Clock()
    arbiter = Arbiter(make_lock(), eng, settings, clock)
    arbiter.start()
    return arbiter, eng, clock
