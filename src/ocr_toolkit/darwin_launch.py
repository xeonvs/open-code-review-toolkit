"""Launch local OCR at its installed path with an OS-enforced code identity."""

from __future__ import annotations

import base64
import json
import os
import selectors
import signal
import subprocess
import sys
from contextlib import ExitStack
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
        task = foundation.NSTask.alloc().init()
        return all(
            task.respondsToSelector_(selector)
            for selector in ("setLaunchRequirementData:", "setStartsNewProcessGroup:")
        )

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
        # The supervisor is the session and group leader. Keep it waitable until
        # group cleanup is complete, including when either executable exits early.
        with ExitStack() as stack:
            read_fd, write_fd = os.pipe()
            receipt = stack.enter_context(os.fdopen(read_fd, "rb"))
            sender = stack.enter_context(os.fdopen(write_fd, "wb"))
            request = json.dumps(
                {
                    "path": self.path,
                    "requirement": base64.b64encode(self.requirement).decode("ascii"),
                    "args": arguments,
                    "cwd": cwd or os.getcwd(),
                    "env": env,
                    "parent": os.getpid(),
                }
            ).encode()
            child = None
            previous_handlers: dict[int, object] = {}
            guard = _block_termination_signals()
            try:
                try:
                    previous_handlers = _install_termination_handlers()
                    child = subprocess.Popen(
                        [
                            sys.executable,
                            "-I",
                            str(Path(__file__).with_name("_darwin_task.py")),
                            str(write_fd),
                        ],
                        stdin=subprocess.PIPE,
                        stdout=stdout,
                        stderr=stderr,
                        pass_fds=(write_fd,),
                        env={"PATH": os.defpath},
                        start_new_session=True,
                    )
                finally:
                    _restore_signal_mask(guard)
                assert child.stdin is not None
                with child.stdin:
                    child.stdin.write(request)
                sender.close()
                with selectors.DefaultSelector() as selector:
                    selector.register(receipt, selectors.EVENT_READ)
                    if not selector.select(timeout):
                        raise subprocess.TimeoutExpired(self.path, timeout)
                    status = os.read(read_fd, 8)
            finally:
                cleanup = _block_termination_signals()
                try:
                    if child is not None:
                        try:
                            os.killpg(child.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        finally:
                            child.wait()
                            if child.stdin is not None:
                                child.stdin.close()
                finally:
                    _restore_termination_handlers(previous_handlers)
                    _restore_signal_mask(cleanup)
            if not status.isdigit():
                raise OSError(
                    "macOS could not complete the qualified installed OCR launch; verify the installed executable"
                )
            return int(status)
