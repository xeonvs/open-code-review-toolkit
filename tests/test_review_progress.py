"""Progress observes closed phases and never owns review result data."""

import io
import os
import sys
import threading

import pytest

from ocr_toolkit import review_progress, review_runner
from ocr_toolkit.evidence.actions import record_action
from ocr_toolkit.review_progress import NativeProgress, ReviewProgress, progress_enabled


@pytest.mark.parametrize("value", ["false", "FALSE", " false "])
def test_progress_accepts_explicit_opt_out(value: str) -> None:
    assert progress_enabled(value) is False


@pytest.mark.parametrize("value", ["", " ", "true", "TRUE", " true "])
def test_progress_is_on_by_default(value: str) -> None:
    assert progress_enabled(value) is True


def test_invalid_progress_value_is_not_echoed() -> None:
    with pytest.raises(ValueError) as error:
        progress_enabled("private-invalid-value")
    assert "private-invalid-value" not in str(error.value)


def test_heartbeat_stops_without_late_output() -> None:
    waiting = threading.Event()

    class Sink(io.StringIO):
        def write(self, value: str) -> int:
            result = super().write(value)
            if "waiting" in value:
                waiting.set()
            return result

    sink = Sink()
    progress = ReviewProgress(sink, interval=0.01)
    try:
        progress.start()
        thread = progress._thread
        progress.phase("subprocess")
        assert waiting.wait(2)
    finally:
        progress.close()
    assert thread is not None and not thread.is_alive()
    final = sink.getvalue()
    progress.phase("reporting")
    progress.start()
    progress.close()
    assert sink.getvalue() == final
    assert "phase=subprocess" in final
    assert review_progress.HEARTBEAT_SECONDS == 30


def test_quick_internal_phases_only_appear_during_a_wait():
    sink = io.StringIO()
    progress = ReviewProgress(sink)
    progress.start()
    try:
        progress.phase("identity")
        progress.phase("configuration")
        progress.phase("evidence")
        progress.phase("evidence")
        progress.phase("mcp-preflight")
        progress.phase("sensitive-name")
        assert len(sink.getvalue().splitlines()) == 2
        progress._tick()
        assert "waiting phase=mcp-preflight" in sink.getvalue()
        assert "sensitive-name" not in sink.getvalue()
    finally:
        progress.close()


def test_real_terminal_emits_while_the_review_is_running():
    reader, writer = os.openpty()
    try:
        os.set_blocking(reader, False)
        with os.fdopen(writer, "w", closefd=False) as sink:
            progress = ReviewProgress(sink)
            try:
                progress.start()
                assert b"phase=configuration" in os.read(reader, 4096)
                progress.phase("subprocess")
                assert b"phase=subprocess" in os.read(reader, 4096)
                assert os.get_blocking(writer)
            finally:
                progress.close()
    finally:
        os.close(writer)
        os.close(reader)


def test_budget_stops_timer_and_caps_all_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(review_progress, "MAX_PROGRESS_MESSAGES", 3)
    sink = io.StringIO()
    progress = ReviewProgress(sink)
    progress.start()
    thread = progress._thread
    for _ in range(10):
        progress.phase("evidence")
        progress.phase("preview")
    progress.close()
    assert len(sink.getvalue().splitlines()) == 3
    assert thread is not None and not thread.is_alive()


def test_real_broken_pipe_disables_progress_and_releases_thread() -> None:
    reader, writer = os.pipe()
    os.close(reader)
    with io.TextIOWrapper(io.FileIO(writer, "w"), write_through=True) as sink:
        progress = ReviewProgress(sink, interval=0.01)
        progress.start()
        thread = progress._thread
        progress.phase("subprocess")
        progress.close()
        assert progress._stop.is_set()
        assert thread is None or not thread.is_alive()


def test_thread_start_failure_does_not_escape(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(_thread: threading.Thread) -> None:
        raise RuntimeError("thread limit")

    monkeypatch.setattr(threading.Thread, "start", reject)
    progress = ReviewProgress(io.StringIO())
    progress.start()
    progress.close()
    assert progress._thread is None


def test_nonblocking_descriptor_writes_without_mutating_the_caller_stream() -> None:
    reader, writer = os.pipe()
    try:
        os.set_blocking(writer, False)
        with io.TextIOWrapper(io.FileIO(writer, "w", closefd=False), write_through=True) as sink:
            progress = ReviewProgress(sink)
            progress.start()
            progress.phase("subprocess")
        assert os.get_blocking(writer) is False
        os.set_blocking(reader, False)
        output = os.read(reader, 4096).decode("ascii")
        assert "OCR progress: phase=configuration" in output
        assert "OCR progress: phase=subprocess" in output
        progress.close()
    finally:
        os.close(writer)
        os.close(reader)


def test_terminal_gets_an_independent_nonblocking_progress_writer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_reader, original, terminal_reader, terminal = *os.pipe(), *os.pipe()
    opened_terminal = -1
    try:
        calls: list[tuple[object, ...]] = []
        os.set_blocking(terminal, False)
        with io.TextIOWrapper(io.FileIO(original, "w", closefd=False), write_through=True) as sink:
            progress = ReviewProgress(sink)
            monkeypatch.setattr(
                review_progress.os, "isatty", lambda descriptor: descriptor == original
            )
            monkeypatch.setattr(review_progress.os, "ttyname", lambda _descriptor: "/synthetic/tty")

            def open_terminal(path: str, flags: int) -> int:
                nonlocal opened_terminal
                calls.append((path, flags))
                assert path == "/synthetic/tty"
                assert flags & os.O_NONBLOCK
                opened_terminal = os.dup(terminal)
                return opened_terminal

            monkeypatch.setattr(review_progress.os, "open", open_terminal)
            progress.start()
            progress.phase("subprocess")
            assert os.get_blocking(original) is True
            os.set_blocking(terminal_reader, False)
            output = os.read(terminal_reader, 4096).decode("ascii")
            assert "OCR progress: phase=configuration" in output
            assert "OCR progress: phase=subprocess" in output
            progress.close()
            with pytest.raises(OSError):
                os.fstat(opened_terminal)
        assert calls
    finally:
        os.close(terminal_reader)
        os.close(terminal)
        os.close(original_reader)
        os.close(original)


def test_blocking_pipe_uses_only_an_independent_nonblocking_writer() -> None:
    reader, writer = os.pipe()
    try:
        with io.TextIOWrapper(io.FileIO(writer, "w", closefd=False), write_through=True) as sink:
            progress = ReviewProgress(sink)
            progress.start()
            progress.phase("subprocess")
            owned = progress._owned_descriptor
            if sys.platform == "linux":
                assert owned is not None and not os.get_blocking(owned)
                assert os.get_blocking(writer)
                assert progress._thread is not None
            else:
                assert owned is None and progress._thread is None
            progress.close()
        assert progress._stop.is_set()
        assert progress._thread is None
        assert os.get_blocking(writer) is True
        os.set_blocking(reader, False)
        if owned is not None:
            with pytest.raises(OSError):
                os.fstat(owned)
            output = os.read(reader, 4096)
            assert b"phase=configuration" in output and b"phase=subprocess" in output
        else:
            with pytest.raises(BlockingIOError):
                os.read(reader, 1)
    finally:
        os.close(writer)
        os.close(reader)


@pytest.mark.parametrize("blocking", [False, True])
def test_full_pipe_disables_progress_without_blocking(blocking) -> None:
    reader, writer = os.pipe()
    try:
        os.set_blocking(writer, False)
        try:
            while True:
                os.write(writer, b"x" * 4096)
        except BlockingIOError:
            pass
        os.set_blocking(writer, blocking)
        with io.TextIOWrapper(io.FileIO(writer, "w", closefd=False), write_through=True) as sink:
            progress = ReviewProgress(sink)
            progress.start()
            progress.close()
            assert progress._stop.is_set()
            assert progress._thread is None
            assert os.get_blocking(writer) is blocking
    finally:
        os.close(writer)
        os.close(reader)


@pytest.mark.parametrize("failure", ["denied", "different", "blocking"])
def test_unusable_linux_pipe_is_silent_and_leaves_caller_unchanged(monkeypatch, failure):
    reader, writer = os.pipe()
    other, output = os.pipe()
    opened = []

    def reopen(path, flags):
        assert path == f"/proc/self/fd/{writer}" and flags & os.O_NONBLOCK
        if failure == "denied":
            raise PermissionError
        fd = os.dup(output if failure == "different" else writer)
        opened.append(fd)
        return fd

    try:
        with monkeypatch.context() as patch, os.fdopen(writer, "w", closefd=False) as sink:
            patch.setattr(sys, "platform", "linux")
            patch.setattr(os, "open", reopen)
            progress = ReviewProgress(sink)
            progress.start()
            progress.close()
            assert progress._messages == 0 and os.get_blocking(writer)
            for fd in opened:
                with pytest.raises(OSError):
                    os.fstat(fd)
    finally:
        for fd in (reader, writer, other, output):
            os.close(fd)


def test_native_heartbeat_uses_live_counts_and_closed_fields(tmp_path, monkeypatch):
    path = tmp_path / "private-name"
    sink = io.StringIO()
    now = 0
    monkeypatch.setattr(review_progress, "time", type("Clock", (), {"monotonic": lambda: now}))
    progress = ReviewProgress(sink)
    progress.start()
    try:
        now = 4
        progress.phase("subprocess", native=NativeProgress(path, 7, True))
        now = 30
        progress._tick()
        assert "evidence_calls=" not in sink.getvalue()
        record_action(path, "summary")
        record_action(path, "get")
        record_action(path, "get", completed=True)
        progress._tick()
        assert (
            "elapsed=30s phase_elapsed=26s task=review+analysis selected_files=7 evidence_calls=1"
            in sink.getvalue()
        )
        record_action(path, "summary", completed=True)
        progress._tick()
        assert "evidence_calls=2" in sink.getvalue()
        path.write_text('{"actions":"private-content"}')
        progress._tick()
        assert "evidence_calls" not in sink.getvalue().splitlines()[-1]
        progress.phase("cleanup")
        progress._tick()
        assert "task=" not in sink.getvalue().splitlines()[-1]
        assert "private" not in sink.getvalue()
    finally:
        progress.close()


def test_late_counter_never_labels_the_next_phase(tmp_path, monkeypatch):
    sink = io.StringIO()
    progress = ReviewProgress(sink)
    progress.start()
    try:
        progress.phase("subprocess", native=NativeProgress(tmp_path / "missing", None, False))

        def transition(_path):
            progress.phase("cleanup")
            return {"completed": {"summary": 1}}

        monkeypatch.setattr(review_progress, "read_receipt_snapshot", transition)
        progress._tick()
        assert "phase=cleanup" in sink.getvalue() and "evidence_calls=" not in sink.getvalue()
        assert "selected_files" not in sink.getvalue()
    finally:
        progress.close()


def test_stalled_counter_does_not_hold_shutdown_or_emit_after_close(tmp_path, monkeypatch):
    entered, release = threading.Event(), threading.Event()

    def stalled(_path):
        entered.set()
        release.wait(5)
        return {"completed": {"summary": 1}}

    monkeypatch.setattr(review_progress, "read_receipt_snapshot", stalled)
    sink = io.StringIO()
    progress = ReviewProgress(sink, interval=0.01)
    progress.start()
    worker = progress._thread
    assert worker is not None
    try:
        progress.phase("subprocess", native=NativeProgress(tmp_path / "receipt", None, False))
        assert entered.wait(2)
        progress.close()
        assert worker.is_alive()
        output = sink.getvalue()
    finally:
        release.set()
        worker.join(timeout=2)
    assert not worker.is_alive() and sink.getvalue() == output


def test_counter_read_failure_keeps_the_heartbeat(tmp_path, monkeypatch):
    def failed(_path):
        raise OSError("private failure")

    monkeypatch.setattr(review_progress, "read_receipt_snapshot", failed)
    sink = io.StringIO()
    progress = ReviewProgress(sink)
    progress.start()
    try:
        progress.phase("subprocess", native=NativeProgress(tmp_path / "receipt", None, False))
        progress._tick()
        line = sink.getvalue().splitlines()[-1]
        assert "waiting phase=subprocess" in line and "task=review" in line
        assert "evidence_calls=" not in line and "private" not in line
    finally:
        progress.close()


def test_progress_stops_when_review_raises(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    observed: list[ReviewProgress] = []
    original_start = ReviewProgress.start

    def start(self: ReviewProgress) -> None:
        observed.append(self)
        original_start(self)

    monkeypatch.setattr(ReviewProgress, "start", start)
    monkeypatch.delenv("OCR_REVIEW_PROGRESS", raising=False)
    monkeypatch.setattr(
        review_runner,
        "_run_evidence_review",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            review_runner.ReviewRunnerError("synthetic late failure")
        ),
    )
    with pytest.raises(review_runner.ReviewRunnerError, match="synthetic late failure"):
        review_runner.run_evidence_review(tmp_path / "result", tmp_path / "stderr", [], local=True)
    assert len(observed) == 1 and observed[0]._thread is None
    assert observed[0]._stop.is_set()
