"""Exercise the local Python installation boundary without operator configuration."""

from __future__ import annotations

import sys

import pytest

from ocr_toolkit import local_incremental_runtime as runtime
from ocr_toolkit.mcp_config import BUILTIN_EVIDENCE_SERVER
from tests.test_local_continuation import _payload, _prepare


def _config(command: str) -> dict:
    """Return a synthetic isolated launch matching the built-in evidence server."""
    server = {"command": command, "args": ["-I", "-m", "ocr_toolkit.evidence"]}
    return {"mcp_servers": {BUILTIN_EVIDENCE_SERVER: server}}


def test_checkpoint_uses_installation_only_for_the_exact_launch(tmp_path, monkeypatch):
    """Reuse a checkpoint across equivalent launches while binding settings and account."""
    monkeypatch.setattr(runtime, "_installation", lambda: ("base", "binary", "packages"))
    original = _config(sys.executable)
    session = _prepare(tmp_path, runtime=original)
    session.admit(_payload(), forbidden=())
    assert session.save()
    assert original == _config(sys.executable)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "another" / "bin" / "python"))
    relocated = _config(sys.executable)
    assert _prepare(tmp_path, runtime=relocated).prior is not None
    assert _prepare(tmp_path, runtime=original).prior is None
    assert _prepare(tmp_path, runtime=relocated, auth_scope="other").prior is None
    assert _prepare(tmp_path, runtime={**relocated, "llm": {"model": "other"}}).prior is None
    changed = _config(sys.executable)
    changed["mcp_servers"][BUILTIN_EVIDENCE_SERVER]["args"].append("--other")
    assert _prepare(tmp_path, runtime=changed).prior is None
    monkeypatch.setattr(runtime, "_installation", lambda: ("base", "binary", "new packages"))
    assert _prepare(tmp_path, runtime=relocated).prior is None


@pytest.mark.parametrize("change", ["link", "startup", "writable", "budget", "custom", "external"])
def test_uncertain_installation_keeps_original_command(tmp_path, monkeypatch, change):
    """Never collapse distinct command paths on incomplete or unsupported inputs."""
    config = _config(sys.executable)
    module = tmp_path / "example.py"
    module.write_text("value = 1")
    if change == "link":
        (tmp_path / "link").symlink_to(module)
    elif change == "startup":
        (tmp_path / "external.pth").write_text("extra")
    elif change == "writable":
        module.chmod(0o666)
    elif change == "budget":
        monkeypatch.setattr(runtime, "_MAX_BYTES", 1)
    elif change == "custom":
        config["mcp_servers"][BUILTIN_EVIDENCE_SERVER]["args"].remove("-I")
    else:
        config["mcp_servers"]["extra"] = {}
    monkeypatch.setattr(
        runtime, "_installation", lambda: ("base", "binary", runtime._package_digest(tmp_path))
    )
    assert runtime.history_runtime(config) is config


def test_installed_dependencies_are_compared_by_content(tmp_path):
    """A stable version and file size cannot hide a change to an installed dependency."""
    module = tmp_path / "dependency.py"
    module.write_text("value = 1")
    metadata = tmp_path / "dependency.dist-info"
    metadata.mkdir()
    baseline = runtime._package_digest(tmp_path)
    (metadata / "RECORD").write_text("entry point with a new shebang")
    assert runtime._package_digest(tmp_path) == baseline
    module.write_text("value = 2")
    assert runtime._package_digest(tmp_path) != baseline
