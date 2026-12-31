"""Defer review cancellation across owned cleanup and replay it afterwards."""

from __future__ import annotations

import signal
import threading
from contextvars import ContextVar, Token
from dataclasses import dataclass


class ReviewRunnerError(Exception):
    """OCR execution or result admission failed safely."""


_DEFERRED_TERMINATION: ContextVar[list[int] | None] = ContextVar(
    "deferred_review_termination", default=None
)


def _interrupt_review(signum: int, _frame: object) -> None:
    deferred = _DEFERRED_TERMINATION.get()
    if deferred is None:
        raise ReviewRunnerError(f"OCR review interrupted by signal {signum}")
    if not deferred:
        deferred.append(signum)


def _install_termination_handlers() -> dict[int, object]:
    """Translate default process termination into an unwind through private cleanup."""

    if threading.current_thread() is not threading.main_thread():
        return {}
    previous_handlers: dict[int, object] = {}

    for signum in (signal.SIGINT, signal.SIGTERM):
        previous = signal.getsignal(signum)
        if previous not in {signal.SIG_DFL, signal.default_int_handler}:
            continue
        try:
            signal.signal(signum, _interrupt_review)
        except (OSError, ValueError):
            continue
        previous_handlers[int(signum)] = previous
    return previous_handlers


def _restore_termination_handlers(previous_handlers: dict[int, object]) -> None:
    """Restore every process handler replaced for one review invocation."""

    for signum, previous in previous_handlers.items():
        try:
            signal.signal(signum, previous)  # type: ignore[arg-type]
        except (OSError, ValueError):
            # Cleanup must still run if the host changes signal ownership mid-review.
            continue


@dataclass
class _DeferredSignals:
    token: Token[list[int] | None]
    pending: list[int]
    previous_mask: set[signal.Signals] | None = None


def _block_termination_signals(*, block_delivery: bool = True) -> _DeferredSignals | None:
    """Defer both main-thread and worker-delivered process signals through cleanup."""
    if threading.current_thread() is not threading.main_thread():
        return None
    pending: list[int] = []
    guard = _DeferredSignals(_DEFERRED_TERMINATION.set(pending), pending)
    if block_delivery and hasattr(signal, "pthread_sigmask"):
        try:
            # Our handler records cancellation without unwinding cleanup. A
            # kernel mask could delay it until after result delivery or even
            # until the default process handler has been restored.
            blocked = {
                sig
                for sig in (signal.SIGINT, signal.SIGTERM)
                if signal.getsignal(sig) is not _interrupt_review
            }
            if blocked:
                guard.previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, blocked)
        except (OSError, ValueError):
            pass
    return guard


def _restore_signal_mask(guard: _DeferredSignals | None) -> None:
    if guard is None:
        return
    try:
        if guard.previous_mask is not None:
            signal.pthread_sigmask(signal.SIG_SETMASK, guard.previous_mask)
    finally:
        _DEFERRED_TERMINATION.reset(guard.token)
        if guard.pending:
            _interrupt_review(guard.pending[0], None)
