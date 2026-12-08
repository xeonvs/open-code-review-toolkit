"""Launch local OCR at its installed path with an OS-enforced code identity."""

from __future__ import annotations

import base64
import json
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from importlib import import_module
from importlib.resources import files
from pathlib import Path
from typing import IO, Any

from ocr_toolkit import preflight
from ocr_toolkit.native_capabilities import NativeCapability, qualified_local_review_assets


@dataclass(frozen=True)
class DarwinOCR:
    path: str
    version: str
    asset: tuple[int, str]
    requirement: bytes

    @classmethod
    def qualify(cls, path: str, capability: NativeCapability) -> DarwinOCR | None:
        requirements = json.loads(
            files("ocr_toolkit").joinpath("_darwin_launch_requirements.json").read_bytes()
        )
        candidates = {
            asset: version
            for version in preflight.SUPPORTED_OCR_VERSIONS
            for asset in qualified_local_review_assets(version, capability)
            if asset[1] in requirements
        }
        asset = preflight._check_local_review_asset(path, frozenset(candidates))
        if asset is None:
            return None
        return cls(
            path, candidates[asset], asset, base64.b64decode(requirements[asset[1]], validate=True)
        )

    def run(
        self,
        arguments: list[str],
        *,
        stdout: IO[Any],
        stderr: IO[Any],
        env: dict[str, str],
        cwd: str | None = None,
        timeout: float | None = None,
    ) -> int:
        # Import only on the macOS launch path. PyObjC exposes Apple's public NSTask API.
        foundation = import_module("Foundation")
        task = foundation.NSTask.alloc().init()
        if not task.respondsToSelector_("setLaunchRequirementData:"):
            raise OSError("Protected local OCR launch requires macOS 14.4 or newer")
        task.setLaunchRequirementData_(self.requirement)
        task.setExecutableURL_(foundation.NSURL.fileURLWithPath_(self.path))
        task.setArguments_(arguments)
        task.setCurrentDirectoryURL_(foundation.NSURL.fileURLWithPath_(cwd or str(Path.cwd())))
        task.setEnvironment_(env)
        handles = foundation.NSFileHandle
        task.setStandardInput_(handles.fileHandleWithNullDevice())
        task.setStandardOutput_(
            handles.alloc().initWithFileDescriptor_closeOnDealloc_(stdout.fileno(), False)
        )
        task.setStandardError_(
            handles.alloc().initWithFileDescriptor_closeOnDealloc_(stderr.fileno(), False)
        )
        started, _error = task.launchAndReturnError_(None)
        if not started:
            raise OSError("macOS could not launch the qualified installed OCR executable")
        deadline = time.monotonic() + timeout if timeout is not None else None
        try:
            while task.isRunning():
                if deadline is not None and time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(self.path, timeout)
                time.sleep(0.1)
            task.waitUntilExit()
        finally:
            if task.isRunning():
                try:
                    os.kill(task.processIdentifier(), signal.SIGKILL)
                except ProcessLookupError:
                    pass
                task.waitUntilExit()
        if task.terminationReason() == foundation.NSTaskTerminationReasonUncaughtSignal:
            raise OSError(
                "macOS terminated the qualified OCR launch; verify the installed executable"
            )
        return int(task.terminationStatus())
