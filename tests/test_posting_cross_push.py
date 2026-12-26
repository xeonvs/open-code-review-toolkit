"""Two publications against the same synthetic GitLab MR and its retained discussions."""

import hashlib
import json
from copy import deepcopy

import pytest

from ocr_toolkit.posting import gitlab, markers, snapshot, workflow
from tests.support import gitlab_config, native_range_input
from tests.test_posting_freshness import _commit, _git
from tests.test_posting_v11_flow import _result


@pytest.mark.parametrize(
    ("change", "visible", "scenario"),
    [
        pytest.param({}, None, "retry", id="same-version-exact"),
        pytest.param({}, None, "retry-remap", id="retry-inferred-line"),
        pytest.param({}, None, "reply-miss", id="miss-with-human-reply"),
        pytest.param({}, None, "miss", id="same-version-missing"),
        pytest.param({}, None, "projected", id="gitlab-ce-current-position"),
        pytest.param({}, "Close the file.", "moved", id="projected-changed-blob"),
        pytest.param({}, None, "push", id="exact-repeat"),
        pytest.param({}, None, "version-only", id="new-version-same-head"),
        pytest.param({}, None, "shift", id="unique-shift"),
        pytest.param({}, "Close the file.", "remap", id="revalidate-inferred-line"),
        pytest.param({}, "suggestion", "invalid-text", id="currently-omitted-suggestion"),
        pytest.param({}, "Close the file.", "missing-date", id="missing-edit-timestamps"),
        pytest.param({}, None, "reanchored", id="original-position-after-reanchor"),
        pytest.param({}, "Close the file.", "edited-date", id="edited-visible-text"),
        pytest.param({}, "with_file(data)", "omitted", id="previously-omitted-suggestion"),
        pytest.param(
            {"content": "Check the return value."},
            "Check the return value.",
            "limit",
            id="retained-finding-before-cap",
        ),
        pytest.param({}, "Close the file.", "edited", id="retain-edited-discussion"),
        pytest.param({}, "Close the file.", "missing-id", id="malformed-history"),
        pytest.param({}, None, "reply", id="human-reply-retained"),
        pytest.param({}, None, "resolved", id="resolution-retained"),
        pytest.param({}, "Close the file.", "ambiguous", id="ambiguous-shift"),
        pytest.param({}, "Close the file.", "legacy", id="legacy-marker"),
        pytest.param({"content": "New finding."}, None, "failure", id="failed-second-publish"),
        pytest.param(
            {"content": "Check the return value."},
            "Check the return value.",
            "push",
            id="different-finding",
        ),
        pytest.param({"severity": "high"}, "high", "push", id="changed-severity"),
        pytest.param(
            {"suggestion_code": "return write(data)"},
            "return write(data)",
            "push",
            id="changed-suggestion",
        ),
    ],
)
@pytest.mark.usefixtures("fresh_auto_approve")
def test_cross_push_visible_discussions(
    tmp_path, monkeypatch, change, visible, scenario, set_post_mode
):
    """Keep prior discussions and exclude their open files from the next inventory."""
    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "init", "-q")
    base = _commit(tmp_path, "base")
    source = "write(data)\n" * (2 if scenario == "ambiguous" else 1)
    (tmp_path / "module.py").write_text(source, encoding="utf-8")
    _git(tmp_path, "add", "module.py")
    first_head = _commit(tmp_path, "add reviewed line")

    set_post_mode("draft")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true" if scenario in {"push", "miss"} else "false")
    monkeypatch.setattr(
        gitlab, "approve_merge_request", lambda *_: pytest.fail("finding allowed approval")
    )
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_: None)
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_: None)
    summaries = []

    def summary(_config, _title, body, _transaction):
        summaries.append(body)
        return {"id": 777}

    monkeypatch.setattr(workflow, "post_review_note_bounded", summary)
    if scenario == "limit":
        monkeypatch.setattr(workflow, "max_post_comments", lambda: 1)
    drafts = {}
    discussions = []

    def history(_config, endpoint, **_kwargs):
        if endpoint == "/discussions":
            history = deepcopy(discussions)
            if scenario == "missing-id" and history:
                history[0]["notes"][0].pop("id")
            return history
        if endpoint.startswith("/notes?"):
            return [deepcopy(thread["notes"][0]) for thread in discussions]
        assert endpoint == "/draft_notes" and not drafts
        return []

    def create(**request):
        assert request["url"].endswith("/draft_notes")
        draft_id = 101 + len(discussions)
        drafts[draft_id] = request["data"]
        return gitlab.GitLabWriteResult(
            "posted", draft_note_id=draft_id, write_id=request["write_id"], create_kind="draft"
        )

    def publish(_config, draft_id):
        draft = drafts.pop(draft_id)
        if scenario == "failure" and discussions:
            return False
        note = {
            "id": draft_id,
            "body": draft["note"],
            "position": draft["position"],
            "type": "DiffNote",
            "author": {"id": 7},
            "resolved": False,
            "created_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:00:00Z",
        }
        discussions.append({"id": f"{draft_id:040x}", "notes": [note]})
        return True

    monkeypatch.setattr(
        gitlab,
        "api_get_paginated",
        lambda _config, endpoint, **_kw: (
            deepcopy(discussions) if endpoint == "/discussions" else history(_config, endpoint)
        ),
    )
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

    def review(head, version, comment, *, expected_exit=0):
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
        result["comments"] = [comment.copy()] if comment else []
        if scenario in {"remap", "retry-remap"}:
            for field in ("line", "start_line", "end_line"):
                result["comments"][0].pop(field, None)
        if scenario == "limit" and version == 8:
            result["comments"].insert(0, finding.copy())
        rows = (tmp_path / "module.py").read_bytes().decode("utf-8", errors="replace").splitlines()
        patch = f"@@ -0,0 +1,{len(rows)} @@\n" + "".join(f"+{row}\n" for row in rows)

        def version_detail(_config, endpoint, *, method):
            assert endpoint == f"/versions/{version}" and method == "GET"
            return {
                "id": version,
                "base_commit_sha": base,
                "head_commit_sha": head,
                "start_commit_sha": base,
                "diffs": [
                    {
                        "old_path": "module.py",
                        "new_path": "module.py",
                        "new_file": True,
                        "diff": patch,
                    }
                ],
            }

        with monkeypatch.context() as invocation:
            invocation.setattr(gitlab, "api_request", version_detail)
            if scenario in {"miss", "reply-miss"} and not comment:
                # The full retry saw no findings on either file.
                history = workflow.gitlab_history
                result[history.KEY] = {}
                invocation.setenv("GITLAB_API_TOKEN", "synthetic-runner")

                def verify(payload):
                    payload.pop(history.KEY)
                    clean = history._paths({"module.py", "other.py"})
                    return {"skipped": [], "body": {"clean": clean}}

                invocation.setattr(history, "verify", verify)
            if scenario == "omitted" and version == 7:
                invocation.chdir(tmp_path.parent)  # Simulate unavailable suggestion source.
            assert workflow.post_results(gitlab_config(), result) == expected_exit
        assert not drafts

    review(first_head, 7, finding)
    assert len(discussions) == 1
    note = discussions[0]["notes"][0]
    if scenario in {"reply", "reply-miss"}:
        discussions[0]["notes"].append({"id": 512, "body": "Investigating.", "author": {"id": 41}})
    if scenario == "resolved":
        note["resolved"] = True
    if scenario == "missing-date":
        del note["created_at"], note["updated_at"]
    if scenario == "edited":
        note["last_edited_by"] = {"id": 41}
    if scenario == "edited-date":
        note.update(created_at="2026-01-01T10:00:00Z", updated_at="2026-01-01T11:00:00Z")
        note["body"] = note["body"].replace("Close the file.", "Edited by a reviewer.")
    if scenario == "legacy":
        lines = note["body"].split("\n", 2)
        lines[1] = markers.build_write_marker(markers.write_id_from_body(note["body"]))
        note["body"] = "\n".join(lines)
    original = deepcopy(discussions[0])
    first = original["notes"][0]
    assert first["id"] == 101 and markers.note_review_revision(first["body"]) == (first_head, 7)
    assert ("with_file(data)" in first["body"]) == (scenario != "omitted")

    if scenario in {"retry", "miss", "reply-miss", "retry-remap"}:
        review(first_head, 7, finding if scenario.startswith("retry") else None)
        assert discussions == [original]
        if scenario in {"miss", "reply-miss"}:
            assert "previous findings remain open" in summaries[-1]
            inventory = json.loads(workflow.gitlab_history.ARTIFACT.read_text())
            assert inventory["body"]["clean"] == [hashlib.sha256(b"other.py").hexdigest()]
        else:
            assert "1 matching previous finding retained" in summaries[-1]
        return

    line = 1
    if scenario == "moved":
        (tmp_path / "module.py").write_text(source + "# changed\n", encoding="utf-8")
        _git(tmp_path, "add", "module.py")
    if scenario in {"shift", "ambiguous", "reanchored"}:
        (tmp_path / "module.py").write_text("# new line\n" + source, encoding="utf-8")
        _git(tmp_path, "add", "module.py")
        line = 2
    if scenario == "invalid-text":
        (tmp_path / "module.py").write_bytes(b"write(data)\n#\xff\n")
        _git(tmp_path, "add", "module.py")
    second_head = first_head if scenario == "version-only" else _commit(tmp_path, "second push")
    if scenario in {"projected", "moved"}:
        note["position"]["head_sha"] = second_head
        original = deepcopy(discussions[0])
    if scenario == "reanchored":
        note["original_position"] = deepcopy(note["position"])
        note["position"].update(head_sha=second_head, new_line=line)
        original = deepcopy(discussions[0])
    review(
        second_head,
        8,
        {**finding, **change, "line": line, "start_line": line, "end_line": line},
        expected_exit=int(scenario == "failure"),
    )
    assert discussions[0] == original
    if visible is None:
        assert len(discussions) == 1
        if scenario == "projected":
            assert "1 matching previous finding retained" in summaries[-1]
            review(second_head, 8, None)
            assert discussions == [original]
            assert "previous findings remain open" in summaries[-1]
        if scenario in {"push", "version-only", "shift", "reanchored"}:
            assert "1 matching previous finding retained" in summaries[-1]
        return

    assert len(discussions) == 2
    second = discussions[1]["notes"][0]
    assert discussions[1]["id"] != original["id"] and second["id"] != first["id"]
    assert markers.note_review_revision(second["body"]) == (second_head, 8)
    assert second["position"]["new_path"] == first["position"]["new_path"] == "module.py"
    assert second["position"]["new_line"] == line and first["position"]["new_line"] == 1
    assert visible.lower() in second["body"].lower()
    if scenario == "limit":
        assert "1 matching previous finding retained" in summaries[-1]
        assert "omitted by posting limit" not in summaries[-1]
    if change:
        assert visible not in first["body"]


def test_same_head_exact_root_survives_additional_historical_copies():
    from ocr_toolkit.posting.repeats import filter_cross_revision_repeats

    comment = {"path": "module.py", "line": 7, "content": "Check the index."}
    digest = markers.repeat_digest(comment)
    assert digest
    history = {digest: {("a" * 40, "module.py", 7), ("b" * 40, "module.py", 9)}}
    assert filter_cross_revision_repeats([comment], history, "a" * 40) == ([], 1)


def test_inferred_line_cannot_claim_an_explicit_marker():
    finding = {"path": "module.py", "existing_code": "work()", "content": "Check the result."}
    assert markers.repeat_digest({**finding, "line": 12})
    assert markers.repeat_digest({**finding, "line": 0}) is None
    assert markers.repeat_digest(finding) is None


def test_repeat_marker_uses_only_public_scalar_finding_fields():
    public = {"path": "module.py", "line": 2, "content": "Close the file."}
    marker = markers.repeat_digest(public)
    assert marker
    assert markers.repeat_digest({**public, "thinking": "synthetic private reasoning"}) == marker
    assert markers.repeat_digest({**public, "content": {"internal": "example"}}) is None


def test_repeat_marker_accepts_gitlab_crlf():
    digest = "d" * 64
    marker = "<!-- open-code-review-bot fp=01234567 -->"
    write = markers.build_write_marker("b" * 32, digest)
    assert markers.published_repeat_digest(f"{marker}\r\n{write}\r\nfinding") == digest


def test_remapped_copy_cannot_clear_a_second_open_root():
    """Two dropped inputs can account for only one published finding."""
    from ocr_toolkit.posting.repeats import filter_cross_revision_repeats

    missing = {"path": "module.py", "content": "Check the index."}
    explicit = {**missing, "line": 7}
    digest = markers.repeat_digest(explicit)
    assert digest
    head = "a" * 40
    root = (head, "module.py", 7)
    matched = set()
    assert filter_cross_revision_repeats(
        [explicit, missing],
        {digest: {root, (head, "module.py", 9)}},
        head,
        locate_missing=lambda item: {**item, "line": 7},
        matched_roots=matched,
    ) == ([], 2)
    assert matched == {(digest, root)}
