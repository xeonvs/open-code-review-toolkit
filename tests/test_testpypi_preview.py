"""Regression tests for deterministic TestPyPI and PyPI publication."""

from __future__ import annotations

import importlib.util
import json
import re
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

SCRIPT = Path(__file__).parents[1] / "scripts" / "testpypi_preview.py"
PROJECT_ROOT = SCRIPT.parents[1]
WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "testpypi.yml"
RELEASE_WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "release.yml"
BUILD_WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "build.yml"
GITLAB_EXAMPLE = PROJECT_ROOT / "examples" / "gitlab" / "ocr-review.gitlab-ci.yml"
DEPENDENCY_REVIEW_WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "dependency-review.yml"
REGISTRY_VERIFY = PROJECT_ROOT / "scripts" / "verify_registry_artifacts.sh"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("testpypi_preview_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


preview = load_script()


def expected_hashes(version: str) -> dict[str, str]:
    return {
        filename: ("a" if kind == "wheel" else "b") * 64
        for filename, kind in preview.expected_filenames(version).items()
    }


def payload(hashes: dict[str, str]) -> dict[str, Any]:
    return {
        "files": [
            {
                "filename": filename,
                "hashes": {"sha256": digest},
                "url": f"https://test-files.pythonhosted.org/packages/synthetic/{filename}",
                "provenance": (
                    "https://test.pypi.org/integrity/open-code-review-toolkit/"
                    f"0.1.0a3/{filename}/provenance"
                ),
            }
            for filename, digest in hashes.items()
        ]
    }


@pytest.mark.parametrize("value", (None, [], True, 1, "metadata"))
def test_registry_json_root_is_a_closed_format_error(value) -> None:
    for parser in (preview.classify_index, preview.artifact_manifest):
        with pytest.raises(preview.PreviewError, match="JSON object"):
            parser(value, "0.1.0a3", expected_hashes("0.1.0a3"))
    with pytest.raises(preview.PreviewError, match="must be an object"):
        preview.pypi_release_json_manifest(value, "0.11.1", expected_hashes("0.11.1"))


@pytest.mark.parametrize("filename", ([], {}))
def test_unhashable_registry_filename_cannot_escape_manifest_validation(filename) -> None:
    hashes = expected_hashes("0.1.0a3")
    document = payload(hashes)
    document["files"][0]["filename"] = filename
    with pytest.raises(preview.PreviewError, match="incomplete"):
        preview.artifact_manifest(document, "0.1.0a3", hashes)


def test_run_number_maps_directly_to_development_version() -> None:
    assert preview.development_version(1, "0.2.0") == "0.2.0.dev1"
    assert preview.development_version(41, "0.2.0") == "0.2.0.dev41"
    with pytest.raises(preview.PreviewError):
        preview.development_version(0, "0.2.0")
    with pytest.raises(preview.PreviewError):
        preview.development_version(1, "0.2.0rc1")
    with pytest.raises(preview.PreviewError):
        preview.expected_filenames("0.1.0a3+local")
    assert set(preview.expected_filenames("1.2.3")) == {
        "open_code_review_toolkit-1.2.3-py3-none-any.whl",
        "open_code_review_toolkit-1.2.3.tar.gz",
    }


def test_missing_release_requires_publish() -> None:
    hashes = expected_hashes("0.1.0a3")
    assert preview.classify_index({"files": []}, "0.1.0a3", hashes) == "publish"


def test_pypi_version_json_recovery_requires_exact_reviewed_release() -> None:
    version = "0.11.1"
    hashes = expected_hashes(version)
    urls = [
        {
            "filename": filename,
            "packagetype": "bdist_wheel" if kind == "wheel" else "sdist",
            "digests": {"sha256": hashes[filename]},
            "url": f"https://files.pythonhosted.org/packages/synthetic/{filename}",
            "yanked": False,
        }
        for filename, kind in preview.expected_filenames(version).items()
    ]
    release = {"info": {"name": preview.PACKAGE, "version": version}, "urls": urls}
    manifest = preview.pypi_release_json_manifest(release, version, hashes)
    assert {item["filename"] for item in manifest} == set(hashes)
    assert all(item["provenance"].startswith("https://pypi.org/integrity/") for item in manifest)

    for mutation in (
        lambda data: data["urls"].pop(),
        lambda data: data["urls"][0].update(yanked=True),
        lambda data: data["urls"][0]["digests"].update(sha256="c" * 64),
        lambda data: data["urls"][0].update(url="https://example.org/file.whl"),
        lambda data: data["urls"][0].update(packagetype="sdist"),
        lambda data: data["urls"].append(dict(data["urls"][0])),
        lambda data: data["info"].update(version="0.11.0"),
    ):
        import copy

        changed = copy.deepcopy(release)
        mutation(changed)
        with pytest.raises(preview.PreviewError):
            preview.pypi_release_json_manifest(changed, version, hashes)
    with pytest.raises(preview.PreviewError):
        preview.pypi_release_json_manifest(release, "0.11.2", hashes)


def test_matching_release_is_idempotent() -> None:
    hashes = expected_hashes("0.1.0a3")
    assert preview.classify_index(payload(hashes), "0.1.0a3", hashes) == "already-published"


def test_neighbouring_alpha_is_not_mistaken_for_requested_version() -> None:
    hashes = expected_hashes("0.1.0a3")
    neighbouring = payload(expected_hashes("0.1.0a30"))
    assert preview.classify_index(neighbouring, "0.1.0a3", hashes) == "publish"


def test_stable_release_ignores_existing_development_versions() -> None:
    hashes = expected_hashes("0.2.0")
    development = payload(expected_hashes("0.2.0.dev7"))

    assert preview.classify_index(development, "0.2.0", hashes) == "publish"


@pytest.mark.parametrize(
    "published,local",
    [
        ("partial", "exact"),
        ("mismatch", "exact"),
        ("exact", "partial"),
    ],
)
def test_conflicting_release_fails_closed(published: str, local: str) -> None:
    hashes = expected_hashes("0.1.0a3")
    published_hashes = dict(hashes)
    local_hashes = dict(hashes)
    if published == "partial":
        published_hashes.pop(next(iter(published_hashes)))
    elif published == "mismatch":
        published_hashes[next(iter(published_hashes))] = "different"
    if local == "partial":
        local_hashes.pop(next(iter(local_hashes)))

    with pytest.raises(preview.PreviewError):
        preview.classify_index(payload(published_hashes), "0.1.0a3", local_hashes)


def test_artifact_manifest_accepts_only_complete_trusted_release() -> None:
    hashes = expected_hashes("0.1.0a3")
    manifest = preview.artifact_manifest(payload(hashes), "0.1.0a3")
    assert {item["filename"] for item in manifest} == set(hashes)

    untrusted = payload(hashes)
    untrusted["files"][0]["url"] = "https://other.example/package.whl"
    with pytest.raises(preview.PreviewError):
        preview.artifact_manifest(untrusted, "0.1.0a3")

    injected = payload(hashes)
    injected["files"][0]["url"] += "%0A--output%20/tmp/other"
    with pytest.raises(preview.PreviewError):
        preview.artifact_manifest(injected, "0.1.0a3")

    production = payload(hashes)
    for item in production["files"]:
        item["url"] = item["url"].replace("test-files.pythonhosted.org", "files.pythonhosted.org")
        item["provenance"] = item["provenance"].replace("test.pypi.org", "pypi.org")
    assert (
        len(preview.artifact_manifest(production, "0.1.0a3", hashes, preview.PYPI_ARTIFACT_HOST))
        == 2
    )
    wrong_hashes = dict(hashes)
    wrong_hashes[next(iter(wrong_hashes))] = "f" * 64
    with pytest.raises(preview.PreviewError):
        preview.artifact_manifest(production, "0.1.0a3", wrong_hashes, preview.PYPI_ARTIFACT_HOST)

    forged_provenance = payload(hashes)
    forged_provenance["files"][0]["provenance"] = (
        "https://test.pypi.org/integrity/open-code-review-toolkit/0.1.0a30/"
        "open_code_review_toolkit-0.1.0a3-py3-none-any.whl/provenance"
    )
    with pytest.raises(preview.PreviewError, match="provenance URL"):
        preview.artifact_manifest(forged_provenance, "0.1.0a3")

    malformed_provenance = payload(hashes)
    malformed_provenance["files"][0]["provenance"] = (
        "https://test.pypi.org:invalid/integrity/open-code-review-toolkit/"
        "0.1.0a3/open_code_review_toolkit-0.1.0a3-py3-none-any.whl/provenance"
    )
    with pytest.raises(preview.PreviewError, match="invalid registry URL"):
        preview.artifact_manifest(malformed_provenance, "0.1.0a3")

    malformed_host = payload(hashes)
    malformed_host["files"][0]["provenance"] = "https://[invalid/provenance"
    with pytest.raises(preview.PreviewError, match="invalid registry URL"):
        preview.artifact_manifest(malformed_host, "0.1.0a3")


def test_workflow_automates_one_idempotent_development_build_per_main_run() -> None:
    """Keep the main-push workflow focused on its public artifact boundary."""

    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "workflow_dispatch:" not in workflow
    assert "  push:\n    branches: [main]" in workflow
    assert "${GITHUB_RUN_NUMBER}" in workflow
    assert "development-version" in workflow
    assert workflow.count("testpypi-development-distributions") == 3
    assert "runtime-requirements.txt" in workflow
    assert "overwrite: true" in workflow
    assert "needs.build.outputs.publish == 'true'" in workflow
    assert "needs.publish.result == 'skipped'" in workflow
    assert "quality.sh check" not in workflow
    assert "pip-audit" not in workflow
    assert "uv export --frozen --no-default-groups --no-emit-project" in workflow
    assert workflow.count("--require-hashes --only-binary=:all:") == 2
    assert workflow.count("scripts/install_local_artifact.py") == 2
    assert "pip install --no-deps dist/*.whl" not in workflow


def test_workflow_bounds_and_verifies_every_testpypi_download() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    bounded_curl = "--retry 3 --retry-delay 2 --retry-connrefused"

    assert workflow.count(bounded_curl) == 1
    assert workflow.count("--connect-timeout 10 --max-time 120") == 1
    assert workflow.count("--proto '=https' --proto-redir '=https'") == 1
    assert "verify_registry_artifacts.sh testpypi" in workflow
    assert "artifact-hashes.json testpypi.yml" in workflow
    assert "testpypi.yml runtime-requirements.txt" in workflow
    assert "python -m build --no-isolation" in workflow


def test_gitlab_example_uses_pinned_bounded_stable_wheel_install() -> None:
    example = GITLAB_EXAMPLE.read_text(encoding="utf-8")
    stable_version = (PROJECT_ROOT / ".release-version").read_text(encoding="utf-8").strip()

    assert f'OCR_TOOLKIT_VERSION: "{stable_version}"' in example
    assert "releases/download/v${OCR_TOOLKIT_VERSION}/SHA256SUMS" in example
    assert (
        'OCR_TOOLKIT_WHEEL="open_code_review_toolkit-${OCR_TOOLKIT_VERSION}-py3-none-any.whl"'
        in example
    )
    assert "--require-hashes --no-deps --only-binary=:all:" in example
    assert "--retries 3 --timeout 10" in example
    assert "--retry 3 --retry-delay 2 --retry-connrefused" in example
    binary_download, metadata_downloads = example.split("--output /usr/local/bin/ocr", 1)
    assert "--connect-timeout 10 --max-time 900 --retry-max-time 900" in binary_download
    assert "--speed-limit 1024 --speed-time 60" in binary_download
    assert "--no-progress-meter" in binary_download
    assert metadata_downloads.count("--connect-timeout 10 --max-time 120") == 2
    assert "--proto '=https' --proto-redir '=https'" in example
    assert "sha256sum --check --strict" in example
    assert 'pip install --no-deps "/tmp/${OCR_TOOLKIT_WHEEL}"' in example


def test_production_release_verifies_reviewed_registry_artifacts() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    verifier = REGISTRY_VERIFY.read_text(encoding="utf-8")

    assert "artifact-hashes.json" in workflow
    assert "SHA256SUMS" in workflow
    assert "SETUPTOOLS_SCM_PRETEND_VERSION" in workflow
    assert "SOURCE_DATE_EPOCH" in workflow
    assert "attestations: true" in workflow
    assert workflow.count("verify_registry_artifacts.sh") == 3
    assert workflow.count("artifact-hashes.json release.yml") == 3
    assert workflow.count("release.yml runtime-requirements.txt") == 3
    assert workflow.count("python: ${{ fromJSON(needs.build.outputs.python-minors) }}") == 2
    assert "python scripts/github_release_api.py ensure" in workflow
    assert "python scripts/github_release_api.py upload" in workflow
    assert "python scripts/github_release_api.py publish" in workflow
    assert "release_id=$(jq -r .id" in workflow
    assert "release_is_draft=$(jq -r .draft" in workflow
    assert "invalid GitHub Release numeric identity" in workflow
    jobs = yaml.safe_load(workflow)["jobs"]
    assert all(0 < job["timeout-minutes"] <= 30 for job in jobs.values())
    assert workflow.count("--max-filesize 10485760") >= 1
    assert "--retry 3 --retry-delay 2 --retry-connrefused" in verifier
    assert "--connect-timeout 10 --max-time 120" in verifier
    assert verifier.count("--max-filesize 10485760") == 2
    assert "--max-filesize 1048576" in verifier
    assert "--proto '=https' --proto-redir '=https'" in verifier
    assert "sha256sum --check --strict" in verifier
    assert verifier.count("--require-hashes --only-binary=:all:") == 2
    assert "verify_registry_provenance.py" in verifier
    assert '--workflow "${workflow}"' in verifier
    assert "application/vnd.pypi.integrity.v1+json" in verifier
    assert '"${destination}"/*.whl' in verifier
    assert "destination=/tmp/${registry}-artifacts-${version}" in verifier
    assert "wheel_environment=/tmp/${registry}-wheel-${version}" in verifier
    assert "sdist_environment=/tmp/${registry}-sdist-${version}" in verifier
    assert "shutil.rmtree(path, ignore_errors=True)" in verifier
    assert 'path.parent != Path("/tmp")' in verifier
    assert "rm -rf" not in verifier
    assert "scripts/install_local_artifact.py" in verifier
    assert "--require-hashes" in (PROJECT_ROOT / "scripts/install_local_artifact.py").read_text(
        encoding="utf-8"
    )
    assert "pip install --no-deps --index-url" not in verifier
    assert '"open-code-review-toolkit==${VERSION}"' not in workflow
    assert "./scripts/quality.sh check" not in workflow
    assert "uv run --no-sync pip-audit --skip-editable" in workflow


def test_distribution_build_is_a_bounded_pull_request_gate() -> None:
    """Build and smoke-test packages once on every protected pull request."""

    workflow = BUILD_WORKFLOW.read_text(encoding="utf-8")
    pull_request_block = workflow.split("  pull_request:", 1)[1].split("\n\npermissions:", 1)[0]

    assert "pull_request:" in workflow
    assert "branches: [main, dev]" in pull_request_block
    assert "  push:" not in workflow
    assert "paths:" not in pull_request_block
    assert "timeout-minutes: 15" in workflow
    assert "python -m build --no-isolation" in workflow
    assert "uv export --frozen --no-default-groups --no-emit-project" in workflow
    assert workflow.count("--require-hashes --only-binary=:all:") == 2
    assert workflow.count("scripts/install_local_artifact.py") == 2
    assert "pip install --no-deps dist/*.whl" not in workflow


def test_ci_matrix_covers_supported_python_minors_and_os_boundaries() -> None:
    """Keep all Linux identities and both advisory macOS endpoints in full runs."""

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    jobs = yaml.safe_load(workflow)["jobs"]
    job = jobs["test-matrix"]
    matrix = job["strategy"]["matrix"]

    assert "  push:" not in workflow
    assert job["continue-on-error"] == "${{ matrix.os == 'macos-latest' }}"
    dispatch = yaml.safe_load(workflow)[True]["workflow_dispatch"]
    assert dispatch["inputs"]["include_macos"]["default"] is False
    assert "github.event_name == 'workflow_dispatch' && !inputs.include_macos" in matrix["os"]
    assert jobs["test-python312"]["name"].endswith("|| 'test-ubuntu-latest-py3.12' }}")
    assert job["name"].endswith("|| format('test-{0}-py{1}', matrix.os, matrix.python) }}")
    assert job["needs"] == "classify"
    floor = jobs["test-python312"]["steps"]
    floor_test = next(s["run"] for s in floor if s.get("name") == "Test")
    compatibility = next(s["run"] for s in job["steps"] if s.get("name") == "Test")
    assert compatibility.splitlines() == [
        "uv run --no-sync python -m compileall -q -f src/ocr_toolkit",
        "uv run --no-sync pytest -q @tests/ci-python.txt",
    ]
    assert floor_test.split() == [
        *compatibility.split(),
        "tests/test_installed_policy_e2e.py",
        "@tests/ci-release.txt",
    ]
    release = next(s for s in floor if s.get("name") == "Verify release preparation")
    assert release["run"].strip() == "uv run --no-sync pytest -q @tests/ci-release.txt"
    assert "scripts/quality.sh hosted-coverage" in workflow
    assert (PROJECT_ROOT / "scripts/quality.sh").read_text().count(
        "--ignore=tests/test_installed_policy_e2e.py"
    ) == 1
    assert 'UV_PYTHON: "3.12"' in workflow
    assert "UV_PYTHON: ${{ matrix.python }}" in workflow
    assert "uv sync --locked --python 3.12" in workflow
    assert 'uv sync --locked --python "${{ matrix.python }}"' in workflow
    assert (
        "github.event_name == 'pull_request' && needs.classify.result == 'success' && "
        "needs.classify.outputs.skip_macos == 'true')) &&"
    ) in matrix["os"]
    selected, fallback = (json.loads(value) for value in re.findall(r"'(\[[^']*\])'", matrix["os"]))
    excluded = {(row["os"], row["python"]) for row in matrix["exclude"]}
    required = {("ubuntu-latest", version) for version in ("3.13", "3.14", "3.15")}
    advisory = {("macos-latest", version) for version in ("3.12", "3.14")}
    assert set(product(selected, matrix["python"])) - excluded == required
    assert set(product(fallback, matrix["python"])) - excluded == required | advisory


def test_required_dependency_review_runs_for_every_pull_request() -> None:
    workflow = DEPENDENCY_REVIEW_WORKFLOW.read_text(encoding="utf-8")
    pull_request_block = workflow.split("  pull_request:", 1)[1].split("\n\npermissions:", 1)[0]

    assert "paths:" not in pull_request_block
    assert "paths-ignore:" not in pull_request_block


def test_dev_retest_uses_fixed_protected_source_and_read_only_build() -> None:
    workflow = yaml.safe_load(BUILD_WORKFLOW.read_text(encoding="utf-8"))
    assert workflow["permissions"] == {"contents": "read"}
    build = workflow["jobs"]["build"]
    assert "permissions" not in build and "environment" not in build
    resolve, checkout, *_ = build["steps"]
    assert resolve["if"] == "github.event_name == 'workflow_dispatch' && inputs.dev_retest"
    assert 'test "$GITHUB_REF" = refs/heads/main' in resolve["run"]
    assert 'test "$GITHUB_REF_PROTECTED" = true' in resolve["run"]
    assert '/branches/dev"' in resolve["run"] and "select(.protected == true)" in resolve["run"]
    assert checkout["with"]["ref"] == "${{ steps.preview.outputs.sha || github.sha }}"
    assert checkout["with"]["persist-credentials"] is False
    bind = next(step for step in build["steps"] if "Bind preview version" in step.get("name", ""))
    assert 'test "$(git rev-parse HEAD)" = "$DEV_SHA"' in bind["run"]
    bundle = next(step for step in build["steps"] if "Package the GitLab" in step.get("name", ""))
    assert bundle["if"] == bind["if"] == "steps.preview.outputs.sha != ''"
    upload_name = build["steps"][-1]["with"]["name"]
    assert "steps.preview.outputs.sha, github.run_attempt" in upload_name
    assert upload_name.endswith("|| 'distributions' }}")
