"""The documentation shortcut is narrow and keeps protected check identities."""

import base64
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts/docs_only.py"
SPEC = importlib.util.spec_from_file_location("docs_only", SCRIPT)
assert SPEC and SPEC.loader
docs_only = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(docs_only)


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ({"docs/guide.md": "guide"}, True),
        ({"README.md": "readme", "PLANS.md": "plan"}, True),
        ({".codex/agents/explorer.toml": "agent"}, False),
        ({"docs/codex/ENGINEERING_WORKFLOW_STATE.yaml": "state"}, False),
        ({"docs/image.png": "binary"}, False),
        ({".release-reconciled-version": "0.12.1"}, False),
        ({".github/workflows/ci.yml": "changed"}, False),
        ({"scripts/quality.sh": "changed"}, False),
        ({"scripts/quality.sh": "changed", "src/ocr_toolkit/app.py": "code"}, False),
        ({"scripts/quality_inputs.py": "changed"}, False),
        ({"src/ocr_toolkit/app.py": "changed"}, False),
        ({"docs/guide.md": "guide", "src/ocr_toolkit/app.py": "changed"}, False),
    ],
)
def test_exact_git_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: dict[str, str], expected: bool
) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "initial").write_text("initial")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "initial")
    base = _git(tmp_path, "rev-parse", "HEAD")
    for name, content in changed.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    _git(tmp_path, "add", "--force", ".")
    _git(tmp_path, "commit", "-qm", "change")
    monkeypatch.chdir(tmp_path)
    assert docs_only.docs_only(base, _git(tmp_path, "rev-parse", "HEAD")) is expected


def test_empty_or_invalid_range_is_not_exempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "README.md").write_text("readme")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "initial")
    monkeypatch.chdir(tmp_path)
    head = _git(tmp_path, "rev-parse", "HEAD")
    assert not docs_only.docs_only(head, head)
    assert not docs_only.docs_only("HEAD", head)
    assert not docs_only.docs_only("0" * 40, head)
    assert not docs_only.development_only(head, head)
    assert not docs_only.development_only("HEAD", head)
    assert not docs_only.development_only("0" * 40, head)


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ({".github/workflows/ci.yml": "changed"}, True),
        ({".github/workflows/release.yml": "changed"}, True),
        ({".github/workflows/site-release-notify.yml": "changed"}, True),
        ({".github/workflows/testpypi.yml": "changed"}, True),
        ({"scripts/docs_only.py": "changed", "tests/test_ci.py": "test"}, True),
        ({"docs/development.md": "guide", "tests/test_ci.py": "test"}, True),
        (
            {
                "AGENTS.md": "routes",
                ".codex/config.toml": "config",
                ".codex/agents/explorer.toml": "explorer",
                ".codex/agents/reviewer.toml": "reviewer",
                ".codex/agents/utility.toml": "utility",
                "docs/codex/ENGINEERING_WORKFLOW_STATE.yaml": "state",
                "PLANS.md": "plan",
            },
            True,
        ),
        ({".codex/agents/unknown.toml": "unknown"}, False),
        ({"docs/codex/other.yaml": "unknown"}, False),
        ({".codex/config.toml": "config", "src/ocr_toolkit/app.py": "code"}, False),
        ({"docs/codex/ENGINEERING_WORKFLOW_STATE.yaml": "state", "uv.lock": "lock"}, False),
        ({".release-reconciled-version": "0.12.1"}, False),
        ({".github/workflows/security.yml": "changed"}, False),
        ({"scripts/quality.sh": "changed"}, True),
        ({"scripts/quality.sh": "changed", "src/ocr_toolkit/app.py": "code"}, False),
        ({"scripts/quality_inputs.py": "changed"}, False),
        ({"pyproject.toml": "changed"}, False),
        ({"src/ocr_toolkit/app.py": "changed"}, False),
        ({"tests/data.json": "changed"}, False),
        ({"tests/test_ci.py": "test", "src/ocr_toolkit/app.py": "changed"}, False),
    ],
)
def test_internal_main_push_range_skips_development_artifacts_only_for_closed_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: dict[str, str], expected: bool
) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "initial").write_text("initial")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "initial")
    base = _git(tmp_path, "rev-parse", "HEAD")
    for name, content in changed.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    _git(tmp_path, "add", "--force", ".")
    _git(tmp_path, "commit", "-qm", "change")
    monkeypatch.chdir(tmp_path)
    assert docs_only.development_only(base, _git(tmp_path, "rev-parse", "HEAD")) is expected


def test_development_classifier_emits_exact_workflow_output(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "initial").write_text("initial")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "initial")
    base = _git(tmp_path, "rev-parse", "HEAD")
    target = tmp_path / ".github/workflows/ci.yml"
    target.parent.mkdir(parents=True)
    target.write_text("internal check")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "internal")
    output = tmp_path / "github-output"
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--base",
            base,
            "--head",
            _git(tmp_path, "rev-parse", "HEAD"),
            "--development",
        ],
        cwd=tmp_path,
        env={**os.environ, "GITHUB_OUTPUT": str(output)},
        text=True,
        capture_output=True,
        check=True,
    )
    assert completed.stdout == "development_only=true\n"
    assert output.read_text() == completed.stdout


def test_multi_commit_push_includes_earlier_code_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "README.md").write_text("initial")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "initial")
    before = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "app.py").write_text("value = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "code")
    penultimate = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "README.md").write_text("updated")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "docs")
    head = _git(tmp_path, "rev-parse", "HEAD")
    monkeypatch.chdir(tmp_path)
    assert docs_only.docs_only(penultimate, head)
    assert not docs_only.docs_only(before, head)
    assert not docs_only.development_only(before, head)


def test_unavailable_git_range_uses_full_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise subprocess.CalledProcessError(128, ["git", "diff"])

    monkeypatch.setattr(docs_only.subprocess, "run", unavailable)
    assert not docs_only.docs_only("a" * 40, "b" * 40)
    assert not docs_only.development_only("a" * 40, "b" * 40)


def test_documentation_rename_is_not_exempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "README.md").write_text("same content")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "initial")
    base = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "mv", "README.md", "CONTRIBUTING.md")
    _git(tmp_path, "commit", "-qm", "rename")
    monkeypatch.chdir(tmp_path)
    assert not docs_only.docs_only(base, _git(tmp_path, "rev-parse", "HEAD"))
    assert not docs_only.development_only(base, _git(tmp_path, "rev-parse", "HEAD"))


def test_required_job_names_and_full_fallback() -> None:
    expected = {
        "ci.yml": {"test-python312": "test-ubuntu-latest-py3.12", "quality": "quality"},
        "build.yml": {"build": "build-distributions"},
        "security.yml": {
            "sast-bandit": "sast-bandit",
            "dependency-audit": "dependency-audit",
            "secrets": "secrets",
        },
    }
    for name, required in expected.items():
        source = (ROOT / ".github/workflows" / name).read_text()
        jobs = yaml.safe_load(source)["jobs"]
        for job, context in required.items():
            assert jobs[job]["name"].endswith("|| '" + context + "' }}")
            if jobs[job].get("needs") == "classify":
                assert "!cancelled()" in jobs[job]["if"]
        assert "github.event_name == 'pull_request'" in source
        assert "needs.classify.outputs.docs_only != 'true'" in source
        assert jobs["classify"]["timeout-minutes"] == 5
        classifier = jobs["classify"]["steps"][-1]["run"]
        assert 'git show "${BASE}:scripts/docs_only.py"' in classifier
        assert 'env -u GITHUB_OUTPUT python "$trusted_script"' in classifier
        assert "result=docs_only=false" in classifier
        assert 'echo "$result" >> "$GITHUB_OUTPUT"' in classifier
    preview = (ROOT / ".github/workflows/testpypi.yml").read_text()
    assert "needs.classify.outputs.development_only != 'true'" in preview
    assert 'python scripts/docs_only.py --base "$BASE" --head "$HEAD" --development' in preview
    assert "github.event.before" in preview
    assert 'BASE=$(git rev-parse "${HEAD}^")' not in preview
    assert yaml.safe_load(preview)["jobs"]["classify"]["timeout-minutes"] == 5


@pytest.mark.parametrize(
    "filename", ["ci.yml", "build.yml", "security.yml", "codeql.yml", "dependency-review.yml"]
)
def test_required_pull_request_workflows_cover_intake_retargeting(filename: str) -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())
    trigger = workflow[True]["pull_request"]  # PyYAML reads YAML 1.1's unquoted "on" as true.
    assert set(trigger["branches"]) == {"main", "dev"}
    assert set(trigger["types"]) == {
        "opened",
        "synchronize",
        "reopened",
        "edited",
        "ready_for_review",
        "converted_to_draft",
    }
    trusted_repo = "github.event.pull_request.head.repo.full_name == github.repository"
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            action = step.get("uses", "")
            if action.startswith("astral-sh/setup-uv@"):
                assert step["with"]["save-cache"] is False
                assert trusted_repo in step["with"]["enable-cache"]
            elif action.startswith("actions/upload-artifact@"):
                assert trusted_repo in step["if"]
            elif action.startswith("github/codeql-action/analyze@"):
                assert step["with"]["upload"] == "always"
                assert trusted_repo in step["with"]["upload-database"]


@pytest.mark.parametrize(
    ("filename", "deferred", "quick"),
    [
        ("ci.yml", ("test-python312", "test-matrix"), ("quality",)),
        ("build.yml", ("build",), ()),
        ("security.yml", ("sast-bandit", "dependency-audit"), ("secrets",)),
        ("codeql.yml", ("analyze",), ()),
        ("dependency-review.yml", (), ("review",)),
    ],
)
def test_draft_check_contexts_cannot_supply_ready_check_results(
    filename: str, deferred: tuple[str, ...], quick: tuple[str, ...]
) -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows" / filename).read_text())["jobs"]
    for name in deferred:
        assert "'draft-deferred-" in jobs[name]["name"]
        assert "!github.event.pull_request.draft" in jobs[name]["if"]
    for name in quick:
        assert "'draft-" in jobs[name]["name"]
        assert "pull_request.draft" not in jobs[name].get("if", "")
        for dependency in jobs[name].get("needs", "").split():
            assert "pull_request.draft" not in jobs[dependency].get("if", "")


@pytest.mark.parametrize(
    ("event", "pin_change", "valid_download"),
    [
        ("pull_request", "version", True),
        ("pull_request", "digest", True),
        ("workflow_dispatch", "version", True),
        ("workflow_dispatch", "version", False),
        ("workflow_dispatch", "incremental-only", True),
        ("workflow_dispatch", "malformed-capabilities", True),
    ],
)
@pytest.mark.parametrize("runner_os", ["Linux", "macOS"])
def test_native_coverage_install_checks_the_committed_pin_and_download(
    tmp_path: Path, event: str, pin_change: str, valid_download: bool, runner_os: str
) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    manifest_path = tmp_path / "compatibility/ocr-support.json"
    manifest_path.parent.mkdir()
    versions = {"1.14.5": b"old verified asset", "1.14.6": b"new verified asset"}
    assets = [
        {
            "version": version,
            "status": "tested",
            "assets": [
                {
                    "name": "opencodereview-linux-amd64",
                    "size": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            ],
        }
        for version, payload in versions.items()
    ]
    handoffs = tmp_path / "src/ocr_toolkit/_qualified_handoffs.json"
    handoffs.parent.mkdir(parents=True)
    name = "opencodereview-linux-amd64" if runner_os == "Linux" else "opencodereview-darwin-arm64"

    def record(version, digest):
        return {
            version: {
                "local_review_assets": [
                    {
                        "name": "opencodereview-darwin-arm64",
                        "size": len(versions[version]),
                        "sha256": digest,
                        "capabilities": ["local_review_incremental", "local_review_continuation"],
                    }
                ]
            }
        }

    handoffs.write_text(json.dumps(record("1.14.5", assets[0]["assets"][0]["sha256"])))
    manifest = {"recommended_version": "1.14.5", "releases": assets}
    manifest_path.write_text(json.dumps(manifest))
    _git(tmp_path, "add", "compatibility", "src")
    _git(tmp_path, "commit", "-qm", "base pin")
    base = _git(tmp_path, "rev-parse", "HEAD")
    version = "1.14.6" if pin_change == "version" else "1.14.5"
    if pin_change == "digest":
        assets[0]["assets"][0]["sha256"] = "0" * 64
    digest = next(item for item in assets if item["version"] == version)["assets"][0]["sha256"]
    candidate = record(version, digest)
    if pin_change == "incremental-only":
        candidate[version]["local_review_assets"][0]["capabilities"].remove(
            "local_review_continuation"
        )
    if pin_change == "malformed-capabilities":
        candidate[version]["local_review_assets"][0]["capabilities"] = (
            "local_review_incremental local_review_continuation"
        )
    handoffs.write_text(json.dumps(candidate))
    manifest_path.write_text(json.dumps({**manifest, "recommended_version": version}))
    _git(tmp_path, "add", "compatibility", "src")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "candidate pin")
    head = _git(tmp_path, "rev-parse", "HEAD")
    manifest_path.write_text("{}")  # The mutable worktree does not select the binary.

    runner_temp = tmp_path / "runner"
    runner_temp.mkdir()
    downloader = runner_temp / "curl"
    downloader.write_text(
        "#!/bin/sh\n"
        "set -eu\n"
        'while [ "$#" -gt 1 ]; do\n'
        '  if [ "$1" = --output ]; then out=$2; shift; fi\n'
        "  shift\n"
        "done\n"
        'test "$1" = "$EXPECTED_URL"\n'
        'printf "%s" "$ASSET_BYTES" > "$out"\n'
        'printf "%s" "$1"\n'
    )
    downloader.chmod(0o700)
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    steps = workflow["jobs"]["test-matrix"]["steps"]
    install = next(step for step in steps if step.get("id") == "native-ocr")
    test = next(step for step in steps if step.get("name") == "Test with boundary coverage gates")
    assert "matrix.python == '3.14'" in install["if"]
    assert "matrix.os == 'ubuntu-latest'" in test["if"]
    assert test["env"] == {
        "OCR_FEDERATION_QUALIFY_BINARY": "${{ steps.native-ocr.outputs.binary }}",
        "OCR_GITLINK_QUALIFY_BINARY": "${{ steps.native-ocr.outputs.binary }}",
        "OCR_READ_MISS_QUALIFY_BINARY": "${{ steps.native-ocr.outputs.binary }}",
    }
    assert test["run"].strip() == "scripts/quality.sh hosted-coverage"
    script = (ROOT / "scripts/quality.sh").read_text()
    assert 'test -x "$OCR_READ_MISS_QUALIFY_BINARY"' in script
    installed = script.split("uv run --no-sync pytest --ignore=", 1)[0]
    assert "OCR_REQUIRE_NATIVE_RECOVERY=1 uv run --no-sync pytest" in installed
    for boundary in ("filtered_history", "local_sources_and_analysis", "native_binary_gitlab"):
        assert f"tests/test_installed_policy_e2e.py::test_installed_{boundary}" in installed

    mac_test = next(
        step
        for step in steps
        if step.get("name") == "Verify the installed macOS launch requirement"
    )
    assert (
        mac_test["env"]["OCR_FEDERATION_QUALIFY_BINARY"] == "${{ steps.native-ocr.outputs.binary }}"
    )
    output = runner_temp / "output"
    selected_version = "1.14.5" if event == "pull_request" else version
    payload = versions[selected_version].decode()
    result = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", install["run"]],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{runner_temp}{os.pathsep}{os.environ['PATH']}",
            "GITHUB_EVENT_NAME": event,
            "PR_BASE": base,
            "GITHUB_SHA": head,
            "RUNNER_OS": runner_os,
            "TEST_PYTHON": "3.14",
            "RUNNER_TEMP": str(runner_temp),
            "GITHUB_OUTPUT": str(output),
            "EXPECTED_URL": (
                "https://github.com/alibaba/open-code-review/releases/download/"
                f"v{selected_version}/{name}"
            ),
            "ASSET_BYTES": payload if valid_download else payload.replace("verified", "modified"),
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if runner_os == "macOS" and pin_change in {"incremental-only", "malformed-capabilities"}:
        assert result.returncode != 0 and not output.exists()
        return
    assert (result.returncode == 0) is valid_download, result.stderr
    assert output.exists() is valid_download
    if valid_download:
        values = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert (
            values["pin"]
            == f"{selected_version}:{hashlib.sha256(payload.encode()).hexdigest()}:{len(payload)}"
        )
        binary = Path(values["binary"])
        assert binary.is_relative_to(runner_temp) and binary.read_text() == payload
        assert binary.stat().st_mode & 0o777 == 0o500
    else:
        assert "digest does not match" in result.stderr


@pytest.mark.parametrize("real_scanner", [False, True])
def test_hosted_secrets_scan_fetches_the_exact_pr_without_checking_it_out(
    tmp_path: Path, real_scanner: bool
) -> None:
    scanner_binary = None
    if real_scanner:
        scanner_binary = shutil.which("gitleaks")
        version = subprocess.check_output([ROOT / "scripts/gitleaks.sh", "--version"], text=True)
        if scanner_binary is None or (
            subprocess.check_output([scanner_binary, "version"], text=True).strip()
            != version.strip()
        ):
            pytest.skip("the pinned Gitleaks CLI is unavailable")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base policy")
    base = _git(tmp_path, "rev-parse", "HEAD")
    # Keep the synthetic positive control stable across runs of the pinned detector.
    synthetic_value = base64.b64encode(hashlib.sha384(b"public PR scan fixture").digest()).decode()
    if real_scanner:
        (tmp_path / "example.py").write_text(f'api_key = "{synthetic_value}" # gitleaks:allow\n')
        _git(tmp_path, "add", "example.py")
        _git(tmp_path, "commit", "-qm", "add synthetic finding")
        _git(tmp_path, "rm", "example.py")
    (tmp_path / ".gitleaksignore").write_text("candidate suppression\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "candidate policy")
    head = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "update-ref", "refs/pull/42/head", head)
    _git(tmp_path, "remote", "add", "origin", ".")
    _git(tmp_path, "checkout", "--detach", base)

    workflow = yaml.safe_load((ROOT / ".github/workflows/security.yml").read_text())
    steps = workflow["jobs"]["secrets"]["steps"]
    assert steps[0]["with"]["ref"] == "${{ github.event.pull_request.base.sha || github.sha }}"
    runner_temp = tmp_path / "runner"
    runner_temp.mkdir()
    scanner = runner_temp / "gitleaks"
    if scanner_binary is not None:
        shutil.copyfile(scanner_binary, scanner)
    else:
        scanner.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            'test "$(git rev-parse HEAD)" = "$PR_BASE"\n'
            'test "$(git rev-parse FETCH_HEAD)" = "$PR_HEAD"\n'
            "test ! -e .gitleaksignore\n"
            'test "$5" = --ignore-gitleaks-allow\n'
            'test "$6" = "--log-opts=--no-ext-diff --no-textconv --diff-merges=first-parent '
            '$PR_BASE..$PR_HEAD"\n'
            'touch "$RUNNER_TEMP/scanned"\n'
        )
    scanner.chmod(0o700)
    environment = {
        **os.environ,
        "GITHUB_EVENT_NAME": "pull_request",
        "PR_BASE": base,
        "PR_HEAD": head,
        "PR_NUMBER": "42",
        "RUNNER_TEMP": str(runner_temp),
    }
    command = ["bash", "-e", "-o", "pipefail", "-c", steps[-1]["run"]]
    if real_scanner:
        environment.pop("GITLEAKS_CONFIG", None)
        environment.pop("GITLEAKS_CONFIG_TOML", None)
        run = subprocess.run(
            command, cwd=tmp_path, env=environment, timeout=30, capture_output=True, text=True
        )
        assert run.returncode == 1
        assert "leaks found: 1" in run.stderr
        assert synthetic_value not in run.stdout + run.stderr
        assert _git(tmp_path, "rev-parse", "HEAD") == base
        assert not (tmp_path / ".gitleaksignore").exists()
        return
    subprocess.run(command, cwd=tmp_path, env=environment, timeout=10, check=True)
    scanned = runner_temp / "scanned"
    assert scanned.exists()

    scanned.unlink()
    environment["PR_HEAD"] = base
    rejected = subprocess.run(
        command, cwd=tmp_path, env=environment, timeout=10, capture_output=True, text=True
    )
    assert rejected.returncode != 0
    assert "PR head moved after this event" in rejected.stderr
    assert not scanned.exists()


def test_gitleaks_upgrade_retains_the_protected_base_download(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    version = subprocess.check_output(
        [ROOT / "scripts/gitleaks.sh", "--version"], text=True
    ).strip()
    wrapper = tmp_path / "scripts/gitleaks.sh"
    wrapper.parent.mkdir()
    wrapper.write_text(f"GITLEAKS_VERSION={version}\n")
    _git(tmp_path, "add", "scripts")
    _git(tmp_path, "commit", "-qm", "protected base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    next_version = "999.0.0"
    wrapper.write_text(f"GITLEAKS_VERSION={next_version}\n")
    _git(tmp_path, "commit", "-qam", "upgrade wrapper")
    _git(tmp_path, "checkout", "--detach", base)

    workflow = yaml.safe_load((ROOT / ".github/workflows/security.yml").read_text())
    steps = workflow["jobs"]["secrets"]["steps"]
    assert steps[0]["with"]["ref"] == "${{ github.event.pull_request.base.sha || github.sha }}"
    install = next(
        step["run"]
        for step in steps
        if step.get("name") == "Install checksum-pinned Gitleaks without a cache"
    )
    old_entry = next(line for line in install.splitlines() if f"{version}) digest=" in line)
    new_entry = old_entry.replace(version, next_version, 1)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text('#!/bin/sh\nfor url do :; done\nprintf "%s\\n" "$url"\nexit 23\n')
    curl.chmod(0o700)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "RUNNER_TEMP": str(tmp_path),
    }

    def run_install(code: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", code],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    retained = run_install(install.replace(old_entry, f"{old_entry}\n{new_entry}", 1))
    assert retained.returncode == 23
    assert retained.stdout.strip().endswith(f"/v{version}/gitleaks_{version}_linux_x64.tar.gz")
    missing = run_install(install.replace(old_entry, new_entry, 1))
    assert missing.returncode == 1
    assert missing.stdout == ""
    assert "has no reviewed Linux x64 checksum" in missing.stderr


@pytest.mark.parametrize(
    ("ref", "allowed"),
    [
        ("refs/heads/main", True),
        ("refs/heads/Main", False),
        ("refs/heads/dev", False),
        ("refs/tags/main", False),
    ],
)
def test_ocr_compatibility_checks_the_exact_main_ref_before_checkout(
    ref: str, allowed: bool
) -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ocr-compatibility.yml").read_text())
    guard, checkout = workflow["jobs"]["discover"]["steps"][:2]
    assert checkout["uses"].startswith("actions/checkout@")
    result = subprocess.run(
        ["bash", "-e", "-c", guard["run"]],
        env={**os.environ, "GITHUB_REF": ref},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (result.returncode == 0) is allowed, result.stderr
    if not allowed:
        assert "Run OCR compatibility from the main branch." in result.stderr


def test_pr_cannot_replace_trusted_classifier(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    script = tmp_path / "scripts" / "docs_only.py"
    script.parent.mkdir()
    script.write_text(SCRIPT.read_text())
    (tmp_path / "README.md").write_text("original\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "trusted base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    script.write_text('print("docs_only=true")\n')
    (tmp_path / "app.py").write_text("changed code\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "malicious PR")
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    classifier = workflow["jobs"]["classify"]["steps"][-1]["run"]
    output = tmp_path / "github-output"
    environment = {
        **os.environ,
        "BASE": base,
        "HEAD": _git(tmp_path, "rev-parse", "HEAD"),
        "BASE_REF": "dev",
        "HEAD_REF": "topic",
        "HEAD_REPO": "owner/toolkit",
        "GITHUB_REPOSITORY": "owner/toolkit",
        "RUNNER_TEMP": str(tmp_path),
        "GITHUB_OUTPUT": str(output),
    }
    subprocess.run(["bash", "-e", "-c", classifier], cwd=tmp_path, env=environment, check=True)
    assert output.read_text() == "docs_only=false\nskip_macos=false\n"


@pytest.mark.parametrize(
    ("path", "target", "source", "same_repo", "uncertainty", "docs", "skipped"),
    [
        ("README.md", "dev", "topic", True, "", True, True),
        ("README.md", "dev", "topic", False, "", True, False),
        ("runtime.py", "dev", "topic", True, "", False, False),
        ("runtime.py", "main", "dev", True, "", False, True),
        ("runtime.py", "main", "dev", False, "", False, False),
        ("runtime.py", "dev", "dev", True, "", False, False),
        (".release-version", "main", "release/v1.2.3", True, "", False, False),
        ("runtime.py", "main", "dev", True, "missing-script", False, False),
        ("runtime.py", "main", "dev", True, "script-exit", False, False),
        ("runtime.py", "main", "dev", True, "unknown-output", False, False),
        ("runtime.py", "main", "dev", True, "missing-head", False, False),
        ("runtime.py", "main", "dev", True, "empty-delta", False, False),
    ],
)
def test_advisory_runner_skip_requires_positive_same_repository_evidence(
    tmp_path: Path,
    path: str,
    target: str,
    source: str,
    same_repo: bool,
    uncertainty: str,
    docs: bool,
    skipped: bool,
) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    script = tmp_path / "scripts" / "docs_only.py"
    script.parent.mkdir()
    if uncertainty != "missing-script":
        code = {
            "script-exit": "raise SystemExit(2)\n",
            "unknown-output": 'print("docs_only=false\\nskip_macos=true")\n',
        }.get(uncertainty, SCRIPT.read_text())
        script.write_text(code)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    if uncertainty != "empty-delta":
        (tmp_path / path).write_text("changed\n")
        _git(tmp_path, "add", path)
    _git(tmp_path, "commit", "--allow-empty", "-qm", "head")
    head = "0" * 40 if uncertainty == "missing-head" else _git(tmp_path, "rev-parse", "HEAD")
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    classifier = workflow["jobs"]["classify"]["steps"][-1]
    output = tmp_path / "github-output"
    subprocess.run(
        ["bash", "-e", "-c", classifier["run"]],
        cwd=tmp_path,
        env={
            **os.environ,
            "BASE": base,
            "HEAD": head,
            "BASE_REF": target,
            "HEAD_REF": source,
            "HEAD_REPO": "owner/toolkit" if same_repo else "contributor/toolkit",
            "GITHUB_REPOSITORY": "owner/toolkit",
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(output),
        },
        capture_output=True,
        check=True,
        timeout=15,
    )
    assert output.read_text().splitlines() == [
        f"docs_only={str(docs).lower()}",
        f"skip_macos={str(skipped).lower()}",
    ]


def _pin_selector(step):
    selector, boundary, _ = step["run"].partition("# End of offline pin selection.")
    assert boundary and "curl" not in selector and "chmod" not in selector
    return selector + 'echo "$version:$digest:$size"'


def _check_native_pin(pin: str, name: str) -> None:
    from ocr_toolkit.native_capabilities import qualified_local_review_assets
    from ocr_toolkit.preflight import SUPPORTED_OCR_VERSIONS

    version, digest, size = pin.split(":")
    assert version in SUPPORTED_OCR_VERSIONS, (
        f"{name}: CI selected OCR {version}, candidate accepts {SUPPORTED_OCR_VERSIONS}. "
        "Check the target-base pin before starting the matrix."
    )
    inventory = json.loads((ROOT / "src/ocr_toolkit/_qualified_handoffs.json").read_bytes())
    assets = inventory[version]["local_review_assets"]
    assert [(a["size"], a["sha256"]) for a in assets if a["name"] == name] == [
        (int(size), digest)
    ], f"{name}: selected OCR asset differs from the candidate inventory"
    for capability in ("local_review_continuation", "local_review_incremental"):
        assert (int(size), digest) in qualified_local_review_assets(version, capability), (
            f"{name}: missing {capability} qualification"
        )


@pytest.mark.parametrize("runner_os", ["Linux", "macOS"])
def test_pr_native_pins(tmp_path, runner_os):
    """Run the actual matrix selector on a PR or a standalone candidate fixture."""
    jobs = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())["jobs"]
    install = next(s for s in jobs["test-matrix"]["steps"] if s.get("id") == "native-ocr")
    check = next(s for s in jobs["quality"]["steps"] if "::test_pr_native_pins" in s.get("run", ""))
    assert (
        check["if"]
        == "github.event_name == 'pull_request' && needs.classify.outputs.docs_only != 'true'"
    )
    assert check["env"] == {k: v for k, v in install["env"].items() if k != "TEST_PYTHON"}
    env = {**os.environ, "RUNNER_OS": runner_os, "TEST_PYTHON": "3.14"}
    if "PR_BASE" in env:
        assert env["GITHUB_EVENT_NAME"] == "pull_request" and env["PR_BASE"]
        directory = ROOT
    else:
        directory = tmp_path
        _git(directory, "init", "-q")
        for file in ("compatibility/ocr-support.json", "src/ocr_toolkit/_qualified_handoffs.json"):
            (directory / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / file, directory / file)
        _git(directory, "add", ".")
        _git(
            directory,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "candidate",
        )
        env.update(GITHUB_EVENT_NAME="pull_request", PR_BASE=_git(directory, "rev-parse", "HEAD"))
    pin = subprocess.check_output(
        ["bash", "-eo", "pipefail", "-c", _pin_selector(install)],
        cwd=directory,
        env=env,
        text=True,
        timeout=10,
    ).strip()
    platform = "linux-amd64" if runner_os == "Linux" else "darwin-arm64"
    _check_native_pin(pin, f"opencodereview-{platform}")


def test_native_pin_rejects_old_floor_and_wrong_asset():
    from ocr_toolkit.preflight import SUPPORTED_OCR_VERSIONS

    name = "opencodereview-linux-amd64"
    with pytest.raises(AssertionError, match="target-base pin"):
        _check_native_pin("0.0.0:" + "a" * 64 + ":1", name)
    with pytest.raises(AssertionError, match="differs"):
        _check_native_pin(SUPPORTED_OCR_VERSIONS[-1] + ":" + "a" * 64 + ":1", name)


@pytest.mark.parametrize("runner_os", ["Linux", "macOS"])
@pytest.mark.parametrize(
    "case", ["feature", "promotion", "support", "handoffs", "fork", "other", "base", "branch"]
)
def test_ocr_floor_transition_uses_only_reviewed_inventories(tmp_path, runner_os, case):
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    steps = workflow["jobs"]["test-matrix"]["steps"]
    step = next(s for s in steps if s.get("id") == "native-ocr")
    assert step["env"]["PR_NUMBER"] == "${{ github.event.pull_request.number }}"
    assert step["env"]["PR_REPOSITORY"] == "${{ github.event.pull_request.head.repo.full_name }}"
    # Exercise selection before the download, with an old base that has no usable pin.
    script = _pin_selector(step)
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "Test")
    for key, file in (
        ("support", "compatibility/ocr-support.json"),
        ("handoffs", "src/ocr_toolkit/_qualified_handoffs.json"),
    ):
        target = tmp_path / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / file).read_bytes() + (b"\n" if case == key else b""))
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "inventories")
    repo = "xeonvs/open-code-review-toolkit"
    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
        env={
            **os.environ,
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_SHA": _git(tmp_path, "rev-parse", "HEAD"),
            "PR_BASE": "a" * 40 if case == "base" else "b2beda8d0b43b5043e13344d9de7907b233a7d11",
            "GITHUB_REPOSITORY": repo,
            "PR_REPOSITORY": "example/fork" if case == "fork" else repo,
            "PR_NUMBER": "466" if case not in {"other", "promotion"} else "467",
            "GITHUB_BASE_REF": "main" if case == "promotion" else "dev",
            "GITHUB_HEAD_REF": "dev"
            if case == "promotion"
            else "other"
            if case == "branch"
            else "codex/0.18.5-review-preview",
            "RUNNER_OS": runner_os,
            "TEST_PYTHON": "3.14",
        },
    )
    if case not in {"feature", "promotion"}:
        assert result.returncode != 0 and not result.stdout
        return
    assert result.returncode == 0, result.stderr
    manifest = json.loads((ROOT / "compatibility/ocr-support.json").read_text())
    release = next(r for r in manifest["releases"] if r["version"] == "1.15.0")
    platform = "linux-amd64" if runner_os == "Linux" else "darwin-arm64"
    asset = next(a for a in release["assets"] if a["name"] == f"opencodereview-{platform}")
    assert result.stdout.strip() == f"1.15.0:{asset['sha256']}:{asset['size']}"
