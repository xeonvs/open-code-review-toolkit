"""Resolve concrete repository references that the instruction schema treats as identifiers."""

import ast
import re
import shlex

from tests.support import PROJECT_ROOT


def test_agent_routes_reference_existing_paths_and_test_selectors():
    routes = re.findall(r"<!-- ew:route (.*?) -->", (PROJECT_ROOT / "AGENTS.md").read_text())
    assert routes
    for route in routes:
        metadata = dict(part.split("=", 1) for part in shlex.split(route))
        for owner in metadata["owners"].split("|"):
            if not owner.startswith("skill://"):
                assert (PROJECT_ROOT / owner).is_file(), (metadata["id"], owner)
        for trigger in metadata["triggers"].split("|"):
            if "/" in trigger or trigger.endswith((".md", ".py", ".toml", ".lock")):
                assert any(PROJECT_ROOT.glob(trigger)), (metadata["id"], trigger)
        for guard in metadata["guards"].split("|"):
            if not guard.startswith(
                ("harness:tests/", "test:tests/", "test:scripts/", "release_gate:.github/")
            ):
                continue
            command = guard.partition(":")[2]
            path, *selectors = shlex.split(command)[0].split("::")
            source = PROJECT_ROOT / path
            assert source.is_file(), (metadata["id"], guard)
            if source.suffix != ".py":
                continue
            tree = ast.parse(source.read_text())
            scope = tree.body
            if selectors:
                for selector in selectors:
                    nodes = [
                        node
                        for node in scope
                        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                        and node.name == selector.partition("[")[0]
                    ]
                    assert len(nodes) == 1, (metadata["id"], guard)
                    scope = nodes[0].body
            for root in scope:
                for call in ast.walk(root):
                    if (
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Name)
                        and call.func.id == "qualified_native_ocr"
                    ):
                        variable = ast.literal_eval(call.args[0])
                        assert variable in metadata["guards"], (metadata["id"], guard, variable)


def test_changed_boundaries_select_their_behavioral_guards():
    """A valid selector is useless when the changed producer cannot reach it."""
    from pathlib import PurePosixPath

    routes = [
        dict(field.split("=", 1) for field in shlex.split(marker))
        for marker in re.findall(
            r"<!-- ew:route (.*?) -->", (PROJECT_ROOT / "AGENTS.md").read_text()
        )
    ]
    expected = {
        "src/ocr_toolkit/common/git.py": "test:tests/test_installed_policy_e2e.py::test_installed_local_sources_and_analysis",
        "src/ocr_toolkit/context/dlp/numeric.py": "test:tests/test_dlp_historical_replay.py",
        "src/ocr_toolkit/context/dlp/datetimes.py": "test:tests/test_dlp_date_ranges.py",
        "src/ocr_toolkit/dlp_audit/scanner.py": "test:tests/test_dlp_audit.py",
        "src/ocr_toolkit/analysis_quotes.py": "test:tests/test_analysis_source_proof.py",
        "src/ocr_toolkit/context/store.py": "test:tests/test_context_store.py",
        "src/ocr_toolkit/evidence/store/readback.py": "test:tests/test_evidence_store.py",
        "src/ocr_toolkit/tool_read_misses.py": "test:tests/test_native_read_misses.py",
        "src/ocr_toolkit/common/posting_timing.py": "test:tests/test_posting_timing.py",
        "src/ocr_toolkit/telemetry/collection/timings.py": "test:tests/test_telemetry_collection.py",
        "src/ocr_toolkit/posting/approval.py": "test:tests/test_posting_approval.py",
        "src/ocr_toolkit/local_reuse.py": "test:tests/test_local_reuse.py",
        "src/ocr_toolkit/local_incremental.py": "test:tests/test_local_incremental.py",
        "src/ocr_toolkit/reporting/incremental.py": "test:tests/reporting/test_report_catalogs.py",
        "src/ocr_toolkit/providers/local.py": "test:tests/providers/test_local_artifact.py",
        "examples/gitlab/README.md": "test:tests/test_environment_contract.py",
        "src/ocr_toolkit/review_analysis.py": "test:tests/test_environment_contract.py",
        "src/ocr_toolkit/context/dlp/markup.py": "test:tests/federation/test_schema_publication.py",
        "src/ocr_toolkit/posting/workflow.py": "test:tests/test_posting_content.py",
        "src/ocr_toolkit/telemetry/publications/summary.py": "test:tests/test_telemetry_insights.py",
        "src/ocr_toolkit/telemetry/presentation/results.py": "harness:tests/providers/telemetry_demo_browser.cjs",
        "scripts/telemetry_demo.py": "test:tests/test_telemetry_demo.py",
        "src/ocr_toolkit/evidence/__main__.py": "test:tests/test_context_mcp.py",
        "src/ocr_toolkit/review_progress.py": "test:tests/test_review_progress.py",
        ".github/workflows/actions-storage.yml": "test:tests/test_actions_cleanup.py",
        "scripts/actions_cleanup.py": "test:tests/test_actions_cleanup.py",
    }
    for path in (
        "context/dlp/admission.py",
        "common/redaction.py",
        "common/value_boundaries.py",
        "common/literal_context.py",
        "dlp_audit/scanner.py",
        "review_runner.py",
        "local_reuse.py",
        "local_incremental.py",
        "local_incremental_state.py",
        "local_continuation.py",
        "providers/local.py",
        "reporting/incremental.py",
        "posting/formatting.py",
        "analysis_redaction.py",
    ):
        assert any(
            "test:tests/test_installed_policy_e2e.py::test_installed_filtered_history"
            in route["guards"].split("|")
            and any(
                PurePosixPath("src/ocr_toolkit", path).match(pattern)
                for pattern in route["triggers"].split("|")
            )
            for route in routes
        ), path
    for source, guard in expected.items():
        assert (PROJECT_ROOT / source).is_file()
        assert any(
            guard in route["guards"].split("|")
            and "docs/development.md" in route["owners"].split("|")
            and any(
                source.startswith(pattern[:-2])
                if pattern.endswith("/**")
                else PurePosixPath(source).match(pattern)
                for pattern in route["triggers"].split("|")
            )
            for route in routes
        ), (source, guard)
