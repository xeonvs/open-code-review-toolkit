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
                filename, _, anchor = owner.partition("#")
                document = PROJECT_ROOT / filename
                assert document.is_file(), (metadata["id"], owner)
                if anchor:
                    headings = re.findall(r"^#{1,6} (.+)$", document.read_text(), re.M)
                    assert [
                        re.sub(r"[^a-z0-9 -]", "", h.lower()).replace(" ", "-") for h in headings
                    ].count(anchor) == 1, (metadata["id"], owner)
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
        "src/ocr_toolkit/gitlab_history_context.py": "test:tests/test_gitlab_history_context.py",
        "src/ocr_toolkit/gitlab_history_groups.py": "test:tests/test_gitlab_enriched_reuse.py",
        "src/ocr_toolkit/posting/history.py": "test:tests/test_posting_history.py",
        "scripts/quality_inputs.py": "test:tests/test_quality_script.py",
        "src/ocr_toolkit/review_controls.py": "test:tests/test_review_limits.py",
        "src/ocr_toolkit/review_limits.py": "test:tests/test_review_limits.py",
        "src/ocr_toolkit/providers/plan_relay.py": "test:tests/test_analysis_plan_wire.py",
        "src/ocr_toolkit/review_debug.py": "test:tests/test_analysis_plan_wire.py",
        "scripts/ocr_qualification/handoffs.py": "test:tests/test_analysis_plan_wire.py",
        "src/ocr_toolkit/preflight.py": "test:tests/test_provider_spending_native.py",
        "src/ocr_toolkit/provider_failure.py": "test:tests/test_provider_spending_native.py",
        "src/ocr_toolkit/local_arguments.py": "test:tests/test_analysis_plan_wire.py::test_native_plain_range_proves_shared_assignment",
        "src/ocr_toolkit/reporting/reuse_decision.py": "test:tests/reporting/test_report_catalogs.py",
        "src/ocr_toolkit/local_reuse_dependencies.py": "test:tests/test_installed_policy_e2e.py::test_installed_reuse_capacity",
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
        "src/ocr_toolkit/local_reuse_files.py": "test:tests/test_local_reuse_files.py",
        "src/ocr_toolkit/local_reuse_session.py": "test:tests/test_local_reuse_session.py",
        "src/ocr_toolkit/reporting/reuse.py": "test:tests/reporting/test_report_catalogs.py",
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
        "local_reuse_files.py",
        "local_reuse_session.py",
        "local_reuse_state.py",
        "local_continuation.py",
        "providers/local.py",
        "reporting/reuse.py",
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
            and "docs/development.md"
            in {owner.partition("#")[0] for owner in route["owners"].split("|")}
            and any(
                source.startswith(pattern[:-2])
                if pattern.endswith("/**")
                else PurePosixPath(source).match(pattern)
                for pattern in route["triggers"].split("|")
            )
            for route in routes
        ), (source, guard)


def test_running_coverage_is_reachable_on_resume_and_during_edits():
    """Both the ordinary edit route and explicit gate invocations need the decision point."""
    routes = [
        dict(field.split("=", 1) for field in shlex.split(marker))
        for marker in re.findall(
            r"<!-- ew:route (.*?) -->", (PROJECT_ROOT / "AGENTS.md").read_text()
        )
    ]
    for trigger in (
        "**",
        "quality.sh check",
        "quality.sh coverage",
        "pytest --cov",
        "coverage report",
        "editing during validation",
    ):
        assert any(
            trigger in route["triggers"].split("|")
            and {
                "docs/development.md#local-validation",
                "docs/development.md#long-running-command-waits",
            }
            <= set(route["owners"].split("|"))
            for route in routes
        ), trigger


def test_runtime_modules_have_a_domain_route():
    from scripts.instruction_routes import matches, routes

    specific = [
        route
        for route in routes()
        if route["id"] not in {"repository-change", "trust-boundary", "coverage-stability"}
    ]
    package = PROJECT_ROOT / "src/ocr_toolkit"
    uncovered = [
        path.relative_to(PROJECT_ROOT).as_posix()
        for path in package.rglob("*.py")
        if path != package / "_version.py"
        and not any(matches(route, path.relative_to(PROJECT_ROOT).as_posix()) for route in specific)
    ]
    assert not uncovered


def test_route_resolution_uses_guarded_tests_and_combines_shared_owners(capsys):
    from scripts.instruction_routes import main, matches, routes

    for source, expected in {
        "src/ocr_toolkit/local_chatgpt.py": {"provider-settings"},
        "src/ocr_toolkit/review_trace.py": {"review-limits"},
        "src/ocr_toolkit/review_runner.py": {
            "review-flow",
            "history-delivery",
            "report-localization",
        },
        "src/ocr_toolkit/_darwin_task.py": {"ocr-qualification"},
        "tests/test_installed_policy_e2e.py::test_installed_reuse_capacity": {"review-limits"},
        "tests/test_dlp_historical_replay.py": {"history-delivery", "dlp"},
        "tests/reporting/test_report_catalogs.py": {"report-localization"},
        "tests/test_ocr_qualification_selection.py": {"ocr-qualification"},
        "cost savings": {"planning"},
        "OCR minimum change": {"release-lifecycle"},
        "compatibility/ocr-support.json": {
            "pr-readiness",
            "ocr-qualification",
            "release-lifecycle",
        },
        "gh pr ready": {"pr-readiness"},
        "gh pr checks": {"pr-readiness"},
        "CI retry": {"pr-readiness"},
        "OCR qualification": {"ocr-qualification", "pr-readiness"},
        ".github/workflows/ci.yml": {"quality-gates", "pr-readiness"},
        "scripts/quality.sh check": {"coverage-stability", "quality-gates"},
        "src/ocr_toolkit/evidence/policy/schema.py": {"evidence-policy"},
        "src/ocr_toolkit/common/markdown.py": {"report-localization"},
    }.items():
        selected = {route["id"] for route in routes() if matches(route, source)}
        assert expected | {"repository-change", "coverage-stability"} <= selected
    assert main(["src/ocr_toolkit/review_runner.py", "quality.sh check"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(set(lines))
    assert "  docs/development.md#local-validation" in lines
    assert "  test:tests/test_installed_policy_e2e.py::test_installed_reuse_capacity" in lines
