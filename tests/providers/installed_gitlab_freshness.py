"""Coordinate a held native model request with a mutable HTTPS GitLab peer."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from threading import Event
from time import monotonic

from tests.test_gitlab_provider import _GitLabHandler

from ocr_toolkit.providers.gitlab import PROVIDER_TIMEOUT_SECONDS


class FreshnessCase:
    def __init__(self, change: str) -> None:
        self.change = change
        self.model_calls = 0
        self.model_waiting = Event()
        self.release_model = Event()
        self.poll_started = Event()
        self.release_read = Event()
        self.changed = False
        self.in_review = False
        self.target_base = ""
        self.next_target = ""
        self.poll_reads: list[str] = []
        self.writes: list[tuple[str, str]] = []

    def hold_model(self) -> None:
        if not self.model_waiting.is_set():
            self.changed = self.change not in {
                "unchanged",
                "disabled",
                "after",
                "after-reserved",
                "partial-write",
            }
            self.model_waiting.set()
            self.release_model.wait(PROVIDER_TIMEOUT_SECONDS + 15)

    def record_read(self, peer: _GitLabHandler, path: str) -> bool:
        if not (self.in_review and self.model_waiting.is_set()):
            return False
        self.poll_reads.append(path)
        self.poll_started.set()
        if self.changed and self.change == "unavailable":
            peer.send_error(503)
            return True
        if self.changed and self.change == "timeout":
            self.release_read.wait(PROVIDER_TIMEOUT_SECONDS + 10)
            peer.close_connection = True
            return True
        return False

    def record_write(self, peer: _GitLabHandler) -> None:
        self.writes.append((peer.command, peer.path))
        if self.change == "partial-write":
            self.changed = True

    def review(self, command: list[str], repository: Path, environment: dict[str, str]):
        self.in_review = True
        with subprocess.Popen(
            command,
            cwd=repository,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as review:
            try:
                assert self.model_waiting.wait(25), "Native OCR did not reach the model checkpoint"
                wait_started = monotonic()
                keep_running = self.change in {
                    "unchanged",
                    "disabled",
                    "after",
                    "after-reserved",
                    "partial-write",
                    "unavailable",
                    "timeout",
                }
                if self.change == "disabled":
                    assert not self.poll_started.wait(1.5)
                else:
                    assert self.poll_started.wait(5), (
                        "No freshness read during the model checkpoint"
                    )
                if keep_running:
                    self.release_model.set()
                if self.change == "timeout":
                    assert self.release_read.wait(PROVIDER_TIMEOUT_SECONDS - 2) is False
                    assert review.poll() is None
                stdout, stderr = review.communicate(timeout=10)
                if self.change == "timeout":
                    assert monotonic() - wait_started >= PROVIDER_TIMEOUT_SECONDS - 1
                return subprocess.CompletedProcess(command, review.returncode, stdout, stderr)
            finally:
                self.release_model.set()
                self.release_read.set()
                self.in_review = False
                if review.poll() is None:
                    review.terminate()
                    try:
                        review.communicate(timeout=8)
                    except subprocess.TimeoutExpired:
                        review.kill()
                        review.communicate(timeout=5)

    def check_delivery(
        self,
        review: subprocess.CompletedProcess[str],
        post_args: list[str],
        repository: Path,
        environment: dict[str, str],
        result: Path,
        delivered: list[tuple[str, dict]],
        notes: dict[int, dict],
        drafts: dict[int, dict],
    ) -> None:
        self.release_read.set()
        expected_reason = {
            "target": "target_changed",
            "reserved": "target_changed",
            "retargeted": "target_changed",
            "protection": "target_changed",
            "authority": "authority_changed",
            "diff": "diff_changed",
            "source": "source_changed",
            "merged": "merged",
            "closed": "closed",
        }.get(self.change)
        review_code = 77 if self.change == "target" else 1 if expected_reason else 0
        assert review.returncode == review_code, review.stderr
        if expected_reason:
            assert _spend_lines(review.stderr) == [
                f"[ocr-ci] review-spend outcome=stopped reason={expected_reason} tokens=unavailable"
            ]
            assert not result.exists() or result.stat().st_size == 0
        else:
            artifact = json.loads(result.read_text())
            assert artifact["status"] == "complete" and artifact["comments"]
            assert not _spend_lines(review.stderr)
        if environment["OCR_REVIEW_FRESHNESS_SECONDS"] == "0":
            assert not self.poll_reads
        else:
            assert self.poll_reads and self.poll_reads[0].endswith("/merge_requests/9")
        previous = notes[800].copy()
        prior_drafts = drafts.copy()
        assert len(self.writes) == (1 if self.change in {"reserved", "after-reserved"} else 0)
        before_post = self.writes.copy()
        if self.change in {"after", "after-reserved"}:
            self.changed = True
        if self.change in {"unavailable", "timeout"}:
            self.changed = False
        post = subprocess.run(
            post_args,
            cwd=repository,
            env={**environment, "OCR_EXIT_CODE": str(review_code)},
            capture_output=True,
            timeout=30,
            text=True,
        )
        post_code = (
            77
            if self.change in {"target", "after"}
            else 1
            if expected_reason or self.change in {"after-reserved", "partial-write"}
            else 0
        )
        assert post.returncode == post_code, post.stderr
        if self.change in {"after", "after-reserved"}:
            lines = _spend_lines(post.stderr)
            assert len(lines) == 1
            assert lines[0].startswith(
                "[ocr-ci] review-spend outcome=refused reason=target_changed tokens="
            )
            assert int(lines[0].rsplit("=", 1)[1]) > 0
        if post_code and self.change != "partial-write":
            assert self.writes == before_post
            assert notes == {800: previous} and drafts == prior_drafts
        elif self.change == "partial-write":
            assert self.writes and notes[800] == previous
        else:
            self.check_publication(delivered, environment)

    @staticmethod
    def check_publication(delivered: list[tuple[str, dict]], environment: dict[str, str]) -> None:
        suffix = "/draft_notes" if environment["OCR_POST_MODE"] == "draft" else "/discussions"
        assert any(
            path.endswith(suffix)
            and "Check the updated value." in item.get("body", item.get("note", ""))
            for path, item in delivered
        )


def _spend_lines(stderr: str) -> list[str]:
    return [line for line in stderr.splitlines() if line.startswith("[ocr-ci] review-spend")]
