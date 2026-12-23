"""Command-line interface for review integration and local diagnostics."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from ocr_toolkit import __version__, local_arguments
from ocr_toolkit.dlp_audit import arguments as audit_arguments
from ocr_toolkit.dlp_audit.state import AuditError
from ocr_toolkit.telemetry import cli as telemetry_cli


def build_parser() -> argparse.ArgumentParser:
    """Build the stable top-level parser and subcommand surface."""

    parser = argparse.ArgumentParser(
        prog="ocr-ci",
        description="Code review integration and local diagnostic tools.",
        exit_on_error=False,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    telemetry_cli.configure_parser(
        subparsers.add_parser("telemetry", help="Collect and report on GitLab reviews locally.")
    )
    audit_parser = subparsers.add_parser(
        "dlp-audit",
        help="Run offline DLP audits of local text/code with private reports.",
        description="Local DLP diagnostics with private reports and exact-run comparisons.",
        exit_on_error=False,
    )
    audit_arguments.configure_parser(audit_parser)
    preflight_parser = subparsers.add_parser(
        "preflight", help="Validate review prerequisites and configured access."
    )
    preflight_parser.add_argument(
        "--local", action="store_true", help="Validate standalone local review prerequisites."
    )
    subparsers.add_parser("configure", help="Write the OCR runtime configuration.")
    subparsers.add_parser("mcp-config", help="Write OCR MCP server configuration.")
    local_arguments.configure_parser(
        subparsers.add_parser(
            "local",
            help="Review workspace edits, a commit or a range with private reports.",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            allow_abbrev=False,
        )
    )
    review_parser = subparsers.add_parser(
        "review",
        allow_abbrev=False,
        help="Run OCR with private artifacts and safe failure diagnostics.",
        epilog=(
            "Diagrams: OCR_REVIEW_DIAGRAM_MODE=local requests a standalone private diagram; "
            "unset/on, off and spoiler do not request one with --local. "
            "GitLab on/spoiler request expanded/collapsed output; off disables it."
        ),
    )
    review_parser.add_argument("--result", required=True, help="OCR JSON output path.")
    review_parser.add_argument("--stderr", required=True, help="Full OCR stderr artifact path.")
    local_arguments.add_analysis_arguments(review_parser, reuse=True, gitlab=True)
    review_parser.add_argument(
        "--local", action="store_true", help="Review immutable Git refs and publish local Markdown."
    )
    review_parser.add_argument(
        "--report", help="Fresh local Markdown path (default: --result path plus .md)."
    )
    review_parser.add_argument(
        "--debug-dir", help="Fresh private diagnostic bundle directory (requires --local)."
    )
    review_parser.add_argument(
        "--reuse",
        action="store_true",
        help="Review changed or unfinished files and report the last review of each skipped file. Stop before model work if file history cannot be prepared.",
    )
    review_parser.add_argument(
        "ocr_args", nargs=argparse.REMAINDER, help="OCR review arguments after --."
    )

    post_parser = subparsers.add_parser(
        "post", allow_abbrev=False, help="Publish an OCR result artifact to GitLab."
    )
    post_parser.add_argument(
        # The public GitLab example writes this fixed path inside an isolated CI job.
        "--result",
        default="/tmp/ocr-result.json",  # nosec B108
        help="OCR JSON result path.",
    )
    post_parser.add_argument(
        # The file contains only the current job's OCR stderr and is never shared.
        "--stderr",
        default="/tmp/ocr-stderr.log",  # nosec B108
        help="OCR stderr log path.",
    )
    post_parser.add_argument(
        "--include-analysis",
        action="store_true",
        help="Publish admitted impact analysis in a separate note for this MR revision.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch one public subcommand and return its process exit code."""

    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    native: list[str] = []
    if arguments[:1] == ["local"]:
        if "--" in arguments:
            separator = arguments.index("--")
            native = arguments[separator + 1 :]
            arguments = arguments[:separator]
        # A bare Analysis switch must never consume the following revision.
        arguments = ["--analysis=on" if token == "--analysis" else token for token in arguments]
        if any(token.partition("=")[0] == "--preview" for token in arguments):
            from ocr_toolkit import local_cli

            return local_cli.preview_command(parser, arguments, native)
    try:
        args, remaining = parser.parse_known_args(arguments)
    except (argparse.ArgumentError, AuditError) as exc:
        if arguments[:1] == ["dlp-audit"]:
            return audit_arguments.error_result()
        parser.error(str(exc))
    if remaining:
        if args.command == "dlp-audit":
            return audit_arguments.error_result()
        parser.error("unrecognized arguments: " + " ".join(remaining))
    if args.command == "dlp-audit":
        from ocr_toolkit.dlp_audit import cli as dlp_cli

        return dlp_cli.run(args)
    if args.command == "telemetry":
        return telemetry_cli.run(args)
    if args.command == "preflight":
        from ocr_toolkit import preflight

        return preflight.main(local=True) if args.local else preflight.main()
    if args.command == "configure":
        from ocr_toolkit import configure

        return configure.main()
    if args.command == "mcp-config":
        from ocr_toolkit import mcp_config

        return mcp_config.configure_mcp_servers()
    if args.command in {"review", "local"}:
        from ocr_toolkit import local_cli, review_runner
        from ocr_toolkit.result_diagnostics import (
            EVIDENCE_UNCONFIRMED_EXIT,
            TARGET_HEAD_CHANGED_EXIT,
        )

        try:
            if args.command == "local":
                code = local_cli.run(args, native)
            else:
                tail = args.ocr_args[1:] if args.ocr_args[:1] == ["--"] else args.ocr_args
                ocr_args, plan = local_cli.options(args, tail)
                code = review_runner.run_evidence_review(
                    Path(args.result),
                    Path(args.stderr),
                    ocr_args,
                    **({"local": True} if args.local else {}),
                    **({"report_path": Path(args.report)} if args.report is not None else {}),
                    **({"debug_dir": Path(args.debug_dir)} if args.debug_dir is not None else {}),
                    **({"reuse": True} if args.reuse else {}),
                    **({"plan_path": plan} if plan is not None else {}),
                )
            # Only toolkit admission can select the dedicated rejection code.
            return 2 if code in {EVIDENCE_UNCONFIRMED_EXIT, TARGET_HEAD_CHANGED_EXIT} else code
        except review_runner.RetryTargetReview:
            return TARGET_HEAD_CHANGED_EXIT
        except review_runner.ReviewRunnerNoHandoff as exc:
            print(f"Cannot run Open Code Review: {exc}", file=sys.stderr)
            return os.EX_TEMPFAIL
        except review_runner.ReviewRunnerError as exc:
            if (
                isinstance(exc, review_runner.ReviewRejected)
                and exc.reason == "evidence-use-unconfirmed"
            ):
                return EVIDENCE_UNCONFIRMED_EXIT
            if not isinstance(exc, review_runner.ReviewRejected):
                print(f"Cannot run Open Code Review: {exc}", file=sys.stderr)
            return 2
    if args.command == "post":
        from ocr_toolkit.common.posting_timing import measure_posting

        with measure_posting():
            from ocr_toolkit.posting.workflow import main as posting_main

            return posting_main(
                [args.result, args.stderr],
                **({"include_analysis": True} if args.include_analysis else {}),
            )
    raise AssertionError(f"unhandled command: {args.command}")
