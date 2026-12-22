"""Write the coding CLI's config into the sandbox image build folder (spec v2 §4.6).

The image carries the config at :data:`IMAGE_PATH`. ``run.py`` generates the same text again at
every job start and refuses a container whose copy differs in any byte. The coding agent gets
no tool-server grants: its only tool is the sandbox shell, so ``grants`` is empty by policy. Run
this with any Python 3.12 before ``docker build`` (stdlib only):

    python <repo>/scripts/local-coder/image/write_cli_config.py image/cli-config.json

With no path, the config goes to standard output, which is what ``run.py`` compares against.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from aiplatform.isolation.cli_config import generate

CLI = "mini-swe-agent"
MODEL = "mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit"
"""Must equal ``run.py``'s ``MODEL``; ``run.py`` passes its own, so a mismatch refuses the job."""
ENDPOINT = "http://worker-shim/v1"
"""The model endpoint as the CLI names it. mini-swe-agent calls the shim from the host."""
IMAGE_PATH = "/etc/aiplatform/cli-config.json"


def expected(model: str = MODEL) -> str:
    """The config text the image must carry for ``model``.

    Args:
        model: The model name the coding agent asks for.

    Returns:
        Canonical JSON from :func:`aiplatform.isolation.cli_config.generate`.
    """
    return generate(CLI, model_endpoint=ENDPOINT, model=model, grants=())


def main(argv: list[str]) -> None:
    """Write the config to ``argv[0]``, or print it when no path is given.

    Args:
        argv: Optional ``--model NAME`` and an optional output path.
    """
    model = MODEL
    if argv[:1] == ["--model"] and len(argv) > 1:
        model, argv = argv[1], argv[2:]
    text = expected(model)
    if argv:
        Path(argv[0]).write_text(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main(sys.argv[1:])
