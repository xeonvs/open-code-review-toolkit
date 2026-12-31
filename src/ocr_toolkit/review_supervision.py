"""Supervise a native GitLab review while checking its publishability."""

from __future__ import annotations

import math
import os
import select
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import closing
from typing import IO, Any

from ocr_toolkit.review_signals import (
    _block_termination_signals,
    _install_termination_handlers,
    _restore_signal_mask,
    _restore_termination_handlers,
)

_EXIT_CHECK_INTERVAL = 0.05
_CLEANUP_TIMEOUT = 5.0


class ReviewStopped(Exception):
    """The review was interrupted because its captured GitLab state was stale."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _watch_until_exit(
    wait: Callable[[float], bool], interval: float, poll: Callable[[], str | None]
) -> str | None:
    next_check = time.monotonic() + interval
    while not wait(max(0.0, next_check - time.monotonic())):
        now = time.monotonic()
        if now >= next_check:
            next_check = now + interval
            reason = poll()
            if reason is not None:
                return reason
    return None


def _wait_for_review(pid: int, interval: float, poll: Callable[[], str | None]) -> str | None:
    # Keep the leader waitable until cleanup, so its process group ID cannot be reused.
    if sys.platform == "darwin":
        # kqueue can observe an exit even on macOS Python 3.12, which lacks waitid.
        with closing(select.kqueue()) as queue:
            event = select.kevent(
                pid,
                filter=select.KQ_FILTER_PROC,
                flags=select.KQ_EV_ADD,
                fflags=select.KQ_NOTE_EXIT,
            )
            try:
                queue.control([event], 0, 0)
            except ProcessLookupError:
                return None  # The leader exited before registration.

            def notified(wait: float) -> bool:
                events = queue.control(None, 1, wait)
                if not events:
                    return False
                notice = events[0]
                if (
                    notice.ident != pid
                    or notice.flags & select.KQ_EV_ERROR
                    or not (notice.fflags & select.KQ_NOTE_EXIT)
                ):
                    raise OSError("Unexpected OCR process notification")
                return True

            return _watch_until_exit(notified, interval, poll)
    else:

        def wait_for_exit(timeout: float) -> bool:
            time.sleep(min(_EXIT_CHECK_INTERVAL, timeout))
            return os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None

        return _watch_until_exit(wait_for_exit, interval, poll)


def _stop_group(child: subprocess.Popen[bytes], *, exit_observed: bool) -> int:
    cleanup = _block_termination_signals()
    try:
        timeout = _CLEANUP_TIMEOUT
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            if sys.platform != "darwin":
                raise
            # XNU can post NOTE_EXIT before the leader becomes waitable.
            # EPERM alone is not exit evidence during cancellation or errors.
            if not exit_observed:
                timeout = 0
        try:
            return child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            raise OSError("OCR process group cleanup could not be verified") from None
    finally:
        _restore_signal_mask(cleanup)


def run_supervised_review(
    command: list[str],
    *,
    stdout: IO[Any],
    stderr: IO[Any],
    env: dict[str, str],
    interval: float,
    poll: Callable[[], str | None],
) -> int:
    """Run OCR with file-backed output and a bounded freshness read at each interval.

    The callback returns None for fresh or unavailable reads and a closed reason for
    a proven stale review. Its network timeouts belong to the GitLab client.
    """
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError("review supervision interval must be finite and positive")

    child: subprocess.Popen[bytes] | None = None
    exit_observed = False
    handlers = _install_termination_handlers()
    try:
        try:
            # Defer Python cancellation across spawn without making OCR or its
            # MCP children inherit blocked termination signals.
            launch = _block_termination_signals(block_delivery=False)
            try:
                child = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=stdout,
                    stderr=stderr,
                    env=env,
                    start_new_session=True,
                )
            finally:
                _restore_signal_mask(launch)
            reason = _wait_for_review(child.pid, interval, poll)
            exit_observed = reason is None
        finally:
            if child is not None:
                code = _stop_group(child, exit_observed=exit_observed)
    finally:
        _restore_termination_handlers(handlers)

    # A review that completed during the GitLab read keeps its native exit code.
    # The publication-time freshness checks still decide whether it can be posted.
    if reason is not None and code == -signal.SIGKILL:
        raise ReviewStopped(reason)
    return code
