"""Production local adapter contracts, with synthetic execution-owner facts."""

from __future__ import annotations

import ast
import io
from dataclasses import replace
from pathlib import Path

import pytest
from tests.test_result_contract import manifest_result

from ocr_toolkit import review_runner
from ocr_toolkit.common.catalogs import catalog
from ocr_toolkit.evidence.actions import EVIDENCE_ACTIONS
from ocr_toolkit.providers.local import local_summary, write_local_report
from ocr_toolkit.reporting.incremental import IncrementalReport, ReusedFile
from ocr_toolkit.reporting.model import ExecutionFacts, failed_report, report_from_result
from ocr_toolkit.result_contract import OcrResultContractError


def execution_facts() -> ExecutionFacts:
    completed = dict.fromkeys(EVIDENCE_ACTIONS, 0)
    completed["summary"] = 1
    return ExecutionFacts(
        mcp_usage={"evidence": 1},
        evidence={
            "mandatory": True,
            "used": True,
            "calls": 1,
            "actions": {
                "state": "verified",
                "attempted": {**completed, "unattributed": 0},
                "completed": completed,
            },
        },
        publication={"state": "passed"},
    )


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("success", "Review complete"),
        ("completed_with_warnings", "Review complete with warnings"),
        ("completed_with_errors", "Review incomplete"),
        ("budget_exceeded", "Review stopped at token budget"),
        ("skipped", "Review skipped"),
    ],
)
def test_local_outcome_matrix(status: str, expected: str) -> None:
    result = {
        "status": status,
        "comments": [],
        "warnings": [],
        "summary": {"budget_exceeded": status == "budget_exceeded"},
    }
    report = report_from_result(result, execution=execution_facts(), reviewed_sha="a" * 40)
    summary = local_summary(report)
    assert expected in summary
    assert "- Reviewed commit: `" + "a" * 40 + "`" in summary
    assert "completed built-in evidence actions: summary: 1" in summary
    assert "DLP admission: passed" in summary
    assert "<details>" not in summary
    assert "Posting:" not in summary
    assert "GitLab" not in summary
    assert "approval" not in summary.lower()


@pytest.mark.parametrize("selected_path", ("failed.py", None))
def test_local_combines_disjoint_exclusions_and_known_failed_paths(selected_path) -> None:
    result = manifest_result(
        "partial", selected=["good", "failure"], completed=["good"], failed=[("failure", "input")]
    )
    coverage = result["manifest"]["coverage"]
    coverage["selected"][1]["path"] = selected_path
    coverage["failed"][0]["path"] = "excluded.bin"
    coverage["excluded"] = [
        {"item_id": "excluded", "path": "excluded.bin", "exclude_reason": "binary"}
    ]

    summary = local_summary(report_from_result(result, execution=execution_facts()))
    headline = next(line for line in summary.splitlines() if line.startswith("**Review"))
    assert "Review incomplete" in headline
    if selected_path is None:
        assert "file not reviewed" not in headline and "files not reviewed" not in headline
    else:
        assert "2 files not reviewed" in headline
        assert "`failed.py`" in summary and "`excluded.bin`" not in summary
    assert "; failed 1; waived 0; excluded 1." in summary


@pytest.mark.parametrize("waived_path", ("waived.py", None))
def test_local_waived_files_join_exclusions_only_with_known_paths(waived_path) -> None:
    result = manifest_result(
        "complete", selected=["good", "waived"], completed=["good"], waived=["waived"]
    )
    coverage = result["manifest"]["coverage"]
    coverage["selected"][1]["path"] = waived_path
    coverage["excluded"] = [
        {"item_id": "excluded", "path": "excluded.bin", "exclude_reason": "binary"}
    ]

    summary = local_summary(report_from_result(result, execution=execution_facts()))
    assert "Review incomplete" in summary
    assert ("2 files not reviewed" in summary) is (waived_path is not None)
    assert "1 file not reviewed" not in summary
    assert "; waived 1; excluded 1." in summary


@pytest.mark.parametrize("native_status", ("complete", "skipped"))
@pytest.mark.parametrize("additional_exclusion", (False, True))
def test_local_incremental_coverage_reconciles_matching_native_exclusions(
    native_status, additional_exclusion
) -> None:
    """Count a reused file once while preserving unrelated native exclusions."""

    fresh = ["fresh"] if native_status == "complete" else []
    result = manifest_result(native_status, selected=fresh, completed=fresh)
    exclusions = [{"item_id": "prior", "path": "prior.py", "exclude_reason": "user_exclude"}]
    if additional_exclusion:
        exclusions.append({"item_id": "asset", "path": "asset.bin", "exclude_reason": "binary"})
    result["manifest"]["coverage"]["excluded"] = exclusions
    report = report_from_result(result, execution=execution_facts())
    report = replace(
        report,
        incremental=IncrementalReport((ReusedFile("prior.py", "a" * 40, "synthetic", ()),), 0),
    )

    stream = io.StringIO()
    write_local_report(report, stream)
    summary = stream.getvalue()
    partial = additional_exclusion and native_status == "skipped"
    expected = "Review incomplete" if partial else "Review complete"
    assert expected in summary
    assert ("1 file not reviewed" in summary) is partial
    assert ("1 file excluded at selection" in summary) is (
        additional_exclusion and native_status == "complete"
    )
    assert f"; excluded {len(exclusions)}." in summary
    assert "Toolkit coverage: reused 1." in summary


def test_local_native_skipped_review_retains_excluded_coverage_details() -> None:
    result = manifest_result("skipped", selected=[])
    result["manifest"]["coverage"]["excluded"] = [
        {"item_id": "excluded", "path": "excluded.bin", "exclude_reason": "binary"}
    ]

    summary = local_summary(report_from_result(result, execution=execution_facts()))
    assert "Review skipped — no supported files changed" in summary
    assert "Review incomplete" not in summary
    assert "; excluded 1." in summary


@pytest.mark.parametrize(
    ("language", "title"), [("en", "Review complete"), ("ru", "Ревью завершено")]
)
def test_local_completion_describes_unsupported_extension_as_selection(language, title):
    """Keep the rendered outcome complete when only selection excluded a file."""
    result = manifest_result("complete", selected=["source"], completed=["source"])
    result["manifest"]["coverage"]["excluded"] = [
        {"item_id": "extra", "path": "sample.unknown", "exclude_reason": "unsupported_ext"}
    ]
    report = report_from_result(result, execution=execution_facts())
    assert title in local_summary(report, labels=catalog("reporting", language)).splitlines()[2]


@pytest.mark.parametrize("history_skipped", (False, True))
def test_local_completion_distinguishes_native_reuse_from_history_only_skips(history_skipped):
    """Treat verified native reuse as coverage and retain unreviewed history-only paths."""
    result = manifest_result(
        "complete", selected=["fresh", "recovered"], completed=["fresh"], reused=["recovered"]
    )
    result["manifest"]["coverage"]["excluded"] = [
        {"item_id": "extra", "path": "asset.bin", "exclude_reason": "binary"}
    ]
    report = report_from_result(result, execution=execution_facts())
    if history_skipped:
        report = replace(
            report,
            incremental=IncrementalReport(
                (), 0, skipped_files=(("asset.bin", "a" * 40, "synthetic"),)
            ),
        )
    expected = "Review incomplete" if history_skipped else "Review complete"
    assert expected in local_summary(report).splitlines()[2]


def test_coverage_detail_limit_is_cumulative():
    """Bound the combined details and retain the known count of distinct files."""
    directory = "synthetic-coverage-directory/" * 7
    names = [f"{directory}file-{index}.py" for index in range(150)]
    result = manifest_result(
        "partial",
        selected=[*names, "finished"],
        completed=["finished"],
        failed=[(name, "timeout") for name in names],
    )
    for row in result["manifest"]["coverage"]["selected"]:
        row["path"] = row["item_id"]
    for row in result["manifest"]["coverage"]["failed"]:
        row["reason"] = "Read timed out while processing a review response. " * 7
    diagnostics = report_from_result(result, execution=execution_facts()).diagnostics
    assert diagnostics.unique_file_count == len(names)
    assert diagnostics.omitted > 0
    assert len(diagnostics.records) + diagnostics.omitted == len(names)


def test_filtered_budget_report_keeps_only_admitted_paths_from_manifest():
    """Show retained paths and count denied paths without disclosing them."""
    failed = [f"file-{index}.py" for index in range(156)] + ["owner@example.invalid.py"]
    result = manifest_result(
        "partial",
        selected=["reviewed", *failed],
        completed=["reviewed"],
        failed=[(name, "budget") for name in failed],
        budget_exceeded=True,
    )
    for row in result["manifest"]["coverage"]["selected"]:
        row["path"] = row["item_id"]
    result["comments"] = [{"path": "reviewed", "content": "Contact reviewer@example.invalid."}]
    projected, publication, filtered = review_runner._publication_projection(
        result, forbidden=(), allowed_tools=frozenset()
    )
    assert filtered and "manifest" not in projected
    assert publication["original"]["failed"] == 157
    diagnostics = publication["coverage_diagnostics"]
    assert len(diagnostics["records"]) == 156 and diagnostics["invalid"] == 1
    report = report_from_result(
        projected, execution=replace(execution_facts(), publication=publication)
    )
    summary = local_summary(report)
    assert "Selected files left unfinished at the token limit — 157." in summary
    assert "<summary>More unreviewed files (146)</summary>" in summary
    assert all(f"`{name}`" in summary for name in failed[:-1])
    assert "@example.invalid" not in summary


def test_all_findings_ignore_posting_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OCR_MAX_POST_COMMENTS", "1")
    monkeypatch.setenv("OCR_POST_BADGES", "true")
    comments = [
        {
            "path": f"src/module_{index}.py",
            "start_line": 10,
            "severity": "HIGH",
            "category": "bug",
            "content": f"Finding body {index}",
            "existing_code": "old()",
            "suggestion_code": "new()",
        }
        for index in range(32)
    ]
    result = {"status": "success", "comments": comments, "warnings": []}
    report = report_from_result(result, execution=execution_facts())
    stream = io.StringIO()
    write_local_report(report, stream)
    output = stream.getvalue()
    assert output.count("### Finding ") == 32
    assert output.count("#### Existing code") == 32
    assert "32 findings" in output
    assert "- `high`: 32" in output
    assert "shields.io" not in output
    assert "published" not in output
    assert "<details>" not in output
    comments[0]["content"] = "changed after report snapshot"
    second = io.StringIO()
    write_local_report(report, second)
    assert second.getvalue() == output


def test_local_summary_prominently_reports_disabled_dlp() -> None:
    facts = replace(execution_facts(), publication={"state": "disabled"})
    report = report_from_result(
        {"status": "success", "comments": [], "warnings": []}, execution=facts
    )
    summary = local_summary(report)
    assert "DLP admission: **disabled**" in summary
    assert "sensitive context or model output" in summary
    assert "automatic approval is blocked" in summary


def test_local_summary_reports_legacy_policy_limitation() -> None:
    facts = replace(execution_facts(), legacy_policy=True)

    summary = local_summary(
        report_from_result({"status": "success", "comments": [], "warnings": []}, execution=facts)
    )

    assert "legacy policy" in summary
    assert "references not executed" in summary


def test_model_content_cannot_escape_literal_fences_or_control_terminal() -> None:
    result = {
        "status": "success",
        "comments": [
            {
                "path": "src/example.py\n/approve",
                "content": "```\n<script>bad()</script>\n\x1b[31m",
                "suggestion_code": "````\n![tracking](https://example.invalid/pixel)",
            }
        ],
        "warnings": [],
    }
    stream = io.StringIO()
    write_local_report(report_from_result(result, execution=execution_facts()), stream)
    output = stream.getvalue()
    assert "\x1b" not in output
    assert "````\n```\n<script>" in output
    assert "`````\n````\n![tracking]" in output
    assert "\n/approve" not in output


def test_failed_check_does_not_claim_clean_review() -> None:
    summary = local_summary(failed_report("mcp-use"))
    assert "Review failed" in summary
    assert "Stopped at: `mcp-use`" in summary
    assert "unavailable or untrusted" in summary
    assert "DLP admission: unavailable" in summary
    assert "no findings" not in summary


def test_independent_warnings_remain_visible_with_incomplete_coverage() -> None:
    result = {
        "status": "partial",
        "comments": [],
        "warnings": [{"message": "Synthetic safe warning"}],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "partial",
            "coverage": {
                "selected": [{"item_id": "src/a.py"}, {"item_id": "src/b.py"}],
                "completed": [{"item_id": "src/b.py"}],
                "reused": [],
                "failed": [
                    {
                        "item_id": "src/a.py",
                        "path": "src/a.py",
                        "classification": "provider",
                        "reason": "review failed",
                    }
                ],
                "waived": [],
            },
        },
    }
    output = local_summary(report_from_result(result, execution=execution_facts()))
    assert "### Incomplete coverage" in output
    assert "### Review warnings" in output
    assert "Synthetic safe warning" in output


def test_missing_execution_verification_is_not_a_clean_report() -> None:
    facts = execution_facts()
    facts.evidence["actions"]["completed"]["summary"] = 0
    with pytest.raises(OcrResultContractError, match="verified evidence usage"):
        report_from_result({"status": "success"}, execution=facts)


def test_filtered_result_preserves_original_coverage_and_announces_loss() -> None:
    facts = execution_facts()
    facts.publication.update(
        {
            "state": "publication-filtered",
            "reason_counts": {
                "forbidden": 0,
                "invalid_text": 0,
                "laundering": 0,
                "limit": 0,
                "pii": 0,
                "secret": 1,
            },
            "retained": {"comments": 0, "warnings": 0},
            "omitted": {"comments": 1, "warnings": 0, "fields": 0},
            "original": {
                "outcome": "clean",
                "selected": 2,
                "completed": 2,
                "reused": 0,
                "failed": 0,
                "waived": 0,
            },
        }
    )
    result = {"status": "completed_with_errors", "comments": [], "warnings": []}
    report = report_from_result(result, execution=facts)
    summary = local_summary(report)
    assert "Analysis complete; output incomplete" in summary
    assert "selected 2; completed 2" in summary
    assert "omitted 1 finding(s)" in summary
    assert "secret: 1" in summary
    assert "published" not in summary


@pytest.mark.parametrize("mutation", ["comments", "warnings", "dlp", "sha"])
def test_report_rejects_invalid_inputs(mutation: str) -> None:
    facts = execution_facts()
    result: dict[str, object] = {"status": "success"}
    if mutation in {"comments", "warnings"}:
        result[mutation] = "not a list"
    if mutation == "dlp":
        facts.publication["unexpected"] = True
    with pytest.raises(OcrResultContractError):
        report_from_result(
            result, execution=facts, reviewed_sha="main" if mutation == "sha" else ""
        )


def test_shared_layer_and_local_adapter_do_not_import_forge_authority() -> None:
    source = Path(__file__).resolve().parents[2] / "src" / "ocr_toolkit"
    paths = [*sorted((source / "reporting").glob("*.py")), source / "providers" / "local.py"]
    forbidden = (
        "ocr_toolkit.posting",
        "ocr_toolkit.providers.gitlab",
        "ocr_toolkit.review_receipt",
    )
    for file_path in paths:
        for node in ast.walk(ast.parse(file_path.read_text(encoding="utf-8"))):
            imports = (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else []
            )
            assert not any(name.startswith(forbidden) for name in imports), file_path
