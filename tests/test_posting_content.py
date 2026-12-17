"""GitLab content filtering, cap accounting and fallback readback."""

import pytest

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.posting import gitlab, markers, workflow
from ocr_toolkit.posting.comments import stub_content
from ocr_toolkit.posting.draft_positions import DraftPositions
from ocr_toolkit.posting.fallback import DIFF_REASONS, fallback_intro
from ocr_toolkit.posting.formatting import format_fallback_comment
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.posting.settings import FALLBACK_NOTE_CHUNK_BUDGET
from ocr_toolkit.posting.snapshot import BotCommentRefs
from ocr_toolkit.telemetry.publications import parse_publication
from ocr_toolkit.telemetry.publications.findings import fallback_publication, finding_details
from tests.support import gitlab_config
from tests.test_posting_v11_flow import _result


@pytest.mark.parametrize(
    "text", [None, "", "   ", "🌍 123!", "…«PlAcEhOlDeR»…", "**TODO:**", " (tBd) ", "`N/A`"]
)
def test_whole_stubs_only(text):
    assert stub_content(text)


@pytest.mark.parametrize(
    "text",
    [
        "TODO: handle errors",
        "Remove placeholder.",
        "N/A here",
        "ToDo2",
        "变量",
        "ё",
        "あ",
        "TBD-42",
    ],
)
def test_meaningful_content_survives(text):
    assert not stub_content(text)


@pytest.mark.parametrize("language", ["en", "ru", "de"])
@pytest.mark.parametrize("valid", [0, 1, 2])
def test_summaries_exclude_stubs_before_cap_and_block_approval(
    monkeypatch, capsys, language, valid, set_post_mode
):
    set_post_mode("direct")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    monkeypatch.setenv("OCR_MAX_POST_COMMENTS", "1")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true")
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_: None)
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_: None)
    previous = BotCommentRefs(
        plain_note_ids=[91, 92], summary_plain_note_ids=[92], discussions_to_resolve=["old"]
    )
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: previous)
    removed = []
    monkeypatch.setattr(
        gitlab, "delete_plain_note", lambda _, note_id: removed.append(note_id) or True
    )
    resolutions = []
    monkeypatch.setattr(
        workflow, "resolve_discussion", lambda _, discussion: resolutions.append(discussion) or True
    )
    notes, inline, eligibility = [], [], []

    def create(**kwargs):
        inline.append(kwargs["body"])
        return gitlab.GitLabWriteResult("posted")

    def note(_config, title, body, _transaction):
        notes.append(gitlab.bounded_note_text(title, body))
        return {"id": len(notes)}

    finalize_review = workflow.finalize_review_approval

    def finalize(*args, **kwargs):
        eligibility.append(args[4])
        assert kwargs["review_identity"] is not None
        return finalize_review(*args, **kwargs)

    monkeypatch.setattr(workflow, "post_review_discussion", create)
    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(workflow, "finalize_review_approval", finalize)
    result = _result("clean")
    item = {"path": "module.py", "line": 2, "severity": "low", "category": "documentation"}
    result["comments"] = [
        {**item, "content": "«PlAcEhOlDeR»"},
        *[{**item, "content": text} for text in ["Check TODO handling.", "Another issue."][:valid]],
    ]
    assert workflow.post_results(gitlab_config(), result) == 0
    assert removed == [92]
    assert resolutions == ["old"]
    assert len(eligibility) == 1 and not eligibility[0].eligible
    assert "omitted from publication" in eligibility[0].result.reason
    assert len(inline) == min(valid, 1)
    if valid:
        assert "Check TODO handling." in inline[0]
    assert "reason=stub_content count=1" in capsys.readouterr().err
    assert "PlAcEhOlDeR" not in "".join(notes + inline)
    labels = report_labels()
    assert labels["outcome_text_stub_one"].format(count=1) in notes[-1]
    if valid == 2:
        assert len(notes) == 2 and notes[0].count(labels["omitted_title"]) == 1
        assert labels["omitted_body"].format(total=2, omitted=1, limit=1) in notes[0]
    else:
        assert len(notes) == 1
    parsed = parse_publication(build_marked_note_body(notes[-1]))
    assert parsed["outcome"] == "complete_with_warnings"
    assert parsed["findings"] == min(valid, 1)
    assert parsed["posting"]["omitted"] == max(0, valid - 1)
    assert parsed["severity"].get("low", 0) == min(valid, 1)


@pytest.mark.parametrize("language", ["en", "ru"])
def test_fallback_readback_checks_translated_intros_and_byte_budget(monkeypatch, language):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    labels = report_labels()
    title = labels["fallback_title"].format(index=1, total=1)
    intro = fallback_intro(labels, dict.fromkeys(DIFF_REASONS, 200))
    item = {
        "path": "one.py",
        "line": 1,
        "content": "Fix this.",
        "severity": "high",
        "category": "bug",
    }
    digest = markers.fallback_digest(item)
    chunk = format_fallback_comment(item, badge_mode="plain")

    def marked(body):
        header = title + "\n\n" + body
        manifest = markers.fallback_manifest((f"{digest}:high",), header)
        return markers.build_write_marker("b" * 32) + "\n" + manifest + "\n" + header

    content = marked(intro + "\n\n" + chunk)
    body = build_marked_note_body(content)
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en" if language == "ru" else "ru")
    assert fallback_publication(body)
    assert finding_details({"body": body}, None) == (f"fallback:{digest}", "high", "bug")
    assert not markers.published_fallback_identities(body + " edited")
    full = marked(intro + "\n\n" + "x" * FALLBACK_NOTE_CHUNK_BUDGET)
    assert gitlab.bounded_note_text("", full) == full


@pytest.mark.parametrize(
    "listing",
    [
        [],
        [{"new_path": "one.py"}],
        [{"new_path": "one.py"}] * 2,
        [{"new_path": "one.py", "collapsed": "yes"}],
        [None, {}],
    ],
)
def test_unproven_rejection_does_not_read_git_or_invent_limits(listing, monkeypatch):
    refs = {f"{side}_sha": "a" * 40 for side in ("base", "head", "start")}
    version = {key.replace("_sha", "_commit_sha"): value for key, value in refs.items()}
    monkeypatch.setattr(
        gitlab, "api_request", lambda *_args, **_kw: {**version, "id": 1, "diffs": listing}
    )
    positions = DraftPositions(
        gitlab_config(), refs, 1, {}, lambda: pytest.fail("unexpected Git read")
    )
    assert positions.resolve("one.py", 2) is None
    assert positions.rejection_reason("one.py") == "invalid_position"


@pytest.mark.parametrize(
    "case", ["missing", "ambiguous", "invalid_id", "stale", "unavailable", "valid"]
)
def test_draft_diagnostics_share_verified_version_and_changed_paths(monkeypatch, case):
    refs = {f"{side}_sha": "a" * 40 for side in ("base", "head", "start")}
    version = {key.replace("_sha", "_commit_sha"): value for key, value in refs.items()}
    version["id"] = True if case == "invalid_id" else 7
    reads = []

    def versions(_config, endpoint, **_kw):
        reads.append(endpoint)
        return [version] * {"missing": 0, "ambiguous": 2}.get(case, 1)

    def detail(_config, endpoint, **_kw):
        reads.append(endpoint)
        if case == "unavailable":
            return None
        head = "b" * 40 if case == "stale" else refs["head_sha"]
        return {**version, "head_commit_sha": head, "diffs": [{"new_path": "listed.py"}]}

    def changed():
        reads.append("git")
        return ["one.py", "two.py"]

    monkeypatch.setattr(gitlab, "api_get_paginated", versions)
    monkeypatch.setattr(gitlab, "api_request", detail)
    positions = DraftPositions(gitlab_config(), refs, None, {}, changed)
    for path in ("one.py", "two.py"):
        assert positions.resolve(path, 1) is None
        assert positions.rejection_reason(path) == (
            "outside_gitlab_diff" if case == "valid" else "invalid_position"
        )
    expected = ["/versions"]
    if case in {"valid", "stale", "unavailable"}:
        expected.append("/versions/7")
    if case == "valid":
        expected.append("git")
    assert reads == expected
