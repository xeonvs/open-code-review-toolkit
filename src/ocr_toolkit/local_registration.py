"""Bind local history to the registration enforced by a qualified OCR executable."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from ocr_toolkit import local_chatgpt, preflight
from ocr_toolkit.native_capabilities import qualified_local_review_assets

if TYPE_CHECKING:
    from ocr_toolkit.darwin_launch import DarwinOCR


@dataclass(frozen=True, slots=True)
class Registration:
    """Keep the original registration private and recheck it after session cleanup."""

    store: Path = field(repr=False)
    executable: str = field(repr=False)
    version: str
    guard: DarwinOCR | None = field(repr=False)
    identifier: str = field(repr=False)

    @classmethod
    def prepare(
        cls, store: Path, executable: str, staged: str, version: str, guard: DarwinOCR | None
    ) -> Registration | None:
        """Use metadata for legacy assets and require valid status for qualified ones."""

        if guard is not None:
            if guard.asset not in qualified_local_review_assets(version, "chatgpt_registration"):
                return None
        elif not preflight.local_review_executable_qualified(
            staged, version, "chatgpt_registration"
        ):
            return None
        return cls(store, executable, version, guard, read_identifier(store, staged, guard))

    def current(self) -> str:
        """Read the original store through a verified executable before saving history."""

        if self.guard is not None:
            return read_identifier(self.store, self.executable, self.guard)
        with tempfile.TemporaryDirectory() as directory:
            staged = preflight.stage_local_review_executable(
                self.executable, self.version, "chatgpt_registration", Path(directory)
            )
            if staged is None:
                raise ValueError("OCR registration executable changed")
            return read_identifier(self.store, staged, None)


def read_identifier(store: Path, binary: str, guard: DarwinOCR | None) -> str:
    """Accept only the opaque status response, never provider diagnostics or credentials."""

    args = ["auth", "status", "--registration-id"]
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryFile() as output:
        env = {"HOME": home, "OCR_HOME": str(store.parent.parent), "OCR_TELEMETRY_ENABLED": "false"}
        if local_chatgpt.native_store(env) != store:
            raise ValueError("OCR registration store changed")
        try:
            if guard is not None:
                with open(os.devnull, "wb") as sink:
                    code = guard.run(
                        args, cwd=home, env=env, stdout=output, stderr=sink, timeout=10
                    )
            else:
                code = subprocess.run(  # nosec B603 - staged checksum-qualified executable
                    [binary, *args],
                    cwd=home,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                ).returncode
        except subprocess.TimeoutExpired:
            raise ValueError("OCR registration check timed out") from None
        output.seek(0)
        data = output.read(66)
        if code or not re.fullmatch(rb"[0-9a-f]{64}\n", data):
            raise ValueError("OCR registration unavailable")
        return data[:-1].decode("ascii")


def verified_binding(identifier: str, binding: object, run_id: object) -> dict[str, str]:
    """Validate OCR's run-specific receipt without deriving a replacement for lost proof."""

    if not isinstance(run_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", run_id):
        raise ValueError("Invalid OCR binding run")
    digest = hashlib.sha256(f"ocr.chatgpt-binding/v1\0{identifier}\0{run_id}".encode()).hexdigest()
    if not isinstance(binding, dict) or binding != {"run_id": run_id, "sha256": digest}:
        raise ValueError("Invalid OCR registration proof")
    return binding


def manifest_binding(identifier: str, manifest: object) -> dict[str, str]:
    """Require the current run's own proof before accepting any native coverage."""

    if isinstance(manifest, dict):
        execution = manifest.get("execution")
        if isinstance(execution, dict) and execution.get("provider") == "chatgpt":
            return verified_binding(
                identifier, execution.get("chatgpt_binding"), manifest.get("run_id")
            )
    raise ValueError("Missing OCR registration proof")
