"""Qualification regressions at observed native and recoverable publication boundaries."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree

import pytest

from tests.test_ocr_compat import load_script
from tests.test_result_contract import manifest_result


@pytest.mark.parametrize("version", ["1.13.9", "1.13.13"])
def test_probe_local_rejects_readback_versions_before_binary_lookup(version, tmp_path):
    module = load_script()
    result = module.cli.main(
        [
            "probe-local",
            "--binary",
            str(tmp_path / "absent"),
            "--version",
            version,
            "--output",
            str(tmp_path / "evidence"),
        ]
    )
    assert result == 1
    assert not (tmp_path / "evidence").exists()


def test_local_probe_stages_ocr_and_preserves_release_asset_identity(tmp_path, monkeypatch):
    module = load_script()
    binary = tmp_path / "opencodereview-darwin-arm64"
    payload = b"synthetic release asset"
    binary.write_bytes(payload)
    identity = {
        "name": binary.name,
        "size": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }
    release = {"assets": [identity], "version": "1.14.13"}
    staging = tmp_path / "probe"
    staging.mkdir()
    monkeypatch.setattr(module.execution, "_run", lambda *a, **kw: "--resume")

    def observe(staged, version, directory, executable, *, flags):
        assert staged == staging / "ocr"
        assert os.access(staged, os.X_OK)
        executable.verify_file(staged)
        assert executable.name == binary.name
        return module.settings.LOCAL_REVIEW_HANDOFFS, []

    monkeypatch.setattr(module.handoffs, "local_review_handoffs", observe)
    receipt = module.handoffs.local_review_receipt(binary, release, staging)
    assert receipt["runs"][0]["executable"] == identity
    assert binary.read_bytes() == payload


def test_archived_evidence_cannot_add_a_schema_five_handoff():
    module = load_script()
    path = module.settings.ROOT / "compatibility" / "evidence" / "ocr-1.14.2.json"
    evidence = module.core.load_json(path)
    assert evidence["schema_version"] == 4
    module.contracts._validate_evidence_contracts("1.14.2", evidence, archived=True)
    handoffs = evidence["contracts"]["native_handoffs"]
    handoffs.append("gitignore_preview_exclusions")
    handoffs.sort()
    with pytest.raises(
        module.core.CompatibilityError, match="invalid native handoff qualification"
    ):
        module.contracts._validate_evidence_contracts("1.14.2", evidence, archived=True)


@pytest.mark.parametrize(
    "defect",
    ["absent", "no-analysis", "missing-protocol", "changed-primary", "no-cli", "wrong-type"],
)
def test_future_plan_qualification_requires_all_consumer_proofs(defect):
    module = load_script()
    evidence = module.core.load_json(
        module.settings.ROOT / "compatibility/evidence/ocr-1.14.12.json"
    )
    validate = module.contracts._validate_evidence_contracts
    validate("1.14.12", evidence)
    with pytest.raises(module.core.CompatibilityError, match="Analysis plan"):
        validate("1.14.12", evidence, fresh=True)
    handoffs = evidence["contracts"]["native_handoffs"]
    observations = evidence["contracts"]["observations"]["native_handoffs"]
    proof = {
        "protocols": ["anthropic", "openai", "openai-responses"],
        "primary_unchanged": True,
        "claims_only_in_analysis": True,
        "workspace_cli_comparison": "reported",
    }
    handoffs.append("analysis_plan")
    handoffs.sort()
    observations["analysis_plan"] = proof
    validate("1.14.12", evidence, fresh=True)
    validate("1.14.13", evidence)
    if defect == "absent":
        handoffs.remove("analysis_plan")
        del observations["analysis_plan"]
    elif defect == "no-analysis":
        handoffs.remove("analysis")
        del observations["analysis"]
    elif defect == "missing-protocol":
        proof["protocols"].pop()
    elif defect == "changed-primary":
        proof["primary_unchanged"] = False
    elif defect == "wrong-type":
        proof["claims_only_in_analysis"] = 1
    else:
        proof["workspace_cli_comparison"] = "unavailable"
    with pytest.raises(module.core.CompatibilityError, match=r"Analysis plan|analysis_plan"):
        validate("1.14.13", evidence)


@pytest.mark.parametrize("defect", ["missing", "duplicate", "skipped", None])
def test_plan_probe_requires_the_exact_six_completed_cases(tmp_path, monkeypatch, defect):
    module = load_script()
    binary = tmp_path / "ocr"
    binary.write_bytes(b"synthetic executable")
    asset = module.core.Asset(
        "ocr", binary.stat().st_size, hashlib.sha256(binary.read_bytes()).hexdigest(), ""
    )

    def run(command, *, cwd, env, timeout):
        assert env["OCR_GITLINK_QUALIFY_BINARY"] == str(binary)
        assert json.loads(env["OCR_QUALIFY_CANDIDATE"])["version"] == "1.14.13"
        cases = [item.split("::")[-1] for item in command if "::" in item]
        assert set(cases) == {
            "test_native_plan_only_reaches_analysis[openai]",
            "test_native_plan_only_reaches_analysis[openai-responses]",
            "test_native_plan_only_reaches_analysis[anthropic]",
            "test_plan_in_workspace_runner_preserves_primary_evidence",
            "test_native_plain_range_proves_shared_assignment[direct-local-rejection]",
            "test_native_plain_range_proves_shared_assignment[direct-no-submission]",
        }
        if defect == "duplicate":
            cases[0] = cases[1]
        if defect == "missing":
            cases.pop()
        root = ElementTree.Element("testsuites")
        suite = ElementTree.SubElement(
            root, "testsuite", tests=str(len(cases)), failures="0", errors="0", skipped="0"
        )
        for name in cases:
            case = ElementTree.SubElement(suite, "testcase", name=name)
        if defect == "skipped":
            ElementTree.SubElement(case, "skipped")
            suite.set("skipped", "1")
        ElementTree.ElementTree(root).write(command[command.index("--junitxml") + 1])

    monkeypatch.setattr(module.execution, "_run", run)
    with pytest.raises(module.core.QualificationStageError) if defect else nullcontext() as failure:
        module.handoffs.analysis_plan_handoff(binary, "1.14.13", tmp_path, asset)
    if defect:
        assert failure.value.operation == "analysis_plan"


def test_promotion_preserves_minimum_and_requires_plan_before_writing(tmp_path):
    module = load_script()
    root = module.settings.ROOT
    shutil.copytree(root / "compatibility", tmp_path / "compatibility")
    package = tmp_path / "src/ocr_toolkit"
    package.mkdir(parents=True)
    for name in ("_qualified_handoffs.json", "preflight.py"):
        shutil.copyfile(root / "src/ocr_toolkit" / name, package / name)
    manifest_path = tmp_path / "compatibility/ocr-support.json"
    original = manifest_path.read_bytes()
    manifest = json.loads(original)
    current = manifest["recommended_version"]
    prefix, patch = current.rsplit(".", 1)
    candidate = f"{prefix}.{int(patch) + 1}"
    row = next(item for item in manifest["releases"] if item["version"] == current)
    evidence = module.core.load_json(tmp_path / row["evidence"])
    evidence.update(
        version=candidate,
        tag="v" + candidate,
        comparison_version=current,
        tested_baseline_version=current,
        classification="human-review-required",
    )
    contracts = evidence["contracts"]
    contracts["native_handoffs"] = sorted(set(contracts["native_handoffs"]) - {"analysis_plan"})
    proofs = contracts["observations"]["native_handoffs"]
    proofs.pop("analysis_plan", None)
    options = dict(
        manifest_path=manifest_path,
        evidence=evidence,
        root=tmp_path,
        fragment_number=415,
        human_conclusions={candidate: "Synthetic adjacent qualification."},
    )
    with pytest.raises(module.core.CompatibilityError, match="required Analysis plan"):
        module.promotion.prepare_update(**options)
    assert manifest_path.read_bytes() == original
    assert not (tmp_path / f"compatibility/evidence/ocr-{candidate}.json").exists()
    contracts["native_handoffs"].append("analysis_plan")
    contracts["native_handoffs"].sort()
    proofs["analysis_plan"] = module.settings.ANALYSIS_PLAN_HANDOFF
    module.promotion.prepare_update(**options)
    promoted = module.core.load_json(manifest_path)
    module.contracts.validate_manifest(promoted, tmp_path)
    supported, deprecated = module.contracts.qualified_runtime_versions(promoted)
    assert supported[0] == "1.15.0" and supported[-1] == candidate and not deprecated
    inventory = module.core.load_json(package / "_qualified_handoffs.json")
    assert set(inventory) == set(supported)
    assert "analysis_plan" in inventory[candidate]["capabilities"]


def test_private_probe_excerpt_retains_both_streams_with_independent_bounds(tmp_path):
    module = load_script()
    command = [
        sys.executable,
        "-c",
        "import sys; print('expired-stdout-' + 'o' * 1100 + '-assertion'); "
        "print('expired-stderr-' + 'e' * 1100 + '-warning', file=sys.stderr); sys.exit(1)",
    ]
    with pytest.raises(module.core.CompatibilityError) as captured:
        module.execution._run(command, cwd=tmp_path)
    stderr, stdout = str(captured.value).split(": exit 1: ", 1)[1].splitlines()
    assert stderr == "stderr: " + ("e" * 992) + "-warning"
    assert stdout == "stdout: " + ("o" * 990) + "-assertion"


def test_gitignore_preview_qualification_binds_the_verified_hosted_executable():
    module = load_script()
    root = module.settings.ROOT
    manifest = module.core.load_json(module.settings.DEFAULT_MANIFEST)
    release = next(entry for entry in manifest["releases"] if entry["version"] == "1.14.9")
    evidence = module.core.load_json(root / release["evidence"])
    capability = "gitignore_preview_exclusions"
    local = module.contracts.effective_native_handoffs(release, evidence, root)
    expected = next(
        asset for asset in release["assets"] if asset["name"] == "opencodereview-linux-amd64"
    )
    assert [
        {key: asset[key] for key in expected}
        for asset in local["local_review_assets"]
        if capability in asset["capabilities"]
    ] == [expected]
    identity = evidence["contracts"]["observations"]["local_review_executable"]
    identity["sha256"] = "0" * 64
    with pytest.raises(module.core.CompatibilityError, match="verified executable asset"):
        module.contracts._validate_evidence_contracts("1.14.9", evidence)
    del evidence["contracts"]["observations"]["local_review_executable"]
    with pytest.raises(module.core.CompatibilityError, match="requires the verified executable"):
        module.contracts._validate_evidence_contracts("1.14.9", evidence)


def test_plan_baseline_uses_verified_supplement_only_for_original_release(tmp_path):
    module = load_script()
    root = module.settings.ROOT
    manifest = module.core.load_json(module.settings.DEFAULT_MANIFEST)
    entry = next(item for item in manifest["releases"] if item["version"] == "1.14.12")
    evidence = module.core.load_json(root / entry["evidence"])
    effective = module.contracts.effective_native_handoffs
    assert "analysis_plan" in effective(entry, evidence, root)["capabilities"]
    link = entry.pop("analysis_plan_evidence")
    assert "analysis_plan" not in effective(entry, evidence, root)["capabilities"]
    entry["analysis_plan_evidence"] = link
    with pytest.raises(module.core.CompatibilityError, match="invalid supplemental Analysis plan"):
        effective({**entry, "version": "1.14.13"}, evidence, root)
    receipt = module.core.load_json(root / link["evidence"])
    proof = receipt["runs"][0]["native_handoffs"]["analysis_plan"]
    proof["claims_only_in_analysis"] = False
    destination = tmp_path / link["evidence"]
    destination.parent.mkdir(parents=True)
    payload = module.core.canonical_json(receipt)
    destination.write_bytes(payload)
    with pytest.raises(module.core.CompatibilityError, match="evidence hash mismatch"):
        effective(entry, evidence, tmp_path)
    link["evidence_sha256"] = hashlib.sha256(payload).hexdigest()
    with pytest.raises(module.core.CompatibilityError, match="invalid local-review handoff"):
        effective(entry, evidence, tmp_path)


def test_historical_gitignore_preview_requires_its_supplemental_observation(tmp_path):
    module = load_script()
    root = module.settings.ROOT
    manifest = module.core.load_json(module.settings.DEFAULT_MANIFEST)
    release = next(entry for entry in manifest["releases"] if entry["version"] == "1.14.6")
    evidence = module.core.load_json(root / release["evidence"])
    capability = "gitignore_preview_exclusions"
    proven = module.contracts.effective_native_handoffs(release, evidence, root)
    assert {
        asset["name"]
        for asset in proven["local_review_assets"]
        if capability in asset["capabilities"]
    } == {"opencodereview-linux-amd64", "opencodereview-darwin-arm64"}
    link = release.pop("gitignore_preview_evidence")
    assert (
        capability
        not in module.contracts.effective_native_handoffs(release, evidence, root)["capabilities"]
    )

    receipt = module.core.load_json(root / link["evidence"])
    receipt["runs"][0]["native_handoffs"][capability]["manifest_omission_verified"] = False
    path = tmp_path / link["evidence"]
    path.parent.mkdir(parents=True)
    payload = module.core.canonical_json(receipt)
    path.write_bytes(payload)
    link["evidence_sha256"] = hashlib.sha256(payload).hexdigest()
    release["gitignore_preview_evidence"] = link
    release.pop("local_review_evidence")
    with pytest.raises(
        module.core.CompatibilityError, match="invalid local-review handoff observation"
    ):
        module.contracts.effective_native_handoffs(release, evidence, tmp_path)


@pytest.mark.parametrize(
    "values,qualified",
    [
        (["omitted"], True),
        (["present"], False),
        (["not-exercised"], False),
        ([], None),
        (["omitted", "present"], None),
        (["unknown"], None),
    ],
)
def test_native_gitlink_junit_qualifies_only_one_observed_omission(
    monkeypatch, tmp_path, values, qualified
):
    module = load_script()
    suite = ElementTree.Element("testsuite")
    case = ElementTree.SubElement(
        suite, "testcase", name="test_installed_ocr_toolkit_local_gitlink_route[updated]"
    )
    properties = ElementTree.SubElement(case, "properties")
    for value in values:
        ElementTree.SubElement(
            properties, "property", name="gitignore_preview_exclusions", value=value
        )
    monkeypatch.setattr(module.handoffs, "_consumer_cases", lambda *_args, **_kwargs: suite)
    if qualified is None:
        with pytest.raises(module.core.QualificationStageError, match="did not record"):
            module.handoffs.consumer_handoffs(tmp_path / "ocr", "1.14.6", tmp_path, None)
    else:
        capabilities = module.handoffs.consumer_handoffs(tmp_path / "ocr", "1.14.6", tmp_path, None)
        assert ("gitignore_preview_exclusions" in capabilities) is qualified


def test_promotion_rolls_back_new_and_replaced_files_and_can_retry(tmp_path, monkeypatch):
    module = load_script()
    existing = tmp_path / "preflight.py"
    inventory = tmp_path / "handoffs.json"
    fresh = tmp_path / "evidence.json"
    existing.write_bytes(b"old preflight")
    inventory.write_bytes(b"old inventory")
    replace = module.promotion.os.replace

    def fail(source, destination):
        if destination == inventory:
            raise OSError("injected commit failure")
        return replace(source, destination)

    writes = [(fresh, b"evidence"), (existing, b"new preflight"), (inventory, b"new inventory")]
    with monkeypatch.context() as patch:
        patch.setattr(module.promotion.os, "replace", fail)
        with pytest.raises(module.core.CompatibilityError, match="commit promotion"):
            module.promotion._commit_outputs(writes, {fresh})
    assert not fresh.exists()
    assert existing.read_bytes() == b"old preflight"
    assert inventory.read_bytes() == b"old inventory"
    module.promotion._commit_outputs(writes, {fresh})
    assert all(path.read_bytes() == content for path, content in writes)


def test_capabilities_need_observations_for_new_evidence():
    module = load_script()
    sample = module.core.load_json(module.settings.ROOT / "compatibility/evidence/ocr-1.14.2.json")
    sample["schema_version"] = 5
    sample["contracts"]["observations"] = {}
    with pytest.raises(module.core.CompatibilityError, match="missing native handoff observations"):
        module.contracts._validate_evidence_contracts("1.14.2", sample)


def test_verified_binary_identity_is_checked_before_consumer_execution(tmp_path, monkeypatch):
    module = load_script()
    binary = tmp_path / "ocr"
    binary.write_bytes(b"replacement")
    expected = module.core.Asset("ocr", binary.stat().st_size, "0" * 64, "")
    monkeypatch.setattr(module.execution, "_run", lambda *_a, **_kw: pytest.fail("execution"))
    with pytest.raises(module.core.CompatibilityError, match="differs from verified candidate"):
        module.probes.handoffs.consumer_handoffs(binary, "1.14.2", tmp_path, expected)


def test_reuse_handoffs_need_their_own_new_consumer_observations():
    module = load_script()
    evidence = module.core.load_json(
        module.settings.ROOT / "compatibility/evidence/ocr-1.14.5.json"
    )
    contracts = evidence["contracts"]
    checked = contracts["observations"]["native_handoffs"]
    contracts["native_handoffs"].extend(sorted(module.settings.LOCAL_REVIEW_HANDOFFS))
    with pytest.raises(module.core.CompatibilityError, match="missing native handoff observations"):
        module.contracts._validate_evidence_contracts(evidence["version"], evidence)
    checked.update(deepcopy(module.settings.LOCAL_REVIEW_HANDOFFS))
    with pytest.raises(module.core.CompatibilityError, match="verified executable asset"):
        module.contracts._validate_evidence_contracts(evidence["version"], evidence)
    contracts["observations"]["local_review_executable"] = next(
        asset for asset in evidence["assets"] if asset["name"] == "opencodereview-linux-amd64"
    )
    contracts["observations"]["local_review_unsupported"] = []
    module.contracts._validate_evidence_contracts(evidence["version"], evidence)
    checked["local_review_continuation"]["requested"] = 15
    with pytest.raises(
        module.core.CompatibilityError,
        match="invalid native handoff observation: local_review_continuation",
    ):
        module.contracts._validate_evidence_contracts(evidence["version"], evidence)


def test_hosted_reuse_receipt_cannot_qualify_other_platforms():
    module = load_script()
    evidence = module.core.load_json(
        module.settings.ROOT / "compatibility/evidence/ocr-1.14.5.json"
    )
    observations = evidence["contracts"]["observations"]
    observations["local_review_executable"] = next(
        asset for asset in evidence["assets"] if asset["name"] == "opencodereview-darwin-arm64"
    )
    observations["local_review_unsupported"] = sorted(module.settings.LOCAL_REVIEW_HANDOFFS)
    with pytest.raises(module.core.CompatibilityError, match="Linux amd64 asset"):
        module.contracts._validate_evidence_contracts(evidence["version"], evidence)


@pytest.mark.parametrize("supplemental_platform", ("linux-amd64", "darwin-arm64"))
def test_fresh_unsupported_reuse_conflicts_only_with_the_same_platform(
    tmp_path, supplemental_platform
):
    module = load_script()
    manifest = module.core.load_json(module.settings.DEFAULT_MANIFEST)
    root = module.settings.ROOT
    # This frozen release keeps both platform proofs in its local supplement.
    version = "1.14.5"
    entry = next(item for item in manifest["releases"] if item["version"] == version)
    evidence = module.core.load_json(root / entry["evidence"])
    observations = evidence["contracts"]["observations"]
    observations["local_review_executable"] = next(
        asset for asset in entry["assets"] if asset["name"] == "opencodereview-linux-amd64"
    )
    observations["local_review_unsupported"] = sorted(module.settings.LOCAL_REVIEW_HANDOFFS)
    module.contracts._validate_evidence_contracts(version, evidence)

    link = entry["local_review_evidence"]
    supplement = module.core.load_json(root / link["evidence"])
    supplement["runs"] = [
        run
        for run in supplement["runs"]
        if run["executable"]["name"].endswith(supplemental_platform)
    ]
    path = tmp_path / link["evidence"]
    path.parent.mkdir(parents=True)
    payload = module.core.canonical_json(supplement)
    path.write_bytes(payload)
    link["evidence_sha256"] = hashlib.sha256(payload).hexdigest()
    if supplemental_platform == "linux-amd64":
        with pytest.raises(module.core.CompatibilityError, match="contradict existing proof"):
            module.contracts.effective_native_handoffs(entry, evidence, tmp_path)
    else:
        current = module.contracts.effective_native_handoffs(entry, evidence, tmp_path)
        assert [asset["name"] for asset in current["local_review_assets"]] == [
            "opencodereview-darwin-arm64"
        ]


@pytest.mark.parametrize(
    "defect,reason,message",
    [
        ("missing-flag", "analysis-contract", "Analysis is required for plan comparison"),
        ("metadata", "analysis-contract", "did not emit report metadata"),
        ("missing-range", "range-contract", "combined Analysis review range mismatch"),
        ("reversed-range", "range-contract", "combined Analysis review range mismatch"),
    ],
)
def test_analysis_contract_failure_is_seen_before_reuse_probes(
    tmp_path, monkeypatch, defect, reason, message
):
    module = load_script()
    monkeypatch.setattr(module.probes.exclusions, "mixed_preview", lambda *args, **kwargs: None)
    binary = tmp_path / "candidate"
    binary.write_bytes(b"synthetic binary")
    real_run = module.execution._run
    version = "1.14.13" if defect == "missing-flag" else "1.14.5"

    def candidate(command, **kwargs):
        if command[0] != str(binary):
            return real_run(command, **kwargs)
        if "--version" in command:
            return f"Open Code Review v{version}"
        if "--help" in command:
            flags = module.settings.REQUIRED_REVIEW_FLAGS | {"--analysis", "--exclude"}
            if defect == "missing-flag":
                flags.remove("--analysis")
            return "\n".join(f"    {flag}  description" for flag in flags)
        if "--preview" in command:
            return json.dumps(
                {"files": [{"path": "example.py", "will_review": "--rule" not in command}]}
            )
        base, head = command[command.index("--from") + 1], command[command.index("--to") + 1]
        result = manifest_result("complete", selected=["a"], completed=["a"])
        result["manifest"]["input"] = {
            "mode": "range",
            "requested_from": base,
            "requested_head": head,
            "resolved_base": base,
            "resolved_head": head,
            "exact_range": f"{base}..{head}",
        }
        result["comments"] = [
            {
                "path": "example.py",
                "start_line": 2,
                "end_line": 2,
                "content": "Synthetic compatibility finding.",
            }
        ]
        result["summary"].update(input_tokens=2, output_tokens=1, total_tokens=3)
        result["tool_calls"] = {"total": 1, "by_tool": {"file_read": 1}}
        if "--analysis" in command and defect != "metadata":
            result.update(
                schema_version="ocr.review-with-analysis/v2",
                review_status="complete",
                analysis="A synthetic source observation. [[obs-1]]",
                analysis_meta={
                    "schema_version": "ocr.review-analysis/v2",
                    "execution_status": "completed",
                    "submission_accepted": True,
                    "declared_completion": "partial",
                    "observation_ids": ["obs-1"],
                    "cited_observation_ids": ["obs-1"],
                    "usage": {"input_tokens": 2, "output_tokens": 1, "total_tokens": 3},
                },
            )
            if defect == "missing-range":
                del result["manifest"]
            else:
                result["manifest"]["input"].update(
                    requested_from=head,
                    requested_head=base,
                    resolved_base=head,
                    resolved_head=base,
                    exact_range=f"{head}..{base}",
                )
        return json.dumps(result)

    monkeypatch.setattr(module.execution, "_run", candidate)
    monkeypatch.setattr(
        module.peer, "_stub_gateway", lambda **_args: nullcontext("http://127.0.0.1")
    )
    monkeypatch.setattr(module.handoffs, "chatgpt_auth_handoff", lambda *_args: False)
    monkeypatch.setattr(
        module.handoffs,
        "local_review_handoffs",
        lambda *_a, **_kw: pytest.fail("reuse obscured the established Analysis failure"),
    )
    monkeypatch.setattr(
        module.handoffs,
        "consumer_handoffs",
        lambda *_a, **_kw: ["diagram_output", "gitlink_projection"],
    )
    with pytest.raises(module.core.QualificationContractMismatch, match=message) as failure:
        module.probes.run_contracts(binary, version, tmp_path)
    assert failure.value.reason == reason


@pytest.mark.parametrize(
    "mutation,match",
    [
        ("asset", "verified executable asset"),
        ("checksum", "verified executable asset"),
        ("duplicate", "unique verified platform asset"),
        ("observation", "invalid local-review handoff observation"),
        ("digest", "evidence hash mismatch"),
    ],
)
def test_review_reuse_supplement_requires_exact_asset_and_proof(tmp_path, mutation, match):
    module = load_script()
    manifest = module.core.load_json(module.settings.DEFAULT_MANIFEST)
    evidence = module.core.load_json(
        module.settings.ROOT / "compatibility/evidence/ocr-1.14.5.json"
    )
    version = evidence["version"]
    entry = next(item for item in manifest["releases"] if item["version"] == version)
    artifact = f"compatibility/evidence/ocr-{version}-local-review.json"
    path = tmp_path / artifact
    path.parent.mkdir(parents=True)
    run = {
        "executable": deepcopy(entry["assets"][0]),
        "native_handoffs": deepcopy(module.settings.LOCAL_REVIEW_HANDOFFS),
    }
    receipt = {"schema_version": 1, "version": version, "runs": [run]}
    payload = module.core.canonical_json(receipt)
    path.write_bytes(payload)
    entry["local_review_evidence"] = {
        "evidence": artifact,
        "evidence_sha256": hashlib.sha256(payload).hexdigest(),
    }
    inventory = module.contracts.effective_native_handoffs(entry, evidence, tmp_path)
    assert set(inventory["capabilities"]) == (
        set(evidence["contracts"]["native_handoffs"]) | module.settings.LOCAL_REVIEW_HANDOFFS.keys()
    )
    assert inventory["local_review_assets"] == [
        {**run["executable"], "capabilities": sorted(module.settings.LOCAL_REVIEW_HANDOFFS)}
    ]
    if mutation == "asset":
        run["executable"]["sha256"] = "0" * 64
    elif mutation == "checksum":
        run["executable"] = next(
            asset for asset in entry["assets"] if asset["name"] == "sha256sum.txt"
        )
    elif mutation == "duplicate":
        receipt["runs"].append(deepcopy(run))
    elif mutation == "observation":
        run["native_handoffs"]["local_review_incremental"]["analysis_seeds_primary_review"] = 1
    else:
        receipt["version"] = "1.14.6"
    replacement = module.core.canonical_json(receipt)
    path.write_bytes(replacement)
    if mutation != "digest":
        entry["local_review_evidence"]["evidence_sha256"] = hashlib.sha256(replacement).hexdigest()
    with pytest.raises(module.core.CompatibilityError, match=match):
        module.contracts.effective_native_handoffs(entry, evidence, tmp_path)


@pytest.mark.parametrize("outcome", ["passed", "unsupported", "unexpected-skip"])
def test_optional_handoff_accepts_only_explicit_unsupported_exchange(
    tmp_path, monkeypatch, outcome
):
    module = load_script()
    binary = tmp_path / "verified"
    binary.write_bytes(b"synthetic")
    executable = module.core.Asset(
        binary.name, binary.stat().st_size, hashlib.sha256(binary.read_bytes()).hexdigest(), ""
    )
    reason = module.settings.UNSUPPORTED_LOCAL_HANDOFF + "local_review_incremental"
    results = {
        "passed": "<testcase/>",
        "unsupported": f'<testcase><skipped type="pytest.xfail" message="{reason}"/></testcase>',
        "unexpected-skip": '<testcase><skipped type="pytest.skip" message="fixture unavailable"/></testcase>',
    }

    def launch(command, **_kwargs):
        junit = Path(command[command.index("--junitxml") + 1])
        skipped = 0 if outcome == "passed" else 1
        junit.write_text(
            f'<testsuites><testsuite tests="1" skipped="{skipped}" errors="0" failures="0">'
            f"{results[outcome]}</testsuite></testsuites>"
        )
        return ""

    monkeypatch.setattr(module.execution, "_run", launch)
    args = (binary, "1.14.5", tmp_path, executable, "reuse", "OCR_TEST_BINARY", ("test",))
    if outcome == "unexpected-skip":
        with pytest.raises(module.core.CompatibilityError, match="did not complete reuse"):
            module.handoffs._consumer_cases(*args, expected=1, unsupported_reason=reason)
    else:
        assert (
            module.handoffs._consumer_cases(*args, expected=1, unsupported_reason=reason)
            is not None
        ) is (outcome == "passed")


@pytest.mark.parametrize("code", [-9, 1, 0])
def test_negative_cli_only_classifies_conclusive_rejection(code):
    module = load_script()
    process = subprocess.CompletedProcess([], code, "", "unrecognized diagnostic")
    with pytest.raises(module.core.CompatibilityError) as captured:
        module.numeric._expect_negative_rejection(process, "--max-tools")
    assert isinstance(captured.value, module.core.QualificationContractMismatch) is (code == 0)


def test_recognized_positive_cli_rejection_is_conclusive():
    module = load_script()
    process = subprocess.CompletedProcess(
        [],
        1,
        "",
        "Error: --max-tools must be a non-negative integer (0 means use template default)\n",
    )
    with pytest.raises(module.core.QualificationContractMismatch):
        module.numeric._accepted_numeric_preview(process, flag="--max-tools")


@pytest.mark.parametrize(
    "comment",
    [None, {}, {"path": "failed.py", "line": 2, "content": "Synthetic compatibility finding."}],
)
def test_budget_requires_publishable_finding_on_completed_path(comment):
    module = load_script()
    sample = manifest_result(
        "partial", selected=["done", "other"], completed=["done"], failed=[("other", "budget")]
    )
    for record in sample["manifest"]["coverage"]["selected"]:
        record["path"] = "done.py" if record["item_id"] == "done" else "failed.py"
    sample["comments"] = [comment]
    with pytest.raises(
        module.core.QualificationContractMismatch, match="lost its completed finding"
    ):
        module.numeric._verify_completed_finding(sample, frozenset({"done.py", "failed.py"}))
    sample["comments"] = [
        {"path": "done.py", "line": 2, "content": "Synthetic compatibility finding."}
    ]
    module.numeric._verify_completed_finding(sample, frozenset({"done.py", "failed.py"}))


def test_inconclusive_probe_keeps_closed_diagnostic_only():
    module = load_script()
    with pytest.raises(module.core.QualificationStageError) as captured:
        with module.core.probe("comment-arguments"):
            try:
                json.loads("PRIVATE")
            except json.JSONDecodeError as exc:
                raise module.core.CompatibilityError("PRIVATE") from exc
    error = captured.value
    assert error.reason == "contract-probe-failed"
    assert (error.probe, error.category) == ("comment-arguments", "invalid-output")


def test_refresh_requires_same_asset_and_checkout_before_replacing_receipts(tmp_path, monkeypatch):
    module = load_script()
    root = module.settings.ROOT
    shutil.copytree(root / "compatibility", tmp_path / "compatibility")
    inventory = "src/ocr_toolkit/_qualified_handoffs.json"
    (tmp_path / inventory).parent.mkdir(parents=True)
    shutil.copyfile(root / inventory, tmp_path / inventory)
    manifest_path = tmp_path / "compatibility/ocr-support.json"
    original = manifest_path.read_bytes()
    manifest = json.loads(original)
    # Use an already-tested patch, preserving recommendation and other receipts.
    version = "1.15.0"
    previous = "1.14.17"
    head = "a" * 40
    artifacts = tmp_path / "artifacts"
    candidate = artifacts / ("ocr-compatibility-v" + version)
    candidate.mkdir(parents=True)
    evidence_path = tmp_path / f"compatibility/evidence/ocr-{version}.json"
    evidence = json.loads(evidence_path.read_bytes())
    evidence.update(
        schema_version=5,
        tested_baseline_version=manifest["recommended_version"],
        comparison_version=previous,
    )
    status = module.contracts.qualification_status(
        tag=f"v{version}",
        comparison_version=previous,
        tested_baseline_version=manifest["recommended_version"],
        result="compatible",
        phase="complete",
        reason="compatible",
    )
    (candidate / "status.json").write_bytes(module.core.canonical_json(status))
    (candidate / "checkout.txt").write_text(head)
    retained = candidate / "evidence.json"
    retained.write_bytes(module.core.canonical_json(evidence))
    refresh = module.cli.refresh.refresh_receipts
    options = dict(after_tag="v" + previous, through_tag="v" + version)
    with pytest.raises(module.core.CompatibilityError, match="checkout mismatch"):
        refresh(manifest_path, artifacts, "b" * 40, **options)
    assert manifest_path.read_bytes() == original
    changed_digest = deepcopy(evidence)
    changed_digest["assets"][0]["sha256"] = "f" * 64
    retained.write_bytes(module.core.canonical_json(changed_digest))
    with pytest.raises(module.core.CompatibilityError, match="asset identity"):
        refresh(manifest_path, artifacts, head, **options)
    assert manifest_path.read_bytes() == original
    retained.write_bytes(module.core.canonical_json(evidence))
    prior_bytes = evidence_path.read_bytes()
    downgraded = deepcopy(evidence)
    downgraded["contracts"]["native_handoffs"].remove("chatgpt_auth")
    del downgraded["contracts"]["observations"]["native_handoffs"]["chatgpt_auth"]
    retained.write_bytes(module.core.canonical_json(downgraded))
    with pytest.raises(module.core.CompatibilityError, match="remove a qualified"):
        refresh(manifest_path, artifacts, head, **options)
    retained.write_bytes(module.core.canonical_json(evidence))
    replacement_path = evidence_path.with_name(f"ocr-{version}-{head}.json")
    replace = os.replace

    def interrupt_after_install(src, dst):
        replace(src, dst)
        if dst == manifest_path and Path(src).name == "new":
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupt_after_install)
        with pytest.raises(KeyboardInterrupt):
            refresh(manifest_path, artifacts, head, **options)
    module.contracts.validate_manifest(json.loads(manifest_path.read_bytes()), tmp_path)
    assert manifest_path.read_bytes() == original and not replacement_path.exists()
    assert refresh(manifest_path, artifacts, head, **options)
    assert evidence_path.read_bytes() == prior_bytes
    assert replacement_path.read_bytes() == retained.read_bytes()
    refreshed = json.loads(manifest_path.read_bytes())
    assert refreshed["recommended_version"] == manifest["recommended_version"]
    module.contracts.validate_manifest(refreshed, tmp_path)
    assert refresh(manifest_path, artifacts, head, **options) == []


@pytest.mark.skipif(not hasattr(os, "getuid"), reason="POSIX native authentication")
@pytest.mark.parametrize("defect", [None, "directory-mode", "hardlinked-lock"])
def test_native_auth_capability_uses_runtime_store_admission(tmp_path, monkeypatch, defect):
    module = load_script()
    directory = tmp_path.resolve()
    binary = directory / "ocr"

    def status(cmd, **_):
        return "  auth    Authentication\n" if cmd[-1] == "--help" else ""

    def failed_review(cmd, **kwargs):
        store = Path(kwargs["env"]["HOME"]) / ".opencodereview/auth/chatgpt"
        store.mkdir(parents=True, mode=0o755 if defect == "directory-mode" else 0o700)
        store.chmod(0o755 if defect == "directory-mode" else 0o700)
        lock = store / "session.lock"
        lock.touch(mode=0o600)
        if defect == "hardlinked-lock":
            os.link(lock, store / "other.lock")
        return subprocess.CompletedProcess(cmd, 1, "", "ocr auth login --provider chatgpt")

    monkeypatch.setattr(module.execution, "_run", status)
    monkeypatch.setattr(subprocess, "run", failed_review)
    result = module.probes.handoffs.chatgpt_auth_handoff(binary, directory, "a", "b", directory)
    assert result is (defect is None)


def test_explicit_completion_cap_rejects_equal_float_as_provider_mismatch(tmp_path, monkeypatch):
    module = load_script()
    monkeypatch.setattr(module.execution, "_synthetic_repo", lambda *args: (tmp_path, "a", "b"))
    monkeypatch.setattr(module.execution, "_run", lambda *args, **kwargs: "")
    monkeypatch.setattr(module.peer, "_stub_gateway", lambda: nullcontext("http://localhost/v1"))
    monkeypatch.setattr(module.peer._StubHandler, "completion_caps", [4096.0])
    with pytest.raises(module.core.QualificationContractMismatch) as captured:
        module.numeric._completion_cap_probe(tmp_path / "ocr", tmp_path)
    assert captured.value.reason == "provider-contract"


@pytest.mark.parametrize("path", ["foreign.py", ["bad"]])
def test_budget_does_not_trust_self_reported_paths(path):
    module = load_script()
    sample = manifest_result("partial", selected=["done"], completed=["done"])
    sample["manifest"]["coverage"]["selected"][0]["path"] = path
    sample["comments"] = [{"path": path, "line": 2, "content": "Synthetic compatibility finding."}]
    with pytest.raises(module.core.QualificationContractMismatch, match="outside its fixture"):
        module.numeric._verify_completed_finding(sample, frozenset({"done.py"}))


def test_failed_rollback_continues_and_keeps_only_unrestored_backups(tmp_path, monkeypatch):
    module = load_script()
    first, second, last = [tmp_path / str(k) for k in range(3)]
    for path in (first, second, last):
        path.write_bytes(b"original")
    replace = os.replace

    def fail(source, target):
        if target == last and Path(source).name == "new":
            raise OSError("original install failure")
        if target == second and Path(source).name == "old":
            raise OSError("injected rollback failure")
        replace(source, target)

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(module.core.CompatibilityError, match="rollback incomplete") as error:
        module.promotion._commit_outputs(
            [(path, b"replacement") for path in (first, second, last)], set()
        )
    assert str(error.value.__cause__) == "original install failure"
    (backup,) = list(tmp_path.glob(".ocr-promotion-*/old"))
    assert str(backup) in str(error.value)
    assert backup.read_bytes() == first.read_bytes() == last.read_bytes() == b"original"
    assert second.read_bytes() == b"replacement"


def test_new_or_changed_manifest_entry_cannot_claim_archived_schema_four(tmp_path):
    module = load_script()
    shutil.copytree(module.settings.ROOT / "compatibility", tmp_path / "compatibility")
    manifest_path = tmp_path / "compatibility/ocr-support.json"
    manifest = json.loads(manifest_path.read_bytes())
    row = next(item for item in manifest["releases"] if item["version"] == "1.14.2")
    original = tmp_path / "compatibility/evidence/ocr-1.14.2.json"
    modified = json.loads(original.read_bytes())
    modified["classification_reasons"] = ["synthetic replacement"]
    payload = module.core.canonical_json(modified)
    original.write_bytes(payload)
    row.update(
        evidence_sha256=hashlib.sha256(payload).hexdigest(),
        evidence="compatibility/evidence/ocr-1.14.2.json",
    )
    with pytest.raises(module.core.CompatibilityError, match="behavioral evidence schema 5"):
        module.contracts.validate_manifest(manifest, tmp_path)


@pytest.mark.parametrize("marker, proves_mismatch", [("COMPARISON_BASE_ONLY", True), ("", False)])
def test_comparison_driver_only_classifies_observed_wrong_revision(
    tmp_path, monkeypatch, marker, proves_mismatch
):
    from tests.test_ocr_comparison import history, schemas

    module = load_script()
    binary = tmp_path / "candidate"
    runner = module.execution._run

    def native_or_git(cmd, **kwargs):
        if cmd[0] != str(binary):
            return runner(cmd, **kwargs)
        conversation = module.peer._StubHandler.tool_script
        _, call_id = conversation({"tools": schemas()})
        try:
            conversation({"messages": history(conversation.cases[0], call_id, marker)})
        except module.core.CompatibilityError:
            # Native sees an HTTP failure when the fixture rejects its observation.
            raise module.core.CompatibilityError("controlled peer exited") from None
        pytest.fail("peer accepted wrong content")

    monkeypatch.setattr(module.execution, "_run", native_or_git)
    with pytest.raises(module.core.CompatibilityError) as error:
        module.comparison.comparison_sides_probe(binary, tmp_path)
    assert isinstance(error.value, module.core.QualificationContractMismatch) is proves_mismatch
    if proves_mismatch:
        assert error.value.reason == "range-contract"


@pytest.mark.parametrize(
    "field,value",
    [
        ("target_tip", "used"),
        ("invalid_sides_rejected", False),
        ("renamed_paths", "worktree"),
        ("default_side", "old"),
        ("deleted_paths", "both"),
    ],
)
def test_contradictory_comparison_observation_is_rejected(field, value):
    module = load_script()
    sample = module.core.load_json(module.settings.ROOT / "compatibility/evidence/ocr-1.14.2.json")
    sample["schema_version"] = 5
    observations = sample["contracts"]["observations"]
    observations["native_handoffs"] = {
        "analysis": {"status": "completed", "citations_verified": True},
        "chatgpt_auth": {"login_required": True, "store_admitted": True},
        "diagram_output": {"consumer": "toolkit-local", "rendered": True},
        "gitlink_projection": {"consumer": "toolkit-local", "immutable_range": True},
    }
    prior = module.core.load_json(module.settings.ROOT / "compatibility/evidence/ocr-1.13.13.json")
    observations["comparison_sides"] = prior["contracts"]["comparison_sides_probe"] | {field: value}
    with pytest.raises(module.core.CompatibilityError, match="comparison-side observations"):
        module.contracts._validate_evidence_contracts("1.14.2", sample)


def test_registration_supplement_qualifies_only_the_exercised_asset(tmp_path):
    """Grant registration support only for a complete per-binary observation."""

    module = load_script()
    root = module.settings.ROOT
    manifest = module.core.load_json(module.settings.DEFAULT_MANIFEST)
    entry = next(item for item in manifest["releases"] if item["version"] == "1.15.2")
    evidence = module.core.load_json(root / entry["evidence"])
    for key in list(entry):
        if key.endswith("_evidence"):
            del entry[key]
    asset = evidence["contracts"]["observations"]["local_review_executable"]
    observations = dict(module.settings.CHATGPT_REGISTRATION_HANDOFF)
    receipt = {
        "schema_version": 1,
        "version": entry["version"],
        "runs": [{"executable": asset, "native_handoffs": {"chatgpt_registration": observations}}],
    }
    name = "compatibility/evidence/ocr-1.15.2-chatgpt-registration.json"
    destination = tmp_path / name
    destination.parent.mkdir(parents=True)

    def effective():
        """Read a linked supplemental receipt through normal promotion validation."""

        payload = module.core.canonical_json(receipt)
        destination.write_bytes(payload)
        entry["chatgpt_registration_evidence"] = {
            "evidence": name,
            "evidence_sha256": hashlib.sha256(payload).hexdigest(),
        }
        return module.contracts.effective_native_handoffs(entry, evidence, tmp_path)

    assert [
        item["sha256"]
        for item in effective()["local_review_assets"]
        if "chatgpt_registration" in item["capabilities"]
    ] == [asset["sha256"]]
    observations["registration_enforced_during_requests"] = False
    with pytest.raises(module.core.CompatibilityError, match="invalid local-review handoff"):
        effective()
