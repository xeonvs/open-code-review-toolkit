"""Pinned metadata limits and current OCR contract inputs."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TypeVar

ROOT = Path(__file__).resolve().parents[2]


BEHAVIORAL_EPOCH = (1, 14, 0)
# The 0.18.0 support window starts mid-line. Prior recommendations still
# reproduce their original policy when validating historical promotions.
PLAN_BASELINE = (1, 14, 12)
ANALYSIS_PLAN_HANDOFF = {
    "protocols": ["anthropic", "openai", "openai-responses"],
    "primary_unchanged": True,
    "claims_only_in_analysis": True,
    "workspace_cli_comparison": "reported",
}
CHATGPT_REGISTRATION_HANDOFF = {
    "consumer": "toolkit-local",
    "refresh_resumed": 3,
    "refresh_fresh": 14,
    "prior_findings_preserved": True,
    "client_switch_fresh": 17,
    "missing_proof_fresh": 17,
    "file_reuse_after_refresh": 17,
    "registration_enforced_during_requests": True,
}
LOCAL_REVIEW_HANDOFFS = {
    "local_review_continuation": {
        "consumer": "toolkit-local",
        "selected": 17,
        "reused": 3,
        "requested": 14,
        "rule_change_requests_full_range": True,
    },
    "local_review_incremental": {
        "consumer": "toolkit-local",
        "selected": 17,
        "reused": 15,
        "requested": 2,
        "analysis_seeds_primary_review": True,
        "rule_change_requests_full_range": True,
        "native_source_dependencies_requalify": True,
    },
}
UNSUPPORTED_LOCAL_HANDOFF = "unsupported toolkit native handoff: "
ARCHIVED_NATIVE_HANDOFFS = frozenset(
    {
        "analysis",
        "chatgpt_auth",
        "diagram_output",
        "gitlink_projection",
        "local_review_continuation",
        "local_review_incremental",
    }
)
NATIVE_HANDOFFS = ARCHIVED_NATIVE_HANDOFFS | {"gitignore_preview_exclusions", "analysis_plan"}
GITIGNORE_PREVIEW_HANDOFF = {"consumer": "toolkit-local", "manifest_omission_verified": True}
BEHAVIORAL_CHECKS = frozenset(
    {
        "identity",
        "range_preview",
        "user_exclusion",
        "review_result",
        "publication",
        "budget_partial",
        "numeric_controls",
        "provider_controls",
        "mcp",
    }
)

DEFAULT_MANIFEST = ROOT / "compatibility" / "ocr-support.json"


PREFLIGHT = ROOT / "src" / "ocr_toolkit" / "preflight.py"


UPSTREAM_REPOSITORY = "alibaba/open-code-review"

# Forge-owned identity, matching the release issue-receipt boundary.
GITHUB_ACTIONS_LOGIN = "github-actions[bot]"
GITHUB_ACTIONS_USER_ID = 41898282


UPSTREAM_API = f"https://api.github.com/repos/{UPSTREAM_REPOSITORY}"


USER_AGENT = "open-code-review-toolkit-compatibility/1"


HTTP_TIMEOUT_SECONDS = 30


MAX_HTTP_BYTES = 2_000_000


MAX_ASSET_BYTES = 64 * 1024 * 1024


MAX_ASSETS = 16


MAX_TOTAL_ASSET_BYTES = 384 * 1024 * 1024


MAX_RELEASES_PER_PAGE = 50


MAX_RELEASE_PAGES = 4


MAX_ISSUE_PAGES = 10


MAX_ISSUE_RESPONSE_BYTES = 8 * 1024 * 1024


MAX_RELEASE_CHANGES_CHARS = 4_000


MAX_RELEASE_CHANGES_LINES = 50


MAX_QUALIFICATION_CHAIN = 10


MAX_CLI_PROBE_BYTES = 100_000


MAX_NUMERIC_PROBE_ROUNDS = 1_000


MAX_GROUPING_INVENTORY_ENTRIES = 100


MAX_GROUPING_PATH_CHARS = 1_000


MAX_GROUPING_CHURN = 1_000_000_000

GROUPING_TOOL = "submit_review_groups"
GROUPING_TOOL_PREFIX = "## Changed files\n\n"
GROUPING_TOOL_SUFFIXES = (
    f"\n\nSubmit all groups using `{GROUPING_TOOL}`.",
    f"\n\nSubmit the related file sets using `{GROUPING_TOOL}`.",
)
GROUPING_EVIDENCE_HEADER = "\n## Change evidence\n\n"
MAX_GROUPING_EVIDENCE_ROWS = 24


GROUPING_PROMPT_PREFIX = "Group the following changed files:\n\n"


GROUPING_RESPONSE_BOUNDARY = (
    '\n\nRespond with a JSON array, where "files" holds the integer indices shown in '
    "brackets beside each file:"
)


DOWNLOAD_ATTEMPTS = 3


VERSION_RE = re.compile(r"^v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


VERSION_LINE_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


SHA256_RE = re.compile(r"^(?:sha256:)?([0-9a-f]{64})$")


REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


PUBLISHED_AT_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")


SAFE_NOTES_RE = re.compile(
    r"\b(fix|bug|documentation|docs|test|chore|refactor|performance)\b", re.I
)


MATERIAL_NOTES_RE = re.compile(
    r"\b(breaking|remove[ds]?|deprecat|security|vulnerab|protocol|schema|format|cli|flag|config|providers?|gitlab|features?|llm|openrouter|models?|timeouts?|deadlines?|planning|opt[- ]in)\b"
    r"|^[ \t]*-[ \t]*feat(?:\([^\r\n)]{1,80}\))?:",
    re.I | re.M,
)


REQUIRED_REVIEW_FLAGS = {
    "--audience",
    "--effort",
    "--background-file",
    "--format",
    "--max-tokens-budget",
    "--max-tools",
    "--from",
    "--preview",
    "--rule",
    "--to",
}


PRIOR_FINDING_RECHECK_MARKER = "Prior/filter-surviving findings remain unverified"


MAX_TOOLS_NORMALIZATION_RE = re.compile(
    r"\[ocr\] --max-tools ([0-9]{1,12}) is below minimum ([0-9]{1,12}), "
    r"using ([0-9]{1,12})\n?\Z"
)


MAX_TOOLS_NEGATIVE_RE = re.compile(
    r"Error: --max-tools must be a non-negative integer "
    r"\(0 means use template default\)\n?\Z"
)


MAX_TOKENS_BUDGET_NEGATIVE_RE = re.compile(
    r"Error: --max-tokens-budget must be a non-negative integer "
    r"\(0 means unlimited\)\n?\Z"
)


CURRENT_NUMERIC_CLI_CONTRACT: dict[str, object] = {
    "max_tokens_budget": {
        "cases": {
            "invalid_below": {"effective": None, "input": -1, "outcome": "rejected"},
            "minimum": {"effective": 1, "input": 1, "outcome": "accepted"},
            "omitted": {"effective": "unlimited", "input": None, "outcome": "accepted"},
            "representative": {"effective": 30000, "input": 30000, "outcome": "accepted"},
            "sentinel": {"effective": "unlimited", "input": 0, "outcome": "accepted"},
        },
        "maximum": None,
        "owner": "ocr-cli",
    },
    "max_tools": {
        "cases": {
            "invalid_below": {"effective": None, "input": -1, "outcome": "rejected"},
            "minimum": {"effective": 50, "input": 50, "outcome": "accepted"},
            "minimum_minus_one": {
                "effective": 50,
                "input": 49,
                "outcome": "normalized",
                "reported_normalization": 50,
            },
            "omitted": {"effective": 100, "input": None, "outcome": "accepted"},
            "representative": {"effective": 125, "input": 125, "outcome": "accepted"},
            "sentinel": {"effective": 100, "input": 0, "outcome": "accepted"},
            "lower_override": {"effective": 75, "input": 75, "outcome": "accepted"},
            "template_value": {"effective": 100, "input": 100, "outcome": "accepted"},
        },
        "maximum": None,
        "owner": "ocr-cli-or-template-default",
        "reported_minimum": 50,
        "manifest_limit_verified": True,
    },
    "result": "passed",
}


DEFAULT_RULE_CONTROL_PATHS = ("BUILDX", "nested/WORKSPACES")

CURRENT_LANGUAGE_RULES = {
    "src/core.clj": "**/*.{clj,cljs,cljc,edn}",
    "src/nested/view.cljs": "**/*.{clj,cljs,cljc,edn}",
    "src/shared.cljc": "**/*.{clj,cljs,cljc,edn}",
    "deps.edn": "**/*.{clj,cljs,cljc,edn}",
    "app/src/Program.cs": "**/*.cs",
    "bazel/rules.bzl": "**/*.{bzl,bazel,star}",
    "bazel/defs.bazel": "**/*.{bzl,bazel,star}",
    "bazel/config.star": "**/*.{bzl,bazel,star}",
    "BUILD": "**/{BUILD,WORKSPACE}",
    "WORKSPACE": "**/{BUILD,WORKSPACE}",
    "nested/BUILD": "**/{BUILD,WORKSPACE}",
    "nested/WORKSPACE": "**/{BUILD,WORKSPACE}",
    "views/page.pug": "**/*.pug",
    "views/page.jinja2": "**/*.{jinja2,j2}",
    "views/component.j2": "**/*.{jinja2,j2}",
    "rtl/module.v": "**/*.{v,sv,vh}",
    "rtl/include.vh": "**/*.{v,sv,vh}",
    "rtl/module.sv": "**/*.{v,sv,vh}",
    "rtl/entity.vhd": "**/*.{vhd,vhdl}",
    "rtl/entity.vhdl": "**/*.{vhd,vhdl}",
    "src/module.mjs": "**/*.{ts,js,tsx,jsx,mjs,cjs}",
    "src/module.cjs": "**/*.{ts,js,tsx,jsx,mjs,cjs}",
    "native/source.cxx": "**/*.{cpp,cc,cxx,hpp,hxx}",
    "native/header.hxx": "**/*.{cpp,cc,cxx,hpp,hxx}",
    "native/object.mm": "**/*.mm",
    "src/parser.ml": "**/*.{ml,mli}",
    "src/parser.mli": "**/*.{ml,mli}",
    "src/component.re": "**/*.{re,rei}",
    "src/component.rei": "**/*.{re,rei}",
    "scripts/setup.kts": "**/*.{kt,kts}",
    "policies/authz.rego": "**/*.rego",
    "types/interface.pyi": "**/*.{py,pyi,ipynb}",
    "src/Program.fs": "**/*.{fs,fsi,fsx}",
    "src/Program.fsi": "**/*.{fs,fsi,fsx}",
    "scripts/check.fsx": "**/*.{fs,fsi,fsx}",
    "scripts/setup.ps1": "**/*.{ps1,psm1,psd1}",
    "scripts/module.psm1": "**/*.{ps1,psm1,psd1}",
    "scripts/module.psd1": "**/*.{ps1,psm1,psd1}",
    "scripts/setup.nu": "**/*.nu",
    "shaders/main.glsl": "**/*.{glsl,hlsl,wgsl,metal}",
    "shaders/main.hlsl": "**/*.{glsl,hlsl,wgsl,metal}",
    "shaders/main.wgsl": "**/*.{glsl,hlsl,wgsl,metal}",
    "shaders/main.metal": "**/*.{glsl,hlsl,wgsl,metal}",
    "infra/main.tofu": "**/*.{tf,tofu,hcl,tfvars}",
    "config/settings.jsonc": "**/*.{json,json5,jsonc}",
    "views/page.ejs": "**/*.{ejs,liquid,njk}",
    "views/page.liquid": "**/*.{ejs,liquid,njk}",
    "views/page.njk": "**/*.{ejs,liquid,njk}",
    "views/page.haml": "**/*.{haml,slim}",
    "views/page.slim": "**/*.{haml,slim}",
    "views/page.erb": "**/*.erb",
    "src/Main.scala": "**/*.scala",
}


CURRENT_DEFAULT_EXCLUDED_PATHS = (
    "test/nested/core.clj",
    "src/core_test.cljs",
    "resources/public/js/compiled/app.js",
    "resources/public/js/compiled/config.edn",
    ".cpcache/cache.edn",
    ".shadow-cljs/build.edn",
    "src/test/kotlin/scripts/Example.kts",
    "test/parser.ml",
    "src/test_helpers.py",
    "src/WidgetTest.fs",
    "node_modules/example/index.ts",
    "dist/generated.js",
)


PYTEST_PREFIX_EXCLUDED_PATH = "src/test_helpers.py"


PYTEST_PREFIX_CONTROL_PATHS = ("src/contest_helpers.py", "src/test_helpers.go")


REQUIRED_ASSETS = {
    "opencodereview-darwin-amd64",
    "opencodereview-darwin-arm64",
    "opencodereview-linux-amd64",
    "opencodereview-linux-arm64",
    "opencodereview-windows-amd64.exe",
    "opencodereview-windows-arm64.exe",
    "sha256sum.txt",
}
NATIVE_EXECUTABLE_ASSETS = REQUIRED_ASSETS - {"sha256sum.txt"}
HOSTED_EXECUTABLE_ASSET = "opencodereview-linux-amd64"


KNOWN_OPTIONAL_CAPABILITIES = {
    "llm_result_identity",
    "per_run_model_override",
    "per_run_provider_override",
    "review_effort",
    "semantic_grouping",
}


QUALIFICATION_STATUS_SCHEMA = "ocr-toolkit.compatibility-status/v1"


QUALIFICATION_PHASES = {"environment", "metadata", "artifact", "contracts", "evidence", "complete"}


CONTRACT_MISMATCH_REASONS = frozenset(
    {
        "invalid-result",
        "invalid-preview",
        "publication-contract",
        "range-contract",
        "cli-contract",
        "budget-contract",
        "provider-contract",
        "mcp-contract",
        "analysis-contract",
    }
)

QUALIFICATION_REASONS = {
    *CONTRACT_MISMATCH_REASONS,
    "dependency-setup-failed",
    "metadata-invalid",
    "metadata-request-failed",
    "artifact-verification-failed",
    "contract-probe-failed",
    "evidence-write-failed",
    "issue-body-write-failed",
    "status-write-failed",
    "unexpected-error",
    "compatible",
}


QUALIFICATION_FAILURE_REASONS = {
    "environment": frozenset({"dependency-setup-failed"}),
    "metadata": frozenset({"metadata-invalid", "metadata-request-failed", "unexpected-error"}),
    "artifact": frozenset({"artifact-verification-failed", "unexpected-error"}),
    "contracts": frozenset({"contract-probe-failed", "unexpected-error"}),
    "evidence": frozenset(
        {
            "evidence-write-failed",
            "issue-body-write-failed",
            "status-write-failed",
            "unexpected-error",
        }
    ),
}


T = TypeVar("T")

# Supplemental exact-version evidence for terminal review failure details.
FILE_READ_MISSES_HANDOFF = {
    "terminal_missing_file": True,
    "terminal_past_end": True,
    "other_failure_retained": True,
}
