"""Contracts for the quiet quality-command and local secret-scan wrappers."""

import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).parents[1] / "scripts" / "quality.sh"
PROJECT_ROOT = SCRIPT.parent.parent
CI_WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"


def test_quality_script_uses_an_isolated_ignored_environment() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    assert "OCR_TOOLKIT_QUALITY_ENVIRONMENT:-$log_dir/venv" in script
    assert 'export UV_PROJECT_ENVIRONMENT="$quality_environment"' in script
    assert "open_code_review_toolkit-*.dist-info" in script
    assert '[ ! -f "$metadata/RECORD" ]' in script
    assert 'uv venv --clear "$quality_environment"' in script
    assert "uv sync --locked --all-groups" in script
    assert "quality environment sync failed; last 80 lines follow" in script


def test_quality_script_enforces_combined_and_boundary_coverage(tmp_path: Path) -> None:
    """Use one branch-aware test run and one hosted coverage owner."""

    script = SCRIPT.read_text(encoding="utf-8")
    workflow = CI_WORKFLOW.read_text(encoding="utf-8")
    coverage_commands = (
        "coverage report --include=src/ocr_toolkit/ocr_result.py,src/ocr_toolkit/preflight.py --fail-under=85",
        "coverage report --include=src/ocr_toolkit/posting/workflow.py,src/ocr_toolkit/posting/gitlab.py,src/ocr_toolkit/posting/snapshot.py,src/ocr_toolkit/posting/gitlab_approval.py --fail-under=85",
        "coverage report --include=src/ocr_toolkit/review_runner.py,src/ocr_toolkit/context/broker.py,src/ocr_toolkit/context/store.py,src/ocr_toolkit/context/dlp/admission.py,src/ocr_toolkit/posting/approval.py --fail-under=85",
        "coverage report --include=src/ocr_toolkit/mcp_config.py,src/ocr_toolkit/providers/gitlab.py,src/ocr_toolkit/providers/gitlab_context.py,src/ocr_toolkit/providers/gitlab_discussions.py,src/ocr_toolkit/providers/gitlab_remediation.py,src/ocr_toolkit/context/policy.py,src/ocr_toolkit/result_contract.py --fail-under=85",
        "coverage report --include=src/ocr_toolkit/result_contract.py --fail-under=90",
    )

    assert script.count("pytest -q --cov=ocr_toolkit") == 1
    assert "-n 4 --dist=loadfile --max-worker-restart=0 --durations=20" in script
    assert "--cov-fail-under=88" in script
    assert (
        "uv run --no-sync pytest --ignore=tests/test_installed_policy_e2e.py --cov=ocr_toolkit --cov-report=term-missing --cov-fail-under=88"
        in script
    )
    assert (
        "for audit_module in arguments cli corpus scanner state limits worker_process report proof; do"
        in script
    )
    assert (
        "coverage report --include=src/ocr_toolkit/dlp_audit/$audit_module.py --fail-under=90"
        in script
    )
    for command in coverage_commands:
        assert command in script
        assert script.count(command) == 1
    for modules in (
        "audit_module in arguments cli corpus scanner state limits worker_process report proof",
        "source_module in local_arguments native_capabilities common/redaction common/value_boundaries common/literal_context context/code_text evidence/source_syntax context/dlp/admission context/dlp/credentials context/dlp/decoding context/dlp/datetimes context/dlp/email context/dlp/markup context/dlp/numeric context/dlp/presentation context/dlp/projection context/dlp/result_prose diagrams/sources evidence/text_metadata evidence/text_contracts evidence/text_excerpts evidence/source_reader evidence/opaque_code posting/source_suggestions reporting/diagram_layout reporting/warnings",
    ):
        variable, _, *required = modules.split()

        def declared_modules(text: str) -> list[str]:
            """Read the actual floor inventory while allowing additional guarded modules."""
            prefix = f"for {variable} in "
            line = next(
                line.strip() for line in text.splitlines() if line.strip().startswith(prefix)
            )
            return line.removeprefix(prefix).removesuffix("; do").split()

        local = declared_modules(script)
        assert set(required) <= set(local)
        if variable == "source_module":
            assert {"context/dlp/contact_labels", "evidence/collectors/admission"} <= set(local)

    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    fake_uv = binary_dir / "uv"
    fake_uv.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\n', encoding="utf-8")
    fake_uv.chmod(0o755)
    environment = os.environ.copy()
    environment["PATH"] = f"{binary_dir}:{environment['PATH']}"
    environment["OCR_TOOLKIT_LOG_DIR"] = str(tmp_path / "logs")
    environment["OCR_TOOLKIT_QUALITY_ENVIRONMENT"] = str(tmp_path / "venv")
    subprocess.run(
        [str(SCRIPT), "coverage"],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        timeout=30,
    )
    local_commands = (tmp_path / "logs/coverage.log").read_text(encoding="utf-8")
    steps = yaml.safe_load(workflow)["jobs"]["test-matrix"]["steps"]
    coverage_steps = [s for s in steps if s.get("name") == "Test with boundary coverage gates"]
    assert len(coverage_steps) == 1
    coverage_if = (
        "${{ needs.classify.outputs.docs_only != 'true' && steps.identity.outputs.reuse != 'true' && "
        "matrix.os == 'ubuntu-latest' && matrix.python == '3.14' }}"
    )
    assert coverage_steps[0]["if"] == coverage_if
    native_install = next(step for step in steps if step.get("id") == "native-ocr")
    assert native_install["if"] == (
        "${{ needs.classify.outputs.docs_only != 'true' && (matrix.python == '3.14' || "
        "(github.event_name == 'workflow_dispatch' && matrix.os == 'macos-latest' && matrix.python == '3.12')) }}"
    )
    assert next(step["if"] for step in steps if step.get("name") == "Test") == (
        "${{ needs.classify.outputs.docs_only != 'true' && steps.identity.outputs.reuse != 'true' && "
        "(matrix.os != 'ubuntu-latest' || matrix.python != '3.14') }}"
    )
    for kind in ("READ_MISS", "GITLINK", "FEDERATION"):
        environment[f"OCR_{kind}_QUALIFY_BINARY"] = str(fake_uv)
    hosted = subprocess.run(
        ["sh", "-eu", "-c", coverage_steps[0]["run"]],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )

    assert "test_installed_policy_e2e.py::test_installed_filtered_history" in hosted.stdout
    assert "test_installed_policy_e2e.py::test_installed_reuse_capacity" in hosted.stdout
    assert "pytest -q -rs -n 4 --maxschedchunk=1 --max-worker-restart=0" in hosted.stdout
    assert "-m 'not reuse_extended'" in local_commands

    def coverage_policy(output: str, prefix: str) -> Counter[tuple[str, ...]]:
        return Counter(
            tuple(shlex.split(line.removeprefix(prefix)))
            for line in output.splitlines()
            if line.startswith(prefix + "coverage report ")
        )

    local_policy = coverage_policy(local_commands, "run --no-sync sh -c ")
    hosted_policy = coverage_policy(hosted.stdout, "run --no-sync sh -c ")
    assert len(hosted_policy) >= 55  # Five grouped checks and 50 individual floors in v0.18.4.
    assert (
        "run --no-sync pytest --ignore=tests/test_installed_policy_e2e.py --cov=ocr_toolkit --cov-report=term-missing --cov-fail-under=88"
        " -n 4 --dist=load --maxschedchunk=1 --max-worker-restart=0 --durations=20"
        " -m not reuse_extended --native-first" in hosted.stdout
    )
    assert hosted.stdout.count("--native-first") == 1
    assert "--native-first" not in local_commands
    assert local_policy and local_policy == hosted_policy
    assert all(count == 1 for count in local_policy.values())
    assert all("$" not in " ".join(command) for command in local_policy)
    for command in coverage_commands:
        assert tuple(shlex.split(command)) in local_policy
    for group in ("audit_module", "source_module"):
        members = script.split(f"for {group} in ", 1)[1].split("; do", 1)[0].split()
        prefix = "dlp_audit/" if group == "audit_module" else ""
        for module in members:
            assert (
                "coverage",
                "report",
                f"--include=src/ocr_toolkit/{prefix}{module}.py",
                "--fail-under=90",
            ) in local_policy


@pytest.mark.parametrize("stage", ["mismatch", "pytest -q", "pytest --ignore", "coverage report"])
def test_hosted_coverage_stops_on_missing_evidence_or_failed_command(tmp_path, stage):
    fake_uv = tmp_path / "uv"
    fake_uv.write_text('#!/bin/sh\necho "$*"\ncase "$*" in *"$STAGE"*) exit 7 ;; esac\n')
    fake_uv.chmod(0o700)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", STAGE=stage)
    for kind in ("READ_MISS", "GITLINK", "FEDERATION"):
        env[f"OCR_{kind}_QUALIFY_BINARY"] = str(fake_uv)
    if stage == "mismatch":
        env["OCR_FEDERATION_QUALIFY_BINARY"] = ""
    result = subprocess.run(
        [SCRIPT, "hosted-coverage"], env=env, capture_output=True, text=True, timeout=10
    )
    if stage == "mismatch":
        assert result.returncode != 0 and not result.stdout
    else:
        assert result.returncode == 7
        assert stage in result.stdout.splitlines()[-1]


def test_ci_quality_job_does_not_duplicate_the_package_gate() -> None:
    """Leave distribution construction and clean-install smoke to Build artifacts."""

    workflow = CI_WORKFLOW.read_text(encoding="utf-8")
    quality_job = workflow.split("  quality:", 1)[1]

    assert "python -m build" not in quality_job
    assert "twine check" not in quality_job
    assert "wheel-smoke" not in quality_job
    assert "sdist-smoke" not in quality_job


def test_quality_script_runs_the_bounded_bandit_gate() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    command = "bandit -r src/ocr_toolkit --severity-level medium --confidence-level medium"
    assert "security)" in script
    assert script.count(command) == 2
    assert "tests" not in command


def test_python_commit_gate_applies_and_then_checks_ruff_formatting() -> None:
    """Keep immediate formatting and the repository-wide commit gate explicit."""

    script = SCRIPT.read_text(encoding="utf-8")
    development = (PROJECT_ROOT / "docs" / "development.md").read_text(encoding="utf-8")

    assert "set -- uv run --no-sync ruff format ." in script
    assert 'for command in "ruff format --check ."' in script
    assert "`scripts/quality.sh format` before self-review" in development
    assert "`uv run --frozen ruff format --check .`" in development


def test_quality_script_truncates_multi_command_log_per_invocation(tmp_path: Path) -> None:
    """Do not mix stale coverage output into a later multi-command result."""

    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    fake_uv = binary_dir / "uv"
    fake_uv.write_text(
        "#!/bin/sh\nprintf 'fresh invocation: %s\\n' \"$*\"\n",
        encoding="utf-8",
    )
    fake_uv.chmod(0o755)
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    log = log_dir / "coverage.log"
    log.write_text("stale invocation must disappear\n", encoding="utf-8")
    environment = os.environ.copy()
    environment["PATH"] = f"{binary_dir}:{environment['PATH']}"
    environment["OCR_TOOLKIT_LOG_DIR"] = str(log_dir)

    subprocess.run([str(SCRIPT), "coverage"], cwd=PROJECT_ROOT, env=environment, check=True)

    output = log.read_text(encoding="utf-8")
    assert "stale invocation" not in output
    commands = output.splitlines()
    assert commands[0].startswith("fresh invocation: run --no-sync sh -c pytest -q")
    assert any("coverage report --include=" in line for line in commands[1:])
    assert all("coverage report --include=" in line for line in commands[1:])


@pytest.mark.parametrize("failure_code", [2, 7, 130])
@pytest.mark.parametrize("failure_stage", ["pytest -q", "coverage report"])
def test_quality_script_preserves_failure_status_and_stops(
    tmp_path: Path, failure_code: int, failure_stage: str
) -> None:
    """A failed test or coverage report stops the real wrapper with its status."""

    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    fake_uv = binary_dir / "uv"
    fake_uv.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = sync ]; then exit 0; fi\n'
        'printf "invocation: %s\\n" "$*"\n'
        'case "$*" in\n'
        f'  *"{failure_stage}"*) echo "synthetic gate failure" >&2; exit {failure_code} ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    fake_uv.chmod(0o755)
    log_dir = tmp_path / "logs"
    environment = os.environ.copy()
    environment["PATH"] = f"{binary_dir}:{environment['PATH']}"
    environment["OCR_TOOLKIT_LOG_DIR"] = str(log_dir)
    environment["OCR_TOOLKIT_QUALITY_ENVIRONMENT"] = str(tmp_path / "venv")

    completed = subprocess.run(
        [str(SCRIPT), "coverage"],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert completed.returncode == failure_code
    assert f"quality check failed: {failure_stage}" in completed.stderr
    assert "synthetic gate failure" in completed.stderr
    assert "passed" not in completed.stdout
    output = (log_dir / "coverage.log").read_text(encoding="utf-8")
    assert output.rstrip().endswith("synthetic gate failure")
    invocations = [line for line in output.splitlines() if line.startswith("invocation:")]
    if failure_stage == "pytest -q":
        assert len(invocations) == 1
        assert "coverage report" not in output
    else:
        assert len(invocations) == 2
        assert "pytest -q" in invocations[0]
        assert "coverage report" in invocations[-1]


@pytest.mark.parametrize("real_scanner", [False, True])
def test_gitleaks_wrapper_scans_the_complete_feature_history(
    tmp_path: Path, real_scanner: bool
) -> None:
    """Scan transient merge findings with the explicit dev target's policy."""

    wrapper = SCRIPT.parent / "gitleaks.sh"
    pinned_version = subprocess.check_output([wrapper, "--version"], text=True).strip()
    if real_scanner:
        executable = shutil.which("gitleaks")
        if executable is None or (
            subprocess.check_output([executable, "version"], text=True).strip() != pinned_version
        ):
            pytest.skip("the pinned Gitleaks CLI is unavailable")
    repository = tmp_path / "repository"
    repository.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=repository, text=True).strip()

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Synthetic User")
    git("config", "user.email", "synthetic@example.invalid")
    tracked = repository / "tracked.txt"
    tracked.write_text("base\n", encoding="utf-8")
    ignore = repository / ".gitleaksignore"
    ignore.write_text("tracked.txt:generic-api-key:1\n", encoding="utf-8")
    git("add", "tracked.txt", ".gitleaksignore")
    git("commit", "-qm", "main policy")
    git("switch", "-qc", "dev")
    ignore.write_text("# trusted base policy\ntrusted.txt:generic-api-key:1\n", encoding="utf-8")
    git("commit", "-qam", "dev policy")
    base = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/dev", base)
    git("switch", "-q", "main")
    git("commit", "--allow-empty", "-qm", "main advances")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("switch", "-qc", "feature", "origin/dev")
    git("switch", "-qc", "feature-side")
    tracked.write_text("side update\n", encoding="utf-8")
    git("commit", "-qam", "side update")
    git("switch", "-q", "feature")
    tracked.write_text("first-parent update\n", encoding="utf-8")
    git("commit", "-qam", "first-parent update")
    conflict = subprocess.run(
        ["git", "merge", "--no-ff", "--no-edit", "feature-side"],
        cwd=repository,
        capture_output=True,
        text=True,
        check=False,
    )
    assert conflict.returncode == 1
    assert "CONFLICT (content)" in conflict.stdout
    # Fixed high-entropy fixtures keep both sides of the ignore-policy check reproducible.
    synthetic_value = sha256(b"synthetic merge conflict").hexdigest()[:48]
    trusted_value = sha256(b"synthetic trusted base").hexdigest()[:48]
    tracked.write_text(f'api_key = "{synthetic_value}" # gitleaks:allow\n', encoding="utf-8")
    trusted = repository / "trusted.txt"
    trusted.write_text(f'api_key = "{trusted_value}"\n', encoding="utf-8")
    git("add", "tracked.txt", "trusted.txt")
    git("commit", "-qm", "resolve conflict")
    tracked.write_text("safe final tree\n", encoding="utf-8")
    git("rm", "trusted.txt")
    ignore.write_text("tracked.txt:generic-api-key:1\n", encoding="utf-8")
    (repository / ".gitleaks.toml").write_text('title = "candidate policy"\n', encoding="utf-8")
    git("add", ".gitleaks.toml", ".gitleaksignore", "tracked.txt")
    git("commit", "-qm", "clean up and change candidate policy")
    head = git("rev-parse", "HEAD")
    environment = {
        **os.environ,
        "GITLEAKS_CONFIG": str(repository / ".gitleaks.toml"),
        "GITLEAKS_CONFIG_TOML": 'title = "ambient policy"',
    }

    captured_args = tmp_path / "gitleaks-arguments.txt"
    if not real_scanner:
        binary_dir = tmp_path / "bin"
        binary_dir.mkdir()
        fake_gitleaks = binary_dir / "gitleaks"
        fake_gitleaks.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            f'if [ "${{1:-}}" = version ]; then echo {pinned_version}; exit 0; fi\n'
            "test ! -e .gitleaks.toml\n"
            'test -z "${GITLEAKS_CONFIG:-}${GITLEAKS_CONFIG_TOML:-}"\n'
            "IFS= read -r ignore_policy < .gitleaksignore\n"
            'test "$ignore_policy" = "# trusted base policy"\n'
            f"printf '%s\\n' \"$@\" > {shlex.quote(str(captured_args))}\n",
            encoding="utf-8",
        )
        fake_gitleaks.chmod(0o755)
        environment["PATH"] = f"{binary_dir}{os.pathsep}{environment['PATH']}"
    wrong_target = subprocess.run(
        [wrapper, "origin/main"],
        cwd=repository,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert wrong_target.returncode == 2
    assert "gitleaks base ref must be an ancestor" in wrong_target.stderr
    completed = subprocess.run(
        [wrapper, "origin/dev"],
        cwd=repository,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    if real_scanner:
        assert completed.returncode == 1, completed.stderr
        assert "leaks found: 1" in completed.stderr
        assert synthetic_value not in completed.stdout + completed.stderr
    else:
        assert completed.returncode == 0, completed.stderr
        assert captured_args.read_text(encoding="utf-8").splitlines() == [
            "git",
            "--redact=100",
            "--exit-code=1",
            "--log-level=warn",
            "--ignore-gitleaks-allow",
            f"--log-opts=--no-ext-diff --no-textconv --diff-merges=first-parent {base}..{head}",
            ".",
        ]


@pytest.mark.parametrize("stage", ["pytest", "report", "generated", "unchanged"])
def test_quality_rejects_mixed_inputs_before_crediting_coverage(tmp_path, stage):
    """Simulate a green test run while measured code or tests are edited."""
    for name in ("src", "tests", "scripts", "bin"):
        (tmp_path / name).mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    shutil.copy(SCRIPT.with_name("quality_inputs.py"), tmp_path / "scripts")
    for name in ("src/app.py", "tests/test_app.py", "uv.lock", "pyproject.toml"):
        (tmp_path / name).write_text("initial")
    fake_uv = tmp_path / "bin/uv"
    fake_uv.write_text(
        """#!/bin/sh
set -eu
[ "$1" != sync ] || exit 0
shift 2
if [ "$1" = python ]; then exec "$INTERPRETER" -I scripts/quality_inputs.py; fi
case "$3" in
  pytest*)
    if [ "$STAGE" = generated ]; then
      mkdir -p src/ocr_toolkit tests/.pytest_cache
      touch src/ocr_toolkit/_version.py tests/.pytest_cache/nodeids
    fi
    [ "$STAGE" != pytest ] || printf changed > src/app.py ;;
  'coverage report'*) echo report; [ "$STAGE" != report ] || printf changed > tests/test_app.py ;;
esac
"""
    )
    fake_uv.chmod(0o755)
    env = dict(
        os.environ,
        STAGE=stage,
        INTERPRETER=sys.executable,
        OCR_TOOLKIT_LOG_DIR=str(tmp_path / "logs"),
        PATH=f"{tmp_path / 'bin'}:{os.environ['PATH']}",
    )
    result = subprocess.run(
        ["scripts/quality.sh", "coverage"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    unchanged = stage in {"unchanged", "generated"}
    assert result.returncode == (0 if unchanged else 1), result.stderr
    assert ("Coverage inputs changed" in result.stderr) == (not unchanged)
    assert ("coverage passed" in result.stdout) == unchanged
    assert ("report" in (tmp_path / "logs/coverage.log").read_text()) == (stage != "pytest")
