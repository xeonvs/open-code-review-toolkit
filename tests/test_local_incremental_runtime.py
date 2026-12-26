"""Exercise the local Python installation boundary without operator configuration."""

from __future__ import annotations

import sys

import pytest

from ocr_toolkit import local_incremental_runtime as runtime
from ocr_toolkit.mcp_config import BUILTIN_EVIDENCE_SERVER
from tests.test_local_continuation import _payload, _prepare


def _config(command: str) -> dict:
    """Return a synthetic isolated launch matching the built-in evidence server."""
    server = {"command": command, "args": list(runtime.HISTORY_EVIDENCE_ARGS)}
    return {"mcp_servers": {BUILTIN_EVIDENCE_SERVER: server}}


def test_checkpoint_uses_installation_only_for_the_exact_launch(tmp_path, monkeypatch):
    """Reuse a checkpoint across equivalent launches while binding settings and account."""
    monkeypatch.setattr(runtime, "_installation", lambda: ("base", "binary", "packages"))
    original = _config(sys.executable)
    cached = _config(sys.executable)
    cached["mcp_servers"][BUILTIN_EVIDENCE_SERVER]["args"] = ["-I", "-m", "ocr_toolkit.evidence"]
    assert runtime.history_runtime(cached) is cached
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


def test_history_launch_ignores_stale_timestamp_bytecode(tmp_path):
    """Prove that a same-size edit within one second cannot replay cached evidence code."""
    import os
    import py_compile
    import subprocess

    from ocr_toolkit.mcp_config import compose_mcp_servers

    module = tmp_path / "synthetic_dependency.py"
    module.write_text("value = 1")
    stamp = module.stat().st_mtime
    py_compile.compile(
        str(module), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP
    )
    module.write_text("value = 2")
    os.utime(module, (stamp, stamp))
    server = compose_mcp_servers([], history=True).payload[BUILTIN_EVIDENCE_SERVER]
    args = server["args"]
    assert args[-2:] == ["-m", "ocr_toolkit.evidence"]
    probe = "import sys; sys.path.insert(0, sys.argv[1]); import synthetic_dependency; print(synthetic_dependency.value)"
    for flags, expected in [(["-I", "-B"], "1"), (args[:-2], "2")]:
        result = subprocess.run(
            [server["command"], *flags, "-c", probe, str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        assert result.stdout.strip() == expected
