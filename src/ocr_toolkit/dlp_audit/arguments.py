"""Source-free audit argument handling without loading the scanner."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NoReturn

from .state import AuditError

LABELS = frozenset({"expected-protection", "confirmed-benign", "conservative-ambiguity"})


class Parser(argparse.ArgumentParser):
    """Never echo rejected operator arguments or paths into console errors."""

    def error(self, _message: str) -> NoReturn:
        raise AuditError("invalid command arguments; use --help")


def configure_parser(result: argparse.ArgumentParser) -> None:
    """Register the local audit commands in the owning CLI or focused parser."""

    result.add_argument("--state-dir", type=Path, required=True)
    sub = result.add_subparsers(dest="operation", required=True, parser_class=Parser)
    scanning = sub.add_parser("scan", help="capture selected sources or replay a captured corpus")
    selection = scanning.add_mutually_exclusive_group(required=True)
    selection.add_argument("--git-ref")
    selection.add_argument("--files-from0", type=Path)
    selection.add_argument("--stdin", action="store_true")
    selection.add_argument("--snapshot")
    scanning.add_argument("--root", type=Path)
    scanning.add_argument(
        "--metadata-only",
        action="store_true",
        help="bind original file bytes without copying sources",
    )
    scanning.add_argument(
        "--seconds", type=int, default=900, choices=range(1, 86_401), metavar="1..86400"
    )
    scanning.add_argument(
        "--file-seconds", type=int, default=60, choices=range(1, 3601), metavar="1..3600"
    )
    scanning.add_argument(
        "--git-seconds", type=int, default=120, choices=range(1, 3601), metavar="1..3600"
    )
    comparison = sub.add_parser("compare", help="compare two complete runs on the same corpus")
    comparison.add_argument("before")
    comparison.add_argument("after")
    annotation = sub.add_parser(
        "annotate", help="classify exact rejected identities without suppressing scanning"
    )
    annotation.add_argument("run")
    annotation.add_argument("--label", choices=sorted(LABELS), required=True)
    annotation.add_argument("--hit", action="append", required=True)
    removal = sub.add_parser(
        "cleanup", help="delete owned raw source snapshots, retain source-free evidence"
    )
    removal.add_argument("corpus")


def error_result() -> int:
    """Emit one source-free failure at either parser or execution boundary."""

    print('{"error":"audit invalid or incomplete; no source values emitted"}', file=sys.stderr)
    return 2
