"""Verify the installed-image launch contract without modifying the installation."""

import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

from ocr_toolkit import darwin_launch, preflight
from ocr_toolkit.darwin_launch import DarwinOCR


@pytest.mark.skipif(sys.platform != "darwin", reason="requires macOS launch constraints")
def test_macos_rejects_replacement_before_it_can_write(tmp_path, native_candidate_inventory):
    variable = (
        "OCR_DARWIN_LAUNCH_BINARY"
        if os.environ.get("OCR_DARWIN_LAUNCH_BINARY")
        else "OCR_FEDERATION_QUALIFY_BINARY"
    )
    candidate = native_candidate_inventory(variable)
    if candidate is None:
        pytest.skip("set OCR_FEDERATION_QUALIFY_BINARY to the recovery-qualified installed OCR")
    binary, version = candidate
    path = str(Path(binary).resolve(strict=True))
    guard = DarwinOCR.identify(path)
    assert guard is not None and guard.version == version
    with (tmp_path / "output").open("w+b") as output:
        assert guard.run(["--version"], stdout=output, stderr=output, env={}, timeout=10) == 0
        output.seek(0)
        assert version.encode() in output.read()
        # A harmless substituted executable would print the marker if main() ran.
        output.seek(0)
        output.truncate()
        substituted = replace(guard, path="/usr/bin/printf")
        with pytest.raises(OSError):
            substituted.run(
                ["replacement executed"], stdout=output, stderr=output, env={}, timeout=10
            )
        output.seek(0)
        assert b"replacement executed" not in output.read()


@pytest.mark.skipif(sys.platform != "darwin", reason="requires Foundation launch constraints")
def test_real_foundation_child_shares_supervisor_group(tmp_path):
    import base64

    if not DarwinOCR.available():
        pytest.skip("requires a macOS runtime supporting launch requirements")
    source = tmp_path / "group.c"
    source.write_text(
        "#include <stdio.h>\n#include <unistd.h>\n"
        'int main(void) { printf("%d %d\\n", getppid(), getpgrp()); return 0; }\n'
    )
    fixture = str(tmp_path / "group-probe")
    subprocess.run(["cc", str(source), "-o", fixture], check=True, timeout=30)
    generator = (
        Path(__file__).resolve().parents[1] / "scripts/ocr_qualification/darwin_requirement.swift"
    )
    digest, requirement = subprocess.check_output(
        ["swift", str(generator), fixture], timeout=60
    ).split()
    guard = DarwinOCR(
        fixture,
        "fixture",
        (os.stat(fixture).st_size, digest.decode()),
        base64.b64decode(requirement, validate=True),
    )
    with (tmp_path / "group").open("w+b") as output:
        assert (
            guard.run(
                [],
                stdout=output,
                stderr=output,
                env={},
                timeout=10,
            )
            == 0
        )
        output.seek(0)
        supervisor, group = map(int, output.read().split())
        assert group == supervisor


def test_unqualified_file_cannot_select_a_macos_launch_requirement(tmp_path):
    path = tmp_path / "unqualified"
    path.write_text("fixture")
    assert DarwinOCR.identify(os.fspath(path)) is None


def test_registered_darwin_launch_requirements_match_tested_assets():
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "compatibility/ocr-support.json").read_bytes())
    registered = json.loads(
        (root / "src/ocr_toolkit/_darwin_launch_requirements.json").read_bytes()
    )
    assets = {
        asset["sha256"]: (release["version"], asset["size"])
        for release in manifest["releases"]
        if release["status"] == "tested"
        for asset in release["assets"]
        if asset["name"] == "opencodereview-darwin-arm64"
    }
    for digest, record in registered.items():
        assert (record["version"], record["size"]) == assets[digest]
    for version in preflight.SUPPORTED_OCR_VERSIONS:
        for capability in (
            "local_review_continuation",
            "local_review_incremental",
            "gitignore_preview_exclusions",
        ):
            for _size, digest in preflight.qualified_local_review_assets(version, capability):
                if digest in assets:
                    assert digest in registered


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX process groups")
@pytest.mark.parametrize("outcome", ["native-exit", "timeout"])
def test_supervisor_pins_and_cleans_group_after_native_leader_exit(tmp_path, monkeypatch, outcome):
    original = subprocess.Popen
    marker = tmp_path / "processes"
    # The synthetic native leader forks a helper and exits before its supervisor reports.
    native = (
        "import os,time; child=os.fork(); (time.sleep(20) if child == 0 else open("
        + repr(str(marker))
        + ", 'w').write(str(child)))"
    )
    helper = (
        "import os,socket,subprocess,sys,time; channel=socket.socket(fileno=0); sys.stdin.buffer.read(); "
        "subprocess.run([sys.executable,'-c',sys.argv[1]],check=True); "
        "(channel.sendall(b'signal:9'),channel.shutdown(socket.SHUT_WR)) if sys.argv[2]=='native-exit' else None; "
        "time.sleep(20)"
    )

    def launch(args, **kwargs):
        return original([sys.executable, "-I", "-c", helper, native, outcome], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", launch)
    guard = DarwinOCR("/installed/ocr", "test", (0, ""), b"fixture")
    before = [signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)]
    error = OSError if outcome == "native-exit" else subprocess.TimeoutExpired
    with (tmp_path / "output").open("wb") as stream, pytest.raises(error):
        guard.run([], stdout=stream, stderr=stream, env={}, timeout=1)
    assert before == [signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)]
    pid = int(marker.read_text())
    # An orphan may remain as a zombie briefly until the host's init reaps it.
    monkeypatch.setattr(subprocess, "Popen", original)
    for _ in range(50):
        state = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True
        ).stdout.strip()
        if not state or state.startswith(b"Z"):
            break
        time.sleep(0.02)
    else:
        pytest.fail("native helper survived group cleanup")


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX signals")
def test_interrupted_handler_install_restores_original_handlers(tmp_path, monkeypatch):
    original = darwin_launch._install_termination_handlers
    before = [signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)]

    def interrupted():
        handlers = original()
        os.kill(os.getpid(), signal.SIGTERM)
        return handlers

    monkeypatch.setattr(darwin_launch, "_install_termination_handlers", interrupted)
    guard = DarwinOCR("/missing/ocr", "test", (0, ""), b"fixture")
    from ocr_toolkit.review_signals import ReviewRunnerError

    with (
        (tmp_path / "out").open("wb") as stream,
        pytest.raises(ReviewRunnerError, match="interrupted"),
    ):
        guard.run([], stdout=stream, stderr=stream, env={}, timeout=2)
    assert before == [signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)]


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX sockets")
def test_stalled_supervisor_request_respects_launch_timeout(tmp_path, monkeypatch):
    original = subprocess.Popen

    def stalled(_args, **kwargs):
        return original([sys.executable, "-I", "-c", "import time; time.sleep(20)"], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", stalled)
    guard = DarwinOCR("/installed/ocr", "test", (0, ""), b"fixture")
    with (tmp_path / "out").open("wb") as stream, pytest.raises(subprocess.TimeoutExpired):
        guard.run([], stdout=stream, stderr=stream, env={"FIXTURE": "x" * 2_000_000}, timeout=0.1)
