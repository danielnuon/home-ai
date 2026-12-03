"""Command line: render or check the Colima config (spec 22.11).

python -m aiplatform.isolation render [--data-root DIR] [--policy FILE]
python -m aiplatform.isolation check PATH [--data-root DIR] [--policy FILE]
"""

import argparse
import sys
from pathlib import Path

from aiplatform.isolation.colima import ColimaSettings, check_config, render_config
from aiplatform.isolation.paths import DataRoot, choose_data_root
from aiplatform.policy import DEFAULT_PATH, load_policy


def main(argv: list[str] | None = None) -> int:
    """Render to stdout, or check a file and print each problem (exit 1 if any)."""
    parser = argparse.ArgumentParser(prog="aiplatform.isolation")
    parser.add_argument("action", choices=["render", "check"])
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--policy", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--data-root", type=Path)
    args = parser.parse_args(argv)
    root = DataRoot(args.data_root) if args.data_root else choose_data_root()
    settings = ColimaSettings(load_policy(args.policy), root)
    if args.action == "render":
        sys.stdout.write(render_config(settings))
        return 0
    problems = check_config(args.path or Path.home() / ".colima/default/colima.yaml", settings)
    for problem in problems:
        sys.stderr.write(problem + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
