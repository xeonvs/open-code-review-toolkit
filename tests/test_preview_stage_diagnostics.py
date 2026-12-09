"""Proven pre-model preview failures have closed identity-bound outcomes."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.evidence.artifacts import prepare_artifact_directory, repository_artifacts
from ocr_toolkit.evidence.gitlink_projection import PreviewExclusion, make_gitlink_projection
from ocr_toolkit.evidence.gitlinks import plan_gitlink_input
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.pre_execution import read_pre_execution_status
from tests.test_gitlinks import _gitignore_fixture
from tests.test_review_runner import BACKGROUND_STATUS_IDENTITY


def test_unclassified_preview_diagnostics_never_start_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = repository_artifacts(tmp_path)
    prepare_artifact_directory(artifacts)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    calls: list[str] = []
    monkeypatch.setattr(
        review_runner,
        "_qualify_review_background",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            review_runner.BackgroundPreviewUnclassified(2)
        ),
    )
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_args, **_kwargs: calls.append("model"),
    )
    base, head, policy = "a" * 40, "b" * 40, "c" * 40
    code, _qualification = review_runner._run_background_qualified_review(
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        [],
        ocr_binary="/private/ocr",
        session_home=home,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs(base, head),
        identity=review_runner.ReviewIdentity(head, policy, None, "off", None, policy, "local"),
    )
    assert code == 2 and not calls
    assert not artifacts.pre_execution_status.exists()


def test_unknown_success_stderr_is_not_a_qualified_preview() -> None:
    with pytest.raises(review_runner.BackgroundPreviewUnclassified) as error:
        review_runner._parse_background_preview(
            returncode=0,
            stderr=b"[ocr] WARNING: cannot read file source at ref unknown: exit status 128\n",
        )
    assert error.value.diagnostic_count == 1


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (
            review_runner.BackgroundQualificationRejected(
                reason="ocr_background_character_limit",
                actual=8_001,
                limit=8_000,
                unit="characters",
            ),
            "ocr_background_character_limit",
        ),
        (
            review_runner.BackgroundPreviewUnclassified(2),
            review_runner.UNCLASSIFIED_PREVIEW_DIAGNOSTICS,
        ),
    ],
)
@pytest.mark.parametrize("legacy_local_mac", [False, True])
def test_pinned_gitignore_preview_refusal_keeps_closed_pre_model_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure, reason, legacy_local_mac
) -> None:
    """Treat the executable's confirmed preview as part of the pre-model gate."""

    base, head = _gitignore_fixture(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    ignored = next(item for item in projection.ordinary_diff if item.path == "nested/ignored.php")
    artifacts = repository_artifacts(tmp_path)
    prepare_artifact_directory(artifacts)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    stage_states = []
    preview_binaries = []
    pinned = str(home / "verified-ocr")

    def preview(*_args, ocr_binary, **_kwargs):
        """Accept initial selection and refuse the confirmed executable's preview."""

        preview_binaries.append(ocr_binary)
        if ocr_binary == pinned:
            raise failure
        return review_runner.BackgroundQualification(
            selected_diff=tuple(item for item in projection.ordinary_diff if item != ignored),
            excluded_diff=(PreviewExclusion(ignored, "gitignore"),),
        )

    def record_stage(_state, stage, status, **_):
        """Capture the preview status without opening a diagnostics bundle."""

        stage_states.append((stage, status))

    def fail_model(*_args, **_kwargs):
        """A refused preview must never enter the model subprocess."""

        pytest.fail("model review started after a refused pinned preview")

    if legacy_local_mac:
        monkeypatch.setattr(review_runner.sys, "platform", "darwin")
        monkeypatch.setattr(review_runner.DarwinOCR, "available", lambda: False)
    monkeypatch.setattr(review_runner, "_qualify_review_background", preview)
    monkeypatch.setattr(review_runner.preflight, "validate_ocr_binary", lambda **_: "1.14.6")
    monkeypatch.setattr(review_runner.preflight, "stage_local_review_executable", lambda *_: pinned)
    monkeypatch.setattr(
        review_runner.preflight, "qualified_local_executable_identity", lambda *_: (1, "a" * 64)
    )
    monkeypatch.setattr(review_runner.ReviewRunState, "observe", record_stage)
    monkeypatch.setattr(review_runner, "run_review", fail_model)

    code, _ = review_runner._run_background_qualified_review(
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        [],
        ocr_binary="/private/original-ocr",
        session_home=home,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs(base, head),
        identity=replace(
            BACKGROUND_STATUS_IDENTITY, source_sha=head, diff_head_sha=head, diff_base_sha=base
        ),
        projection=projection,
        state=review_runner.ReviewRunState(local=legacy_local_mac),
    )
    assert code == 2
    assert preview_binaries == ["/private/original-ocr", pinned]
    assert stage_states == [("preview", "failed")]
    assert (
        read_pre_execution_status(
            artifacts.pre_execution_status, expected_diff_base_sha=base, expected_source_sha=head
        ).reason
        == reason
    )
