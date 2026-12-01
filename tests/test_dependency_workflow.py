"""Committed dependency graphs and reviewed action pins are execution inputs."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize(
    ("sync_exit", "audit_exit", "expected_exit"),
    [(0, 0, 0), (0, 7, 7), (9, 0, 9)],
)
def test_local_dependency_audit_matches_hosted_gate_and_preserves_failure(
    tmp_path: Path, sync_exit: int, audit_exit: int, expected_exit: int
) -> None:
    script = ROOT / "scripts/dependency-audit.sh"
    script_text = script.read_text()
    pin = re.search(r"^UV_VERSION=([0-9.]+)$", script_text, re.MULTILINE)
    assert pin is not None
    security = (ROOT / ".github/workflows/security.yml").read_text()
    audit_job = security.split("  dependency-audit:", 1)[1].split("  secrets:", 1)[0]
    assert "run: ./scripts/dependency-audit.sh" in audit_job
    assert f'version: "{pin.group(1)}"' in audit_job

    fake_uv = tmp_path / "uv"
    trace = tmp_path / "trace"
    fake_uv.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = --version ]; then echo "uv {pin.group(1)} (test)"; exit 0; fi\n'
        'printf "%s|%s|%s\\n" "$PWD" "$UV_PROJECT_ENVIRONMENT" "$*" >> "$AUDIT_TRACE"\n'
        'if [ "$1" = sync ]; then exit "$SYNC_EXIT"; fi\n'
        'if [ "$1" = run ]; then exit "$AUDIT_EXIT"; fi\n'
    )
    fake_uv.chmod(0o755)
    environment = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "AUDIT_TRACE": str(trace),
        "SYNC_EXIT": str(sync_exit),
        "AUDIT_EXIT": str(audit_exit),
    }
    result = subprocess.run(
        [str(script)],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == expected_exit, result.stderr
    expected_calls = [f"{ROOT}|.quality-logs/dependency-audit-venv|sync --locked"]
    if sync_exit == 0:
        expected_calls.append(f"{ROOT}|.quality-logs/dependency-audit-venv|run --no-sync pip-audit")
    assert trace.read_text().splitlines() == expected_calls


def test_local_dependency_audit_uses_ci_pinned_uv_when_installed_uv_is_older(
    tmp_path: Path,
) -> None:
    script = ROOT / "scripts/dependency-audit.sh"
    pin = re.search(r"^UV_VERSION=([0-9.]+)$", script.read_text(), re.MULTILINE)
    assert pin is not None
    fake_uv = tmp_path / "uv"
    fake_uv.write_text('#!/bin/sh\necho "uv 0.9.7 (old)"\n')
    fake_uv.chmod(0o755)
    trace = tmp_path / "trace"
    fake_uvx = tmp_path / "uvx"
    fake_uvx.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$AUDIT_TRACE"\n')
    fake_uvx.chmod(0o755)
    result = subprocess.run(
        [str(script)],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
            "AUDIT_TRACE": str(trace),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert trace.read_text().splitlines() == [
        f"--from uv=={pin.group(1)} uv sync --locked",
        f"--from uv=={pin.group(1)} uv run --no-sync pip-audit",
    ]


def test_workflows_consume_locked_environments_without_implicit_resolution() -> None:
    for name in (
        "ci.yml",
        "build.yml",
        "security.yml",
        "release.yml",
        "testpypi.yml",
        "ocr-compatibility.yml",
    ):
        text = (ROOT / ".github/workflows" / name).read_text()
        assert "uv sync --frozen" not in text, name
        assert not re.search(r"uv run (?!\-\-no-sync\b)", text), name
    release = (ROOT / ".github/workflows/release.yml").read_text()
    assert release.index("uv sync --locked") < release.index("uv run --no-sync")
    updater = (ROOT / ".github/dependabot.yml").read_text()
    assert "package-ecosystem: uv" in updater
    assert "package-ecosystem: pip" not in updater


def test_hosted_uv_installs_match_the_audit_pin_and_require_runner_checksums() -> None:
    audit = (ROOT / "scripts/dependency-audit.sh").read_text()
    pin = re.search(r"^UV_VERSION=([0-9.]+)$", audit, re.MULTILINE)
    assert pin is not None
    linux_checksums = set()
    saw_matrix = False

    for workflow in (ROOT / ".github/workflows").glob("*.yml"):
        for job in yaml.safe_load(workflow.read_text())["jobs"].values():
            for step in job.get("steps", []):
                action = step.get("uses", "")
                if not action.startswith("astral-sh/setup-uv@"):
                    continue
                assert re.fullmatch(r"astral-sh/setup-uv@[0-9a-f]{40}", action)
                inputs = step["with"]
                assert inputs["version"] == pin.group(1), workflow.name
                assert inputs["require-checksums"] is True, workflow.name
                checksum = inputs["checksum"]
                if job["runs-on"] == "${{ matrix.os }}":
                    saw_matrix = True
                    selector = re.fullmatch(
                        r"\$\{\{ fromJSON\('(\{.*\})'\)\[runner\.os\]\[runner\.arch\] \}\}",
                        checksum,
                        re.DOTALL,
                    )
                    assert selector is not None
                    by_runner = json.loads(selector.group(1))
                    assert by_runner.keys() == {"Linux", "macOS"}
                    assert by_runner["Linux"].keys() == {"X64"}
                    assert by_runner["macOS"].keys() == {"ARM64", "X64"}
                    assert all(
                        re.fullmatch(r"[0-9a-f]{64}", digest)
                        for architectures in by_runner.values()
                        for digest in architectures.values()
                    )
                    checksum = by_runner["Linux"]["X64"]
                else:
                    assert job["runs-on"].startswith("ubuntu-"), workflow.name
                assert re.fullmatch(r"[0-9a-f]{64}", checksum), workflow.name
                linux_checksums.add(checksum)

    assert saw_matrix
    assert len(linux_checksums) == 1


def test_stale_manifest_fails_before_commands_and_checked_run_preserves_lock(
    tmp_path: Path,
) -> None:
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is required to verify the committed-graph boundary")
    manifest = tmp_path / "pyproject.toml"
    dependency = tmp_path / "probe"
    dependency.mkdir()
    (dependency / "pyproject.toml").write_text(
        '[project]\nname = "locked-probe"\nversion = "0.1.0"\n[tool.uv]\npackage = false\n'
    )
    extra = tmp_path / "extra"
    extra.mkdir()
    (extra / "pyproject.toml").write_text(
        '[project]\nname = "locked-extra"\nversion = "0.1.0"\n[tool.uv]\npackage = false\n'
    )
    manifest.write_text(
        '[project]\nname = "lock-boundary-fixture"\nversion = "0.1.0"\nrequires-python = ">=3.12"\ndependencies = ["locked-probe>=0.1.0"]\n[tool.uv.sources]\nlocked-probe = { path = "probe" }\nlocked-extra = { path = "extra" }\n'
    )
    environment = {
        **os.environ,
        "UV_PYTHON": sys.executable,
        "UV_PYTHON_DOWNLOADS": "never",
        "UV_PROJECT_ENVIRONMENT": str(tmp_path / ".venv"),
    }

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [uv, *args, "--offline"],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    locked = run("lock")
    assert locked.returncode == 0, locked.stderr
    synced = run("sync", "--locked")
    assert synced.returncode == 0, synced.stderr
    lock = tmp_path / "uv.lock"
    before = hashlib.sha256(lock.read_bytes()).digest()
    executed = subprocess.run(
        [uv, "run", "--no-sync", "python", "-c", 'print("checked-environment")'],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert executed.returncode == 0, executed.stderr
    assert executed.stdout.strip() == "checked-environment"
    assert hashlib.sha256(lock.read_bytes()).digest() == before
    manifest.write_text(
        manifest.read_text().replace(
            '["locked-probe>=0.1.0"]', '["locked-probe>=0.1.0", "locked-extra>=0.1.0"]'
        )
    )
    rejected = run("sync", "--locked")
    assert rejected.returncode != 0
    assert "lockfile" in rejected.stderr.lower() and "--locked" in rejected.stderr
    assert hashlib.sha256(lock.read_bytes()).digest() == before
