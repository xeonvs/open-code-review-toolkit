"""Entry points for authenticated collection and independent offline rendering."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from ocr_toolkit.common.language import resolve_review_language
from ocr_toolkit.telemetry.state import (
    SNAPSHOT,
    TelemetryError,
    private_directory,
    read_snapshot,
    save_report,
    save_snapshot,
)


def configure_parser(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="telemetry_action", required=True)
    collect = actions.add_parser("collect", help="Read GitLab through the active glab context.")
    report = actions.add_parser("report", help="Render private HTML and aggregate JSON offline.")
    for action in (collect, report):
        action.add_argument(
            "--state-dir", type=Path, help="Private physical directory outside Git worktrees."
        )
        action.add_argument(
            "--no-costs", action="store_true", help="Omit pricing and cost information."
        )
    collect.add_argument(
        "--from",
        dest="start",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="First date inclusive (default: 2026-11-01).",
    )
    collect.add_argument(
        "--to",
        dest="end",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="Last date inclusive (default: today in UTC).",
    )
    collect.add_argument("--bot", help="Exact GitLab username (default: mr.bot).")
    collect.add_argument(
        "--job-name",
        action="append",
        help="Review job name, repeatable (default: open_code_review).",
    )
    collect.add_argument(
        "--project", action="append", help="Exact GitLab project ID or namespace/path, repeatable."
    )
    collect.add_argument(
        "--update", action="store_true", help="Refresh the existing snapshot in its original scope."
    )
    collect.add_argument(
        "--quiet-after",
        type=int,
        metavar="DAYS",
        help="With --update, skip inactive complete merged or closed MRs. Late feedback may be missing.",
    )
    collect.add_argument(
        "--job-timings",
        action="store_true",
        help="Read verified review job traces for timings and stopped or refused review spend.",
    )
    collect.add_argument(
        "--assume-model", metavar="ID", help="Model to price reviews without a recorded model."
    )
    collect.add_argument(
        "--assume-model-since",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="First UTC publication date for the assumption, inclusive.",
    )
    collect.add_argument(
        "--assume-model-until",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="Last UTC publication date for the assumption, inclusive.",
    )
    report.add_argument(
        "--lang",
        metavar="LANGUAGE",
        help="English or Russian name or language tag. Overrides OCR_REVIEW_LANGUAGE.",
    )
    report.add_argument(
        "--anonymize", action="store_true", help="Use report-local labels and omit MR links."
    )


def _language(explicit: str | None) -> str:
    from .presentation.labels import DEFAULT_LANGUAGE, language_code

    code = language_code(resolve_review_language(explicit))
    if code is None:
        print("Telemetry report language unavailable; using English.", file=sys.stderr)
    return code or DEFAULT_LANGUAGE


def _collect(directory: int, args: argparse.Namespace) -> None:
    from ocr_toolkit.telemetry.assumptions import read_assumption
    from ocr_toolkit.telemetry.checkpoint import Checkpoint
    from ocr_toolkit.telemetry.collection import collect
    from ocr_toolkit.telemetry.prices import capture_prices

    if not args.update and SNAPSHOT in os.listdir(directory):
        raise TelemetryError("A snapshot already exists. Use --update or a fresh --state-dir.")
    previous = read_snapshot(directory) if args.update else None
    bounds = (args.assume_model_since, args.assume_model_until)
    if args.assume_model is not None:
        if args.no_costs:
            raise TelemetryError("An operator model assumption requires cost collection.")
        assumption = read_assumption(
            {
                "model": args.assume_model,
                "since": bounds[0].isoformat() if bounds[0] else None,
                "until": bounds[1].isoformat() if bounds[1] else None,
            }
        )
        if assumption is None:
            raise TelemetryError("Specify a valid model identifier and ordered UTC date bounds.")
    elif any(bounds):
        raise TelemetryError("Assumption date bounds require --assume-model.")
    else:
        assumption = read_assumption(previous.get("assumed_model")) if previous else None
    if previous and any(
        "source_note_id" not in review for row in previous["records"] for review in row["reviews"]
    ):
        raise TelemetryError(
            "This snapshot lacks review note IDs. Use report offline or collect into a new state directory."
        )
    checkpoint = Checkpoint(directory)
    if previous and checkpoint.header.get("started") == previous["scope"]["updated_at"]:
        checkpoint.finish()
        checkpoint = Checkpoint(directory)
    scope = previous["scope"] if previous else {}
    start = args.start or date.fromisoformat(scope.get("start", "2026-11-01"))
    rolling = args.end is None and (previous is None or previous.get("rolling_end", False))
    end = args.end or (datetime.now(UTC).date() if rolling else date.fromisoformat(scope["end"]))
    if rolling and checkpoint.header:
        end = date.fromisoformat(checkpoint.header["identity"]["end"])
    if start > end:
        raise TelemetryError("The start date must be on or before the end date.")
    if (end - start).days >= 10_000:
        raise TelemetryError("Select a period of at most 10,000 days.")
    if previous and any((args.start, args.bot, args.project, args.job_name)):
        raise TelemetryError(
            "An update reuses the original bot, start date, projects and job names."
        )
    if previous and end < date.fromisoformat(scope["end"]):
        raise TelemetryError("An update cannot shorten the snapshot period.")
    try:
        snapshot = collect(
            previous=previous,
            checkpoint=checkpoint,
            rolling=rolling,
            projects=args.project or [],
            bot=args.bot or scope.get("bot", "mr.bot"),
            job_names=args.job_name or scope.get("job_names", ["open_code_review"]),
            collect_model=not args.no_costs,
            assumed_model=assumption,
            collect_timings=args.job_timings,
            quiet_after=args.quiet_after,
            start=start.isoformat(),
            end=end.isoformat(),
        )
    except TelemetryError:
        if checkpoint.header:
            print(
                f"Completed merge requests in checkpoint: {checkpoint.completed}.", file=sys.stderr
            )
        raise
    snapshot["rolling_end"] = rolling
    snapshot["costs_enabled"] = not args.no_costs
    models = {
        model
        for record in snapshot["records"]
        for review in record["reviews"]
        if isinstance(model := review.get("model"), str) and model
    }
    models.update(
        model
        for project in snapshot["projects"]
        if isinstance(model := project.get("cost_model"), str) and model
    )
    if assumption is not None:
        models.add(assumption.model)
    lookup = not args.no_costs and bool(models)
    prices, captured = capture_prices() if lookup else (None, None)
    if prices is None and lookup:
        if previous and previous.get("prices"):
            prices, captured = previous["prices"], previous["prices_at"]
            print("Price catalog unavailable; keeping the dated snapshot.", file=sys.stderr)
        else:
            print("Price catalog unavailable; token usage remains available.", file=sys.stderr)
    selected_prices = {model: prices[model] for model in models if prices and model in prices}
    snapshot.update(prices=selected_prices or None, prices_at=captured if selected_prices else None)
    save_snapshot(directory, snapshot)
    if checkpoint.header:
        checkpoint.finish()
    print(
        f"Snapshot saved. Projects: {len(snapshot['projects'])}. Merge requests: {len(snapshot['records'])}."
    )


def run(args: argparse.Namespace) -> int:
    directory = (
        args.state_dir
        or Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        / "ocr-toolkit/telemetry"
    )
    collecting = args.telemetry_action == "collect"
    try:
        try:
            directory = directory.expanduser().absolute()
        except RuntimeError:
            raise TelemetryError("Cannot resolve the telemetry state directory.") from None
        if (not collecting or args.update) and not directory.exists():
            raise TelemetryError("Telemetry snapshot is unavailable. Run telemetry collect first.")
        with private_directory(directory, create=collecting and not args.update) as fd:
            if collecting:
                _collect(fd, args)
            else:
                from ocr_toolkit.telemetry.presentation import build_report

                snapshot: dict[str, Any] = read_snapshot(fd)
                lang = _language(args.lang)
                html, report = build_report(
                    snapshot,
                    lang=lang,
                    anonymize=args.anonymize,
                    costs=not args.no_costs and snapshot["costs_enabled"],
                )
                name = save_report(fd, html, report, lang)
                print(directory / name)
    except FileNotFoundError:
        print("Telemetry snapshot is unavailable. Run telemetry collect first.", file=sys.stderr)
        return 2
    except TelemetryError as exc:
        print(str(exc), file=sys.stderr)
        for note in getattr(exc, "__notes__", ()):
            print(note, file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
        print(
            "Cannot process telemetry. Check the private directory, snapshot and collection configuration.",
            file=sys.stderr,
        )
        return 2
    return 0
