"""Public local source selection and fresh private report ownership."""

from __future__ import annotations

import argparse
import os
import secrets
import stat
import sys
import unicodedata
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from ocr_toolkit import review_analysis, review_runner
from ocr_toolkit.common.filesystem import open_private_parent_directory, same_file_identity
from ocr_toolkit.evidence.artifacts import ReviewRunBusy, repository_artifacts
from ocr_toolkit.evidence.repository import RepositoryEvidenceError
from ocr_toolkit.evidence.workspace import capture_workspace
from ocr_toolkit.providers.local import FreshLocalOutputs, prepare_local_report_path
from ocr_toolkit.review_signals import ReviewRunnerError

_EXAMPLES = {
    "workspace": "ocr-ci local workspace\nocr-ci local workspace --include-untracked src/new.py\nocr-ci local workspace --analysis --plan PLANS.md",
    "commit": "ocr-ci local commit HEAD\nocr-ci local commit HEAD --analysis=advice",
    "range": "ocr-ci local range main HEAD\nocr-ci local range main HEAD --reuse",
}
_FILES = {"report": "review.md", "result": "review.json", "stderr": "review.stderr"}
_UNSAFE = (
    "Local outputs require fresh, separate physical paths outside the checkout and recovery state."
)


def add_analysis_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("Behavior/Impact Analysis")
    group.add_argument(
        "--analysis",
        nargs="?",
        const="on",
        action="append",
        metavar="MODE",
        help="Investigate the full change. Use --analysis=off to disable. Locally, --analysis=advice explains impact and --analysis=auto needs a positive budget.",
    )
    group.add_argument(
        "--plan",
        action="append",
        metavar="FILE",
        help="Use --analysis --plan FILE to compare against one Markdown plan (API authentication only).",
    )
    group.add_argument(
        "--analysis-max-tokens-budget",
        action="append",
        metavar="N",
        help="Separate soft token budget. Zero means unlimited for explicit Analysis.",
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
                help="Reuse eligible reviewed files and resume unfinished work.",
            )
        add_analysis_arguments(command)
        advanced = command.add_argument_group("Advanced output and diagnostics")
        for key, filename in _FILES.items():
            advanced.add_argument(
                "--" + key, metavar="FILE", help="Choose a fresh destination for " + filename + "."
            )
        advanced.add_argument(
            "--debug-dir", metavar="DIR", help="Write a private diagnostic bundle."
        )


def options(args: argparse.Namespace, native: list[str]) -> tuple[list[str], str | None]:
    """Normalize Analysis in one place, preserving duplicates for rejection."""
    for token in native:
        name = token.partition("=")[0]
        if name in {"--continue-local", "--incremental"}:
            raise ReviewRunnerError("This option was removed. Use --reuse before --.")
        if name in {"--plan", "--reuse", "--include-untracked"}:
            raise ReviewRunnerError("Put toolkit options before the native -- separator.")
    combined = list(native)
    for mode in args.analysis or ():
        combined.append("--analysis" if mode == "on" else "--analysis=" + mode)
    for budget in args.analysis_max_tokens_budget or ():
        combined.extend(("--analysis-max-tokens-budget", budget))
    plan = None
    if args.plan:
        if len(args.plan) != 1:
            raise ReviewRunnerError("--plan must be provided at most once")
        plan = args.plan[0]
    return combined, plan


def _check_private(fd: int) -> os.stat_result:
    info = os.fstat(fd)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError(_UNSAFE)
    return info


@contextmanager
def _report_directory(home: Path) -> Iterator[Path]:
    """Pin each owner-only component and verify the delivered run directory."""
    with ExitStack() as stack:
        parent, _ = open_private_parent_directory(home / ".ocr-toolkit", create=False)
        stack.callback(os.close, parent)
        folder = home
        for component in (".ocr-toolkit", "reports", secrets.token_hex(12)):
            try:
                os.mkdir(component, mode=0o700, dir_fd=parent)
            except FileExistsError:
                if component not in {".ocr-toolkit", "reports"}:
                    raise
            parent = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            stack.callback(os.close, parent)
            original = _check_private(parent)
            folder /= component
        try:
            yield folder
        finally:
            current, _ = open_private_parent_directory(folder / "review.md", create=False)
            stack.callback(os.close, current)
            if not same_file_identity(original, _check_private(current)):
                raise ValueError(_UNSAFE)


def _comparison_path(path: Path) -> Path:
    # Refuse ambiguous destinations even on volumes that fold case or Unicode.
    return Path(unicodedata.normalize("NFD", str(path.resolve())).casefold())


def _paths(args: argparse.Namespace, stack: ExitStack) -> tuple[dict[str, Path], Path | None]:
    root = Path.cwd()
    if not os.path.lexists(root / ".git"):
        raise ReviewRunnerError("Run ocr-ci local from the Git worktree root.")
    artifacts = repository_artifacts(root)
    home = Path.home()
    if not home.is_absolute() or ".." in home.parts:
        raise ValueError(_UNSAFE)
    excluded = tuple(
        _comparison_path(parent)
        for parent in (root, artifacts.private_root, home / ".ocr-toolkit-state")
    )
    explicit = {
        key: Path(value).absolute()
        for key in (*_FILES, "debug_dir")
        if (value := getattr(args, key)) is not None
    }
    debug = explicit.pop("debug_dir", None)
    auto = len(explicit) != len(_FILES)
    paths = [
        *explicit.values(),
        *([debug] if debug else []),
        *([home / ".ocr-toolkit" / "reports"] if auto else []),
    ]
    for path in paths:
        resolved = _comparison_path(path)
        if ".." in path.parts or any(resolved.is_relative_to(parent) for parent in excluded):
            raise ValueError(_UNSAFE)
    if auto:
        folder = stack.enter_context(_report_directory(home))
        for key, filename in _FILES.items():
            explicit.setdefault(key, folder / filename)
    destinations = [_comparison_path(path) for path in explicit.values()]
    if debug:
        destinations.append(_comparison_path(debug))
    if any(
        first.is_relative_to(second)
        for i, first in enumerate(destinations)
        for j, second in enumerate(destinations)
        if i != j
    ):
        raise ValueError(_UNSAFE)
    for key, path in explicit.items():
        others = tuple(other for other_key, other in explicit.items() if other_key != key)
        prepare_local_report_path(path, other_outputs=others)
    return explicit, debug


def run(args: argparse.Namespace, native: list[str]) -> int:
    """Keep local source ownership and output setup outside the existing runner."""
    options_list, plan = options(args, native)
    try:
        _, analysis = review_analysis.extract_options(options_list, os.environ, local=True)
    except ValueError as exc:
        raise ReviewRunnerError(str(exc)) from exc
    if plan is not None and not (
        analysis.enabled and any(arg.partition("=")[0] == "--analysis" for arg in options_list)
    ):
        raise ReviewRunnerError("--plan requires explicit --analysis")
    if any(
        token.partition("=")[0] in {"--from", "--to", "--commit", "--repo", "--resume", "--"}
        or token.startswith("-c")
        for token in native
    ):
        raise ReviewRunnerError("Local source selectors cannot be replaced after --.")
    if args.source == "commit":
        options_list = ["--commit", args.commit, *options_list]
    elif args.source == "range":
        options_list = ["--from", args.base, "--to", args.head, *options_list]
    try:
        delivery = None
        stack = ExitStack()
        try:
            snapshot = None
            if args.source == "workspace":
                snapshot = stack.enter_context(
                    capture_workspace(Path.cwd(), include_untracked=tuple(args.include_untracked))
                )
            outputs, debug = _paths(args, stack)
            delivery = FreshLocalOutputs(outputs, stack)
            return review_runner.run_evidence_review(
                outputs["result"],
                outputs["stderr"],
                options_list,
                local=True,
                report_path=outputs["report"],
                delivery=delivery,
                debug_dir=debug,
                workspace=snapshot,
                reuse=getattr(args, "reuse", False),
                plan_path=plan,
            )
        finally:
            # Revalidate the directory and finish snapshot cleanup before
            # pointing the operator at the delivered file, even on failure.
            try:
                if delivery is not None:
                    delivery.verify()
            finally:
                stack.close()
            if delivery is not None and "report" in delivery.delivered:
                report = delivery.outputs["report"]
                print(f"Local report saved to {str(report)!r}", file=sys.stderr)
    except ReviewRunBusy as exc:
        raise review_runner.ReviewRunnerNoHandoff(
            "another review is already running in this repository"
        ) from exc
    except RepositoryEvidenceError as exc:
        raise ReviewRunnerError(str(exc)) from exc
    except (OSError, ValueError, RuntimeError) as exc:
        raise ReviewRunnerError(_UNSAFE) from exc
