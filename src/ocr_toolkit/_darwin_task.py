"""Private isolated macOS supervisor for a single constrained native invocation."""

from __future__ import annotations

import base64
import json
import os
import signal
import socket
import sys
import time
from importlib import import_module
from typing import Any


def _require_parent(pid: int) -> None:
    if os.getppid() != pid:
        os.killpg(os.getpid(), signal.SIGKILL)


def _run(request: dict[str, Any]) -> bytes:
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
    task.setLaunchRequirementData_(base64.b64decode(request["requirement"], validate=True))
    task.setExecutableURL_(foundation.NSURL.fileURLWithPath_(request["path"]))
    task.setCurrentDirectoryURL_(foundation.NSURL.fileURLWithPath_(request["cwd"]))
    task.setArguments_(request["args"])
    task.setEnvironment_(request["env"])
    task.setStandardInput_(foundation.NSFileHandle.fileHandleWithNullDevice())
    task.setStandardOutput_(foundation.NSFileHandle.fileHandleWithStandardOutput())
    task.setStandardError_(foundation.NSFileHandle.fileHandleWithStandardError())
    started, error = task.launchAndReturnError_(None)
    if started:
        while task.isRunning():
            _require_parent(request["parent"])
            time.sleep(0.05)
        task.waitUntilExit()
        if task.terminationReason() == foundation.NSTaskTerminationReasonExit:
            return f"exit:{int(task.terminationStatus())}".encode()
        return f"signal:{int(task.terminationStatus())}".encode()
    return f"launch:{int(error.code()) if error else 0}".encode()


def main() -> None:
    if os.getpgrp() != os.getpid() or os.getsid(0) != os.getpid():
        return
    parent = os.getppid()
    with socket.socket(fileno=os.dup(sys.stdin.fileno())) as channel:
        try:
            request = json.load(sys.stdin.buffer)
            parent = request["parent"]
            _require_parent(parent)
            status = _run(request)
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
