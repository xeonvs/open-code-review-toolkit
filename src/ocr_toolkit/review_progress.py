"""Emit bounded toolkit-only progress independently of OCR output and admission."""

from __future__ import annotations

import io
import os
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO, get_args

from ocr_toolkit.common.diagnostics import nonblocking_writer
from ocr_toolkit.evidence.actions import read_receipt_snapshot
from ocr_toolkit.reporting.model import FailureStage
from ocr_toolkit.review_range import ReviewRange
from ocr_toolkit.review_trace import FileCheckpoints, NativeTraceSource

HEARTBEAT_SECONDS = 30.0
MAX_PROGRESS_MESSAGES = 120
_MILESTONES = {"evidence", "subprocess", "cleanup", "reporting"}


def progress_enabled(value: str) -> bool:
    """Parse the explicit progress switch without printing operator input."""

    normalized = value.strip().lower()
    if normalized not in {"", "false", "true"}:
        raise ValueError("OCR_REVIEW_PROGRESS must be true, false, or empty")
    return normalized != "false"


@dataclass(frozen=True, slots=True)
class FileProgress:
    """Bind the native session to the verified selection for this dispatch."""

    home: Path
    repository: Path
    review_range: ReviewRange
    selected: frozenset[str]

    def snapshot(self) -> FileCheckpoints | None:
        """Release the session handle on each tick, including during cleanup."""

        try:
            with closing(NativeTraceSource(self.home, self.repository, self.review_range)) as trace:
                return trace.file_checkpoints(self.selected)
        except (OSError, ValueError, RuntimeError):
            return None


@dataclass(frozen=True, slots=True)
class NativeProgress:
    """Optional counts from preview, toolkit evidence and native checkpoints."""

    receipt: Path
    selected_files: int | None
    analysis: bool
    files: FileProgress | None = None

    def completed_calls(self) -> int | None:
        try:
            snapshot = read_receipt_snapshot(self.receipt)
        except (OSError, ValueError, RecursionError):
            return None
        return sum(snapshot["completed"].values()) if snapshot is not None else None


class ReviewProgress:
    """Own one timer and a bounded stream of closed toolkit phase labels."""

    def __init__(self, stream: TextIO, *, interval: float = HEARTBEAT_SECONDS) -> None:
        if interval <= 0:
            raise ValueError("progress interval must be positive")
        self._stream = stream
        self._interval = interval
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._stage: FailureStage = "configuration"
        self._messages = 0
        self._thread: threading.Thread | None = None
        self._owned_descriptor: int | None = None
        self._started = self._entered = time.monotonic()
        self._native: NativeProgress | None = None
        self._last_files: FileCheckpoints | None = None

    def start(self) -> None:
        """Start optional observation; resource failures cannot reject a review."""

        if self._thread is not None or self._stop.is_set():
            return
        self.phase("configuration")
        if self._stop.is_set():
            return
        thread = threading.Thread(target=self._heartbeat, name="ocr-review-progress", daemon=True)
        try:
            thread.start()
        except (RuntimeError, OSError):
            self._stop.set()
            return
        self._thread = thread

    def _write_descriptor(self, descriptor: int, encoded: bytes) -> bool:
        """Write one optional record only through a nonblocking descriptor.

        ``dup()`` and common ``/dev/fd`` reopens may share the caller's
        open-file status flags. Linux procfs can open a separate writer to
        the same pipe. Never set flags on an inherited descriptor.
        """

        if not os.get_blocking(descriptor):
            return os.write(descriptor, encoded) == len(encoded)
        if self._owned_descriptor is None:
            self._owned_descriptor = nonblocking_writer(descriptor)
            if self._owned_descriptor is None:
                return False
        return os.write(self._owned_descriptor, encoded) == len(encoded)

    def _write(self, message: str) -> bool:
        """Never fall back to a potentially blocking stream write."""

        try:
            descriptor = self._stream.fileno()
        except (AttributeError, io.UnsupportedOperation):
            if not isinstance(self._stream, io.StringIO):
                return False
            self._stream.write(message)
            self._stream.flush()
            return True
        return self._write_descriptor(descriptor, message.encode("ascii"))

    def _emit_locked(self, *, waiting: bool, calls: int | None = None) -> None:
        if self._stop.is_set():
            return
        now = time.monotonic()
        prefix = "waiting " if waiting else ""
        message = f"OCR progress: {prefix}phase={self._stage} elapsed={int(now - self._started)}s"
        if waiting:
            message += f" phase_elapsed={int(now - self._entered)}s"
        if self._native is not None:
            message += " task=review+analysis" if self._native.analysis else " task=review"
            if self._native.selected_files is not None:
                message += f" selected_files={self._native.selected_files}"
            if calls is not None:
                message += f" evidence_calls={calls}"
        self._send_locked(message)

    def _send_locked(self, message: str) -> None:
        """Share the output budget and transport failure policy across record types."""

        if self._stop.is_set():
            return
        try:
            if not self._write(message + "\n"):
                self._stop.set()
                return
        except (OSError, ValueError):
            self._stop.set()
            return
        self._messages += 1
        if self._messages >= MAX_PROGRESS_MESSAGES:
            self._stop.set()

    def phase(self, stage: FailureStage, *, native: NativeProgress | None = None) -> None:
        """Announce milestones and track shorter internal checks for slow waits."""

        if stage not in get_args(FailureStage):
            return
        with self._lock:
            if self._stop.is_set() or (self._messages and stage == self._stage):
                return
            self._stage = stage
            self._entered = time.monotonic()
            self._native = native
            self._last_files = None
            if not self._messages or stage in _MILESTONES:
                self._emit_locked(waiting=False)

    def _tick(self) -> None:
        # Never hold the phase lock over a receipt read or attribute stale
        # observations to a later stage.
        with self._lock:
            observed = self._native
        calls = observed.completed_calls() if observed is not None else None
        files = observed.files if observed else None
        counts = files.snapshot() if files else None
        with self._lock:
            if observed is self._native:
                self._emit_locked(waiting=True, calls=calls)
                if files and counts and counts != self._last_files:
                    self._last_files = counts
                    self._send_locked(
                        f"OCR file checkpoints: selected={len(files.selected)} done={counts.done}"
                        f" reused={counts.reused} failed={counts.failed}"
                    )

    def _heartbeat(self) -> None:
        while not self._stop.wait(self._interval):
            self._tick()

    def close(self) -> None:
        """Stop writes even when a daemon is still waiting for a receipt read."""

        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=0.25)
            self._thread = None
        with self._lock:
            if self._owned_descriptor is not None:
                try:
                    os.close(self._owned_descriptor)
                except OSError:
                    pass
                self._owned_descriptor = None
