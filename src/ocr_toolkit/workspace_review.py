"""Private workspace execution, operator preview and local-only result handoff."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import chdir, contextmanager
from dataclasses import replace
from pathlib import Path

from ocr_toolkit.common.redaction import redact_sensitive
from ocr_toolkit.evidence.analysis_view import _check_system_attributes, analysis_environment
from ocr_toolkit.evidence.gitlink_projection import (
    GitlinkProjection,
    PreviewExclusion,
    RawDiffEntry,
)
from ocr_toolkit.evidence.repository import GitRepositoryReader, normalize_repo_path
from ocr_toolkit.evidence.workspace import WorkspaceRange
from ocr_toolkit.ocr_result import (
    WORKSPACE_RESULT_KEY,
    WORKSPACE_RESULT_SCHEMA,
    encode_ocr_result,
    max_result_bytes,
)
from ocr_toolkit.providers.local import prepare_local_report_path, publish_private_text
from ocr_toolkit.review_signals import ReviewRunnerError

_DEFAULT_RULE = ".opencodereview/rule.json"
_VALUE_OPTIONS = frozenset(
    {
        "--analysis-max-tokens-budget",
        "--audience",
        "--color",
        "--concurrency",
        "--effort",
        "--exclude",
        "--format",
        "-f",
        "--max-git-procs",
        "--max-tokens",
        "--max-tokens-budget",
        "--max-tools",
        "--model",
        "--provider",
        "--rule",
        "--timeout",
    }
)


def review_args(snapshot: WorkspaceRange, args: list[str]) -> list[str]:
    """Own range selectors and map only repository rules to the immutable base."""
    options = ["--from", snapshot.base, "--to", snapshot.head]
    explicit_rule = False
    tokens = iter(args)
    for token in tokens:
        option, equals, attached = token.partition("=")
        if option in ("--analysis", "--no-filter"):
            options.append(token)
            continue
        if option not in _VALUE_OPTIONS:
            raise ReviewRunnerError("Unsupported workspace review option or source selector")
        value = attached if equals else next(tokens, "")
        if not value or value.startswith("-"):
            raise ReviewRunnerError(f"{option} requires a value")
        if option == "--rule":
            if explicit_rule:
                raise ReviewRunnerError("Workspace review accepts only one rule file")
            explicit_rule = True
            if Path(value).is_absolute():
                try:
                    value = Path(value).relative_to(snapshot.source).as_posix()
                except ValueError as exc:
                    raise ReviewRunnerError(
                        "Workspace rules must come from the base commit"
                    ) from exc
            value = normalize_repo_path(value)
        options.extend((option, value))
    if not explicit_rule:
        reader = GitRepositoryReader(snapshot.root, local_only=True)
        if reader.object_at(snapshot.base, _DEFAULT_RULE) is not None:
            options.extend(("--rule", _DEFAULT_RULE))
    return options


@contextmanager
def execution(snapshot: WorkspaceRange, outputs: tuple[Path, ...]) -> Iterator[None]:
    """Run the synchronous local runner entirely inside its locked private view."""
    snapshot.verify()
    for path in outputs:
        if not path.is_absolute() or path.resolve().is_relative_to(snapshot.source):
            raise ReviewRunnerError("Workspace outputs must be outside the source repository")
    result, stderr, report = outputs[:3]
    prepare_local_report_path(result, other_outputs=(stderr, report))
    prepare_local_report_path(stderr, other_outputs=(result, report))
    # Do not let inherited Git settings or optional live tools reach any
    # subprocess, including evidence collection before native preview.
    saved = {
        key: value
        for key, value in os.environ.items()
        if key.startswith("GIT_") or key in {"PATH", "OCR_MCP_SERVERS_JSON"}
    }
    if saved.get("OCR_MCP_SERVERS_JSON", "").strip():
        print(
            "Workspace review disabled external MCP servers because they can read live files.",
            file=sys.stderr,
        )
    try:
        for key in saved:
            del os.environ[key]
        os.environ.update(PATH=snapshot.search_path, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1")
        with chdir(snapshot.root):
            yield
    finally:
        os.environ.pop("PATH", None)
        os.environ.pop("GIT_ALLOW_PROTOCOL", None)
        os.environ.pop("GIT_NO_LAZY_FETCH", None)
        os.environ.update(saved)


def analysis_projection(
    snapshot: WorkspaceRange, projection: GitlinkProjection
) -> GitlinkProjection:
    """The workspace already has a detached index and isolated on-disk Git policy."""
    env = analysis_environment(projection)
    _check_system_attributes(snapshot.root, env)
    return replace(projection, environment=tuple(sorted(env.items())))


def verify_execution(
    snapshot: WorkspaceRange, projection: GitlinkProjection | None, analysis: bool
) -> None:
    """Recheck the workspace before dispatch and again before result admission."""
    if projection is None:
        raise ReviewRunnerError("Workspace review requires verified preview coverage")
    try:
        snapshot.verify()
        if analysis:
            _check_system_attributes(snapshot.root, projection.child_environment())
    except (OSError, ValueError) as exc:
        raise ReviewRunnerError("Workspace inputs changed during review") from exc


def show_selection(
    snapshot: WorkspaceRange,
    selected: tuple[RawDiffEntry, ...],
    excluded: tuple[PreviewExclusion, ...],
) -> None:
    """Only print verified preview rows. Do not enumerate unrelated private files."""
    print(
        f"Workspace against {snapshot.base[:12]}: {len(selected)} selected, "
        f"{len(excluded)} excluded. Untracked files require explicit inclusion.",
        file=sys.stderr,
    )
    included = set(snapshot.included)

    def show(path: str, reason: str) -> None:
        safe = ascii(path) if len(path) <= 1024 and redact_sensitive(path) == path else "[withheld]"
        origin = " (explicit untracked)" if path in included else ""
        print(f"  {reason}: {safe}{origin}", file=sys.stderr)

    for entry in selected:
        show(entry.path, entry.preview_status)
    for exclusion in excluded:
        show(exclusion.entry.path, exclusion.reason)


def publish_result(path: Path, snapshot: WorkspaceRange, review: dict[str, object] | None) -> None:
    """Keep the native result nested so it cannot masquerade as an ordinary handoff."""
    payload = encode_ocr_result(
        {
            "schema_version": WORKSPACE_RESULT_SCHEMA,
            WORKSPACE_RESULT_KEY: {
                "base": snapshot.base,
                "head": snapshot.head,
                "explicit_files": len(snapshot.included),
            },
            "review": review,
        }
    )
    if len(payload) > max_result_bytes():
        raise ReviewRunnerError("Workspace result exceeds the private result limit")
    publish_private_text(path, lambda stream: stream.write(payload.decode("utf-8")))
