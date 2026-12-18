"""Command-line entry point: `python -m claims.cli [folder]`.

Folder choice: the command-line argument, else `input-folder` from .env, else
`documents/claims_intake`.
"""

import argparse
import sys
from pathlib import Path

from claims.agents.intake_agent import Extractor
from claims.config import ConfigError, load_input_folder, load_settings
from claims.graph import build_graph
from claims.llm import build_extractor

DEFAULT_FOLDER = Path("documents") / "claims_intake"


def _extractor_or_none() -> Extractor | None:
    """Return the AI field extractor, or None (with a note) when no model is configured.

    Without a model, JSON claim files are still read; other files are reported invalid.
    """
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Note: {exc}; only JSON claim files can be read.", file=sys.stderr)
        return None
    return build_extractor(settings.model, settings.api_key)


def main(argv: list[str] | None = None) -> int:
    """Run claim intake on a folder and print the results. Returns the exit code."""
    parser = argparse.ArgumentParser(description="Convert Markdown claim files to JSON.")
    parser.add_argument(
        "folder",
        nargs="?",
        help=(
            "folder with .md claim files (default: 'input-folder' from .env, "
            f"else {DEFAULT_FOLDER.as_posix()})"
        ),
    )
    args = parser.parse_args(argv)
    folder = Path(args.folder) if args.folder else (load_input_folder() or DEFAULT_FOLDER)

    if not folder.is_dir():
        print(f"Error: folder not found: {folder}", file=sys.stderr)
        return 1

    build_graph(_extractor_or_none()).invoke({"folder": str(folder)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
