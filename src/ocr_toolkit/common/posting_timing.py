"""Command-scoped GitLab posting diagnostics shared by both HTTP adapters."""

from __future__ import annotations

import io
import os
import stat
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from time import monotonic
from typing import Literal

from .diagnostics import nonblocking_writer

PostingStage = Literal["snapshot", "drafts", "publish", "readback", "summary", "approval", "other"]
STAGES: tuple[PostingStage, ...] = (
    "snapshot",
    "drafts",
    "publish",
    "readback",
    "summary",
    "approval",
    "other",
)


class _Timing:
    def __init__(self) -> None:
        self.started = self.entered = monotonic()
        self.stage: PostingStage = "other"
        self.durations = dict.fromkeys(STAGES, 0.0)
        self.requests: Counter[PostingStage] = Counter()
        self.retries = 0
        self.retry_sleep = 0.0

    def enter(self, stage: PostingStage, now: float) -> None:
        self.durations[self.stage] += now - self.entered
        self.stage = stage
        self.entered = now

    def finish(self) -> str:
        now = monotonic()
        self.enter(self.stage, now)
        durations = " ".join(f"{stage}={self.durations[stage]:.1f}s" for stage in STAGES)
        requests = " ".join(f"{stage}_requests={self.requests[stage]}" for stage in STAGES)
        return (
            f"OCR posting timing: total={now - self.started:.1f}s {durations} "
            f"requests={self.requests.total()} retries={self.retries} "
            f"retry_sleep={self.retry_sleep:.1f}s {requests}\n"
        )


_ACTIVE: ContextVar[_Timing | None] = ContextVar("posting_timing", default=None)


@contextmanager
def measure_posting() -> Iterator[None]:
    """Emit one best-effort line even when the posting command fails."""

    timing = _Timing()
    token = _ACTIVE.set(timing)
    try:
        yield
    finally:
        _ACTIVE.reset(token)
        line = timing.finish()
        with suppress(AttributeError, OSError, ValueError):
            try:
                descriptor = sys.stderr.fileno()
            except (AttributeError, io.UnsupportedOperation):
                if isinstance(sys.stderr, io.StringIO) or isinstance(
                    getattr(sys.stderr, "buffer", None), io.BytesIO
                ):
                    sys.stderr.write(line)
            else:
                if not os.get_blocking(descriptor) or stat.S_ISREG(os.fstat(descriptor).st_mode):
                    os.write(descriptor, line.encode("ascii"))
                elif (writer := nonblocking_writer(descriptor)) is not None:
                    try:
                        os.write(writer, line.encode("ascii"))
                    finally:
                        os.close(writer)


@contextmanager
def posting_stage(stage: PostingStage) -> Iterator[None]:
    """Give nested operations exclusive elapsed time in their own stage."""

    timing = _ACTIVE.get()
    if timing is None or timing.stage == stage:
        yield
        return
    previous = timing.stage
    timing.enter(stage, monotonic())
    try:
        yield
    finally:
        timing.enter(previous, monotonic())


def count_gitlab_attempt(*, retry: bool = False) -> None:
    """Count one outbound HTTP attempt without keeping any request data."""

    if timing := _ACTIVE.get():
        timing.requests[timing.stage] += 1
        timing.retries += retry


@contextmanager
def measure_retry_sleep() -> Iterator[None]:
    """Account for GET backoff separately from other waits in an active stage."""

    timing = _ACTIVE.get()
    if timing is None:
        yield
        return
    started = monotonic()
    try:
        yield
    finally:
        timing.retry_sleep += monotonic() - started
