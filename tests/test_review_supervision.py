"""Exercise supervised native execution with real processes and private streams."""

from __future__ import annotations

import fcntl
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from textwrap import dedent

import pytest

from ocr_toolkit.review_supervision import ReviewStopped, run_supervised_review


def _run(
    root: Path,
    script: str,
    poll: Callable[[], str | None],
    *,
    interval: float = 0.02,
) -> int:
    with (root / "result.json").open("wb") as stdout, (root / "stderr.log").open("wb") as stderr:
        return run_supervised_review(
            [sys.executable, "-c", dedent(script), str(root)],
            stdout=stdout,
            stderr=stderr,
            env={},
            interval=interval,
            poll=poll,
        )


@pytest.mark.parametrize("stop", ["stale", "interrupted"])
def test_stops_native_process_and_mcp_descendants(tmp_path: Path, stop: str) -> None:
    script = """
        import fcntl, os, signal, subprocess, sys, time
        from pathlib import Path

        root = Path(sys.argv[1])
        child = (
            'import fcntl, signal, sys, time; '
            'signal.signal(signal.SIGTERM, signal.SIG_IGN); '
            'lock = open(sys.argv[1], "wb"); '
            'fcntl.flock(lock, fcntl.LOCK_EX); '
            'print("ready", flush=True); '
            'time.sleep(8)'
        )
        assert signal.SIGTERM not in signal.pthread_sigmask(signal.SIG_BLOCK, set())
        with (root / 'ocr.lock').open('wb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            mcp = subprocess.Popen([sys.executable, '-c', child, root / 'mcp.lock'],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            assert mcp.stdout.readline() == b'ready\\n'
            print('started', flush=True)
            (root / 'ready').touch()
            time.sleep(8)
    """

    def poll() -> str | None:
        if not (tmp_path / "ready").exists():
            return None
        if stop == "interrupted":
            raise KeyboardInterrupt
        return "target_head_changed"

    started = time.monotonic()
    expected_error = KeyboardInterrupt if stop == "interrupted" else ReviewStopped
    with pytest.raises(expected_error) as caught:
        _run(tmp_path, script, poll)
    if isinstance(caught.value, ReviewStopped):
        assert caught.value.reason == "target_head_changed"
    assert time.monotonic() - started < 5
    assert (tmp_path / "result.json").read_bytes() == b"started\n"

    # Each live process holds its own lock until killed. The kernel can release
    # the descendant's lock just after the toolkit reaps the leader.
    for member in ("ocr", "mcp"):
        with (tmp_path / f"{member}.lock").open("rb") as lock:
            deadline = time.monotonic() + 1
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        pytest.fail(f"{member} kept its process lock after dispatch stopped")
                    time.sleep(0.01)


def test_preserves_native_result_when_provider_is_unavailable(tmp_path: Path) -> None:
    script = """
        import sys, time
        from pathlib import Path

        complete = Path(sys.argv[1]) / 'complete'
        deadline = time.monotonic() + 8
        while not complete.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert complete.exists()
        assert sys.stdin.buffer.read(1) == b''
        sys.stdout.buffer.write(b'x' * (256 * 1024))
        sys.stderr.buffer.write(b'y' * (256 * 1024))
        sys.exit(7)
    """
    checks = 0

    def poll() -> None:
        nonlocal checks
        checks += 1
        if checks == 2:
            (tmp_path / "complete").touch()

    assert _run(tmp_path, script, poll) == 7
    assert checks >= 2
    assert (tmp_path / "result.json").read_bytes() == b"x" * (256 * 1024)
    assert (tmp_path / "stderr.log").read_bytes() == b"y" * (256 * 1024)


def test_returns_before_first_probe_for_a_short_review(tmp_path: Path) -> None:
    def poll() -> None:
        pytest.fail("a short review contacted GitLab")

    assert _run(tmp_path, "print('finished')", poll, interval=5) == 0
    assert (tmp_path / "result.json").read_text() == "finished\n"


def test_native_completion_can_win_during_a_stale_probe(tmp_path: Path) -> None:
    waitid = getattr(os, "waitid", None)
    if waitid is None:
        pytest.skip("this synchronization check requires waitid")
    script = """
        import os, sys, time
        from pathlib import Path

        root = Path(sys.argv[1])
        (root / 'pid.tmp').write_text(str(os.getpid()))
        (root / 'pid.tmp').rename(root / 'pid')
        deadline = time.monotonic() + 8
        while not (root / 'done').exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        sys.exit(7)
    """

    def poll() -> str | None:
        pid_file = tmp_path / "pid"
        if not pid_file.exists():
            return None
        (tmp_path / "done").touch()
        pid = int(pid_file.read_text())
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None:
                return "target_head_changed"
            time.sleep(0.01)
        pytest.fail("native review did not exit during the probe")

    assert _run(tmp_path, script, poll) == 7
