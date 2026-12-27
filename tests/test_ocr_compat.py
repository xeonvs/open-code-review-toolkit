"""Contracts for OCR release discovery and compatibility qualification."""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from ocr_toolkit import preflight
from tests.support import PROJECT_ROOT, patched_attr, patched_env

SCRIPT = PROJECT_ROOT / "scripts" / "ocr_compat.py"
MANIFEST = PROJECT_ROOT / "compatibility" / "ocr-support.json"
ARCHIVE = MANIFEST.parent / "ocr-archive.json"
FROZEN_113_VERSION = "1.13.10"


def load_script() -> ModuleType:
    """Load production owners; patches target their actual module globals."""
    for name in tuple(sys.modules):
        if name == "ocr_qualification" or name.startswith("ocr_qualification."):
            del sys.modules[name]
    with patched_attr(sys, "path", [str(SCRIPT.parent), *sys.path]):
        importlib.import_module("ocr_qualification.cli")
        return importlib.import_module("ocr_qualification")


def current_contracts(module: ModuleType, version: str = "1.12.8") -> dict[str, Any]:
    """Extend a frozen fixture with the live contract selected for one version."""

    if module.core._version(version) < module.contracts.history.HISTORICAL_CUTOFF:
        return module.core.load_json(PROJECT_ROOT / f"compatibility/evidence/ocr-{version}.json")[
            "contracts"
        ]
    contracts = module.core.load_json(PROJECT_ROOT / "compatibility/evidence/ocr-1.11.5.json")[
        "contracts"
    ]
    contracts["numeric_cli_probe"] = module.contracts._numeric_contract_for_version(version)
    contracts["reasoning_effort_probe"] = {
        "result": "passed",
        "protocols": ["openai", "openai-responses"],
        "efforts": ["unset", "none", "high"],
        "responses_siblings_preserved": True,
        "provider_acceptance": "not-tested",
    }
    contracts["language_rule_probe"].update(
        {
            "extensions": sorted(
                {
                    Path(path).suffix
                    for path in module.contracts._language_rules_for_version(version)
                    if Path(path).suffix
                }
            ),
            "selected": len(module.contracts._language_rules_for_version(version)),
            "default_excluded_paths": list(
                module.contracts._default_excluded_paths_for_version(version)
            ),
            "paths": sorted(module.contracts._language_rules_for_version(version)),
            "excluded_paths": list(module.contracts._language_negative_paths_for_version(version)),
            "rule_documents": ["clojure", "csharp", "starlark"],
            "default_rule_paths": list(module.settings.DEFAULT_RULE_CONTROL_PATHS),
        }
    )
    contracts["stream_override_probe"] = {
        "result": "passed",
        "protocols": ["openai", "openai-responses", "anthropic"],
        "explicit_false": "preserved",
        "non_boolean": "omitted",
        "unset": "omitted",
        "provider_acceptance": "not-tested",
    }
    contracts["comparison_sides_probe"] = {
        "result": "passed",
        "tools": ["file_read", "file_find", "code_search"],
        "default_side": "new",
        "old_ref": "resolved-base",
        "new_ref": "resolved-head",
        "invalid_sides_rejected": True,
        "renamed_paths": "side-relative",
        "deleted_paths": "old-only",
        "worktree": "preserved",
        "target_tip": "not-used",
    }
    contracts["csharp_context_probe"] = {
        "result": "passed",
        "rules_in_main_request": True,
        "context_paths": ["Directory.Build.props", "app/Project.csproj", "global.json"],
        "execution": "read-only-native-tools",
    }
    contracts["clojure_context_probe"] = {
        "result": "passed",
        "rules_in_main_request": True,
        "context_paths": ["deps.edn"],
        "execution": "read-only-native-tools",
    }
    contracts["provider_directory_preview_probe"] = {
        "result": "passed",
        "tracked_provider_directory": ("reported"),
    }
    contracts["excluded_coverage_probe"] = dict(module.contracts.exclusions.EXPECTED)
    contracts["tool_declarations_probe"] = dict(module.contracts.declarations.EXPECTED)
    return contracts


def set_manifest_recommendation(module: ModuleType, manifest: dict[str, Any], version: str) -> None:
    """Move a synthetic manifest and its independent runtime window together."""

    manifest["recommended_version"] = version
    manifest["monitoring_floor"] = version
    manifest["runtime_support"] = module.contracts._rolling_runtime_support(version)


def test_live_contract_runner_uses_candidate_epoch_validation() -> None:
    module = load_script()
    source = inspect.getsource(module.probes.run_contracts)

    assert "_validate_contracts_for_version(version, contracts)" in source
    assert "_validate_current_contracts(contracts)" not in source


def test_live_language_probe_paths_follow_candidate_epoch() -> None:
    module = load_script()
    rules = module.contracts._language_rules_for_version(FROZEN_113_VERSION)
    assert rules["policies/authz.rego"] == "**/*.rego"
    assert rules["types/interface.pyi"] == "**/*.{py,pyi,ipynb}"
    assert rules["views/page.jinja2"] == "**/*.{jinja2,j2}"
    assert rules["src/Program.fs"] == "**/*.{fs,fsi,fsx}"
    assert rules["scripts/setup.ps1"] == "**/*.{ps1,psm1,psd1}"
    assert set(module.contracts._language_negative_paths_for_version(FROZEN_113_VERSION)) == {
        "rtl/include.svh",
        "nested/BUILD.bak",
    }


def release(version: str, *, body: str = "fix: correct parser bug") -> dict[str, Any]:
    return {
        "tag_name": f"v{version}",
        "draft": False,
        "prerelease": False,
        "body": body,
        "published_at": "2026-07-27T00:00:00Z",
    }


def manifest_before_1_11_3(module: ModuleType) -> dict[str, Any]:
    """Return the committed support chain as it stood before 1.11.3 promotion."""

    manifest = module.core.load_json(ARCHIVE)
    set_manifest_recommendation(module, manifest, "1.11.2")
    manifest["releases"] = [
        item for item in manifest["releases"] if module.core._version(item["version"]) < (1, 11, 3)
    ]
    return manifest


def manifest_before_1_11_7(module: ModuleType) -> dict[str, Any]:
    """Return the committed support chain immediately before this promotion."""

    manifest = module.core.load_json(ARCHIVE)
    set_manifest_recommendation(module, manifest, "1.11.6")
    manifest["releases"] = [
        item for item in manifest["releases"] if module.core._version(item["version"]) <= (1, 11, 6)
    ]
    return manifest


def test_committed_manifest_is_valid_and_has_recommended_tested_baseline() -> None:
    """Keep qualified history and exact rolling runtime admission synchronized."""
    module = load_script()
    manifest = module.core.load_json(MANIFEST)

    module.contracts.validate_manifest(manifest, PROJECT_ROOT)

    assert manifest["schema_version"] == 2
    assert manifest["recommended_version"] == preflight.RECOMMENDED_OCR_VERSION
    assert manifest["monitoring_floor"] == preflight.RECOMMENDED_OCR_VERSION
    assert manifest["runtime_support"]["rejected_before"] == "1.15.0"
    assert preflight.SUPPORTED_OCR_VERSIONS[0] == "1.15.0"
    assert "1.14.11" in {row["version"] for row in manifest["releases"]}
    assert "1.14.11" not in preflight.SUPPORTED_OCR_VERSIONS
    assert module.contracts.qualified_runtime_versions(manifest) == (
        list(preflight.SUPPORTED_OCR_VERSIONS),
        list(preflight.DEPRECATED_OCR_VERSIONS),
    )


def test_runtime_window_preserves_patch_floor_on_promotion_and_skips_untested() -> None:
    module = load_script()
    rules = module.contracts
    manifest = module.core.load_json(MANIFEST)
    manifest["releases"] = [
        {"version": version, "status": status}
        for version, status in (
            ("1.14.9", "tested"),
            ("1.14.11", "tested"),
            ("1.14.12", "tested"),
            ("1.14.13", "incompatible"),
            ("1.14.14", "tested"),
        )
    ]
    set_manifest_recommendation(module, manifest, "1.14.14")
    assert manifest["runtime_support"]["rejected_before"] == "1.14.12"
    assert rules.qualified_runtime_versions(manifest) == (["1.14.12", "1.14.14"], [])
    assert rules._rolling_runtime_support("1.15.0")["rejected_before"] == "1.15.0"
    assert rules._rolling_runtime_support("1.15.1")["rejected_before"] == "1.15.0"
    assert rules._rolling_runtime_support("1.15.2")["rejected_before"] == "1.15.0"
    assert rules._rolling_runtime_support("1.15.3")["rejected_before"] == "1.15.0"
    del manifest["runtime_support"]["rejected_before"]
    with pytest.raises(module.core.CompatibilityError, match="patch floor"):
        rules.qualified_runtime_versions(manifest)


def test_archived_catalog_keeps_frozen_evidence_and_asset_digests() -> None:
    module = load_script()
    manifest = module.core.load_json(ARCHIVE)
    module.contracts.validate_manifest(manifest, PROJECT_ROOT)
    historical_releases = [
        ("1.7.17", "tested"),
        ("1.8.0", "tested"),
        ("1.8.1", "tested"),
        ("1.8.2", "tested"),
        ("1.8.3", "tested"),
        ("1.8.4", "tested"),
        ("1.8.5", "tested"),
        ("1.8.6", "tested"),
        ("1.8.7", "tested"),
        ("1.8.8", "tested"),
        ("1.8.9", "tested"),
        ("1.8.10", "tested"),
        ("1.9.0", "tested"),
        ("1.9.1", "tested"),
        ("1.9.2", "tested"),
        ("1.9.3", "tested"),
        ("1.9.4", "tested"),
        ("1.9.5", "tested"),
        ("1.9.6", "tested"),
        ("1.9.7", "tested"),
        ("1.9.8", "tested"),
        ("1.9.9", "tested"),
        ("1.9.10", "tested"),
        ("1.10.0", "tested"),
        ("1.10.1", "tested"),
        ("1.10.2", "tested"),
        ("1.11.0", "tested"),
        ("1.11.1", "tested"),
        ("1.11.2", "tested"),
        ("1.11.3", "tested"),
        ("1.11.4", "tested"),
        ("1.11.5", "tested"),
        ("1.11.6", "tested"),
        ("1.11.7", "tested"),
        ("1.11.8", "tested"),
        ("1.11.9", "tested"),
        ("1.12.0", "tested"),
        ("1.12.1", "tested"),
        ("1.12.2", "tested"),
        ("1.12.3", "tested"),
        ("1.12.4", "tested"),
        ("1.12.5", "tested"),
        ("1.12.6", "tested"),
        ("1.12.7", "tested"),
        ("1.12.8", "tested"),
        ("1.12.9", "tested"),
        ("1.12.10", "tested"),
        ("1.12.11", "tested"),
        ("1.12.12", "tested"),
        ("1.12.13", "tested"),
        ("1.13.0", "tested"),
        ("1.13.1", "tested"),
        ("1.13.2", "tested"),
        ("1.13.3", "tested"),
        ("1.13.4", "tested"),
        ("1.13.5", "tested"),
        ("1.13.6", "tested"),
        ("1.13.7", "tested"),
        ("1.13.8", "tested"),
        ("1.13.9", "tested"),
        ("1.13.10", "tested"),
        ("1.13.11", "tested"),
        ("1.13.12", "tested"),
        ("1.13.13", "tested"),
    ]

    releases = [(item["version"], item["status"]) for item in manifest["releases"]]
    assert releases == historical_releases


def test_language_probe_generation_and_validation_share_canonical_order() -> None:
    """Keep regenerated evidence byte-compatible with the manifest validator."""

    module = load_script()
    version = FROZEN_113_VERSION
    contracts = current_contracts(module, version)
    extensions = contracts["language_rule_probe"]["extensions"]
    assert extensions == sorted(
        {
            Path(path).suffix
            for path in module.contracts._language_rules_for_version(version)
            if Path(path).suffix
        }
    )
    module.contracts._validate_current_contracts(contracts, version)
    extensions.reverse()
    with pytest.raises(module.core.CompatibilityError, match="language_rule_probe"):
        module.contracts._validate_current_contracts(contracts, version)


@pytest.mark.parametrize(
    ("version", "selected", "preview_state"),
    [(FROZEN_113_VERSION, 52, "reported")],
)
def test_current_contract_selects_live_language_and_preview_epoch(
    version: str, selected: int, preview_state: str
) -> None:
    module = load_script()
    contracts = current_contracts(module, version)

    module.contracts._validate_current_contracts(contracts, version)
    assert contracts["language_rule_probe"]["selected"] == selected
    assert (
        contracts["provider_directory_preview_probe"]["tracked_provider_directory"] == preview_state
    )


@pytest.mark.parametrize(
    "version",
    [
        "1.11.7",
        "1.11.8",
        "1.12.0",
        "1.12.1",
        "1.12.6",
        "1.12.7",
        "1.12.8",
        "1.12.10",
        "1.12.11",
        "1.12.13",
    ],
)
def test_frozen_language_epochs_use_readback_without_live_execution(version: str) -> None:
    module = load_script()
    evidence = module.core.load_json(PROJECT_ROOT / f"compatibility/evidence/ocr-{version}.json")
    module.contracts._validate_evidence_contracts(version, evidence)
    for projection in (
        module.contracts._language_rules_for_version,
        module.contracts._language_negative_paths_for_version,
        module.contracts._default_excluded_paths_for_version,
        module.contracts._numeric_contract_for_version,
    ):
        with pytest.raises(module.core.CompatibilityError, match="frozen readback-only"):
            projection(version)
    evidence["contracts"]["language_rule_probe"]["result"] = "invalid"
    with pytest.raises(module.core.CompatibilityError):
        module.contracts._validate_evidence_contracts(version, evidence)


@pytest.mark.parametrize("extension", [".j2", ".jinja2"])
def test_jinja_contract_requires_both_selection_and_rule_evidence(extension: str) -> None:
    module = load_script()
    previous = current_contracts(module, "1.12.10")
    module.contracts._validate_contracts_for_version("1.12.10", previous)
    assert extension not in previous["language_rule_probe"]["extensions"]
    with pytest.raises(module.core.CompatibilityError, match="historical qualification"):
        module.contracts._validate_contracts_for_version("1.12.11", previous)
    current = current_contracts(module, "1.12.11")
    module.contracts._validate_contracts_for_version("1.12.11", current)
    current["language_rule_probe"]["extensions"].remove(extension)
    with pytest.raises(module.core.CompatibilityError, match="historical qualification"):
        module.contracts._validate_contracts_for_version("1.12.11", current)


def test_manifest_rejects_recommended_candidate(tmp_path: Path) -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    recommended = next(
        item for item in manifest["releases"] if item["version"] == manifest["recommended_version"]
    )
    recommended["status"] = "observed-candidate"

    with pytest.raises(module.core.CompatibilityError, match="recommended_version"):
        module.contracts.validate_manifest(manifest, PROJECT_ROOT)


def test_manifest_rejects_evidence_hash_mismatch() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    manifest["releases"][0]["evidence_sha256"] = "0" * 64

    with pytest.raises(module.core.CompatibilityError, match="evidence hash mismatch"):
        module.contracts.validate_manifest(manifest, PROJECT_ROOT)


def test_manifest_rejects_floor_above_recommended() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    manifest["monitoring_floor"] = "2.0.0"

    with pytest.raises(module.core.CompatibilityError, match="monitoring_floor"):
        module.contracts.validate_manifest(manifest, PROJECT_ROOT)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("supported_lines", ["1.10", "1.12"]),
        ("deprecated_lines", ["1.9"]),
        ("rejected_before", "1.9.0"),
        ("rejected_before", "1.14.0"),
        ("qualified_patches_only", False),
    ],
)
def test_manifest_rejects_runtime_window_drift(field: str, value: object) -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    manifest["runtime_support"][field] = value

    with pytest.raises(module.core.CompatibilityError, match="runtime_support"):
        module.contracts.validate_manifest(manifest, PROJECT_ROOT)


def test_manifest_rejects_missing_required_review_budget_evidence(tmp_path: Path) -> None:
    module = load_script()
    root = tmp_path
    compatibility = root / "compatibility"
    evidence_dir = compatibility / "evidence"
    evidence_dir.mkdir(parents=True)
    source_evidence = PROJECT_ROOT / "compatibility" / "evidence" / "ocr-1.9.5.json"
    evidence = json.loads(source_evidence.read_text(encoding="utf-8"))
    evidence["contracts"].pop("review_budget_probe")
    evidence_path = evidence_dir / "ocr-1.9.5.json"
    evidence_path.write_bytes(module.core.canonical_json(evidence))

    manifest = module.core.load_json(ARCHIVE)
    manifest["releases"] = [item for item in manifest["releases"] if item["version"] == "1.9.5"]
    manifest["releases"][0]["evidence_sha256"] = hashlib.sha256(
        evidence_path.read_bytes()
    ).hexdigest()

    with pytest.raises(module.core.CompatibilityError, match="partial review budget behavior"):
        module.contracts.validate_manifest(manifest, root)


def test_manifest_rejects_assets_that_differ_from_evidence() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    manifest["releases"][0]["assets"][0]["sha256"] = "f" * 64

    with pytest.raises(module.core.CompatibilityError, match="assets disagree"):
        module.contracts.validate_manifest(manifest, PROJECT_ROOT)


@pytest.mark.parametrize(
    "corruption",
    [
        "lost-comment",
        "changed-suggestion",
        "wrong-anchor",
        "missing-warning",
        "missing-arguments",
        "malformed-json",
        "top-level-list",
        "top-level-string",
        "top-level-null",
        "tool-calls-list",
        "tool-calls-string",
        "tool-calls-null",
        "failure-details-object",
        "detail-string",
    ],
)
def test_comment_probe_rejects_broken_boundary_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corruption: str
) -> None:
    """Ensure the qualification verifier cannot certify lost output or diagnostic data."""

    import contextlib

    module = load_script()
    monkeypatch.setattr(
        module.execution, "_synthetic_repo", lambda *_: (tmp_path, "a" * 40, "b" * 40)
    )
    mode = "array"

    def gateway(**kwargs: object) -> object:
        nonlocal mode
        mode = str(kwargs["comment_mode"])
        return contextlib.nullcontext("http://127.0.0.1:1/v1")

    def observation(*_args: object, **_kwargs: object) -> str:
        invalid_top_levels = {
            "malformed-json": "{",
            "top-level-list": "[]",
            "top-level-string": '"invalid"',
            "top-level-null": "null",
        }
        if corruption in invalid_top_levels:
            return invalid_top_levels[corruption]
        comments = [
            {**item, "start_line": 2} for item in module.peer._comment_probe_records("example.py")
        ]
        warnings = [{"type": "comment_args_repaired"}] if mode == "repaired" else []
        calls = {}
        if mode == "rejected":
            comments = []
            detail = {
                "tool_call_number": 1,
                "tool_name": "code_comment",
                "error": "invalid character",
                "arguments": module.peer._comment_probe_arguments(mode, "example.py"),
            }
            if corruption == "missing-arguments":
                detail.pop("arguments")
            calls = {
                "total": 1,
                "by_tool": {"code_comment": 1},
                "failure": 1,
                "failure_by_tool": {"code_comment": 1},
                "failure_details": [detail],
            }
            invalid_calls: dict[str, object] = {
                "tool-calls-list": [],
                "tool-calls-string": "invalid",
                "tool-calls-null": None,
            }
            if corruption in invalid_calls:
                calls = invalid_calls[corruption]
            elif corruption == "failure-details-object":
                calls["failure_details"] = {"detail": detail}
            elif corruption == "detail-string":
                calls["failure_details"] = ["invalid"]
        elif corruption == "lost-comment":
            comments.pop()
        elif corruption == "changed-suggestion":
            comments[0]["suggestion_code"] = "wrong"
        elif corruption == "wrong-anchor":
            comments[0]["start_line"] = 99
        elif corruption == "missing-warning":
            warnings = []
        return json.dumps({"comments": comments, "warnings": warnings, "tool_calls": calls})

    monkeypatch.setattr(module.peer, "_stub_gateway", gateway)
    monkeypatch.setattr(module.execution, "_run", observation)
    with pytest.raises(module.core.CompatibilityError, match="comment arguments"):
        module.comments._comment_arguments_probe(tmp_path / "ocr", tmp_path)


def test_qualify_cli_closes_malformed_comment_probe_as_contract_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Malformed OCR JSON reaches a safe failed status without an uncaught traceback."""

    import contextlib

    module = load_script()
    output = tmp_path / "evidence.json"
    status_output = tmp_path / "status.json"
    binary_digest = hashlib.sha256(b"x").hexdigest()
    assets = [
        module.core.Asset(
            name="opencodereview-linux-amd64",
            size=1,
            sha256=binary_digest,
            url="https://github.com/alibaba/open-code-review/releases/download/v1.14.0/bin",
        ),
        module.core.Asset(
            name="sha256sum.txt",
            size=1,
            sha256="1" * 64,
            url="https://github.com/alibaba/open-code-review/releases/download/v1.14.0/sums",
        ),
    ]

    def download(asset: Any, directory: Path) -> Path:
        path = directory / asset.name
        path.write_bytes(b"x")
        return path

    monkeypatch.setattr(module.assets, "release_assets", lambda _release: assets)
    monkeypatch.setattr(module.assets, "_download", download)
    monkeypatch.setattr(
        module.assets,
        "parse_checksum_file",
        lambda _path: {"opencodereview-linux-amd64": binary_digest},
    )
    monkeypatch.setattr(
        module.execution, "_synthetic_repo", lambda root, _env: (root, "a" * 40, "b" * 40)
    )
    monkeypatch.setattr(
        module.peer,
        "_stub_gateway",
        lambda **_kwargs: contextlib.nullcontext("http://127.0.0.1:1/v1"),
    )
    monkeypatch.setattr(module.execution, "_run", lambda *_args, **_kwargs: "{")
    monkeypatch.setattr(
        module.probes,
        "run_contracts",
        lambda binary, _version, directory, _asset: module.comments._comment_arguments_probe(
            binary, directory
        ),
    )

    with (
        patched_env(RUNNER_OS="Linux"),
        patched_attr(module.assets, "_request_json", lambda _url: release("1.14.0")),
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(MANIFEST),
                "qualify",
                "--tag",
                "v1.14.0",
                "--output",
                str(output),
                "--status-output",
                str(status_output),
            ]
        )

    captured = capsys.readouterr()
    status = json.loads(status_output.read_text(encoding="utf-8"))
    assert result == 1
    assert status["phase"] == "contracts"
    assert status["reason"] == "contract-probe-failed"
    assert status["result"] == "failed"
    assert "comment arguments array: review did not emit JSON" in captured.err
    assert "Traceback" not in captured.err
    assert not output.exists()


def test_discovery_filters_known_prerelease_and_old_versions() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    payload = [
        release("1.8.1"),
        release("1.8.0"),
        {**release("1.8.2"), "prerelease": True},
        release("2.0.0", body="breaking: replace result schema"),
        {"tag_name": "nightly", "draft": False, "prerelease": False},
    ]

    with patched_attr(module.assets, "_request_json", lambda _url: payload):
        unseen = module.assets.discover_unseen(manifest)

    assert [item["tag_name"] for item in unseen] == ["v2.0.0"]


def test_discovery_pages_until_the_monitoring_floor() -> None:
    module = load_script()
    manifest = manifest_before_1_11_3(module)
    first_page = [release("1.11.3")]
    first_page.append(release("1.10.99"))
    first_page.extend({"draft": True} for _ in range(module.settings.MAX_RELEASES_PER_PAGE - 2))
    second_page = [release("2.0.0"), release("1.11.2")]
    requested: list[str] = []

    def fake_request(url: str) -> list[dict[str, Any]]:
        requested.append(url)
        return first_page if "page=1" in url else second_page

    with patched_attr(module.assets, "_request_json", fake_request):
        unseen = module.assets.discover_unseen(manifest)

    assert [item["tag_name"] for item in unseen] == ["v1.11.3", "v2.0.0"]
    assert len(requested) == 2


def test_discovery_honors_exact_stable_release_ceiling() -> None:
    module = load_script()
    manifest = manifest_before_1_11_7(module)
    payload = [
        release("1.12.0"),
        release("1.11.9"),
        release("1.11.8"),
        release("1.11.7"),
        release("1.11.6"),
    ]

    with patched_attr(module.assets, "_request_json", lambda _url: payload):
        unseen = module.assets.discover_unseen(manifest, through_tag="v1.11.9")

    assert [item["tag_name"] for item in unseen] == ["v1.11.7", "v1.11.8", "v1.11.9"]


def test_discovery_rejects_missing_release_ceiling() -> None:
    module = load_script()
    manifest = manifest_before_1_11_7(module)
    payload = [release("1.11.8"), release("1.11.7"), release("1.11.6")]

    with patched_attr(module.assets, "_request_json", lambda _url: payload):
        with pytest.raises(module.core.CompatibilityError, match="ceiling was not found"):
            module.assets.discover_unseen(manifest, through_tag="v1.11.9")


def test_discovery_fails_when_bounded_pages_do_not_reach_floor() -> None:
    module = load_script()
    manifest = manifest_before_1_11_3(module)
    page = [release("1.11.3")]
    page.extend({"draft": True} for _ in range(module.settings.MAX_RELEASES_PER_PAGE - 1))

    with patched_attr(module.assets, "_request_json", lambda _url: page):
        with pytest.raises(module.core.CompatibilityError, match="monitoring floor"):
            module.assets.discover_unseen(manifest)


def test_qualification_matrix_uses_adjacent_predecessors() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    manifest["recommended_version"] = "1.8.6"

    matrix = module.assets.qualification_matrix(manifest, [release("1.8.8"), release("1.8.7")])

    assert matrix == {
        "include": [
            {
                "comparison_version": "1.8.6",
                "tag": "v1.8.7",
                "tested_baseline_version": "1.8.6",
            },
            {
                "comparison_version": "1.8.7",
                "tag": "v1.8.8",
                "tested_baseline_version": "1.8.6",
            },
        ]
    }


def test_qualification_matrix_preserves_a_release_gap_for_human_review() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    manifest["recommended_version"] = "1.8.6"

    matrix = module.assets.qualification_matrix(manifest, [release("1.8.8")])

    assert matrix["include"][0]["comparison_version"] == "1.8.6"


def test_qualification_matrix_accepts_the_next_manual_patch() -> None:
    module = load_script()
    manifest = manifest_before_1_11_3(module)

    matrix = module.assets.qualification_matrix(manifest, [release("1.11.3")])

    assert matrix == {
        "include": [
            {
                "comparison_version": "1.11.2",
                "tag": "v1.11.3",
                "tested_baseline_version": "1.11.2",
            }
        ]
    }


def test_qualification_matrix_rejects_duplicate_releases() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)

    with pytest.raises(module.core.CompatibilityError, match="duplicate version"):
        module.assets.qualification_matrix(manifest, [release("1.8.9"), release("1.8.9")])


def test_large_qualification_queue_starts_with_oldest_ten() -> None:
    module = load_script()
    manifest = {"recommended_version": "2.0.0"}
    candidates = [release(f"2.0.{patch}") for patch in range(11, 0, -1)]
    result = module.assets.qualification_matrix(manifest, candidates)
    assert [entry["tag"] for entry in result["include"]] == [f"v2.0.{n}" for n in range(1, 11)]
    assert result["include"][-1]["comparison_version"] == "2.0.9"
    continued = module.assets.qualification_matrix(manifest, candidates, after_tag="v2.0.10")
    assert continued["include"] == [
        {"tag": "v2.0.11", "comparison_version": "2.0.10", "tested_baseline_version": "2.0.0"}
    ]
    with pytest.raises(module.core.CompatibilityError, match="was not discovered"):
        module.assets.qualification_matrix(manifest, candidates, after_tag="v2.0.12")


@pytest.mark.parametrize(
    "notes",
    [
        "fix(llm): allow unlisted OpenRouter model overrides",
        "fix: correct OpenRouter routing",
        "fix: change model overrides",
        "perf(review): make review planning opt-in",
        "fix: change providers selection",
        "fix(llm): clarify independent timeouts and deadline diagnostics",
        "fix: distinguish request timeout diagnostics",
        "fix: distinguish task deadline diagnostics",
    ],
)
def test_execution_signals_require_review_even_when_probes_pass(notes: str) -> None:
    """A passing harness cannot authorize unreviewed provider or deadline changes."""

    classification, reasons = load_script().promotion.classify_candidate(
        comparison_version="1.12.11",
        version="1.12.12",
        release_notes=notes,
        contracts_passed=True,
    )

    assert classification == "human-review-required"
    assert any("material" in reason for reason in reasons)


def test_automatic_safe_policy_is_conservative() -> None:
    module = load_script()

    automatic, reasons = module.promotion.classify_candidate(
        comparison_version="1.7.17",
        version="1.7.18",
        release_notes="fix: correct comment normalization",
        contracts_passed=True,
    )
    breaking, breaking_reasons = module.promotion.classify_candidate(
        comparison_version="1.7.17",
        version="1.7.18",
        release_notes="fix: change JSON schema for comments",
        contracts_passed=True,
    )
    feature_patch, feature_reasons = module.promotion.classify_candidate(
        comparison_version="1.10.1",
        version="1.10.2",
        release_notes="## Features\n\n- feat(rules): add Solidity support\n\n## Bug Fixes\n\n- fix: correct grouping",
        contracts_passed=True,
    )
    minor, minor_reasons = module.promotion.classify_candidate(
        comparison_version="1.7.17",
        version="1.8.0",
        release_notes="fix: update documentation",
        contracts_passed=True,
    )
    skipped, skipped_reasons = module.promotion.classify_candidate(
        comparison_version="1.7.17",
        version="1.7.19",
        release_notes="fix: update documentation",
        contracts_passed=True,
    )

    assert automatic == "automatic-safe"
    assert reasons
    assert breaking == "human-review-required"
    assert any("material" in reason for reason in breaking_reasons)
    assert feature_patch == "human-review-required"
    assert any("material" in reason for reason in feature_reasons)
    assert minor == "human-review-required"
    assert any("major/minor" in reason for reason in minor_reasons)
    assert skipped == "human-review-required"
    assert any("newer patch" in reason for reason in skipped_reasons)


@pytest.mark.parametrize(
    ("previous", "candidate", "expected"),
    [
        ((1, 8, 10), (1, 8, 11), "patch"),
        ((1, 8, 10), (1, 9, 0), "minor"),
        ((1, 9, 9), (2, 0, 0), "major"),
        ((1, 8, 10), (1, 9, 1), None),
        ((1, 8, 10), (1, 10, 0), None),
        ((1, 8, 10), (2, 0, 1), None),
        ((1, 8, 10), (1, 8, 10), None),
    ],
)
def test_release_transition_accepts_only_adjacent_semver_steps(
    previous: tuple[int, int, int],
    candidate: tuple[int, int, int],
    expected: str | None,
) -> None:
    module = load_script()

    assert module.core._release_transition(previous, candidate) == expected


def test_checksum_file_rejects_traversal_and_duplicates(tmp_path: Path) -> None:
    module = load_script()
    checksum = tmp_path / "sha256sum.txt"
    checksum.write_text(f"{'a' * 64}  ../escape\n", encoding="utf-8")

    with pytest.raises(module.core.CompatibilityError, match="unsafe or duplicate"):
        module.assets.parse_checksum_file(checksum)


def test_probe_environment_ignores_operator_ocr_and_git_configuration(
    tmp_path: Path,
) -> None:
    module = load_script()
    home = tmp_path / "probe-home"

    with patched_env(
        GIT_DIR="/tmp/untrusted-git-dir",
        GIT_CONFIG_COUNT="1",
        OCR_CONFIG_PATH="/tmp/operator-config.json",
        OCR_LLM_PROVIDER="operator-provider",
    ):
        env = module.execution._isolated_probe_environment(home)

    assert env["HOME"] == str(home)
    assert env["XDG_CONFIG_HOME"] == str(home / ".config")
    assert env["GIT_CONFIG_GLOBAL"] == os.devnull
    assert env["GIT_CONFIG_SYSTEM"] == os.devnull
    assert env["PATH"].split(os.pathsep)[0] == str(Path(shutil.which("git") or "").parent)
    assert env["TMPDIR"] == str(home / "tmp")
    assert not any(key.startswith("OCR_") for key in env)
    assert not any(
        key.startswith("GIT_")
        for key in env
        if key not in {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"}
    )
    assert home.stat().st_mode & 0o777 == 0o700
    assert (home / "tmp").stat().st_mode & 0o777 == 0o700


def test_issue_body_uses_stable_marker_and_safe_release_changes() -> None:
    module = load_script()
    evidence = {
        "version": "1.7.18",
        "result": "compatible",
        "classification": "human-review-required",
        "classification_reasons": ["release notes contain a material signal"],
        "comparison_version": "1.7.17",
        "tested_baseline_version": "1.7.16",
        "release_changes": module.delivery.release_changes_excerpt(
            "fix parser output\n<script>alert(1)</script>\n```escape"
        ),
    }

    body = module.delivery.render_issue(evidence)

    assert "<!-- ocr-compat-candidate:v1.7.18 -->" in body
    assert "Human checklist" in body
    assert "Upstream release changes" in body
    assert "fix parser output" in body
    assert "<script" not in body
    assert "```escape" not in body
    assert "/compare/v1.7.17...v1.7.18" in body
    assert "current tested baseline: `v1.7.16`" in body

    run_url = "https://github.com/example/toolkit/actions/runs/42"
    assert "dispatch **OCR compatibility**" not in module.delivery.render_workflow_issue(
        evidence, run_url
    )
    evidence["classification"] = "automatic-safe"
    workflow_body = module.delivery.render_workflow_issue(evidence, run_url)
    assert "`ocr-chain-assessment.json`" in workflow_body
    assert (
        "`assess-complete-chain` job summary records the aggregate classification" in workflow_body
    )
    assert "candidate jobs succeed, the complete observed chain is automatic-safe" in workflow_body
    assert "and `qualification_only` is off" in workflow_body
    assert workflow_body.index(
        "still unseen above the current `monitoring_floor`"
    ) < workflow_body.index("dispatch **OCR compatibility**")
    assert "Set `through_tag` to the final release" in workflow_body


@pytest.mark.parametrize(
    ("classification", "candidate_status", "qualification_only", "patch", "artifact"),
    [
        ("automatic-safe", "success", "false", "success", "success"),
        ("automatic-safe", "success", "true", "skipped", "success"),
        ("incomplete", "failure", "false", "skipped", "success"),
        ("", "failure", "false", "skipped", "failure"),
    ],
)
def test_chain_summary_reports_patch_preparation_and_upload_independently(
    tmp_path: Path,
    classification: str,
    candidate_status: str,
    qualification_only: str,
    patch: str,
    artifact: str,
) -> None:
    workflow = PROJECT_ROOT / ".github/workflows/ocr-compatibility.yml"
    steps = yaml.safe_load(workflow.read_text())["jobs"]["aggregate"]["steps"]
    summary = steps[-1]
    assert summary["if"] == "${{ !cancelled() }}"
    assert summary["env"]["CHAIN_OUTCOME"] == "${{ steps.chain.outcome }}"
    chain = "success" if classification else "skipped"
    assert summary["env"]["CHAIN_CLASSIFICATION"] == "${{ steps.chain.outputs.classification }}"
    assert summary["env"]["PATCH_OUTCOME"] == "${{ steps.patch.outcome }}"
    assert summary["env"]["ARTIFACT_OUTCOME"] == "${{ steps.upload_chain.outcome }}"
    output = tmp_path / "summary.md"
    subprocess.run(
        ["bash", "-eu", "-c", summary["run"]],
        env={
            **os.environ,
            "GITHUB_STEP_SUMMARY": str(output),
            "CHAIN_CLASSIFICATION": classification,
            "CHAIN_OUTCOME": chain,
            "CANDIDATE_OUTCOME": candidate_status,
            "QUALIFICATION_ONLY": qualification_only,
            "PATCH_OUTCOME": patch,
            "ARTIFACT_OUTCOME": artifact,
        },
        cwd=tmp_path,
        check=True,
        timeout=10,
    )
    assert output.read_text().splitlines()[-6:] == [
        f"- Chain assessment: `{chain}`",
        f"- Aggregate classification: `{classification or 'unavailable'}`",
        f"- Candidate jobs: `{candidate_status}`",
        f"- Qualification only: `{qualification_only}`",
        f"- Patch generation: `{patch}`",
        f"- Chain artifact upload: `{artifact}`",
    ]


def test_failed_qualification_status_is_closed_and_consistent() -> None:
    """Public failure status accepts only reviewed enum values and exact keys."""

    module = load_script()
    status = module.contracts.qualification_status(
        tag="v1.10.0",
        comparison_version="1.9.10",
        tested_baseline_version="1.9.10",
        result="failed",
        phase="contracts",
        reason="contract-probe-failed",
    )

    assert module.contracts.validate_qualification_status(status) == status
    with pytest.raises(module.core.CompatibilityError, match="schema is invalid"):
        module.contracts.validate_qualification_status(
            {**status, "raw_error": "token=/private/path"}
        )
    with pytest.raises(module.core.CompatibilityError, match="inconsistent"):
        module.contracts.validate_qualification_status({**status, "result": "compatible"})


@pytest.mark.parametrize(
    ("phase", "reason"),
    [
        ("complete", "contract-probe-failed"),
        ("artifact", "metadata-invalid"),
        ("contracts", "evidence-write-failed"),
        ("evidence", "artifact-verification-failed"),
    ],
)
def test_failed_qualification_status_rejects_impossible_stage_pairs(
    phase: str, reason: str
) -> None:
    """Fail closed when individually valid status enums contradict each other."""

    module = load_script()

    with pytest.raises(module.core.CompatibilityError, match="phase and reason are inconsistent"):
        module.contracts.qualification_status(
            tag="v1.10.0",
            comparison_version="1.9.10",
            tested_baseline_version="1.9.10",
            result="failed",
            phase=phase,
            reason=reason,
        )


def test_failed_qualification_issue_contains_no_private_diagnostics() -> None:
    """The issue renderer projects closed status without a raw diagnostic field."""

    module = load_script()
    status = module.contracts.qualification_status(
        tag="v1.10.0",
        comparison_version="1.9.10",
        tested_baseline_version="1.9.10",
        result="failed",
        phase="contracts",
        reason="contract-probe-failed",
    )

    body = module.delivery.render_workflow_failure_issue(
        status,
        "https://github.com/synthetic/repository/actions/runs/123",
    )

    assert "<!-- ocr-compat-candidate:v1.10.0 -->" in body
    assert "closed phase: `contracts`" in body
    assert "closed reason: `contract-probe-failed`" in body
    assert "actions/runs/123" in body
    assert "Raw process diagnostics are not copied" in body
    assert "token=" not in body
    assert "/private/" not in body


def test_optional_capabilities_validate_additive_llm_identity() -> None:
    module = load_script()

    capabilities = module.contracts.detect_optional_capabilities(
        "review --model MODEL --provider PROVIDER",
        {"llm": {"model": "synthetic-model", "provider": "synthetic-provider"}},
    )

    assert capabilities == [
        "llm_result_identity",
        "per_run_model_override",
        "per_run_provider_override",
    ]
    with pytest.raises(module.core.CompatibilityError, match="LLM model identity"):
        module.contracts.detect_optional_capabilities("review", {"llm": {"model": ""}})


def test_optional_capabilities_validate_effort_and_semantic_groups() -> None:
    """Optional capabilities remain additive, bounded, and path-complete."""

    module = load_script()
    sample = {
        "groups": [
            {
                "label": "application flow",
                "files": ["src/app.py", "tests/test_app.py"],
            }
        ]
    }

    capabilities = module.contracts.detect_optional_capabilities("review --effort low", sample)

    assert capabilities == ["review_effort", "semantic_grouping"]
    module.contracts._validate_file_groups(sample["groups"], {"src/app.py", "tests/test_app.py"})


def test_semantic_groups_reject_duplicate_or_unexpected_paths() -> None:
    """One file cannot silently appear in multiple model-produced groups."""

    module = load_script()
    duplicate = [
        {"label": "one", "files": ["src/app.py"]},
        {"label": "two", "files": ["src/app.py"]},
    ]

    with pytest.raises(module.core.CompatibilityError, match="invalid grouped path"):
        module.contracts._validate_file_groups(duplicate)
    with pytest.raises(module.core.CompatibilityError, match="expected paths"):
        module.contracts._validate_file_groups(
            [{"label": "one", "files": ["src/app.py"]}],
            {"src/app.py", "tests/test_app.py"},
        )


def test_complete_chain_requires_every_release_to_be_automatic_safe() -> None:
    module = load_script()
    manifest = module.core.load_json(MANIFEST)
    manifest["recommended_version"] = "1.8.6"

    def evidence(version: str, comparison: str, classification: str) -> dict[str, Any]:
        return {
            "schema_version": 2,
            "version": version,
            "result": "compatible",
            "classification": classification,
            "comparison_version": comparison,
            "tested_baseline_version": "1.8.6",
        }

    automatic = module.promotion.assess_automatic_chain(
        manifest,
        [
            evidence("1.8.8", "1.8.7", "automatic-safe"),
            evidence("1.8.7", "1.8.6", "automatic-safe"),
        ],
    )
    mixed = module.promotion.assess_automatic_chain(
        manifest,
        [
            evidence("1.8.7", "1.8.6", "human-review-required"),
            evidence("1.8.8", "1.8.7", "automatic-safe"),
        ],
    )
    gapped = module.promotion.assess_automatic_chain(
        manifest,
        [evidence("1.8.8", "1.8.6", "human-review-required")],
    )

    assert automatic["classification"] == "automatic-safe"
    assert automatic["target_version"] == "1.8.8"
    assert mixed["classification"] == "human-review-required"
    assert gapped["classification"] == "human-review-required"
    assert gapped["automatic_blockers"] == ["non-contiguous release sequence"]


def test_release_changes_excerpt_is_bounded() -> None:
    module = load_script()

    excerpt = module.delivery.release_changes_excerpt(
        "x" * (module.settings.MAX_RELEASE_CHANGES_CHARS + 10)
    )

    assert len(excerpt) <= module.settings.MAX_RELEASE_CHANGES_CHARS + 40
    assert excerpt.endswith("[release notes excerpt truncated]")


def test_exact_issue_lookup_uses_direct_bounded_listing() -> None:
    module = load_script()
    marker = "<!-- ocr-compat-candidate:v1.8.4 -->"
    requested: list[str] = []

    def request(url: str, **_kwargs: Any) -> list[dict[str, Any]]:
        requested.append(url)
        return [
            {"number": 47, "body": "other"},
            {
                "number": 48,
                "body": marker,
                "user": {"login": "synthetic", "id": 17, "type": "User"},
            },
            {"number": 99, "body": marker, "pull_request": {}},
        ]

    with patched_attr(module.delivery, "_issue_api_request", request):
        assert module.delivery.find_qualification_issue("synthetic/repository", marker) == 48

    assert requested == [
        "https://api.github.com/repos/synthetic/repository/issues?state=all&per_page=100&page=1"
    ]


def test_exact_issue_lookup_fails_closed_on_existing_duplicates() -> None:
    module = load_script()
    marker = "<!-- ocr-compat-candidate:v1.8.4 -->"

    with (
        patched_attr(
            module.delivery,
            "_issue_api_request",
            lambda _url, **_kwargs: [
                {
                    "number": 47,
                    "body": marker,
                    "user": {"login": "synthetic", "id": 17, "type": "User"},
                },
                {
                    "number": 48,
                    "body": marker,
                    "user": {"login": "github-actions[bot]", "id": 41898282, "type": "Bot"},
                },
            ],
        ),
        pytest.raises(module.core.CompatibilityError, match="#47, #48"),
    ):
        module.delivery.find_qualification_issue("synthetic/repository", marker)


def test_exact_issue_lookup_ignores_closed_labeled_duplicate_archives() -> None:
    module = load_script()
    marker = "<!-- ocr-compat-candidate:v1.8.4 -->"

    with patched_attr(
        module.delivery,
        "_issue_api_request",
        lambda _url, **_kwargs: [
            {
                "number": 47,
                "body": marker,
                "state": "closed",
                "labels": [{"name": "duplicate"}, {"name": "dependencies"}],
                "user": {"login": "synthetic", "id": 17, "type": "User"},
            },
            {
                "number": 48,
                "body": marker,
                "state": "open",
                "labels": [],
                "user": {"login": "synthetic", "id": 17, "type": "User"},
            },
        ],
    ):
        assert module.delivery.find_qualification_issue("synthetic/repository", marker) == 48


def test_issue_upsert_updates_the_canonical_issue() -> None:
    module = load_script()
    calls: list[tuple[str, str, dict[str, Any] | None]] = []
    evidence = {
        "version": "1.8.4",
        "result": "compatible",
        "classification": "automatic-safe",
        "classification_reasons": ["maintenance-only"],
        "release_changes": "fix: synthetic parser correction",
    }

    def request(
        url: str, *, method: str = "GET", payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        calls.append((url, method, payload))
        return {"number": 48}

    with (
        patched_attr(module.delivery, "find_qualification_issue", lambda _repo, _marker: 48),
        patched_attr(module.delivery, "_issue_api_request", request),
    ):
        number = module.delivery.upsert_qualification_issue(
            repository="synthetic/repository",
            evidence=evidence,
            run_url="https://github.com/synthetic/repository/actions/runs/123",
        )

    assert number == 48
    assert calls[0][1] == "PATCH"
    assert calls[0][2] is not None
    assert calls[0][2]["state"] == "open"
    body = calls[0][2]["body"]
    assert "fix: synthetic parser correction" in body
    assert "`ocr-compatibility-chain`" in body
    assert "`ocr-chain-update.patch`" in body
    assert "dispatch **OCR compatibility** from `main`" in body
    assert "Leave `tag` and `after_tag` empty" in body
    assert "update bot credential" not in body


def test_failed_qualification_upsert_updates_the_canonical_issue() -> None:
    """A failed attempt reopens and updates the one stable candidate issue."""

    module = load_script()
    calls: list[tuple[str, str, dict[str, Any] | None]] = []
    status = module.contracts.qualification_status(
        tag="v1.10.0",
        comparison_version="1.9.10",
        tested_baseline_version="1.9.10",
        result="failed",
        phase="contracts",
        reason="contract-probe-failed",
    )

    def request(
        url: str, *, method: str = "GET", payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        calls.append((url, method, payload))
        return {"number": 135}

    with (
        patched_attr(module.delivery, "find_qualification_issue", lambda _repo, _marker: 135),
        patched_attr(module.delivery, "_issue_api_request", request),
    ):
        number = module.delivery.upsert_qualification_issue(
            repository="synthetic/repository",
            status=status,
            run_url="https://github.com/synthetic/repository/actions/runs/123",
        )

    assert number == 135
    assert calls[0][0].endswith("/issues/135")
    assert calls[0][1] == "PATCH"
    payload = calls[0][2]
    assert payload is not None
    assert payload["state"] == "open"
    assert "contract-probe-failed" in payload["body"]
    assert "token=" not in payload["body"]


def test_qualify_cli_retains_closed_status_when_private_probe_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI records safe status while stderr retains the private diagnostic."""

    module = load_script()
    output = tmp_path / "evidence.json"
    status_output = tmp_path / "status.json"
    private_detail = "probe token=secret path=/private/workspace/result.json"

    def fail_probe(*_args: object, **_kwargs: object) -> dict[str, Any]:
        raise module.core.QualificationStageError(
            private_detail,
            phase="contracts",
            reason="contract-probe-failed",
        )

    with (
        patched_attr(module.assets, "_request_json", lambda _url: release("1.10.0")),
        patched_attr(module.qualification, "qualify_release", fail_probe),
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(MANIFEST),
                "qualify",
                "--tag",
                "v1.10.0",
                "--comparison-version",
                "1.9.10",
                "--tested-baseline-version",
                "1.9.10",
                "--output",
                str(output),
                "--status-output",
                str(status_output),
            ]
        )

    captured = capsys.readouterr()
    status = json.loads(status_output.read_text(encoding="utf-8"))
    assert result == 1
    assert status["phase"] == "contracts"
    assert status["reason"] == "contract-probe-failed"
    assert status["result"] == "failed"
    assert private_detail not in status_output.read_text(encoding="utf-8")
    assert private_detail in captured.err
    assert not output.exists()


def test_qualification_stage_closes_unexpected_exception() -> None:
    """Unexpected probe failures retain only their closed stage and error class."""

    module = load_script()

    def fail() -> None:
        raise RuntimeError("token=secret path=/private/workspace")

    with pytest.raises(module.core.QualificationStageError) as captured:
        module.core._qualification_stage("contracts", "contract-probe-failed", fail)

    assert captured.value.phase == "contracts"
    assert captured.value.reason == "unexpected-error"
    assert str(captured.value) == "unexpected RuntimeError"


def test_dependency_setup_failure_records_closed_status_without_runtime(
    tmp_path: Path,
) -> None:
    """A failed uv sync still produces issue-ready evidence using stdlib Python."""

    module = load_script()
    output = tmp_path / "status.json"
    assert (
        module.cli.main(
            [
                "record-setup-failure",
                "--tag",
                "v1.12.9",
                "--comparison-version",
                "1.12.8",
                "--tested-baseline-version",
                "1.12.7",
                "--status-output",
                str(output),
            ]
        )
        == 0
    )
    status = module.contracts.validate_qualification_status(json.loads(output.read_text()))
    assert status["phase"] == "environment"
    assert status["reason"] == "dependency-setup-failed"
    assert status["result"] == "failed"


def test_qualify_cli_retains_closed_status_for_unexpected_exception(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The outer qualifier guard retains status without leaking exception detail."""

    module = load_script()
    status_output = tmp_path / "status.json"
    private_detail = "token=secret path=/private/workspace"

    def fail_qualification(*_args: object, **_kwargs: object) -> dict[str, Any]:
        raise RuntimeError(private_detail)

    with (
        patched_attr(module.assets, "_request_json", lambda _url: release("1.12.8")),
        patched_attr(module.qualification, "qualify_release", fail_qualification),
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(MANIFEST),
                "qualify",
                "--tag",
                "v1.12.8",
                "--comparison-version",
                "1.12.7",
                "--tested-baseline-version",
                "1.12.7",
                "--output",
                str(tmp_path / "evidence.json"),
                "--status-output",
                str(status_output),
            ]
        )

    captured = capsys.readouterr()
    status = json.loads(status_output.read_text(encoding="utf-8"))
    assert result == 1
    assert status["phase"] == "metadata"
    assert status["reason"] == "unexpected-error"
    assert private_detail not in status_output.read_text(encoding="utf-8")
    assert private_detail not in captured.err
    assert "unexpected RuntimeError" in captured.err
    assert "Traceback" not in captured.err


def test_qualify_cli_redacts_unexpected_status_writer_exception(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unexpected status-writer failure reports only its exception class."""

    module = load_script()
    private_detail = "token=secret path=/private/status.json"

    def fail_qualification(*_args: object, **_kwargs: object) -> dict[str, Any]:
        raise RuntimeError("qualification stopped")

    def fail_status_write(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError(private_detail)

    with (
        patched_attr(module.assets, "_request_json", lambda _url: release("1.12.8")),
        patched_attr(module.qualification, "qualify_release", fail_qualification),
        patched_attr(module.core, "write_atomic_bytes", fail_status_write),
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(MANIFEST),
                "qualify",
                "--tag",
                "v1.12.8",
                "--comparison-version",
                "1.12.7",
                "--tested-baseline-version",
                "1.12.7",
                "--output",
                str(tmp_path / "evidence.json"),
                "--status-output",
                str(tmp_path / "status.json"),
            ]
        )

    captured = capsys.readouterr()
    assert result == 1
    assert private_detail not in captured.err
    assert "status write failed: unexpected RuntimeError" in captured.err
    assert "Traceback" not in captured.err


def test_qualify_cli_retains_status_when_manifest_validation_fails(tmp_path: Path) -> None:
    """Explicit baseline inputs keep closed status available before manifest load."""

    module = load_script()
    manifest = tmp_path / "invalid-manifest.json"
    status_output = tmp_path / "status.json"
    manifest.write_text("{}\n", encoding="utf-8")

    result = module.cli.main(
        [
            "--manifest",
            str(manifest),
            "qualify",
            "--tag",
            "v1.10.0",
            "--comparison-version",
            "1.9.10",
            "--tested-baseline-version",
            "1.9.10",
            "--output",
            str(tmp_path / "evidence.json"),
            "--status-output",
            str(status_output),
        ]
    )

    status = json.loads(status_output.read_text(encoding="utf-8"))
    assert result == 1
    assert status["phase"] == "metadata"
    assert status["reason"] == "metadata-invalid"


def test_qualify_cli_replaces_retained_evidence_with_failed_status_after_late_write(
    tmp_path: Path,
) -> None:
    """A late public-output failure remains authoritative after evidence exists."""

    module = load_script()
    evidence_output = tmp_path / "evidence.json"
    status_output = tmp_path / "status.json"
    blocked_parent = tmp_path / "blocked-parent"
    blocked_parent.write_text("not a directory\n", encoding="utf-8")
    evidence = json.loads(
        (PROJECT_ROOT / "compatibility" / "evidence" / "ocr-1.10.0.json").read_text(
            encoding="utf-8"
        )
    )

    def retain_evidence(
        _release: dict[str, Any],
        _manifest: dict[str, Any],
        output: Path,
        **_kwargs: object,
    ) -> dict[str, Any]:
        output.write_bytes(module.core.canonical_json(evidence))
        return evidence

    with (
        patched_attr(module.assets, "_request_json", lambda _url: release("1.10.0")),
        patched_attr(module.qualification, "qualify_release", retain_evidence),
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(MANIFEST),
                "qualify",
                "--tag",
                "v1.10.0",
                "--comparison-version",
                "1.9.10",
                "--tested-baseline-version",
                "1.9.10",
                "--output",
                str(evidence_output),
                "--issue-body",
                str(blocked_parent / "issue.md"),
                "--status-output",
                str(status_output),
            ]
        )

    status = json.loads(status_output.read_text(encoding="utf-8"))
    assert result == 1
    assert evidence_output.exists()
    assert status["phase"] == "evidence"
    assert status["reason"] == "issue-body-write-failed"
    assert status["result"] == "failed"
    assert str(blocked_parent) not in status_output.read_text(encoding="utf-8")


def test_atomic_output_preserves_baseline_and_cleans_temporary_on_replace_failure(
    tmp_path: Path,
) -> None:
    """A failed commit cannot replace the baseline or retain private temporary data."""

    module = load_script()
    output = tmp_path / "status.json"
    output.write_bytes(b"baseline\n")

    def fail_replace(_source: object, _target: object) -> None:
        raise OSError("injected replace failure")

    with patched_attr(os, "replace", fail_replace):
        with pytest.raises(
            module.core.CompatibilityError, match="cannot write compatibility status"
        ):
            module.core.write_atomic_bytes(output, b"replacement\n", label="compatibility status")

    assert output.read_bytes() == b"baseline\n"
    assert list(tmp_path.glob(".status.json.*")) == []


def test_qualify_cli_recovers_when_success_status_commit_fails_once(tmp_path: Path) -> None:
    """A failed success-status commit is replaced by its closed failure status."""

    module = load_script()
    evidence_output = tmp_path / "evidence.json"
    status_output = tmp_path / "status.json"
    evidence = json.loads(
        (PROJECT_ROOT / "compatibility" / "evidence" / "ocr-1.10.0.json").read_text(
            encoding="utf-8"
        )
    )
    real_write = module.core.write_atomic_bytes
    status_writes = 0

    def retain_evidence(
        _release: dict[str, Any],
        _manifest: dict[str, Any],
        output: Path,
        **_kwargs: object,
    ) -> dict[str, Any]:
        output.write_bytes(module.core.canonical_json(evidence))
        return evidence

    def fail_first_status_write(path: Path, payload: bytes, *, label: str) -> None:
        nonlocal status_writes
        if path == status_output:
            status_writes += 1
            if status_writes == 1:
                raise module.core.CompatibilityError("cannot write compatibility status")
        real_write(path, payload, label=label)

    with (
        patched_attr(module.assets, "_request_json", lambda _url: release("1.10.0")),
        patched_attr(module.qualification, "qualify_release", retain_evidence),
        patched_attr(module.core, "write_atomic_bytes", fail_first_status_write),
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(MANIFEST),
                "qualify",
                "--tag",
                "v1.10.0",
                "--comparison-version",
                "1.9.10",
                "--tested-baseline-version",
                "1.9.10",
                "--output",
                str(evidence_output),
                "--status-output",
                str(status_output),
            ]
        )

    status = json.loads(status_output.read_text(encoding="utf-8"))
    assert result == 1
    assert status_writes == 2
    assert status["phase"] == "evidence"
    assert status["reason"] == "status-write-failed"
    assert status["result"] == "failed"


def test_status_upsert_does_not_require_a_valid_support_manifest(tmp_path: Path) -> None:
    """Publish a closed recovery status without reopening invalid support metadata."""

    module = load_script()
    invalid_manifest = tmp_path / "invalid-manifest.json"
    invalid_manifest.write_text("{}\n", encoding="utf-8")
    status_path = tmp_path / "status.json"
    status_path.write_bytes(
        module.core.canonical_json(
            module.contracts.qualification_status(
                tag="v1.10.0",
                comparison_version="1.9.10",
                tested_baseline_version="1.9.10",
                result="failed",
                phase="metadata",
                reason="metadata-invalid",
            )
        )
    )
    issue_number = tmp_path / "issue-number.txt"
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def request(
        url: str, *, method: str = "GET", payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        calls.append((url, method, payload))
        return {"number": 140}

    with (
        patched_attr(module.delivery, "find_qualification_issue", lambda _repo, _marker: 140),
        patched_attr(module.delivery, "_issue_api_request", request),
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(invalid_manifest),
                "upsert-issue",
                "--status",
                str(status_path),
                "--repository",
                "synthetic/repository",
                "--run-url",
                "https://github.com/synthetic/repository/actions/runs/123",
                "--output-number",
                str(issue_number),
            ]
        )

    assert result == 0
    assert issue_number.read_text(encoding="utf-8") == "140\n"
    assert calls[0][1] == "PATCH"
    assert calls[0][2] is not None
    assert "metadata-invalid" in calls[0][2]["body"]


def test_qualification_requires_exact_supported_asset_matrix() -> None:
    module = load_script()
    candidate = release("1.7.18")
    candidate["assets"] = []

    with pytest.raises(module.core.CompatibilityError, match="assets are missing"):
        module.assets.release_assets(candidate)


def test_manifest_cli_validate() -> None:
    module = load_script()
    assert module.cli.main(["--manifest", str(MANIFEST), "validate"]) == 0


def test_prepare_update_cli_prints_relative_manifest_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A repository-relative manifest remains printable after a successful update."""

    module = load_script()
    evidence = tmp_path / "evidence.json"
    evidence.write_text("{}\n", encoding="utf-8")
    monkeypatch.chdir(PROJECT_ROOT)
    relative_manifest = MANIFEST.relative_to(PROJECT_ROOT)

    with patched_attr(
        module.promotion,
        "prepare_update",
        lambda **_kwargs: [relative_manifest],
    ):
        result = module.cli.main(
            [
                "--manifest",
                str(relative_manifest),
                "prepare-update",
                "--evidence",
                str(evidence),
                "--fragment-number",
                "135",
            ]
        )

    assert result == 0
    assert str(relative_manifest) in capsys.readouterr().out


def test_evidence_json_is_canonical() -> None:
    module = load_script()
    payload = module.core.canonical_json({"z": 1, "a": 2})
    assert payload == b'{\n  "a": 2,\n  "z": 1\n}\n'
    assert json.loads(payload) == {"a": 2, "z": 1}


def test_metadata_request_scopes_github_token_to_api_origin() -> None:
    module = load_script()
    captured: dict[str, Any] = {}

    class Response:
        headers = {"Content-Length": "2"}

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _limit: int) -> bytes:
            return b"{}"

    class Opener:
        def open(self, request: Any, *, timeout: int) -> Response:
            captured["request"] = request
            captured["timeout"] = timeout
            return Response()

    with (
        patched_attr(module.assets, "METADATA_OPENER", Opener()),
        patched_env(GITHUB_TOKEN="synthetic-github-token"),
    ):
        assert module.assets._request_json(f"{module.settings.UPSTREAM_API}/releases") == {}

    request = captured["request"]
    assert request.get_header("Authorization") == "Bearer synthetic-github-token"
    assert request.get_header("X-github-api-version") == "2022-11-28"
    assert captured["timeout"] == module.settings.HTTP_TIMEOUT_SECONDS


def test_metadata_request_rejects_non_github_origin_before_authentication() -> None:
    module = load_script()

    with (
        patched_env(GITHUB_TOKEN="synthetic-github-token"),
        pytest.raises(
            module.core.CompatibilityError, match="outside the allowed GitHub API origin"
        ),
    ):
        module.assets._request_json("https://downloads.example.invalid/releases")


def test_compatibility_gateway_rejects_malformed_messages_over_real_http() -> None:
    module = load_script()

    with module.peer._stub_gateway() as gateway:
        request = urllib.request.Request(
            f"{gateway}/chat/completions",
            data=json.dumps({"messages": {"invalid": True}}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request, timeout=module.settings.HTTP_TIMEOUT_SECONDS)
        error.value.close()

    assert error.value.code == 400


def test_compatibility_gateway_distinguishes_tool_free_plan_requests() -> None:
    """PLAN traffic must not be parsed as the versioned grouping inventory."""

    module = load_script()
    payload = {
        "messages": [
            {"role": "system", "content": "Produce a structured review plan."},
            {"role": "user", "content": "Please analyze the code changes."},
        ]
    }

    with module.peer._stub_gateway() as gateway:
        request = urllib.request.Request(
            f"{gateway}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(
            request, timeout=module.settings.HTTP_TIMEOUT_SECONDS
        ) as response:
            result = json.loads(response.read())

        assert module.peer._StubHandler.request_stages == ["plan"]
        assert module.peer._StubHandler.grouping_inventories == []

    content = result["choices"][0]["message"]["content"]
    assert content == "Summary: Review the changed code.\n\nIssues\n(none)"


@pytest.mark.parametrize("protocol", ["chat/completions", "responses"])
def test_reasoning_gateway_captures_wire_fields_without_model_reply(protocol: str) -> None:
    module = load_script()
    payload = (
        {"reasoning_effort": "none"}
        if protocol == "chat/completions"
        else {"reasoning": {"effort": "none", "summary": "auto"}}
    )
    with module.peer._stub_gateway(capture_reasoning=True) as gateway:
        request = urllib.request.Request(
            f"{gateway}/{protocol}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request, timeout=module.settings.HTTP_TIMEOUT_SECONDS)
        assert error.value.code == 400
        error.value.close()
        observed = module.peer._StubHandler.reasoning_requests
        assert len(observed) == 1 and observed[0]["path"] == f"/v1/{protocol}"
        assert observed[0]["root_present"] is (protocol == "chat/completions")
        assert observed[0]["nested_present"] is (protocol == "responses")
        assert module.peer._StubHandler.request_count == 0
        assert module.peer._StubHandler.reasoning_overflow is False


def test_reasoning_gateway_records_capture_overflow() -> None:
    module = load_script()
    with module.peer._stub_gateway(capture_reasoning=True) as gateway:
        for _ in range(33):
            request = urllib.request.Request(
                f"{gateway}/responses",
                data=b'{"reasoning":{"effort":"none"}}',
                headers={"Content-Type": "application/json"},
            )
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=module.settings.HTTP_TIMEOUT_SECONDS)
            error.value.close()
        assert len(module.peer._StubHandler.reasoning_requests) == 32
        assert module.peer._StubHandler.reasoning_overflow is True


@pytest.mark.parametrize("with_hints", [False, True])
def test_grouping_tool_accepts_only_the_inventory_as_files(with_hints):
    module = load_script()
    prompt = "## Changed files\n\n[0] MODIFIED   a.py (+1/-1)\n[1] ADDED   b.py (+3/-0)\n"
    if with_hints:
        prompt += "\n## Change evidence\n\n- [0] references [1]\n- [1] adds a helper"
    prompt += "\n\nSubmit all groups using `submit_review_groups`.\n"
    payload = {
        "messages": [{"role": "user", "content": prompt}],
        "tools": [{"type": "function", "function": {"name": "submit_review_groups"}}],
    }
    with module.peer._stub_gateway(grouping_mode="combined") as gateway:
        request = urllib.request.Request(
            f"{gateway}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(
            request, timeout=module.settings.HTTP_TIMEOUT_SECONDS
        ) as response:
            choice = json.loads(response.read())["choices"][0]
        assert module.peer._StubHandler.request_stages == ["grouping"]
        [entries] = module.peer._StubHandler.grouping_inventories
        assert [entry.path for entry in entries] == ["a.py", "b.py"]
    assert choice["finish_reason"] == "tool_calls"
    [call] = choice["message"]["tool_calls"]
    assert call["function"]["name"] == "submit_review_groups"
    assert json.loads(call["function"]["arguments"]) == {
        "groups": [{"label": "compatibility-group", "files": [0, 1]}]
    }


@pytest.mark.parametrize(
    "problem", ["duplicate", "suffix", "ambiguous", "excess", "index", "mixed"]
)
def test_grouping_tool_rejects_malformed_input(problem):
    module = load_script()
    prompt = "## Changed files\n\n[0] MODIFIED   a.py (+1/-1)\n"
    if problem == "ambiguous":
        prompt += "\n## Change evidence\n\n[1] ADDED   b.py (+1/-0)"
    if problem == "excess":
        prompt += "\n## Change evidence\n\n" + "\n".join(["- fact"] * 25)
    if problem == "index":
        prompt = prompt.replace("[0]", "[2]")
    if problem != "suffix":
        prompt += "\n\nSubmit all groups using `submit_review_groups`."
    payload = {
        "messages": [{"role": "user", "content": prompt}] * (2 if problem == "duplicate" else 1),
        "tools": [{"type": "function", "function": {"name": "submit_review_groups"}}],
    }
    if problem == "mixed":
        payload["tools"].append({"type": "function", "function": {"name": "task_done"}})
    with module.peer._stub_gateway() as gateway:
        request = urllib.request.Request(
            f"{gateway}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request, timeout=module.settings.HTTP_TIMEOUT_SECONDS)
        error.value.close()
        assert error.value.code == 400
        assert module.peer._StubHandler.request_stages == []
        assert module.peer._StubHandler.grouping_inventories == []


def test_grouping_inventory_strictly_parses_current_shape() -> None:
    """Live qualification accepts indexed data and rejects both older wire grammars."""

    module = load_script()

    def messages(inventory: str) -> list[dict[str, str]]:
        """Wrap one inventory in OCR's public grouping user prompt."""

        return [
            {
                "role": "user",
                "content": (
                    "Group the following changed files:\n\n"
                    f"{inventory}\n\n"
                    'Respond with a JSON array, where "files" holds the integer indices '
                    "shown in brackets beside each file:\n"
                    '[{"label": "theme", "files": [0]}]'
                ),
            }
        ]

    old_inventory = messages(
        "src/space (unicode) λ.py (ADDED, +10/-0)\n"
        "win\\deleted.hbs (DELETED, +0/-5)\n"
        "renamed.mustache (RENAMED, +0/-0)"
    )
    result = module.peer.parse_grouping_inventory(
        messages(
            "[0] ADDED   src/space (unicode) λ.py (+10/-0)\n"
            "[1] DELETED   win\\deleted.hbs (+0/-5)\n"
            "[2] RENAMED   renamed.mustache (+0/-0)"
        )
    )
    assert result == [
        module.core.GroupingInventoryEntry(0, "ADDED", "src/space (unicode) λ.py", 10, 0),
        module.core.GroupingInventoryEntry(1, "DELETED", "win\\deleted.hbs", 0, 5),
        module.core.GroupingInventoryEntry(2, "RENAMED", "renamed.mustache", 0, 0),
    ]
    with pytest.raises(module.core.CompatibilityError, match="invalid grouping inventory entry"):
        module.peer.parse_grouping_inventory(old_inventory)


def test_schema_three_candidate_remains_chain_aware() -> None:
    """Current behavioral evidence participates in the adjacent release chain."""

    module = load_script()
    manifest = manifest_before_1_11_3(module)
    evidence = {
        "schema_version": 3,
        "version": "1.11.3",
        "tested_baseline_version": "1.11.2",
        "comparison_version": "1.11.2",
        "result": "compatible",
        "classification": "automatic-safe",
    }

    result = module.promotion.assess_automatic_chain(manifest, [evidence])

    assert result == {
        "automatic_blockers": [],
        "classification": "automatic-safe",
        "target_version": "1.11.3",
        "tested_baseline_version": "1.11.2",
        "versions": ["1.11.3"],
    }


@pytest.mark.parametrize(
    "inventory",
    [
        "MODIFIED   one.py (+1/-1)\none.py (MODIFIED, +1/-1)",
        "[0] MODIFIED  one.py (+1/-1)",
        "[0] BINARY   image.bin (+0/-0)",
        "[0] UNKNOWN   one.py (+1/-1)",
        "[00] MODIFIED   one.py (+1/-1)",
        "[0] MODIFIED   one.py (+01/-1)",
        "[0] MODIFIED   one.py (+1000000001/-0)",
        "[1] MODIFIED   one.py (+1/-1)",
        "[0] MODIFIED   one.py (+1/-1)\n[2] MODIFIED   two.py (+1/-1)",
        "[0] MODIFIED   one.py (+1/-1)\n[1] MODIFIED   one.py (+1/-1)",
        "[0] MODIFIED   one.py (+1/-1) trailing",
    ],
)
def test_grouping_inventory_rejects_mixed_duplicate_and_malformed_values(
    inventory: str,
) -> None:
    """Untrusted grouping prompts fail closed on ambiguity, binary markers, and bounds."""

    module = load_script()
    messages = [
        {
            "role": "user",
            "content": (
                "Group the following changed files:\n\n"
                f'{inventory}\n\nRespond with a JSON array, where "files" holds the '
                "integer indices shown in brackets beside each file:\n[]"
            ),
        }
    ]

    with pytest.raises(module.core.CompatibilityError, match="invalid grouping inventory"):
        module.peer.parse_grouping_inventory(messages)


def test_grouping_inventory_rejects_missing_duplicate_and_oversized_blocks() -> None:
    """Prompt boundaries and entry counts remain singular and bounded."""

    module = load_script()
    valid = {
        "role": "user",
        "content": (
            "Group the following changed files:\n\n"
            "[0] MODIFIED   one.py (+1/-1)\n\n"
            'Respond with a JSON array, where "files" holds the integer indices '
            "shown in brackets beside each file:\n[]"
        ),
    }

    with pytest.raises(module.core.CompatibilityError, match="exactly one"):
        module.peer.parse_grouping_inventory([])
    with pytest.raises(module.core.CompatibilityError, match="exactly one"):
        module.peer.parse_grouping_inventory([valid, valid])
    oversized = "\n".join(
        f"[{index}] MODIFIED   file-{index}.py (+1/-1)"
        for index in range(module.settings.MAX_GROUPING_INVENTORY_ENTRIES + 1)
    )
    with pytest.raises(module.core.CompatibilityError, match="invalid entry count"):
        module.peer.parse_grouping_inventory(
            [
                {
                    "role": "user",
                    "content": (
                        "Group the following changed files:\n\n"
                        f'{oversized}\n\nRespond with a JSON array, where "files" holds the '
                        "integer indices shown in brackets beside each file:\n[]"
                    ),
                }
            ],
        )


@pytest.mark.parametrize(
    "observed",
    [
        [
            ("MODIFIED", "second.py", 1, 1),
            ("MODIFIED", "first.py", 1, 1),
        ],
        [
            ("ADDED", "first.py", 1, 1),
            ("MODIFIED", "second.py", 1, 1),
        ],
        [
            ("MODIFIED", "first.py", 0, 0),
            ("MODIFIED", "second.py", 1, 1),
        ],
    ],
)
def test_grouping_inventory_rejects_reorder_status_and_churn_drift(
    observed: list[tuple[str, str, int, int]],
) -> None:
    """Semantic qualification binds order, status, and churn to the controlled fixture."""

    module = load_script()
    expected = [
        module.core.GroupingInventoryEntry(0, "MODIFIED", "first.py", 1, 1),
        module.core.GroupingInventoryEntry(1, "MODIFIED", "second.py", 1, 1),
    ]

    with pytest.raises(module.core.CompatibilityError, match="unexpected status/churn"):
        module.peer._require_exact_grouping_inventory(
            [
                module.core.GroupingInventoryEntry(index, *entry)
                for index, entry in enumerate(observed)
            ],
            expected,
        )


@pytest.mark.parametrize("wrong_limit", ["healthy", None, 0, 49, 50, 75, 100, 125])
def test_numeric_cli_probe_records_closed_boundaries_and_effective_values(
    wrong_limit: str | int | None,
) -> None:
    """Derive effective numeric behavior without retaining raw OCR diagnostics."""

    module = load_script()

    def preview(
        _binary: Path,
        _repo: Path,
        _base: str,
        _head: str,
        _directory: Path,
        *,
        flag: str,
        value: int | None,
    ) -> Any:
        stderr = ""
        returncode = 0
        if flag == "--max-tools" and value in {1, 49}:
            stderr = f"[ocr] --max-tools {value} is below minimum 50, using 50\n"
        elif flag == "--max-tools" and value == -1:
            returncode = 1
            stderr = (
                "Error: --max-tools must be a non-negative integer (0 means use template default)\n"
            )
        elif flag == "--max-tokens-budget" and value == -1:
            returncode = 1
            stderr = (
                "Error: --max-tokens-budget must be a non-negative integer (0 means unlimited)\n"
            )
        return subprocess.CompletedProcess(
            [flag, str(value)],
            returncode,
            stdout='{"files": []}\n',
            stderr=stderr,
        )

    def effective(
        _binary: Path,
        _repo: Path,
        _base: str,
        _head: str,
        _directory: Path,
        *,
        value: int | None,
        expected_diagnostic: object,
        grace_task_done: bool = True,
    ) -> tuple[int, dict[str, object]]:
        rounds = 100 if value in (None, 0) else max(50, value)
        if value == wrong_limit:
            rounds = 42
        return rounds, {
            "completed": grace_task_done,
            "limit_warning": True,
        }

    with (
        patched_attr(module.numeric, "_run_numeric_preview_case", preview),
        patched_attr(module.numeric, "_effective_max_tools_probe", effective),
    ):
        if wrong_limit != "healthy":
            with pytest.raises(module.core.CompatibilityError):
                module.numeric._numeric_cli_probe(
                    Path("/synthetic/ocr"),
                    Path("/synthetic/repo"),
                    "a" * 40,
                    "b" * 40,
                    Path("/synthetic/probe"),
                )
            return
        result = module.numeric._numeric_cli_probe(
            Path("/synthetic/ocr"),
            Path("/synthetic/repo"),
            "a" * 40,
            "b" * 40,
            Path("/synthetic/probe"),
        )

    assert result == module.contracts._numeric_contract_for_version(FROZEN_113_VERSION)
    assert "stderr" not in json.dumps(result)


def test_asset_download_never_uses_github_api_token(tmp_path: Path) -> None:
    module = load_script()
    captured: dict[str, Any] = {}

    class Response:
        headers = {"Content-Length": "3"}

        def __init__(self) -> None:
            self.read_once = False

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _size: int) -> bytes:
            if captured.get("read"):
                return b""
            captured["read"] = True
            return b"ocr"

        def geturl(self) -> str:
            return (
                "https://release-assets.githubusercontent.com/github-production-release-asset/"
                "synthetic?sig=bounded"
            )

    @contextmanager
    def fake_urlopen(request: Any, *, timeout: int) -> Any:
        captured["request"] = request
        captured["timeout"] = timeout
        yield Response()

    digest = hashlib.sha256(b"ocr").hexdigest()
    asset = module.core.Asset(
        name="opencodereview-linux-amd64",
        size=3,
        sha256=digest,
        url=(
            "https://github.com/alibaba/open-code-review/releases/download/"
            "v1.8.2/opencodereview-linux-amd64"
        ),
    )
    with (
        patched_attr(urllib.request, "urlopen", fake_urlopen),
        patched_env(GITHUB_TOKEN="synthetic-github-token"),
    ):
        assert module.assets._download(asset, tmp_path).read_bytes() == b"ocr"

    request = captured["request"]
    assert request.get_header("Authorization") is None
    assert request.get_header("User-agent") == module.settings.USER_AGENT


def test_asset_download_retries_timeout_and_resets_partial_file(tmp_path: Path) -> None:
    module = load_script()
    calls = 0

    class Response:
        headers = {"Content-Length": "3"}

        def __init__(self, *, fail_midstream: bool) -> None:
            self.fail_midstream = fail_midstream
            self.read_count = 0

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _size: int) -> bytes:
            self.read_count += 1
            if self.fail_midstream and self.read_count == 1:
                return b"o"
            if self.fail_midstream:
                raise TimeoutError("synthetic midstream timeout")
            if self.read_count > 1:
                return b""
            return b"ocr"

        def geturl(self) -> str:
            return "https://release-assets.githubusercontent.com/synthetic"

    def flaky_urlopen(request: Any, *, timeout: int) -> Response:
        nonlocal calls
        calls += 1
        return Response(fail_midstream=calls == 1)

    asset = module.core.Asset(
        name="opencodereview-linux-amd64",
        size=3,
        sha256=hashlib.sha256(b"ocr").hexdigest(),
        url=(
            "https://github.com/alibaba/open-code-review/releases/download/"
            "v1.8.5/opencodereview-linux-amd64"
        ),
    )
    with (
        patched_attr(urllib.request, "urlopen", flaky_urlopen),
        patched_attr(time, "sleep", lambda _seconds: None),
    ):
        destination = module.assets._download(asset, tmp_path)

    assert destination.read_bytes() == b"ocr"
    assert calls == 2


def test_asset_download_bounds_transient_retries(tmp_path: Path) -> None:
    module = load_script()
    calls = 0

    def timed_out_urlopen(request: Any, *, timeout: int) -> None:
        nonlocal calls
        calls += 1
        raise TimeoutError("synthetic timeout")

    asset = module.core.Asset(
        name="opencodereview-linux-amd64",
        size=3,
        sha256=hashlib.sha256(b"ocr").hexdigest(),
        url=(
            "https://github.com/alibaba/open-code-review/releases/download/"
            "v1.8.5/opencodereview-linux-amd64"
        ),
    )
    with (
        patched_attr(urllib.request, "urlopen", timed_out_urlopen),
        patched_attr(time, "sleep", lambda _seconds: None),
        pytest.raises(module.core.CompatibilityError, match="after 3 attempts"),
    ):
        module.assets._download(asset, tmp_path)

    assert calls == module.settings.DOWNLOAD_ATTEMPTS


def test_asset_download_does_not_retry_not_found(tmp_path: Path) -> None:
    module = load_script()
    calls = 0

    def not_found_urlopen(request: Any, *, timeout: int) -> None:
        nonlocal calls
        calls += 1
        raise urllib.error.HTTPError(
            request.full_url,
            404,
            "synthetic not found",
            hdrs=None,
            fp=None,
        )

    asset = module.core.Asset(
        name="opencodereview-linux-amd64",
        size=3,
        sha256=hashlib.sha256(b"ocr").hexdigest(),
        url=(
            "https://github.com/alibaba/open-code-review/releases/download/"
            "v1.8.5/opencodereview-linux-amd64"
        ),
    )
    with (
        patched_attr(urllib.request, "urlopen", not_found_urlopen),
        pytest.raises(module.core.CompatibilityError, match="cannot download"),
    ):
        module.assets._download(asset, tmp_path)

    assert calls == 1


@pytest.mark.parametrize(
    "collision", ["none", "fragment", "first-evidence", "last-evidence", "symlink", "identical"]
)
def test_prepare_update_promotes_one_reviewed_release_chain(tmp_path: Path, collision: str) -> None:
    module = load_script()
    root = tmp_path
    (root / "compatibility" / "evidence").mkdir(parents=True)
    (root / "src" / "ocr_toolkit").mkdir(parents=True)
    (root / "examples" / "gitlab").mkdir(parents=True)
    (root / "docs").mkdir(parents=True)
    (root / "changelog.d").mkdir()
    for evidence_name in (
        "ocr-1.7.17.json",
        "ocr-1.8.0.json",
        "ocr-1.8.1.json",
        "ocr-1.8.2.json",
        "ocr-1.8.3.json",
        "ocr-1.8.4.json",
        "ocr-1.8.5.json",
        "ocr-1.8.6.json",
    ):
        baseline_evidence = PROJECT_ROOT / "compatibility" / "evidence" / evidence_name
        (root / "compatibility" / "evidence" / evidence_name).write_bytes(
            baseline_evidence.read_bytes()
        )
    manifest_path = root / "compatibility" / "ocr-support.json"
    synthetic_manifest = module.core.load_json(ARCHIVE)
    set_manifest_recommendation(module, synthetic_manifest, "1.8.6")
    synthetic_manifest["releases"] = [
        item
        for item in synthetic_manifest["releases"]
        if module.core._version(item["version"]) <= (1, 8, 6)
    ]
    manifest_path.write_bytes(module.core.canonical_json(synthetic_manifest))
    preflight = root / "src" / "ocr_toolkit" / "preflight.py"
    old_supported, old_deprecated = module.contracts.qualified_runtime_versions(synthetic_manifest)
    preflight.write_text(
        module.promotion._render_python_constant("RECOMMENDED_OCR_VERSION", "1.8.6")
        + "\n"
        + module.promotion._render_python_constant("SUPPORTED_OCR_VERSIONS", tuple(old_supported))
        + "\n"
        + module.promotion._render_python_constant("DEPRECATED_OCR_VERSIONS", tuple(old_deprecated))
        + "\n",
        encoding="utf-8",
    )
    example = root / "examples" / "gitlab" / "ocr-review.gitlab-ci.yml"
    example.write_text(
        'OCR_VERSION: "v1.8.6"\n'
        'OCR_SHA256: "1f2611766a562aee300af75524270de9b99ab2cf5c63bf75a9546ebf809f78a6"\n',
        encoding="utf-8",
    )
    durable_docs = {
        root / "README.md": "Use the compatibility manifest as the OCR source of truth.\n",
        root / "docs" / "gitlab.md": "Use the manifest and executable CI pin.\n",
        root / "docs" / "security.md": "Verify the manifest-listed checksum.\n",
    }
    for path, content in durable_docs.items():
        path.write_text(content, encoding="utf-8")
    assets = json.loads(baseline_evidence.read_text(encoding="utf-8"))["assets"]
    assets = [dict(asset) for asset in assets]
    for asset in assets:
        asset["sha256"] = "a" * 64
    evidence_187 = {
        "schema_version": 3,
        "upstream_repository": module.settings.UPSTREAM_REPOSITORY,
        "version": "1.8.7",
        "tag": "v1.8.7",
        "published_at": "2026-07-28T00:00:00Z",
        "result": "compatible",
        "classification": "human-review-required",
        "classification_reasons": ["release notes contain a material signal"],
        "comparison_version": "1.8.6",
        "tested_baseline_version": "1.8.6",
        "assets": assets,
        "contracts": {
            **current_contracts(module),
            "optional_capabilities": [
                "per_run_model_override",
                "review_effort",
                "semantic_grouping",
            ],
        },
    }
    final_assets = [dict(asset) for asset in assets]
    for asset in final_assets:
        asset["sha256"] = "b" * 64
    evidence_188 = {
        **evidence_187,
        "version": "1.8.8",
        "tag": "v1.8.8",
        "comparison_version": "1.8.7",
        "assets": final_assets,
        "contracts": {
            **current_contracts(module),
            "optional_capabilities": [
                "llm_result_identity",
                "per_run_model_override",
                "per_run_provider_override",
                "review_effort",
                "semantic_grouping",
            ],
        },
    }

    fragment = root / "changelog.d" / "42.maintenance.md"
    evidence_first = root / "compatibility" / "evidence" / "ocr-1.8.7.json"
    evidence_last = root / "compatibility" / "evidence" / "ocr-1.8.8.json"
    if collision == "fragment":
        fragment.write_text("Preserve existing hand-maintained release notes.\n")
    elif collision == "first-evidence":
        evidence_first.write_bytes(b"unreferenced previous evidence")
    elif collision == "last-evidence":
        evidence_last.write_bytes(b"unreferenced previous evidence")
    elif collision == "symlink":
        target = root / "preserved-target"
        target.write_bytes(b"caller content")
        fragment.symlink_to(target)
    elif collision == "identical":
        evidence_first.write_bytes(module.core.canonical_json(evidence_187))
        fragment.write_text(
            "Target checksum-verified Open Code Review 1.8.8 after qualifying 1.8.7 through 1.8.8.\n"
        )
    arguments = dict(
        manifest_path=manifest_path,
        evidence=[evidence_188, evidence_187],
        fragment_number=42,
        human_conclusions={
            "1.8.7": "Reviewed provider and result additions; toolkit consumers remain additive.",
            "1.8.8": "Reviewed language allowlist changes; toolkit does not consume them.",
        },
        root=root,
    )
    if collision not in {"none", "identical"}:
        before = {
            path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()
        }
        with pytest.raises(module.core.CompatibilityError, match="destination"):
            module.promotion.prepare_update(**arguments)
        assert {
            path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()
        } == before
        if collision == "symlink":
            assert fragment.is_symlink() and target.read_bytes() == b"caller content"
        return
    changed = module.promotion.prepare_update(**arguments)

    assert {path.relative_to(root).as_posix() for path in changed} == {
        "compatibility/ocr-support.json",
        "compatibility/evidence/ocr-1.8.7.json",
        "compatibility/evidence/ocr-1.8.8.json",
        "src/ocr_toolkit/preflight.py",
        "changelog.d/42.maintenance.md",
    }
    updated = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert updated["recommended_version"] == "1.8.8"
    assert updated["monitoring_floor"] == "1.8.8"
    updated_preflight = preflight.read_text(encoding="utf-8")
    assert 'RECOMMENDED_OCR_VERSION = "1.8.8"' in updated_preflight
    assert '    "1.8.8",' in updated_preflight
    release_188 = next(item for item in updated["releases"] if item["version"] == "1.8.8")
    assert release_188["capabilities"] == [
        "llm_result_identity",
        "per_run_model_override",
        "per_run_provider_override",
        "review_effort",
        "semantic_grouping",
    ]
    example_text = example.read_text(encoding="utf-8")
    assert 'OCR_VERSION: "v1.8.6"' in example_text
    assert (
        'OCR_SHA256: "1f2611766a562aee300af75524270de9b99ab2cf5c63bf75a9546ebf809f78a6"'
        in example_text
    )
    for path, content in durable_docs.items():
        assert path.read_text(encoding="utf-8") == content
    fragment = (root / "changelog.d" / "42.maintenance.md").read_text(encoding="utf-8")
    assert "1.8.7 through 1.8.8" in fragment


@pytest.fixture
def promotion_manifest(tmp_path: Path) -> Path:
    """Freeze the promotion-policy baseline independently of the current runtime pin."""

    module = load_script()
    manifest = module.core.load_json(ARCHIVE)
    set_manifest_recommendation(module, manifest, "1.11.3")
    manifest["releases"] = [
        item for item in manifest["releases"] if module.core._version(item["version"]) <= (1, 11, 3)
    ]
    target = tmp_path / "manifest.json"
    target.write_bytes(module.core.canonical_json(manifest))
    return target


def test_prepare_update_rejects_human_review_candidate(promotion_manifest: Path) -> None:
    module = load_script()
    evidence = {
        "schema_version": 2,
        "version": "1.11.4",
        "result": "compatible",
        "classification": "human-review-required",
        "comparison_version": "1.11.3",
        "tested_baseline_version": "1.11.3",
    }

    with pytest.raises(module.core.CompatibilityError, match="bounded conclusion"):
        module.promotion.prepare_update(
            manifest_path=promotion_manifest,
            evidence=evidence,
            fragment_number=42,
            root=PROJECT_ROOT,
        )


def test_historical_evidence_is_independent_of_live_contract_defaults(
    monkeypatch: pytest.MonkeyPatch, promotion_manifest: Path
) -> None:
    """Current suite changes cannot reinterpret already-qualified historical artifacts."""

    module = load_script()
    monkeypatch.setattr(module.settings, "CURRENT_NUMERIC_CLI_CONTRACT", {})
    monkeypatch.setattr(module.settings, "CURRENT_LANGUAGE_RULES", {})
    module.contracts.validate_manifest(module.core.load_json(promotion_manifest), PROJECT_ROOT)


@pytest.mark.parametrize(
    "missing_probe",
    [
        "comment_arguments_probe",
        "reasoning_effort_probe",
        "language_rule_probe",
        "provider_directory_preview_probe",
    ],
)
def test_current_promotion_rejects_missing_contract_before_writing(
    tmp_path: Path,
    missing_probe: str,
) -> None:
    """A compatible label alone cannot promote a candidate missing consumed proof."""

    module = load_script()
    promotion_manifest = tmp_path / "ocr-support.json"
    previous_manifest = module.core.load_json(ARCHIVE)
    set_manifest_recommendation(module, previous_manifest, "1.12.13")
    previous_manifest["releases"] = [
        item
        for item in previous_manifest["releases"]
        if module.core._version(item["version"]) <= (1, 12, 13)
    ]
    promotion_manifest.write_text(json.dumps(previous_manifest), encoding="utf-8")
    evidence = module.core.load_json(PROJECT_ROOT / "compatibility/evidence/ocr-1.12.13.json")
    evidence["version"] = "1.13.0"
    evidence["tag"] = "v1.13.0"
    evidence["classification"] = "human-review-required"
    evidence["comparison_version"] = "1.12.13"
    evidence["tested_baseline_version"] = "1.12.13"
    evidence["contracts"] = current_contracts(module, "1.13.0")
    evidence["contracts"].pop(missing_probe)
    before = promotion_manifest.read_bytes()
    with pytest.raises(module.core.CompatibilityError, match=missing_probe):
        module.promotion.prepare_update(
            manifest_path=promotion_manifest,
            evidence=evidence,
            fragment_number=176,
            human_conclusions={"1.13.0": "Reviewed candidate."},
            root=PROJECT_ROOT,
        )
    assert promotion_manifest.read_bytes() == before


def test_recent_historical_evidence_is_independent_of_live_inventory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load_script()
    manifest = module.core.load_json(ARCHIVE)
    set_manifest_recommendation(module, manifest, "1.11.5")
    manifest["releases"] = [
        item for item in manifest["releases"] if module.core._version(item["version"]) <= (1, 11, 5)
    ]
    monkeypatch.setattr(module.settings, "CURRENT_NUMERIC_CLI_CONTRACT", {})
    monkeypatch.setattr(module.settings, "CURRENT_LANGUAGE_RULES", {})
    monkeypatch.setattr(module.settings, "CURRENT_DEFAULT_EXCLUDED_PATHS", ())
    module.contracts.validate_manifest(manifest, PROJECT_ROOT)


def test_ocr_1136_readback_is_frozen_before_clojure_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load_script()
    path = PROJECT_ROOT / "compatibility/evidence/ocr-1.13.6.json"
    before = path.read_bytes()
    evidence = module.core.load_json(path)
    monkeypatch.setattr(module.settings, "CURRENT_LANGUAGE_RULES", {"future.ext": "**/*.ext"})
    module.contracts._validate_evidence_contracts("1.13.6", evidence)
    evidence["contracts"]["csharp_context_probe"]["result"] = "missing"
    with pytest.raises(module.core.CompatibilityError, match="historical qualification contract"):
        module.contracts._validate_evidence_contracts("1.13.6", evidence)
    assert path.read_bytes() == before


@pytest.mark.parametrize("mutation", ("missing", "rules", "context"))
def test_current_clojure_qualification_requires_main_rules_and_actual_context(
    mutation: str,
) -> None:
    module = load_script()
    version = FROZEN_113_VERSION
    evidence = module.core.load_json(PROJECT_ROOT / f"compatibility/evidence/ocr-{version}.json")
    if mutation == "missing":
        del evidence["contracts"]["clojure_context_probe"]
    elif mutation == "rules":
        evidence["contracts"]["clojure_context_probe"]["rules_in_main_request"] = False
    else:
        evidence["contracts"]["clojure_context_probe"]["context_paths"] = []
    with pytest.raises(module.core.CompatibilityError, match="clojure_context_probe"):
        module.contracts._validate_evidence_contracts(version, evidence)


def test_ocr_1117_uses_frozen_contract_independent_of_live_rego_inventory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load_script()
    evidence = module.core.load_json(PROJECT_ROOT / "compatibility/evidence/ocr-1.11.6.json")
    evidence["version"] = "1.11.7"

    monkeypatch.setattr(module.settings, "CURRENT_LANGUAGE_RULES", {"future.ext": "**/*.ext"})
    module.contracts._validate_evidence_contracts("1.11.7", evidence)

    evidence["contracts"]["language_rule_probe"]["selected"] = 17
    with pytest.raises(module.core.CompatibilityError, match="historical qualification contract"):
        module.contracts._validate_evidence_contracts("1.11.7", evidence)


@pytest.mark.parametrize("version", ["1.11.8", "1.11.9"])
def test_rego_epoch_is_frozen_without_reinterpreting_evidence(version: str) -> None:
    module = load_script()
    evidence_path = PROJECT_ROOT / f"compatibility/evidence/ocr-{version}.json"
    before = evidence_path.read_bytes()
    evidence = module.core.load_json(evidence_path)

    module.contracts._validate_evidence_contracts(version, evidence)
    language = evidence["contracts"]["language_rule_probe"]
    language["extensions"].remove(".rego")
    language["selected"] -= 1

    with pytest.raises(module.core.CompatibilityError, match="historical qualification contract"):
        module.contracts._validate_evidence_contracts(version, evidence)
    assert evidence_path.read_bytes() == before


@pytest.mark.parametrize("version", ["1.12.0", "1.12.1", "1.12.7"])
def test_ocr_1120_to_1127_epochs_are_frozen_without_reinterpreting_evidence(
    version: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = load_script()
    evidence_path = PROJECT_ROOT / f"compatibility/evidence/ocr-{version}.json"
    before = evidence_path.read_bytes()
    evidence = module.core.load_json(evidence_path)

    monkeypatch.setattr(module.settings, "CURRENT_LANGUAGE_RULES", {"future.ext": "**/*.ext"})
    monkeypatch.setattr(module.settings, "CURRENT_DEFAULT_EXCLUDED_PATHS", ())
    module.contracts._validate_evidence_contracts(version, evidence)
    language = evidence["contracts"]["language_rule_probe"]
    language["extensions"].remove(".rego")
    language["selected"] -= 1

    with pytest.raises(module.core.CompatibilityError, match="historical qualification contract"):
        module.contracts._validate_evidence_contracts(version, evidence)
    assert evidence_path.read_bytes() == before


def test_ocr_1117_to_1119_chain_crosses_frozen_epochs_before_writes(
    tmp_path: Path,
) -> None:
    module = load_script()
    manifest_path = tmp_path / "ocr-support.json"
    manifest_path.write_bytes(module.core.canonical_json(manifest_before_1_11_7(module)))
    base = module.core.load_json(PROJECT_ROOT / "compatibility/evidence/ocr-1.11.6.json")
    evidence: list[dict[str, object]] = []
    comparison = "1.11.6"
    for version in ("1.11.7", "1.11.8", "1.11.9"):
        item = {
            **base,
            "schema_version": 3,
            "version": version,
            "tag": f"v{version}",
            "classification": "human-review-required",
            "comparison_version": comparison,
            "tested_baseline_version": "1.11.6",
            "contracts": (base["contracts"] if version == "1.11.7" else current_contracts(module)),
        }
        evidence.append(item)
        comparison = version
    current = evidence[-1]["contracts"]
    assert isinstance(current, dict)
    language = current["language_rule_probe"]
    assert isinstance(language, dict)
    extensions = language["extensions"]
    assert isinstance(extensions, list)
    extensions.remove(".rego")
    language["selected"] = len(extensions)
    before = manifest_path.read_bytes()

    with pytest.raises(module.core.CompatibilityError, match="historical qualification contract"):
        module.promotion.prepare_update(
            manifest_path=manifest_path,
            evidence=evidence,
            fragment_number=196,
            human_conclusions={
                version: "Reviewed candidate." for version in ("1.11.7", "1.11.8", "1.11.9")
            },
            root=PROJECT_ROOT,
        )

    assert manifest_path.read_bytes() == before


def test_prepare_update_requires_human_review_for_minor_transition(
    promotion_manifest: Path,
) -> None:
    module = load_script()
    evidence = {
        "schema_version": 2,
        "version": "1.12.0",
        "result": "compatible",
        "classification": "automatic-safe",
        "comparison_version": "1.11.3",
        "tested_baseline_version": "1.11.3",
    }

    with pytest.raises(module.core.CompatibilityError, match="explicit human review"):
        module.promotion.prepare_update(
            manifest_path=promotion_manifest,
            evidence=evidence,
            fragment_number=73,
            root=PROJECT_ROOT,
        )


@pytest.mark.parametrize("version", ["1.12.0", "2.0.0"])
def test_prepare_update_rejects_schema_one_minor_or_major_transition(
    version: str, promotion_manifest: Path
) -> None:
    """Legacy evidence cannot prove a chain across a semantic-version boundary."""

    module = load_script()
    evidence = {
        "schema_version": 1,
        "version": version,
        "result": "compatible",
        "classification": "human-review-required",
    }

    with pytest.raises(module.core.CompatibilityError, match="chain-aware evidence schema 2"):
        module.promotion.prepare_update(
            manifest_path=promotion_manifest,
            evidence=evidence,
            fragment_number=73,
            human_conclusions={version: "Synthetic reviewed conclusion."},
            root=PROJECT_ROOT,
        )


def test_prepare_update_rejects_nonadjacent_minor_transition(promotion_manifest: Path) -> None:
    module = load_script()
    evidence = {
        "schema_version": 2,
        "version": "1.13.0",
        "result": "compatible",
        "classification": "human-review-required",
        "comparison_version": "1.11.3",
        "tested_baseline_version": "1.11.3",
    }

    with pytest.raises(module.core.CompatibilityError, match="contiguous release sequence"):
        module.promotion.prepare_update(
            manifest_path=promotion_manifest,
            evidence=evidence,
            fragment_number=73,
            human_conclusions={"1.13.0": "Synthetic reviewed conclusion."},
            root=PROJECT_ROOT,
        )


def test_prepare_update_rejects_conclusion_outside_evidence_chain(promotion_manifest: Path) -> None:
    module = load_script()
    evidence = {
        "schema_version": 2,
        "version": "1.11.4",
        "result": "compatible",
        "classification": "automatic-safe",
        "comparison_version": "1.11.3",
        "tested_baseline_version": "1.11.3",
    }

    with pytest.raises(module.core.CompatibilityError, match="only evidence versions"):
        module.promotion.prepare_update(
            manifest_path=promotion_manifest,
            evidence=evidence,
            fragment_number=72,
            human_conclusions={"1.11.5": "Synthetic unrelated conclusion."},
            root=PROJECT_ROOT,
        )


@pytest.mark.parametrize("conclusion", ["", "x" * 2_001, "unsafe\x00text"])
def test_prepare_update_rejects_invalid_optional_reviewed_conclusion(
    conclusion: str,
    promotion_manifest: Path,
) -> None:
    module = load_script()
    evidence = {
        "schema_version": 2,
        "version": "1.11.4",
        "result": "compatible",
        "classification": "automatic-safe",
        "comparison_version": "1.11.3",
        "tested_baseline_version": "1.11.3",
    }

    with pytest.raises(module.core.CompatibilityError, match="bounded plain text"):
        module.promotion.prepare_update(
            manifest_path=promotion_manifest,
            evidence=evidence,
            fragment_number=72,
            human_conclusions={"1.11.4": conclusion},
            root=PROJECT_ROOT,
        )


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (
            {
                "files": [
                    {
                        "path": "fixture.unknown",
                        "will_review": False,
                        "exclude_reason": "unsupported_ext",
                    }
                ]
            },
            (False, "unsupported_ext"),
        ),
        (
            {"files": [{"path": "fixture.unknown", "will_review": True}]},
            (True, None),
        ),
        (
            "Excluded from review (1):\n  [M] fixture.unknown (unsupported_ext)\n",
            (False, "unsupported_ext"),
        ),
        (
            "Will review (1):\n  [M] fixture.unknown +1 -1\n",
            (True, None),
        ),
        (
            "Will review (1):\n  [M] selected.py +1 -1\n"
            "Excluded from review (1):\n  [M] fixture.unknown (unsupported_ext)\n",
            (False, "unsupported_ext"),
        ),
    ],
)
def test_preview_file_selection_accepts_json_and_rejects_legacy_text(
    payload: dict[str, Any] | str, expected: tuple[bool, object]
) -> None:
    module = load_script()

    if isinstance(payload, str):
        with pytest.raises(module.core.CompatibilityError, match="JSON object"):
            module.selection._preview_file_selection(payload, "fixture.unknown")
    else:
        assert module.selection._preview_file_selection(payload, "fixture.unknown") == expected


@pytest.mark.parametrize("invalid_path", [None, 7])
def test_selected_preview_paths_rejects_non_string_selected_path(invalid_path: object) -> None:
    """Hostile preview paths fail closed instead of reaching mixed-type sorting."""

    module = load_script()
    payload = {
        "files": [
            {"path": "valid.py", "will_review": True},
            {"path": invalid_path, "will_review": True},
        ]
    }

    with pytest.raises(
        module.core.CompatibilityError, match="selected a file with an invalid path"
    ):
        module.selection._selected_preview_paths(payload)


@pytest.mark.parametrize(
    "version",
    ["1.12.8", "1.12.10", "1.12.11", "1.12.13", "1.13.0", "1.13.1", "1.13.2", "1.13.3", "1.13.4"],
)
def test_pre_grace_evidence_remains_frozen(version: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """New probe requirements cannot reinterpret existing qualification receipts."""

    module = load_script()
    path = PROJECT_ROOT / f"compatibility/evidence/ocr-{version}.json"
    before = path.read_bytes()
    evidence = module.core.load_json(path)
    monkeypatch.setattr(module.settings, "CURRENT_LANGUAGE_RULES", {})
    monkeypatch.setattr(module.settings, "CURRENT_NUMERIC_CLI_CONTRACT", {})
    module.contracts._validate_evidence_contracts(version, evidence)
    evidence["contracts"]["numeric_cli_probe"]["grace_rounds"] = {}
    with pytest.raises(module.core.CompatibilityError, match="historical qualification contract"):
        module.contracts._validate_evidence_contracts(version, evidence)
    assert path.read_bytes() == before


@pytest.mark.parametrize("version", ["1.13.0", "1.13.1", "1.13.2"])
def test_current_grace_contract_is_mandatory_and_versioned(version: str) -> None:
    module = load_script()
    contracts = current_contracts(module, version)
    module.contracts._validate_contracts_for_version(version, contracts)
    grace = contracts["numeric_cli_probe"]["grace_rounds"]
    fixed = module.core._version(version) >= (1, 13, 1)
    assert grace == {
        "task_done": {"completed": fixed, "limit_warning": fixed},
        "no_task_done": {"completed": False, "limit_warning": fixed},
    }
    contracts["numeric_cli_probe"].pop("grace_rounds")
    with pytest.raises(module.core.CompatibilityError, match="numeric_cli_probe"):
        module.contracts._validate_contracts_for_version(version, contracts)


def test_live_language_contract_retains_prior_rules_and_requires_new_formats() -> None:
    module = load_script()
    version = FROZEN_113_VERSION
    current = module.contracts._language_rules_for_version(version)
    expected = {
        ".ps1": "**/*.{ps1,psm1,psd1}",
        ".psm1": "**/*.{ps1,psm1,psd1}",
        ".psd1": "**/*.{ps1,psm1,psd1}",
        ".nu": "**/*.nu",
        ".glsl": "**/*.{glsl,hlsl,wgsl,metal}",
        ".hlsl": "**/*.{glsl,hlsl,wgsl,metal}",
        ".wgsl": "**/*.{glsl,hlsl,wgsl,metal}",
        ".metal": "**/*.{glsl,hlsl,wgsl,metal}",
        ".tofu": "**/*.{tf,tofu,hcl,tfvars}",
        ".jsonc": "**/*.{json,json5,jsonc}",
        ".scala": "**/*.scala",
        ".ejs": "**/*.{ejs,liquid,njk}",
        ".liquid": "**/*.{ejs,liquid,njk}",
        ".njk": "**/*.{ejs,liquid,njk}",
        ".haml": "**/*.{haml,slim}",
        ".slim": "**/*.{haml,slim}",
        ".erb": "**/*.erb",
    }
    for extension, pattern in expected.items():
        assert {rule for path, rule in current.items() if Path(path).suffix == extension} == {
            pattern
        }
        observed = current_contracts(module, version)
        observed["language_rule_probe"]["extensions"].remove(extension)
        with pytest.raises(module.core.CompatibilityError, match="language_rule_probe"):
            module.contracts._validate_contracts_for_version(version, observed)
    stale_language = current_contracts(module, version)
    stale_language["language_rule_probe"] = current_contracts(module, "1.13.4")[
        "language_rule_probe"
    ]
    with pytest.raises(module.core.CompatibilityError, match="language_rule_probe"):
        module.contracts._validate_contracts_for_version(version, stale_language)


@pytest.mark.parametrize("task_done", [True, False])
def test_exhaustion_peer_distinguishes_completion_from_unadvertised_read(task_done: bool) -> None:
    """Exercise a registered but undeclared read instead of a trivial empty response."""

    module = load_script()
    mode = "exhaust-tools" if task_done else "exhaust-tools-incomplete"
    with module.peer._stub_gateway(main_mode=mode) as gateway:
        request = urllib.request.Request(
            f"{gateway}/chat/completions",
            data=json.dumps(
                {"messages": [], "tools": [{"function": {"name": "task_done"}}]}
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            result = json.load(response)
        assert module.peer._StubHandler.request_stages == ["grace"]
    message = result["choices"][0]["message"]
    if task_done:
        assert message["tool_calls"][0]["function"] == {"name": "task_done", "arguments": "{}"}
    else:
        function = message["tool_calls"][0]["function"]
        assert function["name"] == "file_read"
        assert json.loads(function["arguments"]) == {"file_path": "example.py"}


@pytest.mark.parametrize(
    "corruption",
    [
        None,
        "exit",
        "missing-manifest",
        "warning-verdict",
        "duplicate-warning",
        "failed-warning",
        "tool-count",
        "manifest-missing",
        "manifest-type",
        "manifest-rounds",
    ],
)
def test_effective_tool_probe_rejects_inconsistent_completion_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corruption: str | None
) -> None:
    """Exercise the verifier only; real OCR qualification supplies integration proof."""

    from tests.test_result_contract import manifest_result

    module = load_script()
    payload = manifest_result("complete", selected=["example"], completed=["example"])
    payload["tool_calls"] = {"total": 100, "by_tool": {"file_read": 100}}
    payload["manifest"]["execution"] = {"max_tool_request_times": 100}
    payload["warnings"] = [
        {
            "type": "review_limit_reached",
            "message": "reached the maximum tool-request rounds without finishing; the grace round completed the task",
        }
    ]
    returncode = 0
    if corruption == "exit":
        returncode = 1
    elif corruption == "missing-manifest":
        payload.pop("manifest")
    elif corruption == "warning-verdict":
        payload["warnings"][0]["message"] = "the grace round did not complete the task"
    elif corruption == "duplicate-warning":
        payload["warnings"] *= 2
    elif corruption == "failed-warning":
        payload["warnings"].append({"type": "subtask_error"})
    elif corruption == "tool-count":
        payload["tool_calls"]["total"] = 2
    elif corruption == "manifest-missing":
        payload["manifest"].pop("execution")
    elif corruption == "manifest-type":
        payload["manifest"]["execution"]["max_tool_request_times"] = "100"
    elif corruption == "manifest-rounds":
        payload["manifest"]["execution"]["max_tool_request_times"] = 50

    def observed_run(*_args: Any, **_kwargs: Any) -> Any:
        module.peer._StubHandler.request_stages = ["main"] * 100 + ["grace"]
        return subprocess.CompletedProcess([], returncode, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(subprocess, "run", observed_run)
    arguments = (Path("/synthetic/ocr"), tmp_path, "a" * 40, "b" * 40, tmp_path)
    if corruption is None:
        assert module.numeric._effective_max_tools_probe(
            *arguments, value=100, expected_diagnostic=None
        ) == (
            100,
            {"completed": True, "limit_warning": True},
        )
    else:
        with pytest.raises(module.core.CompatibilityError):
            module.numeric._effective_max_tools_probe(
                *arguments, value=100, expected_diagnostic=None
            )


@pytest.mark.parametrize("field", ["completed", "limit_warning"])
@pytest.mark.parametrize("case", ["task_done", "no_task_done"])
def test_grace_epoch_rejects_inverted_observations(field: str, case: str) -> None:
    module = load_script()
    contracts = current_contracts(module, "1.13.1")
    grace = contracts["numeric_cli_probe"]["grace_rounds"][case]
    grace[field] = not grace[field]
    with pytest.raises(module.core.CompatibilityError, match="numeric_cli_probe"):
        module.contracts._validate_contracts_for_version("1.13.1", contracts)


@pytest.mark.parametrize("version", ["1.12.8", "1.12.13", "1.13.0", "1.13.3", "1.13.4"])
def test_frozen_epoch_fresh_qualification_fails_before_assets_or_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str
) -> None:
    """Old receipts remain readable while the executable suite stays forward-only."""

    module = load_script()
    output = tmp_path / "evidence.json"

    def unexpected_boundary(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("frozen qualification crossed an asset or execution boundary")

    monkeypatch.setattr(module.assets, "release_assets", unexpected_boundary)
    monkeypatch.setattr(module.assets, "_download", unexpected_boundary)
    monkeypatch.setattr(module.execution, "_run", unexpected_boundary)
    monkeypatch.setenv("RUNNER_OS", "Linux")
    with pytest.raises(
        module.core.QualificationStageError, match="frozen readback-only"
    ) as captured:
        module.qualification.qualify_release(release(version), {}, output)
    assert captured.value.phase == "metadata"
    assert captured.value.reason == "metadata-invalid"
    with pytest.raises(module.core.CompatibilityError, match="frozen readback-only"):
        module.probes.run_contracts(
            tmp_path / "absent-binary", version, tmp_path / "absent-workspace"
        )
    assert not output.exists()
    assert not (tmp_path / "absent-workspace").exists()
    evidence = module.core.load_json(PROJECT_ROOT / f"compatibility/evidence/ocr-{version}.json")
    module.contracts._validate_evidence_contracts(version, evidence)


def test_probe_local_refuses_frozen_epoch_before_binary_access(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load_script()
    output = tmp_path / "evidence.json"
    result = module.cli.main(
        [
            "--manifest",
            str(MANIFEST),
            "probe-local",
            "--version",
            "1.12.13",
            "--binary",
            str(tmp_path / "absent-binary"),
            "--output",
            str(output),
        ]
    )
    assert result == 1
    assert "frozen readback-only qualification epoch" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize("version", ["1.13.4", "1.13.5"])
@pytest.mark.parametrize("field", ["required_review_flags", "optional_capabilities"])
@pytest.mark.parametrize("value", [None, True, 4, "flags", {}, [None], [{}], [[]]])
def test_qualification_rejects_malformed_capability_lists_with_closed_error(
    version: str, field: str, value: object
) -> None:
    module = load_script()
    evidence = current_contracts(module, version)
    evidence[field] = value
    with pytest.raises(module.core.CompatibilityError, match="CLI capabilities"):
        module.contracts._validate_contracts_for_version(version, evidence)


def test_live_qualification_boundary_accepts_all_current_candidates() -> None:
    module = load_script()
    for version in (preflight.RECOMMENDED_OCR_VERSION,):
        module.contracts._require_live_qualification_version(version)
