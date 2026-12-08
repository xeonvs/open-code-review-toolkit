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
from ocr_toolkit.review_signals import (
    _block_termination_signals,
    _install_termination_handlers,
    _restore_signal_mask,
    _restore_termination_handlers,
)


@dataclass(frozen=True)
class DarwinOCR:
    path: str
    version: str
    asset: tuple[int, str]
    requirement: bytes

    @staticmethod
    def available() -> bool:
        try:
            foundation = import_module("Foundation")
        except ImportError:
            return False
        return bool(foundation.NSTask.instancesRespondToSelector_("setLaunchRequirementData:"))

    @classmethod
    def identify(cls, path: str) -> DarwinOCR | None:
        inventory = json.loads(
            files("ocr_toolkit").joinpath("_darwin_launch_requirements.json").read_bytes()
        )
        candidates = frozenset(
            (item["size"], digest)
            for digest, item in inventory.items()
            if item["version"] in preflight.SUPPORTED_OCR_VERSIONS
        )
        asset = preflight.match_local_review_asset(path, candidates)
        if asset is None:
            return None
        record = inventory[asset[1]]
        return cls(
            path, record["version"], asset, base64.b64decode(record["requirement"], validate=True)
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
        owned_group = None
        previous_handlers = _install_termination_handlers()
        try:
            started, error = task.launchAndReturnError_(None)
            if not started:
                code = int(error.code()) if error is not None else 0
                raise OSError(
                    f"macOS could not launch the qualified installed OCR executable (error {code})"
                )
            pid = task.processIdentifier()
            try:
                if os.getpgid(pid) == pid:
                    owned_group = pid
            except ProcessLookupError:
                pass  # Short probes may already have exited.
            deadline = time.monotonic() + timeout if timeout is not None else None
            while task.isRunning():
                if deadline is not None and time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(self.path, timeout)
                time.sleep(0.1)
            task.waitUntilExit()
            if task.terminationReason() == foundation.NSTaskTerminationReasonUncaughtSignal:
                raise OSError(
                    "macOS terminated the qualified OCR launch; verify the installed executable"
                )
            return int(task.terminationStatus())
        except BaseException:
            mask = _block_termination_signals()
            try:
                running = task.isRunning()
                try:
                    if owned_group is not None:
                        os.killpg(owned_group, signal.SIGKILL)
                    elif running:
                        pid = task.processIdentifier()
                        if os.getpgid(pid) == pid:
                            os.killpg(pid, signal.SIGKILL)
                        else:
                            os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if running:
                    task.waitUntilExit()
            finally:
                _restore_signal_mask(mask)
            raise
        finally:
            _restore_termination_handlers(previous_handlers)
