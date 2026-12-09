"""Private isolated macOS supervisor for a single constrained native invocation."""

from __future__ import annotations

import base64
import json
import os
import signal
import socket
import subprocess
import sys
import time
from importlib import import_module
from typing import Any


def _require_parent(pid: int) -> None:
    if os.getppid() != pid:
        os.killpg(os.getpid(), signal.SIGKILL)


def _launch(request: dict[str, Any], *, probe: bool = False) -> bytes:
    foundation = import_module("Foundation")
    task = foundation.NSTask.alloc().init()
    if not all(
        task.respondsToSelector_(selector)
        for selector in ("setStartsNewProcessGroup:", "setLaunchRequirementData:")
    ):
        return b"setup"
    if os.getpgrp() != os.getpid() or os.getsid(0) != os.getpid():
        return b"setup"
    task.setStartsNewProcessGroup_(False)
    if request["requirement"] is not None:
        task.setLaunchRequirementData_(base64.b64decode(request["requirement"], validate=True))
    task.setExecutableURL_(foundation.NSURL.fileURLWithPath_(request["path"]))
    task.setCurrentDirectoryURL_(foundation.NSURL.fileURLWithPath_(request["cwd"]))
    task.setArguments_(request["args"])
    task.setEnvironment_(request["env"])
    task.setStandardInput_(foundation.NSFileHandle.fileHandleWithNullDevice())
    null = foundation.NSFileHandle.fileHandleWithNullDevice()
    task.setStandardOutput_(
        null if probe else foundation.NSFileHandle.fileHandleWithStandardOutput()
    )
    task.setStandardError_(null if probe else foundation.NSFileHandle.fileHandleWithStandardError())
    started, error = task.launchAndReturnError_(None)
    if started:
        deadline = time.monotonic() + 2 if probe else None
        while task.isRunning():
            if deadline is not None and time.monotonic() >= deadline:
                return b"setup"
            _require_parent(request["parent"])
            time.sleep(0.05)
        task.waitUntilExit()
        if task.terminationReason() == foundation.NSTaskTerminationReasonExit:
            return f"exit:{int(task.terminationStatus())}".encode()
        return f"signal:{int(task.terminationStatus())}".encode()
    return f"launch:{int(error.code()) if error else 0}".encode()


def _kernel_enforcement() -> bytes:
    """Read AMFI's active policy from the sealed system, independent of child exit status."""
    result = subprocess.run(
        [
            "/usr/sbin/sysctl",
            "-n",
            "security.mac.amfi.launch_constraints_enforced",
            "security.mac.amfi.launch_constraints_3rd_party_allowed",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={},
        cwd="/",
        timeout=2,
        check=False,
    )
    flags = result.stdout.splitlines()
    if result.returncode or len(flags) != 2 or any(flag not in (b"0", b"1") for flag in flags):
        return b"unconfirmed"
    return b"ok" if flags == [b"1", b"1"] else b"unenforced"


def _run(request: dict[str, Any], channel: socket.socket) -> bytes:
    # Exercise the same Foundation launcher and requirement inside this supervisor.
    # Only the sealed system control receives these fixed, non-review inputs.
    if not request.get("requirement"):
        return b"setup"
    policy = _kernel_enforcement()
    if policy != b"ok":
        return policy
    control = dict(
        path="/usr/bin/printf",
        args=["%s", "control"],
        cwd="/",
        env={},
        requirement=None,
        parent=request["parent"],
    )
    if _launch(control, probe=True) != b"exit:0":
        return b"unconfirmed"
    control["requirement"] = request["requirement"]
    negative = _launch(control, probe=True)
    if negative == b"exit:0":
        return b"unenforced"
    if negative != b"signal:9":
        return b"unconfirmed"
    channel.sendall(b"+")  # The parent can now apply the review deadline.
    if request.get("control_only"):
        return b"exit:0"
    return _launch(request)


def main() -> None:
    if os.getpgrp() != os.getpid() or os.getsid(0) != os.getpid():
        return
    parent = os.getppid()
    with socket.socket(fileno=os.dup(sys.stdin.fileno())) as channel:
        try:
            request = json.load(sys.stdin.buffer)
            parent = request["parent"]
            _require_parent(parent)
            status = _run(request, channel)
        except Exception:
            status = b"setup"
        try:
            channel.sendall(status)
            channel.shutdown(socket.SHUT_WR)
        except OSError:
            os.killpg(os.getpid(), signal.SIGKILL)
    # Pin the group while the parent disposes of any surviving native helpers.
    while True:
        _require_parent(parent)
        time.sleep(0.1)


if __name__ == "__main__":
    main()
