"""Verify the installed-image launch contract without modifying the installation."""

import json
import os
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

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


@pytest.mark.parametrize("owns_group", [True, False])
def test_interrupted_launch_reaps_its_owned_child(tmp_path, monkeypatch, owns_group):
    foundation = MagicMock()
    task = foundation.NSTask.alloc.return_value.init.return_value
    task.launchAndReturnError_.side_effect = KeyboardInterrupt
    task.isRunning.return_value = True
    task.processIdentifier.return_value = 1234
    monkeypatch.setattr(darwin_launch, "import_module", lambda _: foundation)
    monkeypatch.setattr(os, "getpgid", lambda _: 1234 if owns_group else 4321)
    group_kill, child_kill = MagicMock(), MagicMock()
    monkeypatch.setattr(os, "killpg", group_kill)
    monkeypatch.setattr(os, "kill", child_kill)
    guard = DarwinOCR("/installed/ocr", "test", (0, ""), b"fixture")
    with (tmp_path / "output").open("wb") as stream, pytest.raises(KeyboardInterrupt):
        guard.run([], stdout=stream, stderr=stream, env={})
    (group_kill if owns_group else child_kill).assert_called_once_with(
        1234, darwin_launch.signal.SIGKILL
    )
    (child_kill if owns_group else group_kill).assert_not_called()
    task.waitUntilExit.assert_called_once()


def test_abnormal_exit_retires_group_after_leader_exits(tmp_path, monkeypatch):
    foundation = MagicMock()
    task = foundation.NSTask.alloc.return_value.init.return_value
    task.launchAndReturnError_.return_value = (True, None)
    task.processIdentifier.return_value = 1234
    task.isRunning.return_value = False
    task.terminationReason.return_value = foundation.NSTaskTerminationReasonUncaughtSignal
    monkeypatch.setattr(darwin_launch, "import_module", lambda _: foundation)
    monkeypatch.setattr(os, "getpgid", lambda pid: pid)
    kill_group = MagicMock()
    monkeypatch.setattr(os, "killpg", kill_group)
    guard = DarwinOCR("/installed/ocr", "test", (0, ""), b"fixture")
    with (tmp_path / "output").open("wb") as stream, pytest.raises(OSError, match="terminated"):
        guard.run([], stdout=stream, stderr=stream, env={})
    kill_group.assert_called_once_with(1234, darwin_launch.signal.SIGKILL)
