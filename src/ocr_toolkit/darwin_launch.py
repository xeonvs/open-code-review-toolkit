"""Launch local OCR at its installed path with an OS-enforced code identity."""

from __future__ import annotations

import base64
import json
import os
import signal
import socket
import subprocess
import sys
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

_HOST_CHECK_TIMEOUT = 10


class DarwinEnforcementUnavailable(OSError):
    """The host ran a known mismatched image under the requested launch constraint."""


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

    def verify_host(self) -> None:
        with open(os.devnull, "wb") as sink:
            self.run([], cwd="/", env={}, stdout=sink, stderr=sink, timeout=10, _control_only=True)

    def run(
        self,
        arguments: list[str],
        *,
        stdout: IO[Any],
        stderr: IO[Any],
        env: dict[str, str],
        cwd: str | None = None,
        timeout: float | None = None,
        _control_only: bool = False,
    ) -> int:
        # The supervisor is the session and group leader. Keep it waitable until
        # group cleanup is complete, including when either executable exits early.
        parent, peer = socket.socketpair()
        deadline = time.monotonic() + timeout if timeout is not None else None
        with parent, peer:
            request = json.dumps(
                {
                    "path": self.path,
                    "requirement": base64.b64encode(self.requirement).decode("ascii"),
                    "args": arguments,
                    "cwd": cwd or os.getcwd(),
                    "env": env,
                    "parent": os.getpid(),
                    "control_only": _control_only,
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
                        ],
                        stdin=peer.fileno(),
                        stdout=stdout,
                        stderr=stderr,
                        env={"PATH": os.defpath},
                        start_new_session=True,
                    )
                finally:
                    _restore_signal_mask(guard)
                peer.close()

                review_deadline = deadline
                deadline = (
                    min(deadline, time.monotonic() + _HOST_CHECK_TIMEOUT)
                    if deadline is not None
                    else time.monotonic() + _HOST_CHECK_TIMEOUT
                )

                def remaining() -> float | None:
                    if deadline is None:
                        return None
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError
                    return left

                try:
                    parent.settimeout(remaining())
                    parent.sendall(request)
                    parent.shutdown(socket.SHUT_WR)
                    parent.settimeout(remaining())
                    first = parent.recv(1)
                    if first == b"+":
                        deadline = review_deadline
                    status = bytearray() if first == b"+" else bytearray(first)
                    while len(status) < 64:
                        parent.settimeout(remaining())
                        part = parent.recv(64 - len(status))
                        if not part:
                            break
                        status.extend(part)
                except TimeoutError as exc:
                    if timeout is None:
                        raise OSError(
                            "Timed out confirming macOS launch constraint enforcement."
                        ) from exc
                    raise subprocess.TimeoutExpired(self.path, timeout) from exc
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
                finally:
                    try:
                        _restore_signal_mask(cleanup)
                    finally:
                        _restore_termination_handlers(previous_handlers)
            if status == b"unenforced":
                raise DarwinEnforcementUnavailable(
                    "macOS did not enforce the installed OCR identity. Local recovery stopped before OCR launch."
                )
            if status == b"unconfirmed":
                raise OSError(
                    "macOS could not confirm launch constraint enforcement. Local recovery stopped before OCR launch."
                )
            if first != b"+":
                raise OSError("macOS could not verify installed OCR launch protection")
            kind, _, code = bytes(status).partition(b":")
            if len(code) <= 10 and code.isdigit():
                if kind == b"exit" and int(code) <= 255:
                    return int(code)
                if kind in (b"launch", b"signal"):
                    raise OSError(
                        f"macOS qualified installed OCR {kind.decode()} error {int(code)}"
                    )
            raise OSError("macOS could not complete the qualified installed OCR launch")
