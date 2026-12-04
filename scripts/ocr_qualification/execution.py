"""Isolated OCR execution and controlled temporary Git repositories."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from . import core


def _run(
    command: list[str], *, cwd: Path, env: dict[str, str] | None = None, timeout: int = 60
) -> str:
    try:
        completed = subprocess.run(  # nosec B603
            command,
            cwd=cwd,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.CalledProcessError as exc:
        # Pytest puts failure details on stdout. Both streams are private;
        # public qualification prints only the closed probe identifiers.
        detail = "\n".join(
            f"{name}: {excerpt[-1000:]}"
            for name, stream in (("stderr", exc.stderr), ("stdout", exc.stdout))
            if (excerpt := (stream or "").strip())
        )
        raise core.CompatibilityError(
            f"contract command failed: {' '.join(command)}: exit {exc.returncode}: {detail}"
        ) from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise core.CompatibilityError(
            f"contract command failed: {' '.join(command)}: {exc}"
        ) from exc
    return completed.stdout


def _isolated_probe_environment(home: Path) -> dict[str, str]:
    """Return a private OCR/Git environment independent of operator configuration."""

    home.mkdir(mode=0o700)
    temp = home / "tmp"
    temp.mkdir(mode=0o700)
    git = shutil.which("git")
    if git is None or not Path(git).is_absolute():
        core._fail("qualification requires an absolute Git executable")
    return {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "HOME": str(home),
        "LANG": "C",
        "LC_ALL": "C",
        "NO_PROXY": "127.0.0.1,localhost",
        "PATH": os.pathsep.join((str(Path(git).parent), os.defpath)),
        "TMPDIR": str(temp),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
    }


def _synthetic_repo(
    directory: Path,
    env: dict[str, str],
    *,
    source_path: str = "example.py",
    baseline: str = "def value():\n    return 1\n",
    changed: str = "def value():\n    return 2\n",
    context_files: dict[str, str] | None = None,
) -> tuple[Path, str, str]:
    """Create an immutable two-commit fixture under isolated Git configuration."""

    repo = directory / "synthetic-review"
    repo.mkdir()
    _run(["git", "init", "--initial-branch=main"], cwd=repo, env=env)
    _run(["git", "config", "user.name", "Synthetic Reviewer"], cwd=repo, env=env)
    _run(["git", "config", "user.email", "reviewer@example.com"], cwd=repo, env=env)
    target = repo / source_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(baseline, encoding="utf-8")
    for path, content in (context_files or {}).items():
        context = repo / path
        context.parent.mkdir(parents=True, exist_ok=True)
        context.write_text(content, encoding="utf-8")
    _run(["git", "add", source_path, *(context_files or {})], cwd=repo, env=env)
    _run(["git", "commit", "-m", "baseline"], cwd=repo, env=env)
    base = _run(["git", "rev-parse", "HEAD"], cwd=repo, env=env).strip()
    target.write_text(changed, encoding="utf-8")
    _run(["git", "add", source_path], cwd=repo, env=env)
    _run(["git", "commit", "-m", "change value"], cwd=repo, env=env)
    head = _run(["git", "rev-parse", "HEAD"], cwd=repo, env=env).strip()
    return repo, base, head
