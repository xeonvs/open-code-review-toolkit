"""Parser definitions shared by local review and the review adapter."""

from __future__ import annotations

import argparse

from ocr_toolkit.analysis_limits import DEFAULT_ANALYSIS_TOKENS, MAX_PLAN_BYTES, MAX_PLAN_LINES

_EXAMPLES = {
    "workspace": "ocr-ci local workspace\nocr-ci local workspace --include-untracked src/new.py\nocr-ci local workspace --analysis --plan PLANS.md",
    "commit": "ocr-ci local commit HEAD\nocr-ci local commit HEAD --analysis=advice",
    "range": "ocr-ci local range main HEAD\nocr-ci local range main HEAD --reuse",
}
OUTPUT_FILES = {"report": "review.md", "result": "review.json", "stderr": "review.stderr"}


def add_analysis_arguments(
    parser: argparse.ArgumentParser, *, reuse: bool, gitlab: bool = False
) -> None:
    group = parser.add_argument_group("Behavior/Impact Analysis")
    group.add_argument(
        "--analysis",
        nargs="?",
        const="on",
        action="append",
        metavar="MODE",
        help=(
            "Investigate the full change (on). Use --analysis=off to disable. "
            "Local modes: --analysis=advice explains the recommendation, "
            "--analysis=auto runs only when recommended."
            + (" With --reuse, auto skips Analysis." if reuse else "")
        ),
    )
    group.add_argument(
        "--plan",
        action="append",
        metavar="FILE",
        help=(
            f"Use --analysis --plan FILE for one UTF-8 Markdown plan "
            f"(up to {MAX_PLAN_BYTES:,} bytes and {MAX_PLAN_LINES:,} lines, API authentication only)."
            + (" With OCR_ANALYSIS=label use --plan FILE alone." if gitlab else "")
        ),
    )
    group.add_argument(
        "--analysis-max-tokens-budget",
        action="append",
        metavar="N",
        help=(
            f"Separate soft token budget (default {DEFAULT_ANALYSIS_TOKENS:,}). "
            "Zero means unlimited for explicit Analysis. "
            + (
                "Auto and label require a positive budget."
                if gitlab
                else "Auto requires a positive budget."
            )
        ),
    )


def configure_parser(parser: argparse.ArgumentParser) -> None:
    parser.description = "\n".join(
        (
            "Examples",
            "  ocr-ci local workspace",
            "  ocr-ci local commit HEAD",
            "  ocr-ci local range main HEAD --reuse",
        )
    )
    commands = parser.add_subparsers(dest="source", required=True)
    for name, description in (
        ("workspace", "Review final tracked edits against HEAD."),
        ("commit", "Review one commit against its first parent."),
        ("range", "Compare an ancestor with a later revision."),
    ):
        command = commands.add_parser(
            name,
            help=description,
            allow_abbrev=False,
            description="Examples\n  " + _EXAMPLES[name].replace("\n", "\n  "),
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="Private reports go to ~/.ocr-toolkit/reports/. Put supported native options after --.",
        )
        if name == "workspace":
            command.add_argument(
                "--include-untracked",
                action="append",
                default=[],
                metavar="PATH",
                help="Include one non-ignored untracked file. Repeat for more files.",
            )
        else:
            if name == "commit":
                command.add_argument("commit", metavar="REV")
            else:
                command.add_argument("base", metavar="BASE")
                command.add_argument("head", metavar="HEAD")
            command.add_argument(
                "--reuse",
                action="store_true",
                help="Reuse eligible reviewed files and resume unfinished work. Stop before model work if file history cannot be prepared.",
            )
        command.add_argument(
            "--preview",
            action="append",
            nargs="?",
            const="text",
            metavar="MODE",
            help="Use --preview or --preview=json to check file selection and budgets without running the model or saving a review.",
        )
        add_analysis_arguments(command, reuse=name != "workspace")
        advanced = command.add_argument_group("Advanced output and diagnostics")
        for key, filename in OUTPUT_FILES.items():
            advanced.add_argument(
                "--" + key, metavar="FILE", help="Choose a fresh destination for " + filename + "."
            )
        advanced.add_argument(
            "--debug-dir", metavar="DIR", help="Write a private diagnostic bundle."
        )
