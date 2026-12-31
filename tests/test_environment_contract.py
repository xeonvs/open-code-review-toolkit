"""Single-owner contract for supported environment inputs and exact defaults."""

from __future__ import annotations

import ast
import os
import re

import pytest
import yaml

from ocr_toolkit import configure, mcp_config, preflight
from ocr_toolkit.common.language import resolve_review_language
from ocr_toolkit.common.redaction import SENSITIVE_ENV_NAMES
from ocr_toolkit.context.dlp import resolve_dlp_enabled
from ocr_toolkit.evidence.review_context import parse_review_context_mode
from ocr_toolkit.ocr_result import max_result_bytes
from ocr_toolkit.posting import settings
from tests.support import PROJECT_ROOT

STABLE_TOOLKIT_VERSION = (PROJECT_ROOT / ".release-version").read_text(encoding="utf-8").strip()

RUNTIME_DEFAULTS = {
    "OCR_MAX_TOOLS": "0",
    "OCR_MAX_TOKENS_BUDGET": "0",
    "OCR_HOME": "Unset",
    "OCR_LLM_AUTH_MODE": "api-key",
    "OCR_LLM_URL": "None",
    "OCR_LLM_TOKEN": "None",
    "OCR_LLM_MODEL": "None",
    "OCR_LLM_PROTOCOL": "openai",
    "OCR_LLM_AUTH_HEADER": "Authorization",
    "OCR_LLM_EXTRA_HEADERS": "Empty object",
    "OCR_LLM_EXTRA_BODY": "Unset",
    "OCR_LLM_REASONING_EFFORT": "Unset (no overlay)",
    "OCR_LLM_MAX_COMPLETION_TOKENS": "Unset (inherits OCR)",
    "OCR_ANTHROPIC_DISABLE_THINKING": "false",
    "OCR_REVIEW_LANGUAGE": "English",
    "OCR_ANALYSIS": "false",
    "OCR_ANALYSIS_MAX_TOKENS_BUDGET": "100000",
    "OCR_REVIEW_EFFORT": "medium",
    "OCR_REVIEW_DIAGRAM_MODE": "on",
    "OCR_REVIEW_PROGRESS": "true",
    "OCR_REVIEW_FRESHNESS_SECONDS": "60",
    "OCR_LLM_VALIDATE_MODEL": "false",
    "OCR_LLM_MODELS_URL": "Derived from `OCR_LLM_URL`",
    "OCR_LLM_ALLOWED_MODELS": "Empty list",
    "OCR_TELEMETRY_ENABLED": "false",
    "OCR_TELEMETRY_CONTENT_LOGGING": "false",
    "OCR_TELEMETRY_EXPORTER": "Empty string",
    "OCR_TELEMETRY_OTLP_ENDPOINT": "Unset",
    "OCR_REVIEW_CONTEXT_MODE": "off",
    "OCR_REVIEW_CONTEXT_ADAPTERS_JSON": "Removed; setting it is an error",
    "OCR_MCP_SERVERS_JSON": "Unset or blank",
    "OCR_MCP_REPLACE": "Removed; setting it is an error",
    "OCR_DLP_ENABLED": "true",
    "OCR_POST_MODE": "draft",
    "OCR_STRICT_POSTING": "false",
    "OCR_POST_EMOJI": "true",
    "OCR_POST_BADGES": "text",
    "OCR_AUTO_APPROVE": "true",
    "OCR_MAX_POST_COMMENTS": "100",
    "OCR_MAX_RESULT_BYTES": "2000000",
    "OCR_EXIT_CODE": "0",
}

GITLAB_DEFAULTS = {
    "GITLAB_API_TOKEN": "None",
    "OCR_FORGE_API_USER_AGENT": "open-code-review-toolkit-provider/1",
    "GITLAB_CI": "None",
    "CI_API_V4_URL": "Derived as `${CI_SERVER_URL}/api/v4`",
    "CI_SERVER_URL": "`https://gitlab.com` in posting only",
    "CI_PROJECT_ID": "None",
    "CI_MERGE_REQUEST_IID": "None",
    "CI_MERGE_REQUEST_SOURCE_BRANCH_SHA": "May be empty",
    "CI_MERGE_REQUEST_DIFF_BASE_SHA": "None",
    "CI_COMMIT_SHA": "None",
    "CI_MERGE_REQUEST_EVENT_TYPE": "None",
    "CI_PIPELINE_ID": "Omitted",
    "CI_JOB_ID": "Omitted",
    "CI_JOB_NAME": "Omitted",
    "CI_MERGE_REQUEST_PROJECT_ID": "Omitted",
    "CI_MERGE_REQUEST_SOURCE_PROJECT_ID": "Omitted",
    "CI_PIPELINE_SOURCE": "None",
    "OCR_GITLAB_TARGET_PROTECTION_MODE": "auto",
}

EXAMPLE_DEFAULTS = {
    # Integration contracts check the selected qualified pair and release transition.
    "OCR_VERSION": "Qualified OCR pin for the example's toolkit release",
    "OCR_SHA256": "Manifest SHA-256 for `opencodereview-linux-amd64`",
    "OCR_TOOLKIT_VERSION": "Toolkit release pinned in the pipeline",
    "OCR_TOOLKIT_CHECKSUMS_URL": "Release URL derived from `OCR_TOOLKIT_VERSION`",
    "OCR_TOOLKIT_WHEEL": "open_code_review_toolkit-${OCR_TOOLKIT_VERSION}-py3-none-any.whl",
    "OCR_TOOLKIT_WHEEL_SHA256": "Matching value from `SHA256SUMS`",
}

DYNAMIC_INPUTS = {
    "Names declared by MCP `env_from`",
    "Names declared by MCP `token_from`",
    "Names declared by MCP `headers_from`",
}

REQUIRED_DISPLAY_NAMES = {
    "OCR_LLM_URL",
    "OCR_LLM_TOKEN",
    "OCR_LLM_MODEL",
    "GITLAB_API_TOKEN",
    "CI_API_V4_URL",
    "CI_SERVER_URL",
    "CI_PROJECT_ID",
    "CI_MERGE_REQUEST_IID",
    "CI_MERGE_REQUEST_DIFF_BASE_SHA",
    "CI_COMMIT_SHA",
    "CI_MERGE_REQUEST_EVENT_TYPE",
    "CI_PIPELINE_SOURCE",
    "OCR_VERSION",
    "OCR_SHA256",
    "OCR_TOOLKIT_VERSION",
    "OCR_TOOLKIT_CHECKSUMS_URL",
    *DYNAMIC_INPUTS,
}

REDACTION_ONLY = {
    "OCR_LLM_AUTH_TOKEN",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
}

CHILD_ENVIRONMENT_DENYLIST = {
    "OCR_RAW_LOGGING",
}

# Forwarded only to the authenticated local glab subprocess.
GLAB_PASSTHROUGH = {
    "CI_JOB_TOKEN",
    "GITLAB_ACCESS_TOKEN",
    "GITLAB_API_HOST",
    "GITLAB_HOST",
    "GITLAB_REPO",
    "GITLAB_TOKEN",
    "GITLAB_URI",
    "GITLAB_URL",
}

REMOVED_PUBLIC_INPUTS = {
    "OCR_GITLAB_BOT_USER_ID",
    "OCR_RUN_HELPER_TESTS",
    "OCR_LLM_SUPPORTS_FUNCTION_CALLING",
    "OCR_LLM_SUPPORTS_REASONING",
    "OCR_CONFIG_PATH",
}

ENVIRONMENT_NAME_RE = re.compile(r"(?:ANTHROPIC|CI|GITLAB|OCR|OPENAI)_[A-Z0-9_]+\Z")


def _display_cell(raw: str) -> str:
    value = raw.strip()
    if value.startswith("**") and value.endswith("**"):
        value = value[2:-2]
    if value.startswith("`") and value.endswith("`") and value.count("`") == 2:
        return value[1:-1]
    return value


def _table(document: str, heading: str) -> tuple[list[str], dict[str, dict[str, str]]]:
    lines = document.splitlines()
    heading_index = lines.index(f"## {heading}")
    header_index = next(
        index for index in range(heading_index + 1, len(lines)) if lines[index].startswith("|")
    )
    headers = [_display_cell(cell) for cell in lines[header_index].strip("|").split("|")]
    rows: dict[str, dict[str, str]] = {}
    for line in lines[header_index + 2 :]:
        if not line.startswith("|"):
            break
        cells = [_display_cell(cell) for cell in line.strip("|").split("|")]
        assert len(cells) == len(headers)
        key = cells[0]
        assert key not in rows
        rows[key] = dict(zip(headers, cells, strict=True))
    return headers, rows


def _public_contract_text() -> str:
    roots = [PROJECT_ROOT / "src" / "ocr_toolkit", PROJECT_ROOT / "examples", PROJECT_ROOT / "docs"]
    documents = []
    for root in roots:
        for path in root.rglob("*"):
            if (
                not path.is_file()
                or path.suffix not in {".json", ".md", ".py", ".toml", ".yaml", ".yml"}
                or "execution_history" in path.parts
            ):
                continue
            documents.append(path.read_text(encoding="utf-8"))
    return "\n".join(documents)


def _literal_source_environment_names() -> set[str]:
    names: set[str] = set()
    for path in (PROJECT_ROOT / "src" / "ocr_toolkit").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and ENVIRONMENT_NAME_RE.fullmatch(node.value) is not None
            ):
                names.add(node.value)
    return names


def test_documented_environment_tables_are_complete_and_exact() -> None:
    configuration = (PROJECT_ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    expected_headers = ["Variable", "Source / owner", "Required", "Exact default", "Behavior"]

    for heading, expected_defaults in (
        ("Toolkit runtime variables", RUNTIME_DEFAULTS),
        ("GitLab and provider variables", GITLAB_DEFAULTS),
        ("Example-local variables", EXAMPLE_DEFAULTS),
    ):
        headers, rows = _table(configuration, heading)
        assert headers == expected_headers
        assert set(rows) == set(expected_defaults)
        assert {name: row["Exact default"] for name, row in rows.items()} == expected_defaults
        assert all(
            row["Source / owner"] and row["Required"] and row["Behavior"] for row in rows.values()
        )

    headers, dynamic_rows = _table(configuration, "Dynamic adapter and MCP inputs")
    assert headers == expected_headers
    assert set(dynamic_rows) == DYNAMIC_INPUTS
    assert all(row["Exact default"] == "None" for row in dynamic_rows.values())

    documented_names = set(RUNTIME_DEFAULTS) | set(GITLAB_DEFAULTS) | set(EXAMPLE_DEFAULTS)
    assert documented_names.isdisjoint(REDACTION_ONLY)
    assert documented_names.isdisjoint(CHILD_ENVIRONMENT_DENYLIST)
    assert REDACTION_ONLY.issubset(SENSITIVE_ENV_NAMES)
    assert documented_names.isdisjoint(REMOVED_PUBLIC_INPUTS | {"OCR_USE_ANTHROPIC"})


def test_required_environment_inputs_are_visually_distinct() -> None:
    """Bold only names whose table scope requires a supplied or predefined value."""

    configuration = (PROJECT_ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    bold_names: set[str] = set()
    for line in configuration.splitlines():
        if not line.startswith("|"):
            continue
        first_cell = line.strip("|").split("|", maxsplit=1)[0].strip()
        if first_cell.startswith("**") and first_cell.endswith("**"):
            bold_names.add(_display_cell(first_cell))

    assert bold_names == REQUIRED_DISPLAY_NAMES


def test_source_environment_inventory_matches_the_documented_contract() -> None:
    source_names = _literal_source_environment_names()
    # The posting CI profile also consumes CI_PIPELINE_SOURCE as a pipeline marker.
    expected = (
        set(RUNTIME_DEFAULTS)
        | set(GITLAB_DEFAULTS)
        | REDACTION_ONLY
        | CHILD_ENVIRONMENT_DENYLIST
        | GLAB_PASSTHROUGH
        | {"OCR_USE_ANTHROPIC"}
    )
    assert source_names == expected


def test_runtime_defaults_match_the_documented_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in set(RUNTIME_DEFAULTS) | {"OCR_USE_ANTHROPIC"}:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OCR_LLM_URL", "https://llm.example.invalid/v1/chat/completions")
    monkeypatch.setenv("OCR_LLM_TOKEN", "unit-test-token")
    monkeypatch.setenv("OCR_LLM_MODEL", "unit-test-model")

    for cached_setting in (
        settings.post_mode,
        settings.post_emoji,
        settings.post_badges,
        settings.auto_approve,
    ):
        cached_setting.cache_clear()
    try:
        updates = configure.build_config_updates()
        assert updates["llm.protocol"] == "openai"
        assert updates["effort"] == "medium"
        assert updates["llm.auth_header"] == "Authorization"
        assert updates["telemetry.enabled"] is False
        assert updates["telemetry.content_logging"] is False
        assert "llm.extra_headers" not in updates
        assert "llm.extra_body" not in updates
        assert "telemetry.exporter" not in updates
        assert "telemetry.otlp_endpoint" not in updates
        assert resolve_review_language() == "English"
        assert preflight._models_url() == "https://llm.example.invalid/v1/models"
        assert parse_review_context_mode(None) == "off"
        assert resolve_dlp_enabled(os.environ) is True
        assert mcp_config.parse_mcp_servers() == []
        assert settings.post_mode() == "draft"
        assert settings.strict_posting() is False
        assert settings.post_emoji() is True
        assert settings.post_badges() == "text"
        assert settings.auto_approve().enabled is True
        assert settings.max_post_comments() == 100
        assert max_result_bytes() == 2_000_000
        assert settings.ocr_exit_code() == 0
    finally:
        for cached_setting in (
            settings.post_mode,
            settings.post_emoji,
            settings.post_badges,
            settings.auto_approve,
        ):
            cached_setting.cache_clear()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("0", 0), ("50", 50), ("101", 101), ("200", 200), ("201", 200), ("-1", 100), ("bad", 100)],
)
def test_post_comment_overrides(monkeypatch, capsys, raw, expected):
    monkeypatch.setenv("OCR_MAX_POST_COMMENTS", raw)
    assert settings.max_post_comments() == expected
    warning = capsys.readouterr().err
    if raw in {"-1", "bad"}:
        assert "using default 100" in warning
    elif raw == "201":
        assert "exceeds hard limit 200" in warning
    else:
        assert not warning


def test_removed_and_redaction_only_names_do_not_reenter_public_configuration() -> None:
    public_contract = _public_contract_text()
    for name in REMOVED_PUBLIC_INPUTS:
        assert name not in public_contract

    configuration = (PROJECT_ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    _headers, runtime_rows = _table(configuration, "Toolkit runtime variables")
    assert set(runtime_rows).isdisjoint(REDACTION_ONLY)
    assert "OCR_USE_ANTHROPIC" not in runtime_rows


def test_example_local_defaults_match_the_pipeline() -> None:
    """Check example controls; integration contracts own exact OCR pin equality."""

    workflow = (PROJECT_ROOT / "examples" / "gitlab" / "ocr-review.gitlab-ci.yml").read_text(
        encoding="utf-8"
    )
    for name, value in {
        "OCR_TOOLKIT_VERSION": STABLE_TOOLKIT_VERSION,
        "OCR_ANALYSIS": "false",
        "OCR_ANALYSIS_MAX_TOKENS_BUDGET": "100000",
        "OCR_REVIEW_PROGRESS": "true",
        "OCR_MAX_TOOLS": "0",
        "OCR_MAX_TOKENS_BUDGET": "0",
        "OCR_REVIEW_EFFORT": "medium",
    }.items():
        assert f'{name}: "{value}"' in workflow
    assert "OCR_GITLAB_TARGET_PROTECTION_MODE:" not in workflow
    assert (
        'export OCR_TOOLKIT_WHEEL="open_code_review_toolkit-${OCR_TOOLKIT_VERSION}-py3-none-any.whl"'
        in workflow
    )
    assert 'export OCR_TOOLKIT_WHEEL_SHA256="$(awk ' in workflow
    assert '--max-tools "${OCR_MAX_TOOLS-0}"' in workflow


def test_example_manual_self_test_inherits_install_without_model_call() -> None:
    """Compose the relevant GitLab extends fields, not just their text presence."""

    workflow = yaml.safe_load(
        (PROJECT_ROOT / "examples" / "gitlab" / "ocr-review.gitlab-ci.yml").read_text(
            encoding="utf-8"
        )
    )
    image = workflow["default"]["image"]
    assert re.fullmatch(r"docker\.io/library/python:3\.12-slim@sha256:[0-9a-f]{64}", image)
    install = workflow[".ocr_install"]
    assert set(install) == {"before_script"}
    install_commands = install["before_script"]
    assert any("sha256sum --check --strict" in command for command in install_commands)
    assert any(
        'pip install --no-deps "/tmp/${OCR_TOOLKIT_WHEEL}"' in command
        for command in install_commands
    )
    assert install_commands[-1] == "pip check"

    for job_name in ("open_code_review", "open_code_review_self_test"):
        job = workflow[job_name]
        assert job["extends"] == ".ocr_install"
        assert "before_script" not in job
        composed = {**install, **job}
        assert "image" not in composed
        assert job.get("inherit", {}).get("default", True) is True
        assert composed["before_script"] == install_commands
        assert composed["script"][:2] == ["ocr-ci preflight", "ocr-ci configure"]

    self_test = workflow["open_code_review_self_test"]
    assert self_test["rules"][0]["when"] == "manual"
    assert self_test["script"] == ["ocr-ci preflight", "ocr-ci configure"]
    assert all("env -u" not in command for command in self_test["script"])
    assert all("ocr llm test" not in command for command in self_test["script"])


def test_documented_analysis_job_reuses_the_pinned_pipeline_and_serializes_requests():
    from ocr_toolkit.review_analysis import extract_options

    pipeline = yaml.safe_load(
        (PROJECT_ROOT / "examples/gitlab/ocr-review.gitlab-ci.yml").read_text()
    )
    guide = (PROJECT_ROOT / "docs/gitlab.md").read_text().split("## One-shot Analysis", 1)[1]
    overlay = yaml.safe_load(guide.split("```yaml", 1)[1].split("```", 1)[0])
    assert set(overlay) == {"open_code_review"}
    job = overlay["open_code_review"]
    standard = pipeline["open_code_review"]
    assert job["resource_group"] == "ocr-review-$CI_MERGE_REQUEST_IID"
    assert job["extends"] == standard["extends"] and job["stage"] == standard["stage"]
    assert job["rules"][1:] == standard["rules"]
    assert job["rules"][0]["when"] == "never" and "no-ai-review" in job["rules"][0]["if"]
    assert set(job["variables"]) == {"OCR_ANALYSIS", "OCR_ANALYSIS_MAX_TOKENS_BUDGET"}
    assert job["variables"]["OCR_ANALYSIS"] == "label"
    environment = {
        **pipeline["variables"],
        **job["variables"],
        "CI_MERGE_REQUEST_IID": "1",
        "CI_JOB_TOKEN": "synthetic",
    }
    _, options = extract_options([], environment)
    assert options.label and options.budget == 100_000
    assert job["script"][:-1] == standard["script"][:-1]
    assert job["script"][-1] == standard["script"][-1].replace(
        "ocr-ci post ", "ocr-ci post --include-analysis "
    )
    plan = guide.split("### Compare a plan in CI", 1)[1].split("```yaml", 1)[1].split("```", 1)[0]
    assert yaml.safe_load(plan) == [
        job["script"][-2].replace("ocr-ci review ", "ocr-ci review --plan PLANS.md ")
    ]
    variables = pipeline["variables"]
    assert (
        variables["OCR_POST_MODE"],
        variables["OCR_REVIEW_PROGRESS"],
        variables["OCR_ANALYSIS"],
    ) == ("draft", "true", "false")
    assert (
        variables["OCR_ANALYSIS_MAX_TOKENS_BUDGET"]
        == job["variables"]["OCR_ANALYSIS_MAX_TOKENS_BUDGET"]
    )
    examples = (PROJECT_ROOT / "examples/gitlab/README.md").read_text()
    options_yaml = (
        examples.split("## Review and Analysis in CI", 1)[1]
        .split("```yaml", 1)[1]
        .split("```", 1)[0]
    )
    assert yaml.safe_load(options_yaml)["variables"] == {
        "OCR_POST_MODE": "direct",
        "OCR_REVIEW_DIAGRAM_MODE": "spoiler",
        "OCR_REVIEW_PROGRESS": "false",
    }


def test_gitlab_reuse_recipe_keeps_history_separate_from_private_results() -> None:
    """Parse the documented opt-in and verify the standard job stays fresh."""
    import shlex

    from ocr_toolkit import cli

    examples = PROJECT_ROOT / "examples/gitlab"
    pipeline = yaml.safe_load((examples / "ocr-review.gitlab-ci.yml").read_text())
    guide = (examples / "README.md").read_text().split("## Reuse across disposable runners", 1)[1]
    overlay = yaml.safe_load(guide.split("```yaml", 1)[1].split("```", 1)[0])
    standard = pipeline["open_code_review"]
    assert set(overlay) == {"dependencies", "cache", "variables", "artifacts"}
    assert overlay["dependencies"] == overlay["cache"] == []
    assert overlay["artifacts"]["paths"] == [".ocr-ci-history.json"]
    assert overlay["artifacts"]["expire_in"] == "5 days"
    assert overlay["artifacts"].get("when", "on_success") == "on_success"
    settings = {**pipeline["variables"], **overlay["variables"]}
    assert settings["GIT_DEPTH"] == "0"
    from ocr_toolkit.diagrams.contracts import parse_diagram_mode

    assert settings["OCR_REVIEW_CONTEXT_MODE"] == "off"
    assert parse_diagram_mode(settings.get("OCR_REVIEW_DIAGRAM_MODE"), local=False) == "on"
    assert settings["OCR_STRICT_POSTING"] == settings["OCR_DLP_ENABLED"] == "true"
    assert settings["OCR_ANALYSIS"] == "false"
    command = standard["script"][-2].split(" || ", 1)[0]
    assert "`ocr-ci review --reuse`" in guide
    opted_in = command.replace("ocr-ci review ", "ocr-ci review --reuse ", 1)
    parser = cli.build_parser()
    assert not parser.parse_args(shlex.split(command)[1:]).reuse
    assert parser.parse_args(shlex.split(opted_in)[1:]).reuse
