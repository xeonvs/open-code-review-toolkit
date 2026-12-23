"""Exercise additive per-note GitLab telemetry against synthetic provider reads."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest

from ocr_toolkit.posting import analysis_report
from ocr_toolkit.posting.analysis import ATTEMPT, Channel, Revision
from ocr_toolkit.posting.analysis_report import render
from ocr_toolkit.posting.formatting import fallback_comment_batches, format_inline_comment
from ocr_toolkit.posting.gitlab import GitLabConfig
from ocr_toolkit.posting.markers import (
    build_write_marker,
    fallback_manifest,
    published_fallback_identities,
)
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.posting.suggestions import SuggestionDecision, SuggestionState
from ocr_toolkit.telemetry.collection import CollectionError
from ocr_toolkit.telemetry.collection.facts import timestamp
from ocr_toolkit.telemetry.collection.observations import (
    merge_note_history,
    polarity,
    read_note_observations,
)
from ocr_toolkit.telemetry.publications.analysis import parse_analysis
from tests.test_telemetry_collection import (
    CURRENT_NOTE,
    HEAD,
    OLD_NOTE,
    PUBLISHED,
    _collect,
    _note,
    _responses,
    _write,
)
from tests.test_telemetry_collection import (
    forge as forge,
)

ENDPOINT = "projects/5/merge_requests/1"
RESOURCE = 80
FINGERPRINT = "e" * 32
MARKDOWN = "Synthetic private findings and Analysis content."


def _analysis(value: dict[str, Any], *, emoji: bool, resource: int = RESOURCE) -> str:
    config = GitLabConfig("https://example.invalid", "5", "1", "unused", "unused", 7, "bot")
    revision = Revision(config, HEAD, 8, "3" * 40, 4, lambda: None)
    channel = Channel(revision, resource, ())
    return channel._body(0, render(value, HEAD, emoji=emoji))


def _award(identifier: int, account: int, name: str, *, bot: bool = False) -> dict[str, Any]:
    return {"id": identifier, "user": {"id": account, "bot": bot}, "name": name}


def _fallback(
    count: int,
    *,
    message: str = MARKDOWN,
    first_suggestion: SuggestionState = SuggestionState.ABSENT,
) -> str:
    decisions = [
        (
            {
                "line": 2,
                "path": "synthetic-private.c",
                "severity": "high",
                "category": "bug" if i == 0 else "security",
                "content": message,
                "_ocr_fallback_digest": str(i + 1) * 64,
            },
            SuggestionDecision(first_suggestion if i == 0 else SuggestionState.ABSENT),
        )
        for i in range(count)
    ]
    [(chunk, identities)] = fallback_comment_batches(decisions, badge_mode="plain")
    content = (
        "**Open Code Review fallback comments (1/1)**\n\n"
        "Open Code Review found issues that could not be posted inline.\n\n" + chunk
    )
    return build_marked_note_body(
        f"{build_write_marker('f' * 32)}\n{fallback_manifest(identities, content)}\n{content}"
    )


@pytest.mark.parametrize("language", ["en", "ru"])
@pytest.mark.parametrize("emoji", [False, True])
def test_analysis_checks_scope_digest_and_generated_totals(language, emoji, monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    report = _analysis(
        {
            "status": "partial",
            "declared_completion": "partial",
            "stop_reason": "token_budget",
            "request": {"event": 12},
            "usage": {"input_tokens": 650, "output_tokens": 351, "total_tokens": 1001},
            "budget": 1100,
            "markdown": MARKDOWN,
        },
        emoji=emoji,
    )
    scope = {"project_id": 5, "iid": 1, "mr_id": RESOURCE}
    assert parse_analysis(report, **scope) == {
        "outcome": "partial",
        "reason": "token_budget",
        "tokens": 1001,
    }
    assert parse_analysis(report + " ", **scope) is None
    assert parse_analysis(report, **{**scope, "mr_id": 81}) is None
    assert parse_analysis(report, **{**scope, "mr_id": None}) is None
    assert parse_analysis(report.replace(" event=0", " event=1"), **scope) is None


@pytest.mark.parametrize("language", ["en", "ru"])
@pytest.mark.parametrize("emoji", [False, True])
@pytest.mark.parametrize("cause", ["space", "filter"])
def test_analysis_retains_status_with_or_without_emoji(language, emoji, cause, monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    if cause == "space":
        monkeypatch.setattr(analysis_report, "_LIMIT", 128)
    else:
        from dataclasses import replace

        original = analysis_report.check_text

        def reject_details(text, **options):
            checked = original(text, **options)
            return replace(checked, text="withheld") if "<details>" in text else checked

        monkeypatch.setattr(analysis_report, "check_text", reject_details)
    value = {"status": "failed", "stop_reason": "timeout", "usage": {"total_tokens": 10}}
    report = _analysis(value, emoji=emoji)
    labels = analysis_report.report_labels()
    assert labels["omitted" if cause == "space" else "filtered"] in report
    assert ("🔒 " in report) is (emoji and cause == "filter")
    assert "<details>" not in report
    assert parse_analysis(report, project_id=5, iid=1, mr_id=RESOURCE) == {
        "outcome": "failed",
        "reason": None,
        "tokens": None,
    }


def test_fallback_with_one_identity_and_two_findings_stays_grouped():
    body = _fallback(2, first_suggestion=SuggestionState.NO_OP)
    assert len(published_fallback_identities(body)) == 1
    assert body.count("**Severity:** `high`") == 2
    assert "**Category:** `bug`" in body and "**Category:** `security`" in body
    observations = read_note_observations(
        [[_note(24, body)]],
        {"project_id": 5, "iid": 1},
        7,
        max_note_bytes=2048,
    )
    assert observations.findings == []
    assert observations.findings_state == "partial"


@pytest.mark.parametrize(
    ("status", "native", "outcome", "reason"),
    [
        ("completed", {}, "complete", None),
        (
            "failed",
            {"stop_reason": "provider_limit", "submission_status": "rejected"},
            "failed",
            "provider_limit",
        ),
        (
            "failed",
            {"stop_reason": "plan_transport", "submission_status": "not_submitted"},
            "failed",
            "plan_transport",
        ),
        ("failed", {"stop_reason": "opaque-provider-message"}, "failed", None),
        ("skipped", {"reason": "git_view"}, "skipped", "git_view"),
        ("interrupted", {}, "interrupted", None),
        ("unavailable", {}, "unavailable", None),
    ],
)
def test_analysis_uses_only_generated_status_and_accounting(status, native, outcome, reason):
    report = _analysis(
        {"status": status, "markdown": "- Total tokens — 3,999\n\nAnalysis timed out", **native},
        emoji=False,
    )
    assert parse_analysis(report, project_id=5, iid=1, mr_id=RESOURCE) == {
        "outcome": outcome,
        "reason": reason,
        "tokens": None,
    }


def test_verified_findings_collect_feedback_while_analysis_stays_independent(forge):
    config, _log = forge
    responses = _responses()
    responses[ENDPOINT]["id"] = RESOURCE
    root = _note(
        24,
        build_marked_note_body(
            format_inline_comment(
                {"severity": "medium", "category": "security", "content": MARKDOWN},
                badge_mode="shields",
            ),
            fingerprint=FINGERPRINT,
            write_id="d" * 32,
            inline=True,
        ),
        resolvable=True,
        resolved=True,
        position={"position_type": "text", "new_path": "synthetic-private.c"},
        suggestions=[
            {"id": 71, "applied": True, "to_content": MARKDOWN},
            {"id": 71, "applied": True},
            {"id": 72, "applied": False},
            {"id": 73},
        ],
    )
    repeated = _note(
        25,
        root["body"],
        resolvable=True,
        resolved=False,
        suggestions=[{"id": 77, "applied": True}, {"id": 77, "applied": False}],
    )
    report = _analysis(
        {"status": "completed", "usage": {"total_tokens": 120}, "markdown": MARKDOWN}, emoji=True
    )
    discussions = responses[f"{ENDPOINT}/discussions"]
    discussions[4:6] = [
        {"notes": [root, _note(70, "Synthetic author reply.", author=40)]},
        {"notes": [repeated, _note(78, "Unknown account.", author=None)]},
    ]
    discussions.extend(
        [
            {"notes": [_note(81, report)]},
            {"notes": [_note(81, report)]},
            {"notes": [_note(80, report, author=40)]},
            {"notes": [_note(83, f"{ATTEMPT}5/1/80 event=5 -->")]},
            {"notes": [_note(84, report + " amended")]},
            {"notes": [_note(85, report, last_edited_by={"id": 5})]},
            {"notes": [_note(91, _fallback(1))]},
            {"notes": [_note(92, _fallback(2))]},
        ]
    )
    responses[f"{ENDPOINT}/notes/24/award_emoji"] = [
        _award(21, 81455001, "thumbsup"),
        _award(21, 81455001, "thumbsup"),
        _award(22, 81455001, "thumbsup"),
        _award(23, 81455001, "thumbsdown"),
        _award(24, 7, "thumbsdown"),
        _award(25, 81455002, "thumbsdown", bot=True),
        _award(26, 81455003, "synthetic-other-award"),
    ]
    responses[f"{ENDPOINT}/notes/25/award_emoji"] = {"failure": 403}
    responses[f"{ENDPOINT}/notes/91/award_emoji"] = []
    responses[f"{ENDPOINT}/notes/92/award_emoji"] = []
    _write(config, responses)
    mr = _collect()["records"][0]
    assert mr["completeness"]["analyses"] == mr["completeness"]["findings"] == "partial"
    assert {row["source_note_id"] for row in mr["reviews"]} == {OLD_NOTE, CURRENT_NOTE}
    assert mr["analyses"] == [
        {
            "note_id": 81,
            "outcome": "complete",
            "reason": None,
            "tokens": 120,
            "created_at": timestamp(PUBLISHED),
            "updated_at": timestamp(PUBLISHED),
        }
    ]
    assert mr["findings"] == [
        {
            "note_id": 24,
            "severity": "medium",
            "category": "security",
            "resolved": True,
            "author_reply": True,
            "positive": 1,
            "negative": 1,
            "both": 1,
            "proposals": 3,
            "proposals_known": 2,
            "applied": 1,
            "created_at": timestamp(PUBLISHED),
            "repeated": None,
        },
        {
            "note_id": 25,
            "severity": "medium",
            "category": "security",
            "resolved": False,
            "author_reply": None,
            "positive": None,
            "negative": None,
            "proposals": 1,
            "proposals_known": 0,
            "applied": None,
            "created_at": timestamp(PUBLISHED),
            "repeated": True,
        },
        {
            "note_id": 91,
            "severity": "high",
            "category": "bug",
            "resolved": None,
            "author_reply": False,
            "positive": 0,
            "negative": 0,
            "both": 0,
            "proposals": None,
            "applied": None,
            "created_at": timestamp(PUBLISHED),
            "repeated": None,
        },
    ]
    serialized = json.dumps(mr)
    for private in (
        MARKDOWN,
        HEAD,
        FINGERPRINT,
        "synthetic-private.c",
        "Synthetic author reply",
        "8145500",
        "synthetic-other-award",
    ):
        assert private not in serialized


def test_old_or_unavailable_notes_differ_from_checked_empty_and_refresh_without_new_events(forge):
    config, _log = forge
    responses = _responses()
    responses[ENDPOINT]["id"] = RESOURCE
    endpoint = f"{ENDPOINT}/discussions"
    responses[endpoint] = {"failure": 403}
    _write(config, responses)
    unavailable = _collect()
    mr = unavailable["records"][0]
    assert "findings" not in mr and "analyses" not in mr
    assert mr["completeness"]["findings"] == mr["completeness"]["analyses"] == "unavailable"
    for key in ("findings", "analyses"):
        del mr["completeness"][key]
    responses["projects/5/merge_requests"] = []
    responses["projects/5/pipelines"] = []
    responses[endpoint] = []
    _write(config, responses)
    empty = _collect(unavailable)
    mr = empty["records"][0]
    assert mr["findings"] == mr["analyses"] == []
    assert mr["completeness"]["findings"] == mr["completeness"]["analyses"] == "complete"


def test_analysis_only_and_finding_history_refresh_and_retention(forge):
    config, _log = forge
    responses = _responses()
    responses[ENDPOINT]["id"] = RESOURCE
    endpoint = f"{ENDPOINT}/discussions"
    initial_report = _analysis({"status": "failed", "stop_reason": "timeout"}, emoji=False)
    responses[endpoint] = [{"notes": [_note(81, initial_report)]}]
    _write(config, responses)
    original = _collect()
    mr = original["records"][0]
    assert not mr["reviews"] and not mr["discussions"]
    assert mr["analyses"][0]["reason"] == "timeout"
    responses["projects/5/merge_requests"] = []
    responses["projects/5/pipelines"] = []
    report = _analysis({"status": "completed", "usage": {"total_tokens": 0}}, emoji=False)
    finding = _note(
        24, build_marked_note_body("Synthetic prose.", fingerprint=FINGERPRINT), resolvable=True
    )
    publication_time = "2026-11-09T01:00:00Z"
    responses[endpoint] = [
        {"notes": [_note(81, report, updated_at=publication_time)]},
        {"notes": [finding]},
    ]
    _write(config, responses)
    updated = _collect(original)
    mr = updated["records"][0]
    assert len(mr["analyses"]) == len(mr["findings"]) == 1
    assert mr["analyses"][0]["outcome"] == "complete" and mr["analyses"][0]["tokens"] == 0
    assert mr["analyses"][0]["created_at"] == timestamp(PUBLISHED)
    assert mr["analyses"][0]["updated_at"] == timestamp(publication_time)
    assert mr["findings"][0]["positive"] == 0
    assert mr["findings"][0]["both"] == 0
    # A legacy mixed finding gains overlap when the MR is read again.
    old_finding = mr["findings"][0]
    old_finding.pop("both")
    old_finding.update(positive=1, negative=1)
    responses[f"{ENDPOINT}/notes/24/award_emoji"] = [
        _award(82, 40, "thumbsup"),
        _award(83, 40, "thumbsdown"),
    ]
    responses[endpoint] = [{"notes": [_note(81, initial_report)]}, {"notes": [finding]}]
    _write(config, responses)
    refreshed = _collect(updated)
    mr = refreshed["records"][0]
    assert mr["analyses"] == updated["records"][0]["analyses"]
    assert mr["findings"][0]["positive"] == 1
    assert mr["findings"][0]["both"] == 1
    responses[endpoint] = [{"notes": [finding]}]
    _write(config, responses)
    refreshed = _collect(refreshed)
    assert refreshed["records"][0]["analyses"] == mr["analyses"]
    responses[endpoint] = {"failure": 404}
    _write(config, responses)
    failed = _collect(refreshed)["records"][0]
    assert mr["findings"] == failed["findings"] and mr["analyses"] == failed["analyses"]
    assert failed["completeness"]["findings"] == failed["completeness"]["analyses"] == "unavailable"
    responses[endpoint] = [{"notes": [{**finding, "created_at": "2026-11-02T23:57:00Z"}]}]
    _write(config, responses)
    with pytest.raises(CollectionError, match="creation identity"):
        _collect(refreshed)


@pytest.mark.parametrize(
    "awards",
    [
        [{"name": "thumbsup", "user": {"id": 40}}],
        [_award(1, 40, "thumbsup"), _award(1, 41, "thumbsdown")],
        [{"id": 9, "name": "thumbsup", "user": {"id": True}}],
        [{"id": 9}],
    ],
)
def test_incomplete_or_conflicting_thumb_rows_are_unknown(awards):
    assert polarity(awards, 7) is None


def test_polarity_counts_each_direction_and_its_overlap_once_per_human_account():
    assert polarity(
        [
            _award(1, 40, "thumbsup"),
            _award(1, 40, "thumbsup"),
            _award(2, 40, "thumbsup"),
            _award(3, 41, "thumbsdown"),
            _award(4, 42, "thumbsup"),
            _award(5, 42, "thumbsdown"),
            _award(6, 43, "thumbsup", bot=True),
            _award(7, 43, "thumbsdown", bot=True),
            _award(8, 7, "thumbsup"),
        ],
        7,
    ) == (2, 2, 1)


@pytest.mark.parametrize(
    ("suggestions", "counts"),
    [
        (None, {"proposals": None, "applied": None}),
        ([], {"proposals": 0, "applied": 0}),
        ([{"id": 1, "applied": False}], {"proposals": 1, "applied": 0}),
        (
            [{"id": 1, "applied": False}, {"id": 2, "applied": 1}],
            {"proposals": 2, "proposals_known": 1, "applied": 0},
        ),
        (
            [{"id": 1, "applied": True}, {"id": 2, "applied": False}, {"id": 2, "applied": True}],
            {"proposals": 2, "proposals_known": 1, "applied": 1},
        ),
    ],
)
def test_suggestion_application_coverage_preserves_measured_zero_and_known_outcomes(
    suggestions, counts
):
    body = build_marked_note_body("Synthetic prose.", fingerprint=FINGERPRINT)
    findings = read_note_observations(
        [[_note(24, body, resolvable=True, suggestions=suggestions)]],
        {"project_id": 5, "iid": 1},
        7,
        max_note_bytes=1024,
    ).findings
    counts_observed = {
        key: value
        for key, value in findings[0].items()
        if key in {"applied", "proposals", "proposals_known"}
    }
    assert counts_observed == counts


def test_missing_creation_time_cannot_prove_a_repeat():
    body = build_marked_note_body("Synthetic prose.", fingerprint=FINGERPRINT)
    findings = read_note_observations(
        [
            [_note(24, body, resolvable=True, created_at=None)],
            [_note(25, body, position={"position_type": "text"})],
            [_note(26, body, resolvable=True, created_at="2026-11-02T23:57:00Z")],
        ],
        {"project_id": 5, "iid": 1},
        7,
        max_note_bytes=1024,
    ).findings
    assert [row["repeated"] for row in findings] == [None, None, True]
    assert all(row["author_reply"] is None for row in findings)


def test_disappeared_findings_leave_unproven_repeats_unknown():
    body = build_marked_note_body("Synthetic prose.", fingerprint=FINGERPRINT)
    first = [_note(24, body, resolvable=True)]
    second = [_note(25, body, resolvable=True, created_at="2026-11-02T23:57:00Z")]

    def observe(*threads):
        return read_note_observations(
            list(threads), {"project_id": 5, "iid": 1}, 7, max_note_bytes=1024
        ).findings

    archived = observe(first)
    assert archived[0]["repeated"] is False
    second_only = observe(second)
    history = merge_note_history(archived, second_only, maximum=8)
    assert [row["repeated"] for row in history] == [False, None]
    assert second_only[0]["repeated"] is False
    recovered = merge_note_history(history, observe(first, second), maximum=8)
    assert [row["repeated"] for row in recovered] == [False, True]
    assert merge_note_history(recovered, second_only, maximum=8)[1]["repeated"] is None


@pytest.mark.parametrize("updated", [None, "invalid", "2026-11-02T23:55:00Z"])
def test_invalid_or_earlier_analysis_update_stays_unknown(updated):
    report = _analysis({"status": "completed"}, emoji=False)
    observations = read_note_observations(
        [[_note(24, report, updated_at=updated)]],
        {"project_id": 5, "iid": 1, "id": RESOURCE},
        7,
        max_note_bytes=1024,
    )
    assert observations.analyses[0]["created_at"] == timestamp(PUBLISHED)
    assert observations.analyses[0]["updated_at"] is None


def test_invalid_and_oversized_analysis_publications_do_not_enter_history():
    from ocr_toolkit.posting.settings import MAX_NOTE_CHARS

    original = _analysis({"status": "interrupted"}, emoji=False)
    marker, text = original.split("\n", 1)
    key = marker.partition("digest=")[0]

    def signed(prefix, body):
        digest = hashlib.sha256((prefix + body).encode()).hexdigest()
        return f"{prefix}digest={digest} -->\n{body}"

    assert signed(key, text) == original
    assert parse_analysis(original, project_id=5, iid=1, mr_id=RESOURCE)
    large = signed(key, text + "€" * (MAX_NOTE_CHARS // 2))
    assert len(large) < MAX_NOTE_CHARS < len(large.encode())
    for malformed in (
        marker,
        original + " edited",
        signed(key.replace(" event=0 ", f" event={2**63} "), text),
        large,
        marker + "\n\ud800",
    ):
        assert parse_analysis(malformed, project_id=5, iid=1, mr_id=RESOURCE) is None


def test_bad_root_and_untrusted_edits_do_not_create_feedback_or_erase_siblings():
    body = build_marked_note_body("Synthetic prose.", fingerprint=FINGERPRINT)
    observed = read_note_observations(
        [
            [_note(1, body, resolvable=True, last_edited_by={"id": 8})],
            [{**_note(2, body), "body": None}],
            [_note(3, build_marked_note_body("Unclassified note."))],
            [
                _note(4, body, resolvable=True, suggestions=[{"applied": True}]),
                _note(5, "Automated action", author=9, system=True),
            ],
        ],
        {"project_id": 5, "iid": 1, "author": {"id": 9}},
        7,
        max_note_bytes=1024,
    )
    assert observed.analyses_state == observed.findings_state == "partial"
    (finding,) = observed.findings
    assert finding["note_id"] == 4 and finding["author_reply"] is False
    assert finding["applied"] is finding["proposals"] is finding["repeated"] is None
    prior = [{**finding, "note_id": 6}]
    with pytest.raises(CollectionError, match="history limit"):
        merge_note_history(prior, [finding], maximum=1)
    assert prior[0]["note_id"] == 6


@pytest.mark.parametrize("head,expected", [(HEAD, False), ("1" * 40, True), (None, False)])
def test_success_without_a_current_publication_cannot_enter_sample(forge, head, expected):
    from ocr_toolkit.posting.markers import REVIEW_REVISION
    from ocr_toolkit.telemetry.metrics import aggregate_report
    from tests.test_telemetry_collection import BASE

    config, _ = forge
    token = REVIEW_REVISION.set((head, 1) if head else None)
    try:
        responses = _responses()
    finally:
        REVIEW_REVISION.reset(token)
    responses[ENDPOINT]["sha"] = BASE
    responses[ENDPOINT + "/discussions"] = responses[ENDPOINT + "/discussions"][:1]
    _write(config, responses)
    source = _collect()
    mr = source["records"][0]
    assert mr["checkpoints"] and mr["revisions"][0]["commits"] == 0
    assert mr["review_on_current_head"] is expected
    assert BASE not in json.dumps(mr) and HEAD not in json.dumps(mr)
    _, details = aggregate_report(source, anonymize=False, costs=False)
    assert details[0]["no_findings"] is expected


def test_corrupt_review_body_is_rejected_by_collection(forge):
    config, _ = forge
    responses = _responses()
    threads = responses[ENDPOINT + "/discussions"]
    threads[0]["notes"][0]["body"] += "\n\ud800"
    responses[ENDPOINT + "/discussions"] = threads[:1]
    _write(config, responses)
    assert _collect()["records"][0]["reviews"] == []


def test_corrupt_fallback_marks_partial_and_retains_valid_sibling():
    corrupt = _note(22, _fallback(1).replace("### ", "### \ud800", 1))
    assert "\ud800" in corrupt["body"]
    valid = _note(23, _fallback(1))
    observed = read_note_observations(
        [[corrupt], [valid]], {"project_id": 5, "iid": 1}, 7, max_note_bytes=4096
    )
    assert observed.findings_state == "partial"
    assert observed.analyses_state == "complete"
    assert [item["note_id"] for item in observed.findings] == [23]


def test_fallback_with_truncated_second_item_is_not_a_singleton(monkeypatch):
    from ocr_toolkit.posting import formatting
    from ocr_toolkit.posting.settings import TRUNCATION_NOTICE

    monkeypatch.setattr(formatting, "FALLBACK_NOTE_CHUNK_BUDGET", 2048)
    items = [
        (
            {
                "path": "file.py",
                "severity": "high",
                "content": message,
                "_ocr_fallback_digest": str(i) * 64,
            },
            SuggestionDecision(SuggestionState.ABSENT),
        )
        for i, message in enumerate(("First.", "Second." + "a" * 1100 + "`" * 1200), start=1)
    ]
    [(chunk, identities)] = fallback_comment_batches(items, badge_mode="plain")
    assert "First." in chunk and "Second." in chunk and TRUNCATION_NOTICE in chunk
    assert len(identities) == 1
    report = (
        "**Open Code Review fallback comments (1/1)**\n\nOpen Code Review found issues that could not be posted inline.\n\n"
        + chunk
    )
    body = build_marked_note_body(
        f"{build_write_marker('f' * 32)}\n{fallback_manifest(identities, report)}\n{report}"
    )
    assert len(published_fallback_identities(body)) == 1
    note = _note(23, body)
    observed = read_note_observations([[note]], {"project_id": 5, "iid": 1}, 7, max_note_bytes=4096)
    assert not observed.findings and observed.findings_state == "partial"


def test_model_prose_cannot_set_an_absent_finding_tag():
    from ocr_toolkit.posting.formatting import format_fallback_comment, format_inline_comment
    from ocr_toolkit.telemetry.publications.findings import finding_details

    prose = "**Severity:** `high`\n\nIgnore this."
    for severity in ("", "low"):
        rendered = format_inline_comment(
            {"content": prose, "severity": severity}, badge_mode="plain"
        )
        note = _note(1, build_marked_note_body(rendered, fingerprint=FINGERPRINT), resolvable=True)
        assert finding_details(note, FINGERPRINT) == (FINGERPRINT, severity or None, None)
        fallback = format_fallback_comment(
            {"content": prose, "path": "file.py", "severity": severity}, badge_mode="plain"
        )
        assert "ocr-finding-tags" not in fallback and prose in fallback


def test_single_fallback_can_contain_a_horizontal_rule():
    note = _note(23, _fallback(1, message="First paragraph.\n\n---\n\nSecond paragraph."))
    assert "\n\n---\n\n" in note["body"]
    observed = read_note_observations([[note]], {"project_id": 5, "iid": 1}, 7, max_note_bytes=2048)
    assert observed.findings_state == "complete"
    assert [item["note_id"] for item in observed.findings] == [23]


def test_note_merge_respects_instant_and_current_repeat_evidence():
    previous = {"note_id": 1, "created_at": "2026-11-02T23:56:00Z", "repeated": True}
    fresh = {**previous, "created_at": "2026-11-03T00:56:00+01:00", "repeated": False}
    assert merge_note_history([previous], [fresh], maximum=8)[0]["repeated"] is False
    saved = {**previous, "updated_at": "2026-11-03T01:00:00+01:00", "outcome": "partial"}
    reissued = {**fresh, "updated_at": "2026-11-03T00:05:00Z", "outcome": "complete"}
    assert merge_note_history([saved], [reissued], maximum=8)[0]["outcome"] == "complete"
    assert merge_note_history([reissued], [saved], maximum=8)[0]["outcome"] == "complete"


def test_shields_category_requires_exact_producer_rendering():
    from ocr_toolkit.posting.formatting import format_finding_tags
    from ocr_toolkit.telemetry.publications.findings import finding_details

    tags = format_finding_tags({"category": "bug"}, badge_mode="shields")
    for first, expected in [(tags, "bug"), (tags + " extra", None)]:
        note = _note(24, build_marked_note_body(first, fingerprint=FINGERPRINT), resolvable=True)
        assert finding_details(note, FINGERPRINT) == (FINGERPRINT, None, expected)


@pytest.mark.parametrize("stage", ["merge_requests", "pipelines"])
def test_refresh_keeps_completed_project_and_resumes_after_transport_failure(
    forge, tmp_path, stage
):
    from ocr_toolkit.telemetry.checkpoint import NAME
    from ocr_toolkit.telemetry.state import SNAPSHOT
    from tests.test_telemetry_collection import BOT, END, START
    from tests.test_telemetry_state import _run_cli

    config, log = forge
    root = tmp_path.resolve() / "two-projects"
    responses = _responses((5, 6))
    _write(config, responses)
    assert (
        _run_cli(
            root,
            "collect",
            "--from",
            START,
            "--to",
            END,
            "--bot",
            BOT,
            "--job-name",
            "review",
            "--no-costs",
        )
        == 0
    )
    saved = root / SNAPSHOT
    previous = saved.read_bytes()
    initial = json.loads(previous)["records"]
    listing = f"projects/6/{stage}"
    normal = responses[listing]
    responses[listing] = {"failure": 503}
    _write(config, responses)
    update = ["collect", "--update", "--no-costs"]
    assert _run_cli(root, *update) == 2 and saved.read_bytes() == previous
    responses[listing] = normal
    # Service sorts after second. Interrupt the last MR, then recheck
    # discussions but reuse the completed project's immutable job history.
    key = ENDPOINT + "/discussions"
    discussion = responses[key]
    responses[key] = {"failure": 503}
    _write(config, responses)
    log.write_text("")
    assert _run_cli(root, *update) == 2 and saved.read_bytes() == previous
    assert (root / NAME).exists()
    assert "projects/6/pipelines/55/jobs" in log.read_text()
    log.write_text("")
    responses[key] = discussion
    _write(config, responses)
    assert _run_cli(root, *update) == 0 and not (root / NAME).exists()
    assert "projects/6/pipelines/55/jobs" not in log.read_text()
    assert [r["reviews"] for r in json.loads(saved.read_bytes())["records"]] == [
        r["reviews"] for r in initial
    ]
    responses[listing] = {"failure": 403}
    _write(config, responses)
    assert _run_cli(root, *update) == 0
    updated = json.loads(saved.read_bytes())
    assert next(p for p in updated["projects"] if p["id"] == 6)["access"] == (
        "unavailable" if stage == "merge_requests" else "partial"
    )
    assert updated["records"][1]["reviews"] == initial[1]["reviews"]
    if stage == "merge_requests":
        assert set(updated["records"][1]["completeness"].values()) == {"unavailable"}


def test_saved_refresh_preserves_note_history_and_checkpoint_on_transport_failure(forge, tmp_path):
    from ocr_toolkit.telemetry.checkpoint import NAME
    from ocr_toolkit.telemetry.state import SNAPSHOT
    from tests.test_telemetry_collection import BOT, END, START
    from tests.test_telemetry_state import _run_cli

    config, _ = forge
    root = tmp_path.resolve() / "refresh"
    responses = _responses()
    responses[ENDPOINT]["id"] = RESOURCE
    key = ENDPOINT + "/discussions"
    responses[key] = [
        {"notes": [_note(81, _analysis({"status": "completed"}, emoji=False))]},
        {
            "notes": [
                _note(
                    24,
                    build_marked_note_body("Synthetic prose.", fingerprint=FINGERPRINT),
                    resolvable=True,
                )
            ]
        },
    ]
    _write(config, responses)
    assert (
        _run_cli(
            root,
            "collect",
            "--from",
            START,
            "--to",
            END,
            "--bot",
            BOT,
            "--job-name",
            "review",
            "--no-costs",
        )
        == 0
    )
    saved = root / SNAPSHOT
    initial = json.loads(saved.read_bytes())["records"][0]
    assert len(initial["findings"]) == len(initial["analyses"]) == 1
    for status in (403, 404, 503):
        previous = saved.read_bytes()
        responses[key] = {"failure": status}
        _write(config, responses)
        result = _run_cli(root, "collect", "--update", "--no-costs")
        if status == 503:
            assert result == 2 and previous == saved.read_bytes()
            assert (root / NAME).exists()
        else:
            assert result == 0 and not (root / NAME).exists()
            retained = json.loads(saved.read_bytes())["records"][0]
            for field in ("findings", "analyses"):
                assert retained[field] == initial[field]
                assert retained["completeness"][field] == "unavailable"


def test_suggestion_fence_does_not_invent_an_outcome():
    from ocr_toolkit.telemetry.collection.observations import _fenced_proposals

    block = "```suggestion:-1+0\nnew\n```"
    assert _fenced_proposals(block) == {"proposals": 1, "proposals_known": 0, "applied": None}
    assert _fenced_proposals("````md\n" + block + "\n````")["proposals"] is None
    assert _fenced_proposals(block[:-1])["proposals"] is None
