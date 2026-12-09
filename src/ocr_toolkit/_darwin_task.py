"""Private isolated macOS supervisor for a single constrained native invocation."""

from __future__ import annotations

import base64
import json
import os
import signal
import sys
import time
from importlib import import_module
from typing import Any


def _require_parent(pid: int) -> None:
    if os.getppid() != pid:
        os.killpg(os.getpid(), signal.SIGKILL)


def _run(request: dict[str, Any]) -> int | None:
    foundation = import_module("Foundation")
    task = foundation.NSTask.alloc().init()
    if not all(
        task.respondsToSelector_(selector)
        for selector in ("setStartsNewProcessGroup:", "setLaunchRequirementData:")
    ):
        return None
    if os.getpgrp() != os.getpid() or os.getsid(0) != os.getpid():
        return None
    task.setStartsNewProcessGroup_(False)
    task.setLaunchRequirementData_(base64.b64decode(request["requirement"], validate=True))
    task.setExecutableURL_(foundation.NSURL.fileURLWithPath_(request["path"]))
    task.setCurrentDirectoryURL_(foundation.NSURL.fileURLWithPath_(request["cwd"]))
    task.setArguments_(request["args"])
    task.setEnvironment_(request["env"])
    task.setStandardInput_(foundation.NSFileHandle.fileHandleWithNullDevice())
    task.setStandardOutput_(foundation.NSFileHandle.fileHandleWithStandardOutput())
    task.setStandardError_(foundation.NSFileHandle.fileHandleWithStandardError())
    started, _ = task.launchAndReturnError_(None)
    if started:
        while task.isRunning():
            _require_parent(request["parent"])
            time.sleep(0.05)
        task.waitUntilExit()
        if task.terminationReason() == foundation.NSTaskTerminationReasonExit:
            return int(task.terminationStatus())
    return None


def main() -> None:
    receipt = int(sys.argv[1])
    os.set_inheritable(receipt, False)
    parent = os.getppid()
    try:
        request = json.load(sys.stdin.buffer)
        parent = request["parent"]
        if os.getpgrp() != os.getpid() or os.getsid(0) != os.getpid():
            return
        _require_parent(parent)
        status = _run(request)
    except Exception:
        status = None
    try:
        os.write(receipt, b"failed" if status is None else str(status).encode("ascii"))
    except BrokenPipeError:
        if os.getpgrp() == os.getpid():
            os.killpg(os.getpid(), signal.SIGKILL)
        return
    os.close(receipt)
    # Pin the group while the parent disposes of any surviving native helpers.
    while True:
        _require_parent(parent)
        time.sleep(0.1)


if __name__ == "__main__":
    main()
