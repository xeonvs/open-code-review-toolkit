"""Identify a trusted installed evidence server independently of its venv name."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
import sysconfig
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ocr_toolkit.mcp_config import BUILTIN_EVIDENCE_SERVER, HISTORY_EVIDENCE_ARGS

# Installer bookkeeping includes script shebangs, local wheel URLs and build times.
_INSTALLER_FILES = {"RECORD", "direct_url.json", "uv_cache.json"}
_MAX_ENTRIES = 12_000
_MAX_BYTES = 256 * 1024 * 1024


def _raise_walk_error(error: OSError) -> None:
    """Never use a partial package tree as evidence of equivalence."""
    raise error


def _trusted_entry(info: os.stat_result) -> bool:
    """Require a local owner and reject symlinks and shared write access."""
    return (
        info.st_uid in (0, os.getuid())
        and not info.st_mode & 0o022
        and not stat.S_ISLNK(info.st_mode)
    )


def _package_digest(root: Path) -> str:
    """Hash installed names and actual contents, excluding generated installation records."""
    digest = hashlib.sha256()
    remaining = _MAX_BYTES
    entries = 0
    for directory, dirs, files, parent in os.fwalk(root, onerror=_raise_walk_error):
        entries += len(dirs) + len(files)
        if entries > _MAX_ENTRIES:
            raise ValueError("large installation")
        relative = Path(directory).relative_to(root)
        dirs.sort()
        for name in dirs + sorted(files):
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if not _trusted_entry(info):
                raise ValueError("untrusted package entry")
            path = relative / name
            if stat.S_ISDIR(info.st_mode):
                if name != "__pycache__":
                    digest.update(b"D" + os.fsencode(path) + b"\0")
                continue
            if (
                not stat.S_ISREG(info.st_mode)
                or name.endswith(".pth")
                or name == "sitecustomize.py"
            ):
                raise ValueError("unsupported package layout")
            if relative.name == "__pycache__" and name.endswith(".pyc"):
                continue
            if (
                len(relative.parts) == 1
                and relative.name.endswith(".dist-info")
                and name in _INSTALLER_FILES
            ):
                continue
            remaining -= info.st_size
            if remaining < 0:
                raise ValueError("large installation")
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, "rb") as stream:
                if not os.path.samestat(info, os.fstat(fd)):
                    raise ValueError("package entry changed")
                content = hashlib.sha256()
                left = info.st_size
                while left:
                    block = stream.read(min(left, 1024 * 1024))
                    if not block:
                        raise ValueError("truncated package entry")
                    content.update(block)
                    left -= len(block)
                if stream.read(1) or os.fstat(fd).st_ctime_ns != info.st_ctime_ns:
                    raise ValueError("package contents changed")
            digest.update(b"F" + os.fsencode(path) + b"\0" + content.digest())
    return digest.hexdigest()


def _installation() -> tuple[int, int, str, str, str] | None:
    """Accept an isolated wheel using the same physical base Python installation."""
    prefix = Path(sys.prefix)
    packages = Path(sysconfig.get_path("purelib"))
    if (
        sys.prefix == sys.base_prefix
        or Path(sys.executable).parent != prefix / "bin"
        or not packages.is_relative_to(prefix)
        or packages != Path(sysconfig.get_path("platlib"))
        or packages.resolve(strict=True) != packages
        or Path(__file__) != packages / "ocr_toolkit" / "local_incremental_runtime.py"
        or not _trusted_entry(packages.stat())
        or not (packages / "ocr_toolkit" / "evidence" / "__main__.py").is_file()
    ):
        return None
    settings = prefix / "pyvenv.cfg"
    info = settings.lstat()
    if (
        not _trusted_entry(prefix.lstat())
        or not _trusted_entry((prefix / "bin").lstat())
        or not _trusted_entry(info)
        or not stat.S_ISREG(info.st_mode)
        or info.st_size > 16_384
    ):
        return None
    config = settings.read_text(encoding="utf-8").lower().splitlines()
    system = [
        row.strip() for row in config if row.strip().startswith("include-system-site-packages")
    ]
    if system != ["include-system-site-packages = false"]:
        return None
    interpreter = Path(sys.executable).resolve(strict=True)
    base = Path(sys.base_prefix).stat()
    binary_info = interpreter.stat()
    if (
        not _trusted_entry(binary_info)
        or not stat.S_ISREG(binary_info.st_mode)
        or binary_info.st_size > _MAX_BYTES
    ):
        return None
    with interpreter.open("rb") as stream:
        binary = hashlib.file_digest(stream, "sha256").hexdigest()
    return base.st_dev, base.st_ino, sys.version, binary, _package_digest(packages)


def history_runtime(config: Mapping[str, Any]) -> Mapping[str, Any]:
    """Normalize only the isolated built-in launch in a private history comparison."""
    servers = config.get("mcp_servers")
    if not isinstance(servers, dict) or set(servers) != {BUILTIN_EVIDENCE_SERVER}:
        return config
    server = servers[BUILTIN_EVIDENCE_SERVER]
    if (
        not isinstance(server, dict)
        or server.get("command") != sys.executable
        or not isinstance(args := server.get("args"), list)
        or tuple(args[: len(HISTORY_EVIDENCE_ARGS)]) != HISTORY_EVIDENCE_ARGS
    ):
        return config
    try:
        installation = _installation()
    except (OSError, ValueError, RecursionError, RuntimeError):
        return config
    if installation is None:
        return config
    normalized = {**server, "command": {"installed_python_v1": installation}}
    return {**config, "mcp_servers": {BUILTIN_EVIDENCE_SERVER: normalized}}
