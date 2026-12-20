"""Qualify installed-toolkit native handoffs with their actual local consumers."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree  # nosec B405 - locally generated pytest report

from . import core, execution, settings


def chatgpt_auth_handoff(binary: Path, repo: Path, base: str, head: str, directory: Path) -> bool:
    """Verify native config selection and the empty-store boundary without credentials."""

    if not hasattr(os, "getuid"):
        return False
    env = execution._isolated_probe_environment(directory / "native-auth-home")
    env["OCR_TELEMETRY_ENABLED"] = "false"
    help_output = execution._run([str(binary), "--help"], cwd=repo, env=env)
    if not any(line.split()[:1] == ["auth"] for line in help_output.splitlines()):
        return False
    execution._run([str(binary), "auth", "status", "--provider", "chatgpt"], cwd=repo, env=env)
    for key, value in (("provider", "chatgpt"), ("providers.chatgpt.model", "synthetic-model")):
        execution._run([str(binary), "config", "set", key, value], cwd=repo, env=env)
    result = subprocess.run(  # nosec B603 - checksum-verified local binary
        [
            str(binary),
            "review",
            "--from",
            base,
            "--to",
            head,
            "--format",
            "json",
            "--audience",
            "agent",
        ],
        cwd=repo,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    store = directory / "native-auth-home" / ".opencodereview" / "auth" / "chatgpt"
    lock = store / "session.lock"
    if (
        result.returncode <= 0
        or "ocr auth login --provider chatgpt" not in result.stderr
        or not lock.is_file()
        or any((store / filename).exists() for filename in ("accounts.json", "host.json"))
    ):
        return False
    from ocr_toolkit.local_chatgpt import LocalChatGPTError, _directory, _native_file

    # The empty synthetic store lacks registration files. Check the directories
    # and lock using the installed consumer's metadata admission directly.
    home = Path(env["HOME"])
    try:
        for ancestor in (*reversed(home.parents), home):
            _directory(ancestor, owned=ancestor == home)
        _directory(home / ".opencodereview", owned=True)
        _directory(store.parent, owned=True)
        _directory(store, owned=True, private=True)
        _native_file(lock, limit=0, required=False)
        return lock.exists()
    except (OSError, LocalChatGPTError):
        return False


def consumer_handoffs(
    binary: Path,
    version: str,
    directory: Path,
    executable: core.Asset,
) -> list[str]:
    """Exercise the verified executable through toolkit gitlink and diagram routes."""

    with core.probe("native-handoffs", operation="native-core"):
        suite = _consumer_cases(
            binary,
            version,
            directory,
            executable,
            "native-core",
            "OCR_GITLINK_QUALIFY_BINARY",
            (
                "tests/test_gitlinks.py::test_installed_ocr_toolkit_local_gitlink_route[updated]",
                "tests/diagrams/test_native.py::test_qualified_native_diagram_handoff_preserves_review_and_checkout[flow]",
            ),
            expected=2,
        )
        assert suite is not None
        cases = suite.findall(
            "testcase[@name='test_installed_ocr_toolkit_local_gitlink_route[updated]']"
        )
        readings = (
            cases[0].findall("properties/property[@name='gitignore_preview_exclusions']")
            if len(cases) == 1
            else []
        )
        if len(readings) != 1 or readings[0].get("value") not in {
            "omitted",
            "present",
            "not-exercised",
        }:
            core._fail("native gitlink consumer did not record its Git ignore observation")
    capabilities = ["diagram_output", "gitlink_projection"]
    if readings[0].get("value") == "omitted":
        capabilities.append("gitignore_preview_exclusions")
    return capabilities


def analysis_plan_handoff(
    binary: Path, version: str, directory: Path, executable: core.Asset
) -> None:
    """Require paired wire controls, refusal attribution and a workspace invocation."""
    names = {
        f"test_native_plan_only_reaches_analysis[{protocol}]"
        for protocol in settings.ANALYSIS_PLAN_HANDOFF["protocols"]
    }
    names.add("test_plan_in_workspace_runner_preserves_primary_evidence")
    names.update(
        f"test_native_plain_range_proves_shared_assignment[{case}]"
        for case in ("direct-local-rejection", "direct-no-submission")
    )
    with core.probe("native-handoffs", operation="analysis_plan"):
        suite = _consumer_cases(
            binary,
            version,
            directory,
            executable,
            "analysis_plan",
            "OCR_GITLINK_QUALIFY_BINARY",
            tuple("tests/test_analysis_plan_wire.py::" + name for name in sorted(names)),
            expected=len(names),
        )
        if suite is None or {case.get("name") for case in suite.findall("testcase")} != names:
            core._fail("incomplete Analysis plan protocol, refusal and workspace controls")


def local_review_handoffs(
    binary: Path,
    version: str,
    directory: Path,
    executable: core.Asset,
    *,
    flags: set[str],
) -> tuple[dict[str, object], list[str]]:
    """Qualify the reuse handoffs independently through toolkit-owned native routes."""

    cases = {
        "local_review_continuation": (
            {"--resume"},
            "tests/test_local_continuation.py::test_native_local_continuation_reuses_three_and_requests_fourteen",
            2,
        ),
        "local_review_incremental": (
            {"--analysis", "--exclude"},
            "tests/test_local_incremental.py::test_native_incremental_reviews_two_files_reuses_fifteen_and_invalidates_rules",
            3,
        ),
    }
    observed: dict[str, object] = {}
    unsupported = []
    for capability, (required, test, expected) in cases.items():
        if not required <= flags:
            unsupported.append(capability)
            continue
        with core.probe("native-handoffs", operation=capability):
            suite = _consumer_cases(
                binary,
                version,
                directory,
                executable,
                capability,
                "OCR_FEDERATION_QUALIFY_BINARY",
                (test,),
                expected=expected,
                unsupported_reason=settings.UNSUPPORTED_LOCAL_HANDOFF + capability,
            )
        if suite is not None:
            observed[capability] = settings.LOCAL_REVIEW_HANDOFFS[capability]
        else:
            unsupported.append(capability)
    return observed, sorted(unsupported)


def local_review_receipt(
    binary: Path, release: dict[str, object], directory: Path
) -> dict[str, object]:
    """Generate supplementary handoff evidence for an already verified release asset."""

    with binary.open("rb") as reader:
        size = os.fstat(reader.fileno()).st_size
        if not 0 < size <= settings.MAX_ASSET_BYTES:
            core._fail("local-review executable size is outside the verified bounds")
        digest = hashlib.file_digest(reader, "sha256").hexdigest()
    assets, version = release.get("assets"), release.get("version")
    if not isinstance(assets, list) or not isinstance(version, str):
        core._fail("local-review evidence requires a validated release")
    matches = [
        asset
        for asset in assets
        if asset["name"] in settings.NATIVE_EXECUTABLE_ASSETS
        and (asset["size"], asset["sha256"]) == (size, digest)
    ]
    if len(matches) != 1:
        core._fail("local-review executable does not match a recorded release asset")
    identity = matches[0]
    executable = core.Asset(identity["name"], size, digest, "")
    executable.verify_file(binary)
    # Local recovery resolves "ocr" on PATH. Keep the upstream filename
    # only in the receipt, independently of the temporary installation.
    staged = directory / "ocr"
    shutil.copyfile(binary, staged)
    executable.verify_file(staged)
    staged.chmod(0o700)
    # Native capabilities remain opt-in until actual pytest consumers pass.
    from .probes import review_flags

    env = execution._isolated_probe_environment(directory / "local-review-help-home")
    env["OCR_TELEMETRY_ENABLED"] = "false"
    help_output = execution._run([str(staged), "review", "--help"], cwd=directory, env=env)
    observations, _unsupported = local_review_handoffs(
        staged, version, directory, executable, flags=review_flags(help_output)
    )
    if not observations:
        core._fail("local-review executable exposes no supported local review handoffs")
    return {
        "schema_version": 1,
        "version": version,
        "runs": [{"executable": identity, "native_handoffs": observations}],
    }


def _consumer_cases(
    binary: Path,
    version: str,
    directory: Path,
    executable: core.Asset,
    suite_name: str,
    binary_environment: str,
    cases: tuple[str, ...],
    *,
    expected: int,
    unsupported_reason: str | None = None,
) -> ElementTree.Element | None:
    """Verify official asset identity and count completed live consumer exchanges."""

    executable.verify_file(binary)
    env = execution._isolated_probe_environment(directory / f"{suite_name}-home")
    env.update(
        {binary_environment: str(binary)},
        OCR_QUALIFY_CANDIDATE=json.dumps(
            {"version": version, "sha256": executable.sha256, "size": executable.size}
        ),
        GIT_AUTHOR_NAME="Synthetic Reviewer",
        GIT_COMMITTER_NAME="Synthetic Reviewer",
        GIT_AUTHOR_EMAIL="reviewer@example.com",
        GIT_COMMITTER_EMAIL="reviewer@example.com",
    )
    junit = directory / f"{suite_name}.xml"
    execution._run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-o",
            "addopts=",
            "-o",
            "junit_family=xunit1",
            "--tb=short",
            "--junitxml",
            str(junit),
            *cases,
        ],
        cwd=settings.ROOT,
        env=env,
        timeout=180,
    )
    suite = ElementTree.parse(junit).getroot().find("testsuite")  # nosec B314
    if (
        suite is None
        or suite.get("tests") != str(expected)
        or any(suite.get(key) != "0" for key in ("errors", "failures"))
    ):
        core._fail(f"native consumer tests did not complete {suite_name}")
    skipped = suite.findall("testcase/skipped")
    if not skipped and suite.get("skipped") == "0":
        return suite
    if (
        unsupported_reason is not None
        and skipped
        and suite.get("skipped") == str(len(skipped))
        and all(
            result.get("type") == "pytest.xfail" and result.get("message") == unsupported_reason
            for result in skipped
        )
    ):
        return None
    core._fail(f"native consumer tests did not complete {suite_name}")
