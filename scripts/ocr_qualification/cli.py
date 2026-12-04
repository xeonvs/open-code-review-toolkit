"""Validate OCR support metadata and qualify checksum-pinned upstream candidates."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import assets, core, delivery, handoffs, probes, promotion, qualification, refresh, settings
from . import contracts as contract_rules


def _reserve_candidate_outputs(evidence: Path, status: Path, issue_body: Path | None) -> None:
    """Reserve a fresh status slot before the attempt can overwrite retained evidence."""

    outputs = [evidence, status, status.with_name("incompatibility.json")]
    if issue_body is not None:
        outputs.append(issue_body)
    if len({path.resolve() for path in outputs}) != len(outputs):
        core._fail("qualification output files must be distinct")
    if any(path.is_symlink() or path.exists() for path in outputs):
        core._fail("qualification outputs already exist; select a fresh output directory")
    status.parent.mkdir(parents=True, exist_ok=True)
    # A concurrent attempt with the same bundle must also fail the reservation.
    status.touch(mode=0o600, exist_ok=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=settings.DEFAULT_MANIFEST)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("validate")
    discover = subparsers.add_parser("discover")
    discover.add_argument("--output", type=Path, required=True)
    discover.add_argument("--through-tag")
    discover.add_argument("--after-tag")
    discover.add_argument("--qualification-only", action="store_true")
    matrix = subparsers.add_parser("build-matrix")
    matrix.add_argument("--after-tag")
    matrix.add_argument("--releases", type=Path, required=True)
    matrix.add_argument("--output", type=Path, required=True)
    qualify = subparsers.add_parser("qualify")
    qualify.add_argument("--tag", required=True)
    qualify.add_argument("--comparison-version")
    qualify.add_argument("--tested-baseline-version")
    qualify.add_argument("--output", type=Path, required=True)
    qualify.add_argument("--issue-body", type=Path)
    qualify.add_argument("--status-output", type=Path)
    qualify.add_argument(
        "--public-log", action="store_true", help="emit only closed failure reasons"
    )
    setup_failure = subparsers.add_parser("record-setup-failure")
    setup_failure.add_argument("--tag", required=True)
    setup_failure.add_argument("--comparison-version", required=True)
    setup_failure.add_argument("--tested-baseline-version", required=True)
    setup_failure.add_argument("--status-output", type=Path, required=True)
    assess = subparsers.add_parser("assess-chain")
    assess.add_argument("--evidence", type=Path, action="append", required=True)
    assess.add_argument("--output", type=Path, required=True)
    matrix_results = subparsers.add_parser("assess-matrix")
    matrix_results.add_argument("--matrix", type=Path, required=True)
    matrix_results.add_argument("--artifacts", type=Path, required=True)
    matrix_results.add_argument("--head", required=True)
    matrix_results.add_argument("--after-tag")
    matrix_results.add_argument("--issue-repository")
    matrix_results.add_argument("--run-url")
    matrix_results.add_argument("--output", type=Path, required=True)
    prepare = subparsers.add_parser("prepare-update")
    prepare.add_argument("--evidence", type=Path, action="append", required=True)
    prepare.add_argument("--incompatible-status", type=Path, action="append", default=[])
    prepare.add_argument("--human-conclusion", action="append", default=[])
    prepare.add_argument("--fragment-number", type=int, required=True)
    update_receipts = subparsers.add_parser("refresh-receipts")
    update_receipts.add_argument("--artifacts", type=Path, required=True)
    update_receipts.add_argument("--head", required=True)
    update_receipts.add_argument("--after-tag", required=True)
    update_receipts.add_argument("--through-tag", required=True)
    probe_local = subparsers.add_parser("probe-local")
    probe_local.add_argument("--binary", type=Path, required=True)
    probe_local.add_argument("--version", required=True)
    probe_local.add_argument("--output", type=Path, required=True)
    probe_local.add_argument(
        "--local-review-handoffs",
        action="store_true",
        help="Probe only local review reuse against a checksum-verified tested asset.",
    )
    upsert_issue = subparsers.add_parser("upsert-issue")
    upsert_input = upsert_issue.add_mutually_exclusive_group(required=True)
    upsert_input.add_argument("--evidence", type=Path)
    upsert_input.add_argument("--status", type=Path)
    upsert_issue.add_argument("--repository", required=True)
    upsert_issue.add_argument("--run-url", required=True)
    upsert_issue.add_argument("--output-number", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest: dict[str, Any] | None = None

    if args.command == "qualify" and args.status_output is not None:
        try:
            _reserve_candidate_outputs(args.output, args.status_output, args.issue_body)
        except (OSError, RuntimeError, core.CompatibilityError) as exc:
            detail = (
                str(exc)
                if isinstance(exc, core.CompatibilityError)
                else "select a fresh output directory"
            )
            print(f"OCR qualification output reservation failed: {detail}", file=sys.stderr)
            return 1

    if args.command == "record-setup-failure":
        status = contract_rules.qualification_status(
            tag=args.tag,
            comparison_version=args.comparison_version,
            tested_baseline_version=args.tested_baseline_version,
            result="failed",
            phase="environment",
            reason="dependency-setup-failed",
        )
        core.write_atomic_bytes(
            args.status_output,
            core.canonical_json(status),
            label="compatibility status",
        )
        return 0

    def finish_issue_upsert(
        *, evidence: dict[str, Any] | None = None, status: dict[str, Any] | None = None
    ) -> int:
        issue_number = delivery.upsert_qualification_issue(
            repository=args.repository,
            evidence=evidence,
            status=status,
            run_url=args.run_url,
        )
        core.write_atomic_bytes(
            args.output_number,
            f"{issue_number}\n".encode(),
            label="qualification issue number",
        )
        print(f"qualification issue: #{issue_number}")
        return 0

    try:
        if args.command == "refresh-receipts":
            changed = refresh.refresh_receipts(
                args.manifest,
                args.artifacts,
                args.head,
                after_tag=args.after_tag,
                through_tag=args.through_tag,
            )
            print(f"refreshed {len(changed)} tracked qualification files")
            return 0
        if args.command == "upsert-issue" and args.status is not None:
            return finish_issue_upsert(status=core.load_json(args.status))
        manifest = core.load_json(args.manifest)
        contract_rules.validate_manifest(manifest, args.manifest.resolve().parents[1])
        if args.command == "validate":
            print("OCR support manifest validated")
            return 0
        if args.command == "discover":
            if (
                args.qualification_only
                and args.after_tag
                and args.through_tag
                and core._version(args.through_tag) <= core._version(manifest["monitoring_floor"])
            ):
                unseen = assets.retained_window(
                    manifest, after_tag=args.after_tag, through_tag=args.through_tag
                )
            else:
                unseen = assets.discover_unseen(manifest, through_tag=args.through_tag)
            args.output.write_bytes(core.canonical_json({"releases": unseen}))
            print(f"found {len(unseen)} stable OCR release(s) in the requested window")
            return 0
        if args.command == "build-matrix":
            release_payload = core.load_json(args.releases)
            releases = release_payload.get("releases")
            if not isinstance(releases, list):
                core._fail("discovery payload must contain a release list")
            result = assets.qualification_matrix(manifest, releases, after_tag=args.after_tag)
            args.output.write_bytes(core.canonical_json(result))
            print(f"built qualification matrix with {len(result['include'])} release(s)")
            remaining = sum(
                not args.after_tag
                or core._version(item["tag_name"]) > core._version(args.after_tag)
                for item in releases
            ) - len(result["include"])
            if remaining:
                print(f"{remaining} further stable release(s) remain after this batch")
            return 0
        if args.command == "assess-matrix":
            assessment = delivery.assess_matrix(
                manifest,
                core.load_json(args.matrix),
                args.artifacts,
                args.head,
                after_tag=args.after_tag,
                issue_repository=args.issue_repository,
                run_url=args.run_url,
            )
            core.write_atomic_bytes(
                args.output, core.canonical_json(assessment), label="qualification assessment"
            )
            for tag, outcome in assessment["outcomes"].items():
                print(f"{tag}: {outcome}")
            return int(assessment["classification"] == "incomplete")
        if args.command == "assess-chain":
            evidences = [core.load_json(path) for path in args.evidence]
            result = promotion.assess_automatic_chain(manifest, evidences)
            args.output.write_bytes(core.canonical_json(result))
            print(f"assessed OCR chain: {result['classification']}")
            return 0
        if args.command == "prepare-update":
            if (
                len(args.evidence) + len(args.incompatible_status)
                > settings.MAX_RELEASE_PAGES * settings.MAX_RELEASES_PER_PAGE
            ):
                core._fail("promotion exceeds the bounded discovery window")
            dispositions = [
                delivery.load_incompatible_receipt(path) for path in args.incompatible_status
            ]
            for receipt in dispositions:
                assets.verify_disposition_asset(receipt["status"]["tag"], receipt["executable"])
            evidences = [core.load_json(path) for path in args.evidence]
            changed = promotion.prepare_update(
                manifest_path=args.manifest,
                evidence=evidences,
                fragment_number=args.fragment_number,
                human_conclusions=promotion.parse_human_conclusions(args.human_conclusion),
                incompatible_statuses=dispositions,
            )
            print("prepared OCR compatibility update:")
            for path in changed:
                print(path.resolve().relative_to(settings.ROOT))
            return 0
        if args.command == "upsert-issue":
            assert args.evidence is not None
            return finish_issue_upsert(evidence=core.load_json(args.evidence))
        if args.command == "probe-local":
            version = args.version.removeprefix("v")
            contract_rules.require_behavioral_version(version)
            binary = args.binary.resolve(strict=True)
            if not binary.is_file():
                core._fail("local OCR binary must be a regular file")
            with tempfile.TemporaryDirectory(prefix="ocr-local-probe-") as temp_value:
                if args.local_review_handoffs:
                    release = next(
                        (
                            entry
                            for entry in manifest["releases"]
                            if entry["version"] == version and entry["status"] == "tested"
                        ),
                        None,
                    )
                    if release is None:
                        core._fail("local-review handoffs require a tested version")
                    receipt = handoffs.local_review_receipt(binary, release, Path(temp_value))
                else:
                    contracts = probes.run_contracts(binary, version, Path(temp_value))
                    receipt = {"contracts": contracts, "result": "compatible", "version": version}
            args.output.write_bytes(core.canonical_json(receipt))
            print(f"local OCR {version} contract probes passed")
            return 0
        try:
            release = assets._request_json(f"{settings.UPSTREAM_API}/releases/tags/{args.tag}")
        except core.CompatibilityError as exc:
            raise core.QualificationStageError(
                str(exc), phase="metadata", reason="metadata-request-failed"
            ) from exc
        if (
            not isinstance(release, dict)
            or release.get("tag_name") != args.tag
            or release.get("draft") is not False
            or release.get("prerelease") is not False
        ):
            core._fail("upstream response must identify the requested published stable release")
        evidence = qualification.qualify_release(
            release,
            manifest,
            args.output,
            comparison_version=args.comparison_version,
            tested_baseline_version=args.tested_baseline_version,
            root=args.manifest.resolve().parents[1],
        )
        if args.issue_body is not None:
            core._qualification_stage(
                "evidence",
                "issue-body-write-failed",
                lambda: core.write_atomic_bytes(
                    args.issue_body,
                    delivery.render_issue(evidence).encode(),
                    label="qualification issue body",
                ),
            )
        if args.status_output is not None:
            status = contract_rules.qualification_status(
                tag=args.tag,
                comparison_version=args.comparison_version or str(manifest["recommended_version"]),
                tested_baseline_version=args.tested_baseline_version
                or str(manifest["recommended_version"]),
                result="compatible",
                phase="complete",
                reason="compatible",
            )
            core._qualification_stage(
                "evidence",
                "status-write-failed",
                lambda: core.write_atomic_bytes(
                    args.status_output,
                    core.canonical_json(status),
                    label="compatibility status",
                ),
            )
        print(f"qualified OCR {evidence['version']}: {evidence['classification']}")
        return 0
    except Exception as exc:
        if args.command != "qualify" and not isinstance(exc, core.CompatibilityError):
            raise
        if args.command == "qualify" and args.status_output is not None:
            phase = exc.phase if isinstance(exc, core.QualificationStageError) else "metadata"
            if isinstance(exc, core.QualificationStageError):
                reason = exc.reason
            elif isinstance(exc, core.CompatibilityError):
                reason = "metadata-invalid"
            else:
                reason = "unexpected-error"
            manifest_version = (
                str(manifest["recommended_version"])
                if isinstance(manifest, dict) and "recommended_version" in manifest
                else ""
            )
            try:
                status = contract_rules.qualification_status(
                    tag=args.tag,
                    comparison_version=args.comparison_version or manifest_version,
                    tested_baseline_version=args.tested_baseline_version or manifest_version,
                    result="incompatible"
                    if isinstance(exc, core.QualificationContractMismatch)
                    else "failed",
                    phase=phase,
                    reason=reason,
                )
                if isinstance(exc, core.QualificationContractMismatch):
                    receipt = {
                        "schema": "ocr.incompatibility/v1",
                        "status": status,
                        "executable": exc.verified_executable,
                    }
                    contract_rules.validate_incompatible_receipt(receipt)
                    core.write_atomic_bytes(
                        args.status_output.with_name("incompatibility.json"),
                        core.canonical_json(receipt),
                        label="verified incompatible executable",
                    )
                core.write_atomic_bytes(
                    args.status_output,
                    core.canonical_json(status),
                    label="compatibility status",
                )
                if status["result"] == "incompatible":
                    print(f"OCR {status['version']} is incompatible: {reason}")
                    return 0
                if args.public_log:
                    probe_detail = ""
                    if isinstance(exc, core.QualificationStageError) and exc.probe:
                        probe_detail = "".join(
                            f" / {part}"
                            for part in (exc.probe, exc.operation, exc.category)
                            if part
                        )
                    print(
                        f"OCR {status['version']} qualification incomplete: {phase} / {reason}{probe_detail}",
                        file=sys.stderr,
                    )
                    return 1
            except Exception as status_exc:
                status_detail = (
                    str(status_exc)
                    if isinstance(status_exc, core.CompatibilityError)
                    else f"unexpected {type(status_exc).__name__}"
                )
                if not args.public_log:
                    print(
                        f"OCR compatibility status write failed: {status_detail}", file=sys.stderr
                    )
        detail = (
            str(exc)
            if isinstance(exc, core.CompatibilityError)
            else f"unexpected {type(exc).__name__}"
        )
        if args.command == "qualify" and args.public_log:
            detail = "could not retain a validated status"
        print(f"OCR compatibility qualification failed: {detail}", file=sys.stderr)
        return 1
