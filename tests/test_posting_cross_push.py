"""Two publications against the same synthetic GitLab MR and its retained discussions."""

from copy import deepcopy

import pytest

from ocr_toolkit.posting import gitlab, markers, snapshot, workflow
from tests.support import gitlab_config, native_range_input
from tests.test_posting_freshness import _commit, _git
from tests.test_posting_v11_flow import _result


class OriginalThreadDuplicated(AssertionError):
    """The first thread survived but an exact second copy was also published."""


@pytest.mark.parametrize(
    ("change", "visible"),
    [
        pytest.param(
            {},
            None,
            id="exact-repeat",
            marks=pytest.mark.xfail(
                strict=True, raises=OriginalThreadDuplicated, reason="#385 cross-push carry-forward"
            ),
        ),
        pytest.param(
            {"content": "Check the return value."},
            "Check the return value.",
            id="different-finding",
        ),
        pytest.param({"severity": "high"}, "high", id="changed-severity"),
        pytest.param(
            {"suggestion_code": "return write(data)"}, "return write(data)", id="changed-suggestion"
        ),
    ],
)
def test_cross_push_visible_discussions(tmp_path, monkeypatch, change, visible):
    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "init", "-q")
    base = _commit(tmp_path, "base")
    (tmp_path / "module.py").write_text("write(data)\n", encoding="utf-8")
    _git(tmp_path, "add", "module.py")
    first_head = _commit(tmp_path, "add reviewed line")

    monkeypatch.setenv("OCR_POST_MODE", "draft")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_: None)
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_: None)
    monkeypatch.setattr(workflow, "post_review_note_bounded", lambda *_: {"id": 777})
    drafts = {}
    discussions = []

    def history(_config, endpoint, **_kwargs):
        if endpoint == "/discussions":
            return deepcopy(discussions)
        if endpoint.startswith("/notes?"):
            return [deepcopy(thread["notes"][0]) for thread in discussions]
        assert endpoint == "/draft_notes" and not drafts
        return []

    def create(**request):
        assert request["url"].endswith("/draft_notes")
        draft_id = 101 + len(discussions)
        drafts[draft_id] = request["data"]
        return gitlab.GitLabWriteResult("posted", draft_note_id=draft_id)

    def publish(_config, draft_id):
        draft = drafts.pop(draft_id)
        note = {
            "id": draft_id,
            "body": draft["note"],
            "position": draft["position"],
            "type": "DiffNote",
            "author": {"id": 7},
            "resolved": False,
        }
        discussions.append({"id": f"{draft_id:040x}", "notes": [note]})
        return True

    monkeypatch.setattr(snapshot, "api_get_paginated", history)
    monkeypatch.setattr(gitlab, "api_write_url_detailed", create)
    monkeypatch.setattr(gitlab, "publish_draft_note", publish)
    monkeypatch.setattr(
        gitlab, "delete_discussion_note", lambda *_: pytest.fail("original thread deleted")
    )
    finding = {
        "path": "module.py",
        "line": 1,
        "start_line": 1,
        "end_line": 1,
        "content": "Close the file.",
        "severity": "medium",
        "existing_code": "write(data)",
        "suggestion_code": "with_file(data)",
    }

    def review(head, version, comment):
        result = _result("clean")
        result["manifest"]["input"] = native_range_input(base, head)
        result["_ocr_toolkit"]["review"].update(
            source_sha=head,
            diff_head_sha=head,
            diff_base_sha=base,
            diff_start_sha=base,
            diff_version_id=version,
        )
        result["_ocr_toolkit"]["range"].update(
            base_sha=base, head_sha=head, exact_range=f"{base}..{head}"
        )
        result["comments"] = [comment.copy()]
        assert workflow.post_results(gitlab_config(), result) == 0
        assert not drafts

    review(first_head, 7, finding)
    assert len(discussions) == 1
    original = deepcopy(discussions[0])
    first = original["notes"][0]
    assert first["id"] == 101 and markers.note_review_revision(first["body"]) == (first_head, 7)
    assert "with_file(data)" in first["body"]

    second_head = _commit(tmp_path, "unrelated change")
    review(second_head, 8, {**finding, **change})
    assert discussions[0] == original
    if visible is None and len(discussions) == 1:
        return

    assert len(discussions) == 2
    second = discussions[1]["notes"][0]
    assert discussions[1]["id"] != original["id"] and second["id"] != first["id"]
    assert markers.note_review_revision(second["body"]) == (second_head, 8)
    assert second["position"]["new_path"] == first["position"]["new_path"] == "module.py"
    assert second["position"]["new_line"] == first["position"]["new_line"] == 1
    if visible is None:
        # The ownership and write markers identify separate publications.
        assert second["body"].split("\n", 2)[2] == first["body"].split("\n", 2)[2]
        raise OriginalThreadDuplicated("two published discussions for the same finding")
    assert visible in second["body"] and visible not in first["body"]
