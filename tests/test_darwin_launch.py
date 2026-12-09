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
from ocr_toolkit.darwin_launch import DarwinEnforcementUnavailable, DarwinOCR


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
        try:
            guard.verify_host()
        except DarwinEnforcementUnavailable:
            with pytest.raises(DarwinEnforcementUnavailable):
                guard.run(["--version"], stdout=output, stderr=output, env={}, timeout=10)
        else:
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
    try:
        guard.verify_host()
    except DarwinEnforcementUnavailable:
        pytest.skip("native group qualification requires an enforcing host")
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
        "(channel.sendall(b'+signal:9'),channel.shutdown(socket.SHUT_WR)) if sys.argv[2]=='native-exit' else None; "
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
@pytest.mark.parametrize("timeout", [0.1, None])
def test_stalled_supervisor_request_respects_launch_timeout(tmp_path, monkeypatch, timeout):
    monkeypatch.setattr(darwin_launch, "_HOST_CHECK_TIMEOUT", 0.1)
    original = subprocess.Popen

    def stalled(_args, **kwargs):
        return original([sys.executable, "-I", "-c", "import time; time.sleep(20)"], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", stalled)
    guard = DarwinOCR("/installed/ocr", "test", (0, ""), b"fixture")
    with (
        (tmp_path / "out").open("wb") as stream,
        pytest.raises(subprocess.TimeoutExpired if timeout is not None else OSError),
    ):
        guard.run(
            [], stdout=stream, stderr=stream, env={"FIXTURE": "x" * 2_000_000}, timeout=timeout
        )


@pytest.mark.parametrize(
    ("positive", "negative", "expected"),
    [
        (b"exit:0", b"exit:0", b"unenforced"),
        (b"exit:1", None, b"unconfirmed"),
        (b"exit:0", b"launch:1", b"unconfirmed"),
        (b"exit:0", b"signal:15", b"unconfirmed"),
        (b"exit:0", b"signal:9", b"exit:42"),
    ],
)
def test_host_control_isolated_before_native_inputs(monkeypatch, positive, negative, expected):
    from ocr_toolkit import _darwin_task

    request = dict(
        path="/fixture/ocr",
        cwd="/repo",
        args=["review"],
        env={"TEST": "private"},
        parent=1,
        requirement="qualified",
    )
    results = iter([positive, negative])
    native = []

    def launch(item, *, probe=False):
        if probe:
            assert item["path"] == "/usr/bin/printf" and item["cwd"] == "/"
            assert item["env"] == {} and item["args"] == ["%s", "control"]
            return next(results)
        native.append(item)
        return b"exit:42"

    monkeypatch.setattr(_darwin_task, "_launch", launch)
    monkeypatch.setattr(_darwin_task, "_kernel_enforcement", lambda: b"ok")
    import socket

    with socket.socket() as channel, monkeypatch.context() as patch:
        patch.setattr(socket.socket, "sendall", lambda self, data: None)
        assert _darwin_task._run(request, channel) == expected
    assert native == ([request] if expected == b"exit:42" else [])


@pytest.mark.skipif(sys.platform != "darwin", reason="requires installed macOS recovery")
@pytest.mark.parametrize("mode", ["--incremental", "--continue-local"])
def test_cli_host_refusal_stops_before_review(
    tmp_path, monkeypatch, capsys, mode, native_candidate_inventory
):
    from ocr_toolkit import cli, review_runner

    candidate = native_candidate_inventory("OCR_FEDERATION_QUALIFY_BINARY")
    if candidate is None:
        pytest.skip("requires a qualified local OCR")
    binary, _ = candidate
    path = str(Path(binary).resolve(strict=True))
    guard = DarwinOCR.identify(path)
    assert guard is not None
    try:
        guard.verify_host()
    except DarwinEnforcementUnavailable:
        pass  # Exercise the real rejection on a non-enforcing host.
    else:

        def refuse(_self):
            raise DarwinEnforcementUnavailable("macOS did not enforce the installed OCR identity")

        monkeypatch.setattr(DarwinOCR, "verify_host", refuse)
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    monkeypatch.chdir(root)
    monkeypatch.setattr(review_runner, "_resolve_ocr_binary", lambda: path)
    monkeypatch.setattr(
        review_runner, "_collect_run_evidence", lambda *a, **kw: pytest.fail("collector started")
    )
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "CI_", "GIT_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(tmp_path))
    result = tmp_path / "result.json"
    assert (
        cli.main(
            [
                "review",
                "--local",
                mode,
                "--result",
                str(result),
                "--stderr",
                str(tmp_path / "err"),
                "--",
                "--commit",
                "HEAD",
            ]
        )
        == 2
    )
    assert "macOS did not enforce the installed OCR identity" in capsys.readouterr().err
    assert not result.exists()


@pytest.mark.parametrize(
    ("code", "data", "expected"),
    [
        (0, b"1\n1\n", b"ok"),
        (0, b"1\n0\n", b"unenforced"),
        (0, b"0\n1\n", b"unenforced"),
        (1, b"1\n1\n", b"unconfirmed"),
        (0, b"1\n", b"unconfirmed"),
        (0, b"yes\n1\n", b"unconfirmed"),
    ],
)
def test_kernel_enforcement_requires_two_affirmative_flags(monkeypatch, code, data, expected):
    from ocr_toolkit import _darwin_task

    def query(command, **options):
        assert command == [
            "/usr/sbin/sysctl",
            "-n",
            "security.mac.amfi.launch_constraints_enforced",
            "security.mac.amfi.launch_constraints_3rd_party_allowed",
        ]
        assert options["cwd"] == "/" and options["env"] == {} and options["timeout"] == 2
        return subprocess.CompletedProcess(command, code, data)

    monkeypatch.setattr(subprocess, "run", query)
    assert _darwin_task._kernel_enforcement() == expected
