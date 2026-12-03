"""Which candidates may be benchmarked at all (spec 8.2 step 1, decision 102).

A candidate is refused before any benchmark when its publisher is not in ``policy.yaml``
``model_sources``, it needs ``trust_remote_code``, it is not MLX safetensors, its license is not
accepted, or its tokenizer configuration or chat template differs from the vendor's files.
"""

import hashlib
from dataclasses import dataclass, field

TEMPLATE_FILES = ("tokenizer_config.json", "chat_template.jinja")


@dataclass(frozen=True)
class Candidate:
    """A model as downloaded into quarantine.

    Attributes:
        name: The catalog name.
        repo: ``<publisher>/<model>`` on the configured hub.
        revision: The commit downloaded.
        quant: ``4bit``, ``6bit`` or ``8bit``; each is a separate candidate.
        family_of_origin: The vendor's model family, for the REVIEW independence rule.
        license: The license identifier.
        size_gb: Weights in memory.
        kv_bytes_per_token: KV cache per context token at the planned KV bit width.
        files: File name to SHA-256, the tokenizer files and chat template included.
        fmt: The weight format.
        trust_remote_code: Whether loading needs the model's own code.
    """

    name: str
    repo: str
    revision: str
    quant: str
    family_of_origin: str
    license: str
    size_gb: float
    kv_bytes_per_token: int
    files: dict[str, str] = field(default_factory=dict)
    fmt: str = "mlx-safetensors"
    trust_remote_code: bool = False

    @property
    def publisher(self) -> str:
        """The account that published the repository."""
        return self.repo.split("/", 1)[0]

    def checksum(self) -> str:
        """One SHA-256 over every file's name and hash, templates included (8.2 step 1)."""
        digest = hashlib.sha256()
        for name in sorted(self.files):
            digest.update(f"{name}\0{self.files[name]}\n".encode())
        return digest.hexdigest()


@dataclass(frozen=True)
class SourcePolicy:
    """``policy.yaml`` ``model_sources`` and the accepted licenses."""

    publishers: frozenset[str]
    licenses: frozenset[str]


def admission_problems(
    candidate: Candidate, policy: SourcePolicy, vendor_files: dict[str, str]
) -> list[str]:
    """Why a candidate may not be benchmarked; an empty list admits it."""
    problems = []
    if candidate.publisher not in policy.publishers:
        problems.append(f"publisher {candidate.publisher} is not in model_sources")
    if candidate.trust_remote_code:
        problems.append("trust_remote_code is forbidden")
    if candidate.fmt != "mlx-safetensors":
        problems.append(f"format {candidate.fmt} is not MLX safetensors")
    if candidate.license not in policy.licenses:
        problems.append(f"license {candidate.license} is not accepted")
    for name in TEMPLATE_FILES:
        if candidate.files.get(name) != vendor_files.get(name):
            problems.append(f"{name} differs from the vendor's file")
    return problems
