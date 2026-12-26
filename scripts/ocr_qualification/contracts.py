"""Validate versioned OCR evidence, support metadata and closed outcome shapes."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import ocr_compat_history as history

from . import core, declarations, exclusions, settings


def _numeric_contract_for_version(version: str) -> dict[str, object]:
    """Select required grace verdicts without changing frozen numeric defaults."""

    _require_live_qualification_version(version)
    contract = dict(settings.CURRENT_NUMERIC_CLI_CONTRACT)
    contract["grace_rounds"] = {
        "task_done": {"completed": True, "limit_warning": True},
        "no_task_done": {"completed": False, "limit_warning": True},
    }
    return contract


def _validate_current_contracts(value: object, version: str) -> None:
    """Require the live consumed contract epoch selected for one candidate version."""

    _require_live_qualification_version(version)
    if not isinstance(value, dict):
        core._fail("current qualification contracts are missing")
    flags = value.get("required_review_flags")
    capabilities = value.get("optional_capabilities")
    if (
        not isinstance(flags, list)
        or not all(isinstance(flag, str) for flag in flags)
        or not settings.REQUIRED_REVIEW_FLAGS.issubset(flags)
        or not isinstance(capabilities, list)
        or not all(isinstance(capability, str) for capability in capabilities)
        or not {"review_effort", "semantic_grouping"}.issubset(capabilities)
    ):
        core._fail("current qualification omitted required CLI capabilities")
    language_paths = _language_rules_for_version(version)
    extensions = sorted({Path(path).suffix for path in language_paths if Path(path).suffix})
    expected = {
        "excluded_coverage_probe": exclusions.EXPECTED,
        "tool_declarations_probe": declarations.EXPECTED,
        "numeric_cli_probe": _numeric_contract_for_version(version),
        "review_budget_probe": {
            "budget": 30_000,
            "completed": 2,
            "failed_budget": 1,
            "partial_findings_preserved": True,
            "result": "passed",
            "selected": 3,
            "grouping_requests": 0,
            "grouping_strategy": "per_file",
        },
        "semantic_grouping_probe": {
            "default_effort": "medium",
            "filter_requests": 1,
            "grouping_requests": 1,
            "main_requests": 3,
            "result": "passed",
            "review_rounds": 2,
            "grouping_completion_cap": 16_384,
            "files": 4,
            "prior_finding_semantics": "filter_survivors_as_confirmed",
            "recheck_instruction_requests": 3,
        },
        "small_change_grouping_probe": {
            "grouping_requests": 0,
            "high_churn": "per_file",
            "low_churn": "bundle_all",
            "result": "passed",
            "single_file": "per_file",
            "threshold_files": 4,
        },
        "provider_directory_preview_probe": {
            "result": "passed",
            "tracked_provider_directory": "reported",
        },
        "language_rule_probe": {
            "excluded_extensions": [".svh"],
            "default_excluded_paths": list(_default_excluded_paths_for_version(version)),
            "extensions": extensions,
            "result": "passed",
            "rule_source": "system_builtin",
            "selected": len(language_paths),
            "m_routing": "matlab_and_objective_c",
            "paths": sorted(_language_rules_for_version(version)),
            "excluded_paths": list(_language_negative_paths_for_version(version)),
            "rule_documents": ["clojure", "csharp", "starlark"],
            "default_rule_paths": list(settings.DEFAULT_RULE_CONTROL_PATHS),
        },
        "completion_cap_probe": {
            "explicit": 4_096,
            "inherited": 16_384,
            "result": "passed",
            "wire_field": "max_completion_tokens",
        },
        "reasoning_effort_probe": {
            "result": "passed",
            "protocols": ["openai", "openai-responses"],
            "efforts": ["unset", "none", "high"],
            "responses_siblings_preserved": True,
            "provider_acceptance": "not-tested",
        },
        "stream_override_probe": {
            "result": "passed",
            "protocols": ["openai", "openai-responses", "anthropic"],
            "explicit_false": "preserved",
            "non_boolean": "omitted",
            "unset": "omitted",
            "provider_acceptance": "not-tested",
        },
        "csharp_context_probe": {
            "result": "passed",
            "rules_in_main_request": True,
            "context_paths": ["Directory.Build.props", "app/Project.csproj", "global.json"],
            "execution": "read-only-native-tools",
        },
        "clojure_context_probe": {
            "result": "passed",
            "rules_in_main_request": True,
            "context_paths": ["deps.edn"],
            "execution": "read-only-native-tools",
        },
        "comparison_sides_probe": {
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
        },
        "comment_arguments_probe": {
            "result": "passed",
            "intact_cases": ["array", "serialized", "repaired"],
            "comments_per_batch": 2,
            "suspect_batch_rejected": True,
            "failure_arguments_preserved": True,
            "repair_warning": True,
        },
    }
    for name, contract in expected.items():
        if value.get(name) != contract:
            core._fail(f"current qualification contract disagrees: {name}")
    if value.get("version_probe") != "passed" or value.get("preview_probe") != {
        "format": "json",
        "path": "example.py",
        "result": "passed",
        "session_store_created": False,
    }:
        core._fail("current qualification omitted version or isolated JSON preview proof")
    result = value.get("result_contract_probe")
    if (
        not isinstance(result, dict)
        or result.get("result") != "passed"
        or result.get("manifest_schema") != "ocr.run-manifest/v1"
        or result.get("normalized_outcome") != "clean"
    ):
        core._fail("current qualification omitted the review-result contract")


def _validate_contracts_for_version(
    version: str, contracts: Any, *, archived: bool = False, fresh: bool = True
) -> None:
    """Validate observed contracts against the epoch owned by the candidate version."""

    version_tuple = core._version(version)
    if version_tuple >= settings.BEHAVIORAL_EPOCH:
        if not isinstance(contracts, dict):
            core._fail("behavioral qualification requires a contracts object")
        checks = contracts.get("checks")
        if not isinstance(checks, dict) or any(
            checks.get(name) != "passed" for name in settings.BEHAVIORAL_CHECKS
        ):
            core._fail("behavioral qualification omitted a required consumer check")
        handoffs = contracts.get("native_handoffs")
        allowed = settings.ARCHIVED_NATIVE_HANDOFFS if archived else settings.NATIVE_HANDOFFS
        if (
            not isinstance(handoffs, list)
            or not all(isinstance(item, str) for item in handoffs)
            or handoffs != sorted(set(handoffs))
            or not set(handoffs) <= allowed
            or not {"diagram_output", "gitlink_projection"} <= set(handoffs)
        ):
            core._fail("invalid native handoff qualification")
        # Only historical readback of the original baseline predates the probe.
        if (
            version_tuple > settings.PLAN_BASELINE
            or (fresh and version_tuple == settings.PLAN_BASELINE)
        ) and "analysis_plan" not in handoffs:
            core._fail("missing required Analysis plan qualification")
        if "analysis_plan" in handoffs and (
            "analysis" not in handoffs or version_tuple < settings.PLAN_BASELINE
        ):
            core._fail("invalid Analysis plan prerequisite")
        observations = contracts.get("observations")
        if not isinstance(observations, dict):
            core._fail("missing behavioral qualification observations")
        if not archived:
            expected = {
                "analysis": {"status": "completed", "citations_verified": True},
                "analysis_plan": settings.ANALYSIS_PLAN_HANDOFF,
                "chatgpt_auth": {"login_required": True, "store_admitted": True},
                "diagram_output": {"consumer": "toolkit-local", "rendered": True},
                "gitlink_projection": {"consumer": "toolkit-local", "immutable_range": True},
                "gitignore_preview_exclusions": settings.GITIGNORE_PREVIEW_HANDOFF,
                **settings.LOCAL_REVIEW_HANDOFFS,
            }
            proofs = observations.get("native_handoffs")
            if not isinstance(proofs, dict) or set(proofs) != set(handoffs):
                core._fail("missing native handoff observations")
            for name in handoffs:
                observation = proofs[name]
                if not isinstance(observation, dict) or any(
                    type(observation.get(key)) is not type(value) or observation[key] != value
                    for key, value in expected[name].items()
                ):
                    core._fail(f"invalid native handoff observation: {name}")
            sides = observations.get("comparison_sides")
            if (
                not isinstance(sides, dict)
                or sides.get("result") != "passed"
                or sides.get("old_ref") != "resolved-base"
                or sides.get("new_ref") != "resolved-head"
                or sides.get("worktree") != "preserved"
                or sides.get("target_tip") != "not-used"
                or sides.get("invalid_sides_rejected") is not True
                or sides.get("default_side") != "new"
                or sides.get("renamed_paths") != "side-relative"
                or sides.get("deleted_paths") != "old-only"
                or not isinstance(sides.get("tools"), list)
                or any(
                    name not in sides["tools"] for name in ("file_read", "file_find", "code_search")
                )
            ):
                core._fail("missing immutable comparison-side observations")
    elif version_tuple < history.HISTORICAL_CUTOFF:
        history.validate_contracts(version, version_tuple, {"contracts": contracts}, core._fail)
    else:
        _validate_current_contracts(contracts, version)


def _validate_evidence_contracts(
    version: str, evidence: dict[str, Any], *, archived: bool = False, fresh: bool = False
) -> None:
    """Select the frozen or live qualification epoch from the candidate version."""

    if core._version(version) >= settings.BEHAVIORAL_EPOCH and evidence.get(
        "schema_version"
    ) not in ({4, 5} if archived else {5}):
        core._fail("current candidate requires current behavioral evidence schema 5")
    _validate_contracts_for_version(
        version,
        evidence.get("contracts"),
        archived=archived and evidence.get("schema_version") == 4,
        fresh=fresh,
    )
    if core._version(version) >= settings.BEHAVIORAL_EPOCH:
        _hosted_local_review_proof(evidence["contracts"], evidence.get("assets"))


def _language_rules_for_version(version: str) -> dict[str, str]:
    """Return live probe paths for the frozen or current candidate epoch."""

    _require_live_qualification_version(version)
    rules = dict(settings.CURRENT_LANGUAGE_RULES)
    return rules


def _language_negative_paths_for_version(version: str) -> tuple[str, ...]:
    """Keep next-epoch languages observable as negative controls."""

    _require_live_qualification_version(version)
    paths = ["rtl/include.svh", "nested/BUILD.bak"]
    return tuple(paths)


def _default_excluded_paths_for_version(version: str) -> tuple[str, ...]:
    """Return the exact built-in test exclusions owned by one OCR epoch."""

    _require_live_qualification_version(version)
    return settings.CURRENT_DEFAULT_EXCLUDED_PATHS


def _rolling_runtime_support(version: str) -> dict[str, object]:
    """Keep the patch floor on promotion within the same supported line."""

    current = core._version(version)
    major, minor, _patch = current
    if current >= settings.BEHAVIORAL_EPOCH:
        floor = (major, minor, 0)
        if current >= settings.PLAN_BASELINE:
            floor = max(floor, settings.PLAN_BASELINE)
        return {
            "deprecated_lines": [],
            "qualified_patches_only": True,
            "rejected_before": ".".join(map(str, floor)),
            "supported_lines": [f"{major}.{minor}"],
        }
    if minor < 2:
        core._fail("rolling runtime support requires two preceding minor lines")
    return {
        "deprecated_lines": [f"{major}.{minor - 2}"],
        "qualified_patches_only": True,
        "rejected_before": f"{major}.{minor - 2}.0",
        "supported_lines": [f"{major}.{minor - 1}", f"{major}.{minor}"],
    }


def qualified_runtime_versions(manifest: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Project exact supported and deprecated patches from tested evidence."""

    policy = manifest.get("runtime_support")
    releases = manifest.get("releases")
    if not isinstance(policy, dict) or not isinstance(releases, list):
        core._fail("runtime support requires a policy and release inventory")
    supported_lines = policy.get("supported_lines")
    deprecated_lines = policy.get("deprecated_lines")
    if not isinstance(supported_lines, list) or not isinstance(deprecated_lines, list):
        core._fail("runtime support lines must be lists")
    supported_set = set(supported_lines)
    deprecated_set = set(deprecated_lines)
    minimum = policy.get("rejected_before")
    if not isinstance(minimum, str):
        core._fail("runtime support requires an exact patch floor")
    floor = core._version(minimum)
    supported: list[str] = []
    deprecated: list[str] = []
    for entry in releases:
        if not isinstance(entry, dict) or entry.get("status") != "tested":
            continue
        version = entry.get("version")
        if not isinstance(version, str):
            continue
        current = core._version(version)
        if current < floor:
            continue
        major, minor, _patch = current
        line = f"{major}.{minor}"
        if line in supported_set:
            supported.append(version)
        elif line in deprecated_set:
            deprecated.append(version)
    supported.sort(key=core._version)
    deprecated.sort(key=core._version)
    return supported, deprecated


def _validate_runtime_support(manifest: dict[str, Any], recommended: str) -> None:
    """Validate policy shape separately from discovery and historical evidence."""

    expected = _rolling_runtime_support(recommended)
    policy = manifest.get("runtime_support")
    if not isinstance(policy, dict) or set(policy) != set(expected):
        core._fail("runtime_support must use the closed rolling-window schema")
    if policy != expected:
        core._fail("runtime_support does not match the recommended release line")
    for field in ("supported_lines", "deprecated_lines"):
        lines = policy[field]
        assert isinstance(lines, list)
        if any(
            not isinstance(line, str) or settings.VERSION_LINE_RE.fullmatch(line) is None
            for line in lines
        ):
            core._fail(f"runtime_support {field} contains an invalid version line")
    supported, _deprecated = qualified_runtime_versions(manifest)
    if not supported or supported[-1] != recommended:
        core._fail("runtime_support must resolve the recommendation to an exact tested patch")


def validate_candidate_assets(item: dict[str, Any], candidate_version: str) -> list[dict[str, Any]]:
    """Validate the complete canonical inventory before classification or promotion."""

    assets = item.get("assets")
    if not isinstance(assets, list) or len(assets) != len(settings.REQUIRED_ASSETS):
        core._fail(f"candidate evidence {candidate_version} assets must be the supported matrix")
    asset_names: set[str] = set()
    for asset in assets:
        if not isinstance(asset, dict):
            core._fail(f"candidate evidence {candidate_version} asset must be an object")
        name, size, sha256 = asset.get("name"), asset.get("size"), asset.get("sha256")
        if not isinstance(name, str) or name in asset_names or Path(name).name != name:
            core._fail(f"candidate evidence {candidate_version} asset name is invalid")
        asset_names.add(name)
        if type(size) is not int or size <= 0 or size > settings.MAX_ASSET_BYTES:
            core._fail(f"candidate evidence {candidate_version}/{name} size is invalid")
        if not isinstance(sha256, str) or (
            len(sha256) != 64 or settings.SHA256_RE.fullmatch(sha256) is None
        ):
            core._fail(f"candidate evidence {candidate_version}/{name} digest is invalid")
    if asset_names != settings.REQUIRED_ASSETS:
        core._fail(f"candidate evidence {candidate_version} asset set is invalid")
    return assets


def validate_manifest(manifest: dict[str, Any], root: Path = settings.ROOT) -> None:
    """Validate the versioned OCR support contract and evidence linkage."""

    if manifest.get("schema_version") != 2:
        core._fail("manifest schema_version must be 2")
    if manifest.get("upstream_repository") != settings.UPSTREAM_REPOSITORY:
        core._fail(f"manifest upstream_repository must be {settings.UPSTREAM_REPOSITORY}")
    recommended = manifest.get("recommended_version")
    floor = manifest.get("monitoring_floor")
    if not isinstance(recommended, str) or not isinstance(floor, str):
        core._fail("recommended_version and monitoring_floor must be strings")
    core._version(recommended)
    if core._version(floor) > core._version(recommended):
        core._fail("monitoring_floor cannot be newer than recommended_version")
    releases = manifest.get("releases")
    if not isinstance(releases, list) or not releases:
        core._fail("manifest releases must be a non-empty list")
    versions: set[str] = set()
    tested_versions: set[str] = set()
    recommended_found = False
    native_handoffs = {}
    incompatible_statuses = []
    for entry in releases:
        if not isinstance(entry, dict):
            core._fail("each release entry must be an object")
        version = entry.get("version")
        status = entry.get("status")
        if not isinstance(version, str):
            core._fail("release version must be a string")
        core._version(version)
        if version in versions:
            core._fail(f"duplicate release version: {version}")
        versions.add(version)
        if status not in {"tested", "observed-candidate", "incompatible"}:
            core._fail(f"invalid support status for {version}: {status!r}")
        if status == "incompatible":
            conclusion = entry.get("human_conclusion")
            if not _valid_human_conclusion(conclusion):
                core._fail(f"incompatible candidate {version} requires a bounded human conclusion")
            evidence = _read_manifest_evidence(entry, root, version)
            checked = validate_incompatible_receipt(evidence)
            if checked["result"] != "incompatible" or checked["version"] != version:
                core._fail(f"disposition does not identify incompatible candidate {version}")
            incompatible_statuses.append(checked)
            continue
        if status == "tested":
            tested_versions.add(version)
        capabilities = entry.get("capabilities", [])
        if (
            not isinstance(capabilities, list)
            or len(capabilities) > len(settings.KNOWN_OPTIONAL_CAPABILITIES)
            or any(
                capability not in settings.KNOWN_OPTIONAL_CAPABILITIES
                for capability in capabilities
            )
            or capabilities != sorted(set(capabilities))
        ):
            core._fail(f"invalid optional capabilities for {version}")
        if version == recommended:
            if status != "tested":
                core._fail("recommended_version must have tested status")
            recommended_found = True
        assets = entry.get("assets")
        if not isinstance(assets, list) or len(assets) > settings.MAX_ASSETS:
            core._fail(f"{version} assets must be a bounded list")
        asset_names: set[str] = set()
        for asset in assets:
            if not isinstance(asset, dict):
                core._fail(f"{version} asset must be an object")
            name, size, sha256 = asset.get("name"), asset.get("size"), asset.get("sha256")
            if not isinstance(name, str) or name in asset_names or Path(name).name != name:
                core._fail(f"invalid or duplicate asset name for {version}: {name!r}")
            asset_names.add(name)
            if not isinstance(size, int) or size <= 0 or size > settings.MAX_ASSET_BYTES:
                core._fail(f"invalid asset size for {version}/{name}")
            if not isinstance(sha256, str) or settings.SHA256_RE.fullmatch(sha256) is None:
                core._fail(f"invalid SHA-256 for {version}/{name}")
        if asset_names != settings.REQUIRED_ASSETS:
            core._fail(f"{version} asset set does not match the supported upstream matrix")
        evidence = _read_manifest_evidence(entry, root, version)
        if evidence.get("version") != version or evidence.get("result") != "compatible":
            core._fail(f"evidence does not qualify {version} as compatible")
        archived = False
        if evidence.get("schema_version") == 4:
            archive = core.load_json(root / "compatibility" / "schema-4-archive.json")
            archived = archive.get(version) == entry["evidence_sha256"]
        _validate_evidence_contracts(version, evidence, archived=archived)
        if "qualification_checkout" in entry:
            checkout = entry["qualification_checkout"]
            if (
                not isinstance(checkout, str)
                or not re.fullmatch(r"[0-9a-f]{40}", checkout)
                or entry["evidence"] != f"compatibility/evidence/ocr-{version}-{checkout}.json"
            ):
                core._fail("requalification receipt and checkout disagree")
        if core._version(version) >= settings.BEHAVIORAL_EPOCH and status == "tested":
            native_handoffs[version] = effective_native_handoffs(entry, evidence, root)
        evidence_assets = evidence.get("assets")
        if not isinstance(evidence_assets, list):
            core._fail(f"evidence assets are missing for {version}")
        manifest_asset_tuples = sorted(
            (asset["name"], asset["size"], asset["sha256"])
            for asset in assets
            if isinstance(asset, dict)
        )
        evidence_asset_tuples = sorted(
            (asset.get("name"), asset.get("size"), asset.get("sha256"))
            for asset in evidence_assets
            if isinstance(asset, dict)
        )
        if manifest_asset_tuples != evidence_asset_tuples:
            core._fail(f"manifest and evidence assets disagree for {version}")
    if not recommended_found:
        core._fail("recommended_version is missing from releases")
    for checked in incompatible_statuses:
        version = checked["version"]
        baseline = checked["tested_baseline_version"]
        comparison = checked["comparison_version"]
        if (
            baseline not in tested_versions
            or comparison not in versions
            or core._version(comparison) < core._version(baseline)
            or core._release_transition(core._version(comparison), core._version(version)) is None
        ):
            core._fail(f"incompatible candidate {version} has invalid chain provenance")
    _validate_runtime_support(manifest, recommended)
    if core._version(recommended) >= settings.BEHAVIORAL_EPOCH:
        supported, _deprecated = qualified_runtime_versions(manifest)
        packaged = root / "src" / "ocr_toolkit" / "_qualified_handoffs.json"
        if core.load_json(packaged) != {version: native_handoffs[version] for version in supported}:
            core._fail("packaged native handoffs disagree with exact supported evidence")


def _verified_local_review_executable(asset: object, assets: object) -> dict[str, Any]:
    if (
        not isinstance(asset, dict)
        or set(asset) != {"name", "sha256", "size"}
        or not isinstance(asset["name"], str)
        or asset["name"] not in settings.NATIVE_EXECUTABLE_ASSETS
        or type(asset["size"]) is not int
        or not 0 < asset["size"] <= settings.MAX_ASSET_BYTES
        or not isinstance(asset["sha256"], str)
        or re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]) is None
        or not isinstance(assets, list)
        or asset not in assets
    ):
        core._fail("local-review evidence does not identify a verified executable asset")
    return asset


def _hosted_local_review_proof(
    contracts: dict[str, Any], assets: object
) -> tuple[dict[str, Any] | None, set[str], set[str]]:
    """Read the optional, complete outcomes from the one hosted platform."""

    supported = settings.LOCAL_REVIEW_HANDOFFS.keys() & set(contracts["native_handoffs"])
    observations = contracts.get("observations", {})
    executable = observations.get("local_review_executable")
    if "gitignore_preview_exclusions" in contracts["native_handoffs"] and executable is None:
        core._fail("gitignore preview qualification requires the verified executable")
    if not supported and executable is None and "local_review_unsupported" not in observations:
        # Earlier frozen evidence did not exercise these optional consumers.
        return None, set(), set()
    asset = _verified_local_review_executable(executable, assets)
    if asset["name"] != settings.HOSTED_EXECUTABLE_ASSET:
        core._fail("hosted local-review evidence requires the Linux amd64 asset")
    unsupported = observations.get("local_review_unsupported")
    if (
        not isinstance(unsupported, list)
        or not all(isinstance(name, str) for name in unsupported)
        or unsupported != sorted(set(unsupported))
        or set(unsupported) != settings.LOCAL_REVIEW_HANDOFFS.keys() - supported
    ):
        core._fail("hosted local-review handoff outcomes are incomplete or contradictory")
    return asset, supported, set(unsupported)


def effective_native_handoffs(
    entry: dict[str, Any], evidence: dict[str, Any], root: Path
) -> list[str] | dict[str, Any]:
    """Merge an exact reviewed local supplement without rewriting archived evidence."""

    qualified = set(evidence["contracts"]["native_handoffs"])
    # Only the baseline predates the paired plan controls. New candidates
    # must pass them in their own qualification, including hosted readback.
    if "analysis_plan_evidence" in entry:
        if core._version(entry["version"]) != settings.PLAN_BASELINE or "analysis" not in qualified:
            core._fail("invalid supplemental Analysis plan qualification")
        _native_handoff_supplement(
            entry,
            entry["analysis_plan_evidence"],
            root,
            suffix="analysis-plan",
            expected={"analysis_plan": settings.ANALYSIS_PLAN_HANDOFF},
        )
        qualified.add("analysis_plan")
    executable_proofs: dict[str, dict[str, Any]] = {}
    hosted, local_qualified, unsupported = _hosted_local_review_proof(
        evidence["contracts"], entry["assets"]
    )
    gitignore = "gitignore_preview_exclusions"
    if gitignore in qualified:
        local_qualified.add(gitignore)
    if hosted is not None and local_qualified:
        executable_proofs[hosted["name"]] = {**hosted, "capabilities": sorted(local_qualified)}
    supplements = (
        (
            "chatgpt_registration_evidence",
            "chatgpt-registration",
            {"chatgpt_registration": settings.CHATGPT_REGISTRATION_HANDOFF},
        ),
        (
            "file_read_misses_evidence",
            "file-read-misses",
            {"file_read_misses": settings.FILE_READ_MISSES_HANDOFF},
        ),
        ("local_review_evidence", "local-review", settings.LOCAL_REVIEW_HANDOFFS),
        (
            "gitignore_preview_evidence",
            "gitignore-preview",
            {gitignore: settings.GITIGNORE_PREVIEW_HANDOFF},
        ),
    )
    for field, suffix, expected in supplements:
        if field not in entry:
            continue
        for asset, observations in _native_handoff_supplement(
            entry, entry[field], root, suffix=suffix, expected=expected
        ):
            if asset == hosted and unsupported & observations.keys():
                core._fail(
                    "fresh local-review outcomes contradict existing proof for the same asset"
                )
            qualified.update(observations)
            kept = executable_proofs.get(asset["name"], {}).get("capabilities", ())
            executable_proofs[asset["name"]] = {
                **asset,
                "capabilities": sorted(set(kept) | observations.keys()),
            }
    if not executable_proofs:
        return sorted(qualified)
    return {
        "capabilities": sorted(qualified),
        "local_review_assets": [executable_proofs[name] for name in sorted(executable_proofs)],
    }


def _native_handoff_supplement(
    entry: dict[str, Any],
    link: object,
    root: Path,
    *,
    suffix: str,
    expected: dict[str, Any],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    version = entry["version"]
    if (
        not isinstance(link, dict)
        or set(link) != {"evidence", "evidence_sha256"}
        or link["evidence"] != f"compatibility/evidence/ocr-{version}-{suffix}.json"
    ):
        core._fail("invalid local-review evidence link")
    receipt = _read_manifest_evidence(link, root, version)
    runs = receipt.get("runs")
    if (
        set(receipt) != {"schema_version", "version", "runs"}
        or type(receipt["schema_version"]) is not int
        or receipt["schema_version"] != 1
        or receipt["version"] != version
        or not isinstance(runs, list)
        or not 1 <= len(runs) <= len(entry["assets"])
    ):
        core._fail("invalid local-review evidence identity")
    seen = set()
    qualified_runs = []
    for run in runs:
        if not isinstance(run, dict) or set(run) != {"executable", "native_handoffs"}:
            core._fail("invalid local-review evidence run shape")
        asset = _verified_local_review_executable(run["executable"], entry["assets"])
        if asset["name"] in seen:
            core._fail("local-review evidence must identify a unique verified platform asset")
        seen.add(asset["name"])
        observations = run["native_handoffs"]
        if (
            not isinstance(observations, dict)
            or not observations
            or not observations.keys() <= expected.keys()
            or any(
                not isinstance(proof, dict)
                or proof.keys() != expected[name].keys()
                or any(
                    type(proof[key]) is not type(value) or proof[key] != value
                    for key, value in expected[name].items()
                )
                for name, proof in observations.items()
            )
        ):
            core._fail("invalid local-review handoff observation")
        qualified_runs.append((asset, observations))
    return qualified_runs


def _read_manifest_evidence(entry: dict[str, Any], root: Path, version: str) -> dict[str, Any]:
    evidence_rel = entry.get("evidence")
    evidence_hash = entry.get("evidence_sha256")
    if not isinstance(evidence_rel, str) or not isinstance(evidence_hash, str):
        core._fail(f"{version} evidence path and hash are required")
    evidence_path = (root / evidence_rel).resolve()
    if not evidence_path.is_relative_to((root / "compatibility").resolve()):
        core._fail(f"{version} evidence path escapes compatibility/")
    try:
        payload = evidence_path.read_bytes()
    except OSError as exc:
        raise core.CompatibilityError(f"cannot read evidence for {version}: {exc}") from exc
    if hashlib.sha256(payload).hexdigest() != evidence_hash:
        core._fail(f"evidence hash mismatch for {version}")
    return core.load_json(evidence_path)


def _valid_human_conclusion(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value) <= 2_000
        and all(ord(character) >= 32 or character in "\n\t" for character in value)
    )


def detect_optional_capabilities(help_output: str, sample: dict[str, Any]) -> list[str]:
    """Validate additive OCR identity fields and return observed optional capabilities."""

    optional_capabilities: set[str] = set()
    if "--effort" in help_output:
        optional_capabilities.add("review_effort")
    if "--model" in help_output:
        optional_capabilities.add("per_run_model_override")
    if "--provider" in help_output:
        optional_capabilities.add("per_run_provider_override")
    llm_identity = sample.get("llm")
    if llm_identity is not None:
        if not isinstance(llm_identity, dict):
            core._fail("candidate full review emitted an invalid additive LLM identity")
        model = llm_identity.get("model")
        provider = llm_identity.get("provider")
        if not isinstance(model, str) or not model or len(model) > 500:
            core._fail("candidate full review emitted an invalid additive LLM model identity")
        if provider is not None and (
            not isinstance(provider, str) or not provider or len(provider) > 200
        ):
            core._fail("candidate full review emitted an invalid additive LLM provider identity")
        optional_capabilities.add("llm_result_identity")
    groups = sample.get("groups")
    if groups is not None:
        _validate_file_groups(groups)
        optional_capabilities.add("semantic_grouping")
    return sorted(optional_capabilities)


def _validate_file_groups(value: Any, expected_paths: set[str] | None = None) -> None:
    """Validate bounded additive group metadata without retaining its labels."""

    if not isinstance(value, list) or not value or len(value) > 100:
        core._fail("candidate full review emitted invalid additive file groups")
    observed: list[str] = []
    for group in value:
        if not isinstance(group, dict):
            core._fail("candidate full review emitted an invalid file group")
        label = group.get("label")
        files = group.get("files")
        if (
            not isinstance(label, str)
            or not label
            or len(label) > 500
            or any(ord(character) < 32 for character in label)
            or not isinstance(files, list)
            or not files
            or len(files) > 10
        ):
            core._fail("candidate full review emitted an invalid file group")
        for path in files:
            if (
                not isinstance(path, str)
                or not path
                or len(path) > 1_000
                or any(ord(character) < 32 for character in path)
                or path in observed
            ):
                core._fail("candidate full review emitted an invalid grouped path")
            observed.append(path)
    if expected_paths is not None and set(observed) != expected_paths:
        core._fail("candidate semantic grouping did not cover the expected paths")


def require_behavioral_version(version: str) -> None:
    if core._version(version) < settings.BEHAVIORAL_EPOCH:
        core._fail(f"OCR {version} belongs to a frozen readback-only qualification epoch")


def _require_live_qualification_version(version: str) -> None:
    """Keep frozen readback epochs outside the forward-only executable suite."""

    if core._version(version) < history.HISTORICAL_CUTOFF:
        floor = ".".join(str(part) for part in history.HISTORICAL_CUTOFF)
        core._fail(
            f"OCR {version} belongs to a frozen readback-only qualification epoch; "
            f"fresh qualification requires OCR {floor} or newer"
        )


def qualification_status(
    *,
    tag: str,
    comparison_version: str,
    tested_baseline_version: str,
    result: str,
    phase: str,
    reason: str,
) -> dict[str, str]:
    """Build the closed public status retained for one qualification attempt."""

    if settings.VERSION_RE.fullmatch(tag) is None:
        core._fail("qualification status tag is invalid")
    version = tag.removeprefix("v")
    comparison = comparison_version.removeprefix("v")
    baseline = tested_baseline_version.removeprefix("v")
    core._version(comparison)
    core._version(baseline)
    if result not in {"compatible", "failed", "incompatible"}:
        core._fail("qualification status result is invalid")
    if phase not in settings.QUALIFICATION_PHASES or reason not in settings.QUALIFICATION_REASONS:
        core._fail("qualification status phase or reason is invalid")
    if (result == "compatible") != (phase == "complete" and reason == "compatible"):
        core._fail("qualification status result is inconsistent")
    if result == "incompatible" and (
        phase != "contracts" or reason not in settings.CONTRACT_MISMATCH_REASONS
    ):
        core._fail("qualification status incompatibility requires a proven contract mismatch")
    if result == "failed" and reason not in settings.QUALIFICATION_FAILURE_REASONS.get(
        phase, frozenset()
    ):
        core._fail("qualification status failure phase and reason are inconsistent")
    return {
        "comparison_version": comparison,
        "phase": phase,
        "reason": reason,
        "result": result,
        "schema": settings.QUALIFICATION_STATUS_SCHEMA,
        "tag": f"v{version}",
        "tested_baseline_version": baseline,
        "version": version,
    }


def validate_qualification_status(value: dict[str, Any]) -> dict[str, str]:
    """Reject any status that contains open-ended or inconsistent public data."""

    expected_keys = {
        "comparison_version",
        "phase",
        "reason",
        "result",
        "schema",
        "tag",
        "tested_baseline_version",
        "version",
    }
    if set(value) != expected_keys or value.get("schema") != settings.QUALIFICATION_STATUS_SCHEMA:
        core._fail("qualification status schema is invalid")
    status = qualification_status(
        tag=value.get("tag") if isinstance(value.get("tag"), str) else "",
        comparison_version=(
            value.get("comparison_version")
            if isinstance(value.get("comparison_version"), str)
            else ""
        ),
        tested_baseline_version=(
            value.get("tested_baseline_version")
            if isinstance(value.get("tested_baseline_version"), str)
            else ""
        ),
        result=value.get("result") if isinstance(value.get("result"), str) else "",
        phase=value.get("phase") if isinstance(value.get("phase"), str) else "",
        reason=value.get("reason") if isinstance(value.get("reason"), str) else "",
    )
    if value.get("version") != status["version"]:
        core._fail("qualification status version is inconsistent")
    return status


def validate_incompatible_receipt(value: dict[str, Any]) -> dict[str, str]:
    """Require the verified Linux executable identity behind a retained disposition."""
    if (
        set(value) != {"schema", "status", "executable"}
        or value["schema"] != "ocr.incompatibility/v1"
    ):
        core._fail("invalid incompatible executable receipt")
    executable = value["executable"]
    if not isinstance(executable, dict) or set(executable) != {"name", "size", "sha256"}:
        core._fail("invalid incompatible executable identity")
    validate_digest = executable["sha256"]
    if (
        executable["name"] != "opencodereview-linux-amd64"
        or type(executable["size"]) is not int
        or not 0 < executable["size"] <= settings.MAX_ASSET_BYTES
        or not isinstance(validate_digest, str)
        or len(validate_digest) != 64
        or settings.SHA256_RE.fullmatch(validate_digest) is None
        or not isinstance(value["status"], dict)
    ):
        core._fail("invalid incompatible executable identity")
    status = validate_qualification_status(value["status"])
    if status["result"] != "incompatible":
        core._fail("receipt does not qualify candidate as incompatible")
    return status
