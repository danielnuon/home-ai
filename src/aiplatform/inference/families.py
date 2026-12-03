"""Task families, their gates and their token settings (spec 8.2, 8.8.2).

The values marked [DEFAULT] in the spec are the starting values here; the selector's plan
replaces the measured ones (decision 213).
"""

from dataclasses import dataclass
from enum import StrEnum

GB = 1024**3

POOL_BYTES = 42 * GB
"""The MLX pool (8.3). Nothing the arbiter loads may take it past this."""

WIRED_LIMIT_FLOOR_BYTES = 43 * GB
"""Below this GPU working-set limit the boot job sets ``iogpu.wired_limit_mb`` (8.4)."""

WIRED_LIMIT_MB = 44032
"""The value the boot job sets (8.4)."""


class Family(StrEnum):
    """The task families of 8.2."""

    CONVERSE = "CONVERSE"
    REASON = "REASON"
    CODE = "CODE"
    REVIEW = "REVIEW"
    EXTRACT = "EXTRACT"
    WRITE = "WRITE"
    VISION = "VISION"
    EMBED = "EMBED"


@dataclass(frozen=True)
class FamilySpec:
    """What a family needs from its model (8.2) and how many tokens it may spend (8.8.2).

    Attributes:
        min_decode_tps: The decode gate in tokens per second; 0 for batch-only families.
        context_target: The context floor in tokens; the selector may raise it (decision 87).
        output_cap: The answer cap, excluding reasoning (``models.tokens.output_cap``).
        reasoning_ceiling: The thinking budget until measured (``models.tokens.reasoning``).
        batch: Whether the family's work runs in batch windows (8.5).
    """

    min_decode_tps: float
    context_target: int
    output_cap: int
    reasoning_ceiling: int
    batch: bool = False


SPECS: dict[Family, FamilySpec] = {
    Family.CONVERSE: FamilySpec(25, 32_768, 1_536, 1_024),
    Family.REASON: FamilySpec(12, 32_768, 4_096, 8_192, batch=True),
    Family.CODE: FamilySpec(15, 32_768, 8_192, 4_096, batch=True),
    Family.REVIEW: FamilySpec(12, 32_768, 3_072, 4_096, batch=True),
    Family.EXTRACT: FamilySpec(30, 16_384, 1_024, 0),
    Family.WRITE: FamilySpec(15, 16_384, 4_096, 0),
    Family.VISION: FamilySpec(0, 16_384, 1_024, 0, batch=True),
    Family.EMBED: FamilySpec(0, 8_192, 0, 0),
}

INTERACTIVE = frozenset({Family.CONVERSE, Family.EXTRACT, Family.WRITE})
"""Families that never get test-time attempts (8.9.1)."""

BATCH_FAMILIES = frozenset({Family.CODE, Family.REVIEW, Family.REASON})
"""Families ranked by ``selector.objective`` (8.2 step 4)."""
