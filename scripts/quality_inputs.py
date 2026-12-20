"""Fingerprint local coverage inputs without logging paths or writing a manifest."""

import hashlib
import os
import stat
from pathlib import Path


def fingerprint() -> str:
    digest = hashlib.sha256()
    files = [Path("pyproject.toml"), Path("uv.lock")]
    for root in ("src", "tests", "scripts"):
        for directory, children, names in Path(root).walk(on_error=raise_error):
            children[:] = sorted(
                child
                for child in children
                if child not in {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
            )
            files.extend(
                directory / name for name in sorted(names) if not name.endswith((".pyc", ".pyo"))
            )
    for path in files:
        # Hatch regenerates this ignored file during the installed wheel tests.
        if path == Path("src/ocr_toolkit/_version.py"):
            continue
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("unexpected quality input")
        digest.update(os.fsencode(path) + b"\0")
        # Include file identity and change time to catch an edit followed by a revert.
        digest.update(f"{before.st_ino}:{before.st_ctime_ns}:{before.st_size}:".encode())
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()


def raise_error(error: OSError) -> None:
    raise error


if __name__ == "__main__":
    try:
        print(fingerprint())
    except (OSError, ValueError):
        raise SystemExit(
            "Cannot verify quality inputs. Check the source, scripts and tests."
        ) from None
