"""Standalone local Markdown output; no forge acquisition, actions or posting policy."""

from __future__ import annotations

import os
import secrets
import shutil
import stat
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import TextIO

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.common.filesystem import (
    fsync_directory,
    open_private_parent_directory,
    same_file_identity,
)
from ocr_toolkit.common.markdown import inline_code, markdown_code_block
from ocr_toolkit.diagrams.lifecycle import diagram_warning
from ocr_toolkit.reporting.diagram import diagram_status, prepare_diagram_section, range_details
from ocr_toolkit.reporting.dlp import admission_dlp_state, format_dlp_admission
from ocr_toolkit.reporting.metadata import finding_metadata, format_ocr_core_advisory
from ocr_toolkit.reporting.model import ReviewReport
from ocr_toolkit.reporting.outcome import FindingVisibility, review_outcome_line
from ocr_toolkit.reporting.sections import coverage_description, report_sections
from ocr_toolkit.reporting.text import clean_text, code_text, comment_line


def local_summary(report: ReviewReport, *, labels: dict[str, str] | None = None) -> str:
    """Render common review facts for private Markdown."""

    labels = labels or report_labels()
    incomplete = report.reuse is not None and report.reuse.incomplete
    unconfirmed = len(report.reuse.unconfirmed_files) if report.reuse else 0
    history_skipped = bool(report.reuse and report.reuse.skipped_files)
    reused_paths = {file.path for file in report.reuse.files} if report.reuse else set()
    reused_exclusions = sum(
        entry.path in reused_paths and entry.reason == "user_exclude"
        for entry in report.outcome.excluded_items
    )
    effective = replace(
        report.outcome, excluded_count=report.outcome.excluded_count - reused_exclusions
    )
    selection_only = (
        effective.status == "complete"
        and effective.manifest_present
        and effective.selected_count == effective.completed_count + effective.reused_count > 0
        and not (
            effective.failed_count
            or effective.waived_count
            or incomplete
            or unconfirmed
            or history_skipped
        )
    )
    unreviewed = report.diagnostics.unreviewed_file_count(effective)
    if unconfirmed:
        # Show native and reuse counts separately when paths can overlap.
        unreviewed = (
            None
            if effective.excluded_count or effective.waived_count or effective.failed_count
            else (unreviewed or 0) + unconfirmed
        )

    outcome_status = effective.status
    skipped = effective.kind == "skipped"
    if effective.kind == "failed" or (skipped and not reused_exclusions and not incomplete):
        outcome_status = effective.kind
    elif effective.budget_exceeded:
        outcome_status = "budget_exceeded"
    elif (effective.excluded_count and not selection_only) or effective.waived_count or incomplete:
        outcome_status = "partial"
    elif (
        effective.kind in {"clean", "warning"}
        and admission_dlp_state(report.publication) == "publication-filtered"
    ):
        outcome_status = "admission-filtered"
    elif skipped:
        outcome_status = "complete"

    lines = [
        "## Open Code Review",
        "",
        review_outcome_line(
            labels=labels,
            findings=FindingVisibility(count=len(report.comments)),
            warning_count=len(report.warnings),
            outcome_status=outcome_status,
            outcome_message=report.outcome_message,
            unreviewed_file_count=unreviewed,
            selection_excluded_count=effective.excluded_count if selection_only else 0,
        ),
    ]
    if (
        report.reuse is not None
        and report.reuse.skipped_files
        and effective.kind == "skipped"
        and not incomplete
        and not report.warnings
        and admission_dlp_state(report.publication) in {"passed", "private-sanitized"}
    ):
        lines[-1] = (
            "**"
            + labels["reuse_no_fresh"].format(
                skipped=len(report.reuse.skipped_files), carried=len(reused_paths)
            )
            + "**"
        )
    if report.workspace_base:
        lines.extend(["", labels["workspace_base"].format(base=report.workspace_base)])
    if report.failure_stage is not None:
        lines.extend(
            [
                "",
                labels["failure_stage"].format(
                    stage=inline_code(report.failure_stage, escape_controls=True)
                ),
            ]
        )
        if report.reuse_refusal is not None:
            lines.append(report.reuse_refusal.render(labels))
        elif report.linked_isolation:
            lines.append(labels["linked_isolation"])
            if not report.gitlink_unqualified:
                lines.append(labels["linked_without_reuse"])
        elif report.analysis_failure is not None:
            lines.append(report.analysis_failure.summary(labels))
            lines.append(labels["failure_untrusted"])
        elif report.repository_coverage is None:
            lines.append(labels["failure_untrusted"] + " " + labels["failure_check"])
    if report.repository_coverage is not None:
        repository = report.repository_coverage
        key = "gitlink_empty" if repository.state == "not_started" else "gitlink_partial"
        lines.extend(
            [
                "",
                labels[key].format(
                    completed=repository.ordinary_completed,
                    changed=repository.ordinary_changed,
                    pointers=repository.gitlink_changes,
                ),
            ]
        )
    elif report.gitlink_unqualified:
        lines.extend(
            [
                "",
                labels["gitlink_unqualified"],
            ]
        )
    lines.extend(
        report_sections(report.comments, report.diagnostics, report.warnings, labels=labels)
    )
    if report.reuse is not None:
        reuse = report.reuse
        coverage = labels["reuse_files"].format(count=len(reuse.files))
        if reuse.reused_groups is not None:
            coverage = labels["reuse_groups"].format(
                groups=len(reuse.reused_groups), count=len(reuse.files)
            )
        lines.extend(["", "### " + labels["reuse_title"], "", coverage])
        if reuse.assignment is not None:
            work = reuse.assignment
            lines.append(labels["reuse_assigned"].format(**work.counts()))
            if not reuse.assignment_counts()["reconciled"]:
                lines.append(labels["reuse_unreconciled"])
        if counts := reuse.work_counts():
            lines.append(
                labels["reuse_counts"].format(
                    reviewed=counts["reviewed_now"]
                    if counts["reviewed_now"] is not None
                    else labels["unknown"],
                    carried=len(reuse.files),
                    skipped=len(reuse.skipped_files),
                    unfinished=counts["unfinished"]
                    if counts["unfinished"] is not None
                    else labels["unknown"],
                )
            )
        for path, head, run in reuse.resumed_files:
            lines.append(
                "- "
                + labels["reuse_resumed"].format(
                    path=inline_code(path, escape_controls=True),
                    run=inline_code(run),
                    head=inline_code(head),
                )
            )
        if reuse.skipped_files:
            lines.append(labels["reuse_skipped"])
            if reuse.skip_reason:
                lines.append(reuse.skip_reason)
            if reuse.carry_reason:
                lines.append(labels["reuse_carry"].format(reason=reuse.carry_reason))
            for path, head, run in reuse.skipped_files:
                lines.append(
                    "- "
                    + labels["reuse_previous"].format(
                        path=inline_code(path, escape_controls=True),
                        run=inline_code(run),
                        head=inline_code(head),
                    )
                )
        lines.append(labels["reuse_cost"])
        if reuse.history_reason:
            lines.append(
                labels["history_" + reuse.history_reason].format(count=reuse.history_eligible)
            )
        if reuse.history_constraint:
            lines.append(labels["history_constraint_" + reuse.history_constraint])
        if reuse.full_reason and not reuse.resumed_files:
            lines.append(labels["reuse_full"].format(reason=reuse.full_reason))
        if reuse.baseline_qualified_files is not None:
            lines.append(labels["reuse_next"].format(count=reuse.baseline_qualified_files))
        if reuse.baseline_groups is not None:
            lines.extend(reuse.baseline_groups.lines(labels=labels))
        if reuse.baseline_members:
            lines.extend(["", labels["reuse_eligible"]])
            lines.extend(f"- {_group_paths(group)}" for group in reuse.baseline_members)
        if (checkpoint := reuse.checkpoint) is not None:
            completed_ineligible = checkpoint.completed_files - checkpoint.eligible_files
            lines.extend(
                [
                    "",
                    labels["reuse_checkpoint"].format(
                        groups=len(checkpoint.groups), files=checkpoint.eligible_files
                    ),
                    labels["reuse_outside"].format(
                        completed=completed_ineligible, unfinished=checkpoint.unfinished_files
                    ),
                ]
            )
            reason = (
                checkpoint.assessment.reason_line(labels=labels) if checkpoint.assessment else ""
            )
            if checkpoint.filtered:
                lines.append(labels["reuse_filtered"])
            elif reason:
                lines.append(reason)
            elif completed_ineligible and checkpoint.narrowed:
                lines.append(labels["reuse_narrowed"])
            elif completed_ineligible:
                lines.append(labels["reuse_refusal"])
            lines.extend(f"- {_group_paths(group)}" for group in checkpoint.groups)
        if reuse.dropped_findings:
            lines.append(labels["reuse_dropped"].format(count=reuse.dropped_findings))
        if reuse.files or reuse.unconfirmed_files:
            lines.append("")
        reused_by_path = {file.path: file for file in reuse.files}
        grouped_paths: set[str] = set()
        for group in reuse.reused_groups or ():
            source = reused_by_path[group[0]]
            grouped_paths.update(group)
            lines.append(
                "- "
                + labels["reuse_source"].format(
                    path=_group_paths(group),
                    head=inline_code(source.source_head),
                    run=inline_code(source.source_run),
                )
            )
        for file in reuse.files:
            if file.path in grouped_paths:
                continue
            lines.append(
                "- "
                + labels["reuse_source"].format(
                    path=inline_code(file.path, escape_controls=True),
                    head=inline_code(file.source_head),
                    run=inline_code(file.source_run),
                )
            )
        for file in reuse.unconfirmed_files:
            lines.append(
                "- "
                + labels["reuse_fresh"].format(path=inline_code(file.path, escape_controls=True))
            )
    diagram, section, diagram_failed = prepare_diagram_section(report.diagram, labels=labels)
    if diagram_failed:
        diagram_warning()
    if section:
        lines.extend(["", section])
    lines.extend(["", "### " + labels["details"], "", "- " + labels["local_format"]])
    lines.extend(
        range_details(report.review_range, reviewed_sha=report.reviewed_sha, labels=labels)
    )
    if diagram is not None:
        lines.append(diagram_status(diagram, labels=labels))
    if detail := coverage_description(report.outcome, labels):
        if report.reuse is not None:
            detail = labels["local_native"].format(coverage=detail)
        lines.append("- " + detail)
    for detail in (
        report.mcp_usage_summary,
        report.tool_calls_summary,
        report.token_usage_summary,
        format_ocr_core_advisory(report.advisory),
        format_dlp_admission(report.publication),
    ):
        if detail:
            lines.append(detail)
    return "\n".join(lines)


def _group_paths(group: tuple[str, ...]) -> str:
    return ", ".join(inline_code(path, escape_controls=True) for path in group)


def local_report_parts(report: ReviewReport) -> Iterator[str]:
    """Yield every admitted finding without posting limits or executable markup."""

    labels = report_labels()
    yield local_summary(report, labels=labels)
    reused = {file.path: file for file in report.reuse.files} if report.reuse else {}
    unconfirmed = (
        {file.path: file for file in report.reuse.unconfirmed_files} if report.reuse else {}
    )
    for ordinal, comment in enumerate(report.comments, 1):
        path = clean_text(comment.get("path"))
        location = path or labels["unknown"]
        line = comment_line(comment)
        if line:
            location += f":L{line}"
        tags = ", ".join(part for part in finding_metadata(comment) if part)
        header = "### " + labels["local_finding"].format(
            ordinal=ordinal, location=inline_code(location, escape_controls=True)
        )
        if tags:
            header += f" — {inline_code(tags)}"
        if path in reused:
            header += " — " + labels["local_reused"].format(
                head=inline_code(reused[path].source_head)
            )
        if path in unconfirmed:
            header += " — " + labels["local_prior"].format(
                head=inline_code(unconfirmed[path].source_head)
            )
        body = clean_text(comment.get("content")) or labels["finding_missing"]
        if not report.prepared_prose:
            body = markdown_code_block("", body)
        yield "\n\n" + header + "\n\n" + body
        for field, label in (
            ("existing_code", labels["local_existing"]),
            ("suggestion_code", labels["local_suggested"]),
        ):
            content = code_text(comment.get(field))
            if content:
                yield f"\n\n#### {label}\n\n" + markdown_code_block("", content)
    yield "\n"


def write_local_report(report: ReviewReport, stream: TextIO) -> None:
    """Write admitted output incrementally; the runner owns output failure handling."""

    for part in local_report_parts(report):
        stream.write(part)
    stream.flush()


def prepare_local_report_path(path: Path, *, other_outputs: tuple[Path, ...]) -> None:
    """Validate a fresh report destination without overwriting caller-owned data."""

    if path.resolve() in {output.resolve() for output in other_outputs}:
        raise ValueError("local report path must differ from result and stderr")
    if path.is_symlink() or path.exists():
        raise ValueError("local report path must be fresh")
    # Catch symlinked ancestors before model execution. Publication opens and
    # pins the then-current parent again before writing.
    parent_descriptor, _ = open_private_parent_directory(path)
    os.close(parent_descriptor)


def publish_local_report(
    report: ReviewReport, path: Path, analysis_section: str = ""
) -> os.stat_result:
    """Publish complete private Markdown atomically without replacing another file."""

    def write(stream: TextIO) -> None:
        write_local_report(report, stream)
        if analysis_section:
            stream.write("\n" + analysis_section)

    return publish_private_text(path, write)


def append_history_outcome(path: Path, original: os.stat_result, message: str) -> None:
    """Append only to the private Markdown delivered by this invocation."""

    parent, name = open_private_parent_directory(path, create=False)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            current = os.fstat(fd)
            if (
                not same_file_identity(original, current)
                or not stat.S_ISREG(current.st_mode)
                or current.st_nlink != 1
                or current.st_size != original.st_size
                or current.st_mtime_ns != original.st_mtime_ns
                or current.st_mode & 0o077
            ):
                raise ValueError("delivered report changed before history update")
            data = ("\n" + message + "\n").encode("utf-8")
            if os.write(fd, data) != len(data):
                raise OSError("incomplete history status")
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def publish_private_text(
    path: Path, write: Callable[[TextIO], object], *, parent: int | None = None
) -> os.stat_result:
    """Deliver a fresh local text artifact without exposing an intermediate version."""
    if parent is None:
        prepare_local_report_path(path, other_outputs=())
        parent_descriptor, destination = open_private_parent_directory(path)
    else:
        parent_descriptor, destination = os.dup(parent), path.name
    temporary = ".ocr-report-" + secrets.token_hex(12)
    descriptor = -1
    temporary_identity: os.stat_result | None = None
    try:
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=parent_descriptor,
        )
        os.fchmod(descriptor, 0o600)
        temporary_identity = os.fstat(descriptor)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            descriptor = -1
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        # Unlike replace(), link() rejects a destination created since preflight.
        current = os.stat(temporary, dir_fd=parent_descriptor, follow_symlinks=False)
        if not same_file_identity(temporary_identity, current) or current.st_nlink != 1:
            raise OSError("private report temporary artifact changed")
        os.link(
            temporary,
            destination,
            src_dir_fd=parent_descriptor,
            dst_dir_fd=parent_descriptor,
            follow_symlinks=False,
        )
        os.unlink(temporary, dir_fd=parent_descriptor)
        temporary_identity = None
        fsync_directory(parent_descriptor)
        return current
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary_identity is not None:
            try:
                current = os.stat(temporary, dir_fd=parent_descriptor, follow_symlinks=False)
                if same_file_identity(temporary_identity, current):
                    os.unlink(temporary, dir_fd=parent_descriptor)
            except FileNotFoundError:
                pass
        os.close(parent_descriptor)


class FreshLocalOutputs:
    """Bind the short CLI's three fresh names before execution and publish the report last."""

    def __init__(self, outputs: dict[str, Path], stack: ExitStack) -> None:
        self.outputs = outputs
        self.parents: dict[str, int] = {}
        self.delivered: dict[str, os.stat_result] = {}
        for key, path in outputs.items():
            parent, name = open_private_parent_directory(path, create=False)
            stack.callback(os.close, parent)
            self.parents[key] = parent
            try:
                os.stat(name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise ValueError("local output must be fresh")

    def verify(self) -> None:
        for key, path in self.outputs.items():
            current, name = open_private_parent_directory(path, create=False)
            try:
                if not same_file_identity(os.fstat(current), os.fstat(self.parents[key])):
                    raise ValueError("local output directory changed")
                if key in self.delivered:
                    info = os.stat(name, dir_fd=current, follow_symlinks=False)
                    if not same_file_identity(info, self.delivered[key]) or info.st_nlink != 1:
                        raise ValueError("local output changed")
            finally:
                os.close(current)

    def publish(self, result: Path, stderr: Path, report: Path) -> None:
        self.verify()
        for key, source in (("result", result), ("stderr", stderr), ("report", report)):
            try:
                descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except FileNotFoundError:
                if key == "report":
                    raise
                continue
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(descriptor)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError("invalid private output")
                self.delivered[key] = publish_private_text(
                    self.outputs[key],
                    lambda target: shutil.copyfileobj(stream, target.buffer),
                    parent=self.parents[key],
                )
        self.verify()
