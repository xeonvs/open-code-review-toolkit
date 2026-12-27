"""GitLab content filtering, cap accounting and fallback readback."""

import pytest

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.posting import gitlab, markers, workflow
from ocr_toolkit.posting.comments import stub_content
from ocr_toolkit.posting.draft_positions import DraftPositions
from ocr_toolkit.posting.fallback import DIFF_REASONS, fallback_intro
from ocr_toolkit.posting.formatting import fallback_comment_batches, format_fallback_comment
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.posting.settings import FALLBACK_NOTE_CHUNK_BUDGET
from ocr_toolkit.posting.snapshot import BotCommentRefs
from ocr_toolkit.posting.suggestions import SuggestionDecision, SuggestionState
from ocr_toolkit.telemetry.publications import parse_publication
from ocr_toolkit.telemetry.publications.findings import fallback_publication, finding_details
from tests.support import gitlab_config
from tests.test_posting_v11_flow import _identity, _outcome, _result


@pytest.mark.parametrize("stop", ["summary", "draft", "terminal", "resolve", None])
def test_stub_cleanup_stops_at_first_unconfirmed_write(monkeypatch, stop):
    from dataclasses import replace

    refs = BotCommentRefs(
        plain_note_ids=[1, 2],
        summary_plain_note_ids=[2],
        draft_note_ids=[3, 4],
        summary_draft_note_ids=[4],
        discussion_note_refs=[("old", 5)],
        terminal_plain_note_ids=[6],
        discussions_to_resolve=["requested"],
    )
    transaction = workflow.PostingTransaction()
    transaction.stubs_only_omission = True
    writes = []

    def write(config, identifier):
        stage = {2: "summary", 4: "draft", 6: "terminal", "requested": "resolve"}[identifier]
        writes.append(stage)
        return stage != stop

    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_: None)
    monkeypatch.setattr(gitlab, "delete_plain_note", write)
    monkeypatch.setattr(gitlab, "delete_draft_note", write)
    monkeypatch.setattr(gitlab, "delete_discussion_note", lambda *_: pytest.fail("old finding"))
    monkeypatch.setattr(workflow, "resolve_discussion", write)
    result = workflow.finalize_previous_review_state(
        gitlab_config(),
        refs,
        replace(_outcome("clean"), publication_incomplete=True),
        transaction=transaction,
        review_identity=_identity(),
    )
    expected = ["summary", "draft", "terminal", "resolve"]
    assert result is (stop is None)
    assert writes == (expected if stop is None else expected[: expected.index(stop) + 1])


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


@pytest.mark.parametrize(
    ("total", "limit"), [(99, None), (100, None), (101, None), (51, 50), (1, 0)]
)
def test_direct_posting_limit_and_summary(monkeypatch, set_post_mode, total, limit):
    set_post_mode("direct")
    if limit is None:
        monkeypatch.delenv("OCR_MAX_POST_COMMENTS", raising=False)
    else:
        monkeypatch.setenv("OCR_MAX_POST_COMMENTS", str(limit))
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_: None)
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_: None)
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: BotCommentRefs())
    inline, notes = [], []

    def discussion(**kwargs):
        inline.append(kwargs["line"])
        return gitlab.GitLabWriteResult("posted")

    def note(_config, title, body, _transaction):
        notes.append(gitlab.bounded_note_text(title, body))
        return {"id": len(notes)}

    monkeypatch.setattr(workflow, "post_review_discussion", discussion)
    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(workflow, "finalize_review_approval", lambda *args, **kwargs: 0)
    result = _result("clean")
    result["comments"] = [
        {"path": "module.py", "line": i, "content": f"Check item {i}."} for i in range(1, total + 1)
    ]
    assert workflow.post_results(gitlab_config(), result) == 0
    expected = min(total, 100 if limit is None else limit)
    assert inline == list(range(1, expected + 1))
    assert len(notes) == 1 + (total > expected)
    parsed = parse_publication(build_marked_note_body(notes[-1]))
    assert parsed["posting"]["inline"] == expected
    assert parsed["posting"]["omitted"] == total - expected


@pytest.mark.parametrize("language", ["en", "ru", "de"])
@pytest.mark.parametrize("valid", [0, 1, 2])
@pytest.mark.usefixtures("fresh_auto_approve")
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
    approvals = []

    def approve(config, decision, *args, **kwargs):
        approvals.append(decision.eligible)
        return workflow.ApprovalExecution(decision.result)

    monkeypatch.setattr(workflow, "execute_approval", approve)
    monkeypatch.setattr(workflow, "replace_current_summary", lambda *args, **kwargs: True)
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
    assert approvals == []
    if valid == 1:
        control = _result("clean")
        control["comments"] = [{**item, "content": "Check TODO handling."}]
        assert workflow.post_results(gitlab_config(), control) == 0
        assert approvals == [True]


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

    localized = []
    for index in range(2):
        comment = {**item, "line": index + 1, "content": "€" * (FALLBACK_NOTE_CHUNK_BUDGET // 5)}
        comment["_ocr_fallback_digest"] = markers.fallback_digest(comment)
        localized.append((comment, SuggestionDecision(SuggestionState.ABSENT)))
    batches = fallback_comment_batches(localized, badge_mode="plain")
    assert len(batches) == 2
    for index, (chunk, identities) in enumerate(batches, 1):
        assert identities == (localized[index - 1][0]["_ocr_fallback_digest"] + ":high",)
        header = (
            labels["fallback_title"].format(index=index, total=2) + "\n\n" + intro + "\n\n" + chunk
        )
        body = (
            markers.build_write_marker("b" * 32)
            + "\n"
            + markers.fallback_manifest(identities, header)
            + "\n"
            + header
        )
        assert markers.published_fallback_identities(
            build_marked_note_body(gitlab.bounded_note_text("", body))
        )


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


@pytest.mark.parametrize("mixed", [False, True])
def test_direct_fallback_survives_repeat_and_missing_finding(monkeypatch, set_post_mode, mixed):
    """Read the rendered fallback through the real snapshot on each retry."""
    from ocr_toolkit.posting import snapshot

    set_post_mode("direct")
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_: None)
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_: None)
    monkeypatch.setattr(workflow, "finalize_review_approval", lambda *args, **kwargs: 0)
    notes = []

    def post(_config, title, body, _transaction):
        note = {
            "id": len(notes) + 1,
            "author": {"id": 7},
            "body": build_marked_note_body(gitlab.bounded_note_text(title, body)),
            "created_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:00:00Z",
        }
        notes.append(note)
        return note

    def history(config):
        refs = snapshot.collect_review_refs(config)
        assert refs is not None
        assert 1 not in refs.plain_note_ids
        if notes:
            assert refs.open_finding_paths is None
        return refs

    monkeypatch.setattr(
        snapshot,
        "api_get_paginated",
        lambda _, url, **kw: notes if url.startswith("/notes?") else [],
    )
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", history)
    monkeypatch.setattr(workflow, "post_review_note_bounded", post)
    result = _result("clean")
    result["comments"] = [{"path": "module.py", "content": "Check the total.", "severity": "high"}]
    first = result.copy()
    if mixed:
        unverified = {
            "path": "other.py",
            "content": "Check the index.",
            "suggestion_code": "return 1",
            "severity": "high",
        }
        first["comments"] = [*result["comments"], unverified]
    assert workflow.post_results(gitlab_config(), first) == 0
    assert len(markers.published_fallback_identities(notes[0]["body"])) == 1
    assert workflow.post_results(gitlab_config(), result) == 0
    assert "1 matching previous finding retained" in notes[-1]["body"]
    assert ("previous findings remain open" in notes[-1]["body"]) is mixed
    assert workflow.post_results(gitlab_config(), _result("clean")) == 0
    assert "previous findings remain open" in notes[-1]["body"]
    assert len(notes) == 4
