"""Run the toolkit-owned repository evidence and optional context MCP server."""

import argparse
import os
import sys
from io import TextIOWrapper
from pathlib import Path

from ocr_toolkit.context.dlp import dlp_mode
from ocr_toolkit.evidence.actions import PROBE_DIRECTORY_ENV
from ocr_toolkit.evidence.artifacts import repository_artifacts
from ocr_toolkit.evidence.mcp import serve


def main() -> int:
    """Serve the fixed private evidence store for the current repository."""

    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--artifact-root", type=Path)
    parser.add_argument("--context-store", type=Path)
    parser.add_argument("--context-run-id", default="")
    parser.add_argument("--context-policy-digest", default="")
    parser.add_argument("--dlp-enabled", choices=("true", "false"), default="true")
    parser.add_argument("--diagram-run-id", default="")
    arguments = parser.parse_args()
    # JSON-RPC is UTF-8 on the wire, independent of the runner's locale.
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="strict")
    try:
        if arguments.artifact_root is not None and not arguments.artifact_root.is_absolute():
            parser.error("artifact root must be absolute")
        artifacts = repository_artifacts(arguments.artifact_root)
        receipt = artifacts.action_receipt
        if probe := os.environ.pop(PROBE_DIRECTORY_ENV, ""):
            if not probe.startswith(".probe-") or Path(probe).name != probe:
                parser.error("invalid private probe directory")
            directory = artifacts.directory / probe
            if directory.is_symlink() or not directory.is_dir():
                parser.error("private probe directory is unavailable")
            receipt = directory / receipt.name
    except (OSError, RuntimeError):
        parser.error("private review paths are unavailable")
    with dlp_mode(arguments.dlp_enabled == "true"):
        return serve(
            artifacts.store,
            action_receipt_path=receipt,
            context_path=arguments.context_store,
            context_run_id=arguments.context_run_id,
            context_policy_digest=arguments.context_policy_digest,
            diagram_path=artifacts.diagram if arguments.diagram_run_id else None,
            diagram_run_id=arguments.diagram_run_id,
        )


if __name__ == "__main__":
    raise SystemExit(main())
