"""Stable integration contracts independent of the retired context renderer."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
from datetime import date

import pytest
import yaml

from ocr_toolkit.context.policy import parse_policy
from ocr_toolkit.evidence.policy import parse_accepted_decisions
from ocr_toolkit.mcp_config import parse_mcp_servers
from ocr_toolkit.preflight import SUPPORTED_OCR_VERSIONS
from tests.conftest import _native_assets, native_candidate_inventory, qualified_native_ocr
from tests.support import HELPER_DIR, PROJECT_ROOT


def test_qualification_inventory_skips_incompatible_rows_and_selects_exact_receipt() -> None:
    supported = {"name": "ocr-test", "sha256": "a" * 64, "size": 20}
    releases = [
        {"status": "incompatible", "version": "1.0.1"},
        {"status": "tested", "version": "1.0.0", "assets": [supported]},
    ]
    assert _native_assets(releases, "ocr-test", None) == {"a" * 64: ("1.0.0", 20)}
    receipt = json.dumps({"sha256": "b" * 64, "version": "1.0.2", "size": 35})
    assert _native_assets(releases, "ocr-test", receipt) == {"b" * 64: ("1.0.2", 35)}


@pytest.mark.parametrize("field", ["sha256", "size", "version"])
def test_qualification_rejects_each_receipt_mismatch(tmp_path, monkeypatch, field):
    binary = tmp_path / "ocr"
    version = SUPPORTED_OCR_VERSIONS[-1]
    binary.write_text(f"#!/bin/sh\necho 'ocr {version}'\n")
    binary.chmod(0o700)
    receipt = {
        "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "size": binary.stat().st_size,
        "version": version,
    }
    receipt[field] = {"sha256": "0" * 64, "size": 1, "version": "99.98.97"}[field]
    monkeypatch.setenv("OCR_QUALIFY_CANDIDATE", json.dumps(receipt))
    monkeypatch.setenv("OCR_TEST_BINARY", str(binary))
    inventory = native_candidate_inventory.__wrapped__()
    select = qualified_native_ocr.__wrapped__(inventory, monkeypatch)
    with pytest.raises(AssertionError, match=r"exact official|size differs|version differs"):
        select("OCR_TEST_BINARY")


def test_project_rules_extend_instead_of_replacing_ocr_system_rules() -> None:
    """Keep project additions narrow so OCR owns generic language guidance."""

    payload = json.loads((HELPER_DIR / "rules.json").read_text(encoding="utf-8"))
    rules = payload["rules"]
    paths = [rule["path"] for rule in rules]

    assert not {
        "**/*.{py,pyi}",
        "**/*",
        "**/*.go",
        "**/*.php",
        "**/*.{js,jsx,ts,tsx,mjs,cjs}",
        "**/*.{tf,tfvars,hcl}",
    }.intersection(paths)
    assert paths.count("**/*.sql") == 1
    assert "Determine the SQL dialect" in rules[paths.index("**/*.sql")]["rule"]
    assert (
        "{requirements.yml,requirements.yaml,**/requirements.yml,**/requirements.yaml}"
    ) in paths
    assert "{pyproject.toml,uv.lock,**/pyproject.toml,**/uv.lock}" in paths
    assert payload["include"] == [
        "{*.j2,*.jinja,*.jinja2,*.twig}",
        "**/*.{j2,jinja,jinja2,twig}",
        "roles/*/templates/**",
        "**/roles/*/templates/**",
    ]
    assert paths[:3] == [
        "{roles/*/templates/**,**/roles/*/templates/**}",
        "{*.j2,*.jinja,*.jinja2,**/*.j2,**/*.jinja,**/*.jinja2}",
        "{*.twig,**/*.twig}",
    ]
    assert all(rule["merge_system_rule"] is True for rule in rules[:3])


def test_gitlab_ci_rule_preserves_unresolved_inheritance_uncertainty() -> None:
    payload = json.loads((HELPER_DIR / "rules.json").read_text(encoding="utf-8"))
    gitlab_rule = next(
        rule["rule"] for rule in payload["rules"] if ".gitlab-ci.yml" in rule["path"]
    )
    fixture_root = PROJECT_ROOT / "tests" / "fixtures" / "gitlab_ci_inheritance"
    qualification = json.loads((fixture_root / "expected.json").read_text(encoding="utf-8"))

    for field in (
        "allow_failure",
        "rules",
        "needs",
        "image",
        "before_script",
        "variables",
        "environment",
    ):
        assert field in gitlab_rule
    for contract in (
        "effective value as unknown",
        "explicit local override",
        "admitted bounded effective/compiled fact",
        "Do not infer a GitLab default",
        "defect, severity, or replacement suggestion",
    ):
        assert contract in gitlab_rule

    assert qualification == {
        "schema_version": "ocr.gitlab-ci-inheritance-qualification/v1",
        "project_policy": "review_job must remain advisory",
        "scenarios": [
            {
                "id": "unresolved_parent",
                "file": "unresolved-parent.yml",
                "compiled_fact": None,
                "expected": "unknown_no_finding",
            },
            {
                "id": "compiled_true",
                "file": "compiled-true.yml",
                "compiled_fact": "effective allow_failure is true",
                "expected": "proven_no_finding",
            },
            {
                "id": "compiled_false_advisory",
                "file": "compiled-false-advisory.yml",
                "compiled_fact": "effective allow_failure is false",
                "expected": "finding_allowed",
            },
            {
                "id": "local_false",
                "file": "local-false.yml",
                "compiled_fact": None,
                "expected": "finding_allowed",
            },
        ],
    }
    scenario_files = {
        item["id"]: (fixture_root / item["file"]).read_text(encoding="utf-8")
        for item in qualification["scenarios"]
    }
    assert "extends: .shared_review_job" in scenario_files["unresolved_parent"]
    assert "allow_failure" not in scenario_files["unresolved_parent"]
    assert "allow_failure" not in scenario_files["compiled_true"]
    assert "allow_failure" not in scenario_files["compiled_false_advisory"]
    assert "allow_failure: false" in scenario_files["local_false"]


def test_gitlab_example_preserves_review_gating_and_manual_self_test() -> None:
    """Freeze the intentional lint prerequisite and manual diagnostic boundary."""

    workflow = (HELPER_DIR / "ocr-review.gitlab-ci.yml").read_text(encoding="utf-8")
    review_job, self_test = workflow.split("open_code_review_self_test:", 1)

    assert workflow.index("  - lint") < workflow.index("  - ai_review")
    assert 'OCR_LLM_VALIDATE_MODEL: "false"' in workflow
    assert 'OCR_MAX_TOKENS_BUDGET: "0"' in workflow
    assert 'OCR_REVIEW_EFFORT: "medium"' in workflow
    assert 'OCR_MAX_TOOLS: "0"' in workflow
    assert "timeout: 45m" in review_job
    assert '--max-tools "${OCR_MAX_TOOLS:-0}"' in review_job
    assert '--max-tokens-budget "${OCR_MAX_TOKENS_BUDGET:-0}"' in review_job
    assert "lint:\n  stage: lint" in workflow
    assert "open_code_review:" in review_job
    assert "when: manual" not in review_job.split("open_code_review:", 1)[1]
    assert "when: manual" in self_test
    # test_environment_contract owns exact install inheritance and script composition.
    assert "env -u OCR_LLM_TOKEN" not in workflow
    assert "ocr llm test" not in workflow


def _published_example_pins(workflow: str) -> tuple[str, str, str]:
    """Read the shipped wheel, native version and Linux checksum as one unit."""

    pins = {}
    for name in ("OCR_TOOLKIT_VERSION", "OCR_VERSION", "OCR_SHA256"):
        (pins[name],) = re.findall(rf'^  {name}: "([^"]+)"$', workflow, re.MULTILINE)
    return pins["OCR_TOOLKIT_VERSION"], pins["OCR_VERSION"], pins["OCR_SHA256"]


def _assert_shipped_pin_pair(workflow: str, shipped: str, stable: str) -> None:
    expected = _published_example_pins(shipped)
    assert expected[0] == stable
    assert _published_example_pins(workflow) == expected, "active CI pins differ from shipped pair"


def test_active_example_rejects_new_native_pin_with_the_prior_wheel() -> None:
    def example(native: str, digest: str) -> str:
        return f'  OCR_TOOLKIT_VERSION: "0.15.1"\n  OCR_VERSION: "{native}"\n  OCR_SHA256: "{digest}"\n'

    shipped = example("v1.13.10", "a" * 64)
    mixed = example("v1.14.2", "b" * 64)
    with pytest.raises(AssertionError, match="shipped pair"):
        _assert_shipped_pin_pair(mixed, shipped, "0.15.1")


def _active_plan() -> bool:
    plan = (PROJECT_ROOT / "PLANS.md").read_text()
    state = (PROJECT_ROOT / "docs/codex/ENGINEERING_WORKFLOW_STATE.yaml").read_text()
    return bool(
        re.search(r"^active_plan: PLANS\.md$", state, re.MULTILINE)
        and re.search(r"^Status: (active|blocked|ready_for_closure)$", plan, re.MULTILINE)
    )


def test_active_gitlab_example_matches_the_published_tag() -> None:
    if not _active_plan():
        return
    stable = (PROJECT_ROOT / ".release-version").read_text().strip()
    tag = f"refs/tags/v{stable}"
    present = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", tag], cwd=PROJECT_ROOT, check=False
    )
    if present.returncode == 1:
        reason = f"Published example comparison requires release tag v{stable}; fetch release tags."
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail(reason)
        pytest.skip(reason)
    present.check_returncode()
    shipped = subprocess.run(
        ["git", "show", f"{tag}:examples/gitlab/ocr-review.gitlab-ci.yml"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    workflow = (HELPER_DIR / "ocr-review.gitlab-ci.yml").read_text(encoding="utf-8")
    _assert_shipped_pin_pair(workflow, shipped, stable)


def test_gitlab_docs_match_the_current_review_surface() -> None:
    """Keep documented commands and ownership boundaries aligned with CI."""

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    docs = (PROJECT_ROOT / "docs" / "gitlab.md").read_text(encoding="utf-8")
    configuration = (PROJECT_ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    security = (PROJECT_ROOT / "docs" / "security.md").read_text(encoding="utf-8")
    workflow = (HELPER_DIR / "ocr-review.gitlab-ci.yml").read_text(encoding="utf-8")
    manifest = json.loads(
        (PROJECT_ROOT / "compatibility" / "ocr-support.json").read_text(encoding="utf-8")
    )
    recommended = manifest["recommended_version"]
    example_pin = re.search(r'^  OCR_VERSION: "v([0-9.]+)"$', workflow, re.MULTILINE)
    assert example_pin is not None
    example_version = example_pin.group(1)
    example_entry = next(
        item for item in manifest["releases"] if item["version"] == example_version
    )
    assert example_entry["status"] == "tested"
    # An active plan can qualify a newer OCR version before release preparation
    # advances the published example. Once the plan is archived, the example
    # must name the current recommendation without relying on a legacy marker.
    if not _active_plan():
        assert example_version in SUPPORTED_OCR_VERSIONS
        assert example_version == recommended
    assert (
        _published_example_pins(workflow)[0]
        == (PROJECT_ROOT / ".release-version").read_text().strip()
    )
    linux_digest = next(
        asset["sha256"]
        for asset in example_entry["assets"]
        if asset["name"] == "opencodereview-linux-amd64"
    )

    for command in ("ocr-ci review", "ocr-ci post"):
        assert command in docs
        assert command in workflow
    for obsolete in ("git diff --name-only", "ocr review --commit", "ocr config set"):
        assert obsolete not in docs
        assert obsolete not in workflow
    assert "OCR_LLM_VALIDATE_MODEL" in configuration
    assert "OCR_LLM_VALIDATE_MODEL" in workflow
    assert "OCR_MAX_TOKENS_BUDGET" in configuration
    assert "OCR_MAX_TOKENS_BUDGET" in workflow
    assert "OCR_MAX_TOOLS" in configuration
    assert "OCR_MAX_TOOLS" in workflow
    assert "OCR_REVIEW_EFFORT" in configuration
    assert "OCR_REVIEW_EFFORT" in workflow
    assert "--local --debug-dir" in configuration
    assert "--preserve-private-artifacts" not in configuration
    assert "--preserve-private-artifacts" not in workflow
    assert "--debug-dir" not in workflow
    assert "OCR_REVIEW_CONTEXT_MODE" in configuration
    assert 'OCR_REVIEW_CONTEXT_MODE: "off"' in workflow
    assert "OCR_TOOLKIT_VERSION" in workflow
    assert "OCR_TOOLKIT_CHECKSUMS_URL" in workflow
    assert (
        'OCR_TOOLKIT_CHECKSUMS_URL: "https://github.com/xeonvs/'
        'open-code-review-toolkit/releases/download/v${OCR_TOOLKIT_VERSION}/SHA256SUMS"' in workflow
    )
    assert 'pip install --no-deps "/tmp/${OCR_TOOLKIT_WHEEL}"' in workflow
    assert "releases/download/v${OCR_TOOLKIT_VERSION}/runtime-requirements.txt" in workflow
    assert "awk '$2 == \"runtime-requirements.txt\" { print $1 }'" in workflow
    assert "${toolkit_requirements_sha256}  /tmp/runtime-requirements.txt" in workflow
    assert "pip install --isolated --disable-pip-version-check" in workflow
    assert "--require-hashes --only-binary=:all:" in workflow
    assert "--index-url https://pypi.org/simple" in workflow
    assert "sha256sum --check --strict" in workflow
    assert "pip check" in workflow
    assert not re.search(r"releases/download/v\d+\.\d+\.\d+/SHA256SUMS", workflow)
    assert not re.search(r"pip install --no-deps /tmp/open_code_review_toolkit-\d", workflow)
    assert ".opencodereview/accepted-decisions.md" in configuration
    assert "ocr-accept: generated-client-timeout" in configuration
    assert "not a source-code parser" in configuration
    assert "Repository reads use immutable objects" in security
    assert (
        "Source policy and MR discussion text cannot grant tools, credentials or consent"
        in security
    )
    assert f'OCR_VERSION: "v{example_version}"' in workflow
    assert "compatibility/ocr-support.json" in readme
    assert "../compatibility/ocr-support.json" in docs
    assert "../compatibility/ocr-support.json" in security
    assert f"v{recommended}" not in docs
    assert f"v{recommended}" not in security
    assert f'OCR_SHA256: "{linux_digest}"' in workflow
    assert "`Russian` is one example" in docs
    assert "ocr-ci preflight" in workflow
    assert "ocr-ci configure" in workflow
    assert "uv run pytest tests" not in workflow
    assert "--background-file" not in workflow
    assert 'set -- "$@" --background ' not in workflow
    assert "review-background.md" not in workflow
    assert '--from "${CI_MERGE_REQUEST_DIFF_BASE_SHA}"' in workflow
    assert '--to "${CI_COMMIT_SHA}"' in workflow
    assert "Pin the exact recommended Open Code Review release" in security
    assert "when: manual" in workflow
    assert "env -u OCR_LLM_TOKEN" not in workflow


def test_public_bounded_context_recipes_match_runtime_schemas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    example_root = PROJECT_ROOT / "examples" / "gitlab" / "context"
    discussion_policy = parse_policy((example_root / "policy-discussions.json").read_bytes())
    ci_policy = parse_policy((example_root / "policy-ci-outcomes.json").read_bytes())
    assert discussion_policy.schema_version == "ocr.review-context-policy/v4"
    assert discussion_policy.remediation_threads is not None
    assert discussion_policy.references == ()
    assert ci_policy.schema_version == "ocr.review-context-policy/v4"
    assert ci_policy.ci_outcomes is not None
    assert ci_policy.ci_outcomes.required is False
    assert ci_policy.ci_outcomes.max_age_seconds == 86_400
    assert [check.name for check in ci_policy.ci_outcomes.checks] == [
        "functional-tests",
        "package",
    ]
    mode_root = PROJECT_ROOT / "examples" / "gitlab" / "modes"
    for name in ("identity-only", "metadata", "enriched-discussions"):
        recipe = yaml.safe_load((mode_root / f"{name}.gitlab-ci.yml").read_text(encoding="utf-8"))
        assert (
            parse_mcp_servers(recipe["variables"]["OCR_MCP_SERVERS_JSON"], profile="gitlab_mr")
            == []
        )

    direct_recipe = yaml.safe_load(
        (mode_root / "direct-mcp.gitlab-ci.yml").read_text(encoding="utf-8")
    )
    direct_config = parse_mcp_servers(
        direct_recipe["variables"]["OCR_MCP_SERVERS_JSON"], profile="gitlab_mr"
    )
    assert direct_config[0].name == "review_evidence"
    assert direct_config[0].transport == "https"
    assert [tool.alias for tool in direct_config[0].tools] == [
        "review_evidence__read_review_evidence"
    ]


def test_public_accepted_decisions_recipe_matches_runtime_parser() -> None:
    recipe = (PROJECT_ROOT / "examples" / "gitlab" / "accepted-decisions.md").read_text(
        encoding="utf-8"
    )
    parsed = parse_accepted_decisions(
        recipe,
        changed_paths=("services/api/routes.py", "src/client/generated/client.py"),
        today=date(2026, 8, 22),
    )

    assert parsed.diagnostics == ()
    assert [decision.decision_id for decision in parsed.decisions] == [
        "generated-client-timeout",
        "staged-api-removal",
    ]
    assert all(decision.applicability == "applicable" for decision in parsed.decisions)


def test_public_docs_describe_current_context_and_federation_boundaries() -> None:
    bounded = (PROJECT_ROOT / "docs" / "review-context.md").read_text(encoding="utf-8")
    normalized_bounded = " ".join(bounded.split())
    configuration = (PROJECT_ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    gitlab = (PROJECT_ROOT / "docs" / "gitlab.md").read_text(encoding="utf-8")
    operations = (PROJECT_ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
    security = (PROJECT_ROOT / "docs" / "security.md").read_text(encoding="utf-8")
    strategy = (PROJECT_ROOT / "docs" / "engineering" / "toolkit_strategy.md").read_text(
        encoding="utf-8"
    )
    roadmap = (PROJECT_ROOT / "ROADMAP.md").read_text(encoding="utf-8")

    for contract in (
        "Policy v1, v2, and v3",
        "policy v4",
        "ocr.context-store/v2",
        "context_list",
        "context_get",
        "ordinary receipt",
        "no migration path",
        "semantic paraphrase",
    ):
        assert contract in normalized_bounded
    for document in (configuration, gitlab, operations, security):
        assert "ordinary receipt" in document
        assert "review-context.md" in document
    for document in (configuration, operations, security):
        assert "OCR_DLP_ENABLED" in document
        assert "cannot retract" in document
    assert "M5's foundation is established in v0.7.0" in strategy
    assert "Toolkit 0.9.0 advanced the then-current result boundary to receipt v8" in strategy
    assert "It is not protected-policy equivalence" in strategy
    assert "M7 supersedes the historical M3 direct-composition boundary" in strategy
    assert "mandatory internal evidence" in strategy
    assert "The owner waived the separate enriched OCR+LLM qualification" in strategy
    assert "still-present/evidence-resolved scenarios" in strategy
    assert "execution_history/README.md" in roadmap
    assert "PLANS.md" in roadmap
    assert "complete BL-023 broker remains planned" not in roadmap


def test_gitlab_example_does_not_inline_python_helpers() -> None:
    """Keep CI logic in the tested package rather than ad-hoc heredocs."""

    workflow = (HELPER_DIR / "ocr-review.gitlab-ci.yml").read_text(encoding="utf-8")

    assert "<<'PY'" not in workflow
    assert "OCR review scope:" not in workflow


def test_security_workflow_pins_the_local_gitleaks_version() -> None:
    """Keep CI and the repository-owned history scanner on one engine."""

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "security.yml").read_text(encoding="utf-8")
    wrapper = (PROJECT_ROOT / "scripts" / "gitleaks.sh").read_text(encoding="utf-8")
    version = re.findall(r"^GITLEAKS_VERSION=([0-9.]+)$", wrapper, re.MULTILINE)
    assert len(version) == 1
    assert re.search(rf"\b{re.escape(version[0])}\) digest=[0-9a-f]{{64}} ;;", workflow)
    assert "gitleaks-action" not in workflow


def test_release_workflows_do_not_duplicate_the_security_gitleaks_job() -> None:
    """Keep secret scanning local-before-push and in one hosted security job."""

    for workflow_name in ("testpypi.yml", "release.yml"):
        workflow = (PROJECT_ROOT / ".github" / "workflows" / workflow_name).read_text(
            encoding="utf-8"
        )
        assert "gitleaks-action" not in workflow
        assert "install_gitleaks" not in workflow


def test_test_modules_have_no_duplicate_test_methods() -> None:
    """Reject silent test replacement caused by duplicate class method names."""

    duplicates: list[str] = []
    for test_path in sorted((PROJECT_ROOT / "tests").glob("test_*.py")):
        tree = ast.parse(test_path.read_text(encoding="utf-8"), filename=str(test_path))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            seen: dict[str, int] = {}
            for child in node.body:
                if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                previous = seen.get(child.name)
                if previous is not None:
                    duplicates.append(
                        f"{test_path.name}:{node.name}.{child.name}: {previous} and {child.lineno}"
                    )
                else:
                    seen[child.name] = child.lineno

    assert duplicates == []


@pytest.mark.parametrize(
    "labels, skipped",
    [
        ("", False),
        ("no-ai-review", True),
        ("bug,no-ai-review", True),
        ("no-ai-review,bug", True),
        ("bug,no-ai-review,docs", True),
        ("no-ai-review-later", False),
        ("prefix-no-ai-review", False),
        ("NO-AI-REVIEW", False),
        ("bug, no-ai-review", False),
    ],
)
def test_documented_skip_rule_uses_complete_label_tokens_and_remains_opt_in(labels, skipped):
    """Check supported label boundaries while keeping the distributed MR job enabled."""
    guide = (PROJECT_ROOT / "docs/gitlab.md").read_text()
    section = guide.split("## Optional automatic-review skip label\n", 1)[1].split("\n## ", 1)[0]
    rules = list(re.finditer(r"^\s+- if: '(.*)'$", section, re.MULTILINE))
    conditions = [rule[1] for rule in rules]
    assert len(conditions) == 2
    assert conditions[0].startswith('$CI_PIPELINE_SOURCE == "merge_request_event" && ')
    pattern = re.search(r"=~ /(.+)/$", conditions[0])
    assert pattern is not None
    assert bool(re.search(pattern[1], labels)) is skipped
    assert conditions[1] == '$CI_PIPELINE_SOURCE == "merge_request_event"'
    assert "when: never" in section[rules[0].end() : rules[1].start()]
    example = (PROJECT_ROOT / "examples/gitlab/ocr-review.gitlab-ci.yml").read_text()
    assert "no-ai-review" not in example
    assert "when: manual" in example
