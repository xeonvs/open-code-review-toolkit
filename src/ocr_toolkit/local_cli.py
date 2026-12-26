"""Public local source selection and fresh private report ownership."""

from __future__ import annotations

import argparse
import os
import secrets
import stat
import sys
import tempfile
import unicodedata
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path

from ocr_toolkit import review_analysis, review_runner
from ocr_toolkit.common.filesystem import open_private_parent_directory, same_file_identity
from ocr_toolkit.evidence.artifacts import ReviewRunBusy, repository_artifacts
from ocr_toolkit.evidence.repository import RepositoryEvidenceError
from ocr_toolkit.evidence.workspace import capture_workspace
from ocr_toolkit.local_arguments import OUTPUT_FILES
from ocr_toolkit.providers.local import FreshLocalOutputs, prepare_local_report_path
from ocr_toolkit.reporting.preview import Preview, failure
from ocr_toolkit.reporting.reuse_decision import ReuseRefused
from ocr_toolkit.review_controls import InvalidReviewLimit
from ocr_toolkit.review_signals import ReviewRunnerError

_UNSAFE = (
    "Local outputs require fresh, separate physical paths outside the checkout and recovery state."
)


def options(args: argparse.Namespace, native: list[str]) -> tuple[list[str], str | None]:
    """Normalize Analysis in one place, preserving duplicates for rejection."""
    for token in native:
        name = token.partition("=")[0]
        if name in {"--continue-local", "--incremental"}:
            raise ReviewRunnerError("This option was removed. Use --reuse before --.")
        if name in {"--plan", "--reuse", "--include-untracked", "--preview", "-p"}:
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
        for key in (*OUTPUT_FILES, "debug_dir")
        if (value := getattr(args, key)) is not None
    }
    debug = explicit.pop("debug_dir", None)
    auto = len(explicit) != len(OUTPUT_FILES)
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
        for key, filename in OUTPUT_FILES.items():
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


def preview_command(
    parser: argparse.ArgumentParser, arguments: list[str], native: list[str]
) -> int:
    """Never emit an argument, checkout path, native diagnostic or credential."""
    machine = "--preview=json" in arguments
    result: list[Preview] = []
    code = 2
    try:
        # Keep argparse and preparation diagnostics away from the closed output.
        with open(os.devnull, "w") as sink, redirect_stderr(sink), redirect_stdout(sink):
            args = parser.parse_args(
                ["--preview=text" if token == "--preview" else token for token in arguments]
            )
            if (
                args.preview != (["json"] if machine else ["text"])
                or any(getattr(args, key) is not None for key in (*OUTPUT_FILES, "debug_dir"))
                or not os.path.lexists(Path.cwd() / ".git")
            ):
                raise argparse.ArgumentError(None, "invalid preview")
            with _offline():
                code = run(args, native, preview=result)
        if code or len(result) != 1:
            raise ReviewRunnerError("unverified preview")
        text = result[0].render(machine=machine)
    except (argparse.ArgumentError, SystemExit):
        code, text = 2, failure(machine=machine, reason="invalid")
    except InvalidReviewLimit:
        code, text = 2, failure(machine=machine, reason="invalid_limits")
    except review_runner.ReviewRunnerBusy:
        code, text = os.EX_TEMPFAIL, failure(machine=machine, reason="busy")
    except ReuseRefused as exc:
        code, text = 2, failure(machine=machine, refusal=exc.decision)
    except (ReviewRunnerError, ValueError, OSError, RuntimeError):
        code, text = 2, failure(machine=machine)
    print(text, file=sys.stdout if machine or code == 0 else sys.stderr)
    return code


@contextmanager
def _offline() -> Iterator[None]:
    if os.environ.get("OCR_TELEMETRY_ENABLED", "").strip().lower() == "true":
        raise ReviewRunnerError("Preview requires offline execution")
    restrictions = {"GIT_ALLOW_PROTOCOL": "", "GIT_NO_LAZY_FETCH": "1"}
    added = []
    try:
        for key, value in restrictions.items():
            if key not in os.environ:
                os.environ[key] = value
                added.append(key)
            elif os.environ[key] != value:
                raise ReuseRefused("git")
        yield
    finally:
        for key in added:
            os.environ.pop(key, None)


def run(
    args: argparse.Namespace, native: list[str], *, preview: list[Preview] | None = None
) -> int:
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
            if preview is not None:
                scratch = Path(
                    stack.enter_context(tempfile.TemporaryDirectory(prefix="ocr-preview-"))
                ).resolve(strict=True)
                return review_runner.run_evidence_review(
                    scratch / "result.json",
                    scratch / "stderr",
                    options_list,
                    local=True,
                    workspace=snapshot,
                    reuse=getattr(args, "reuse", False),
                    plan_path=plan,
                    preview=preview,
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
