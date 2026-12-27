"""Publish real HTTP requests to a peer that silently discards an accepted draft."""

import json
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import count as sequence
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest

from ocr_toolkit.posting import snapshot, workflow
from ocr_toolkit.posting.draft_positions import patch_coordinate
from ocr_toolkit.telemetry.metrics.technical import technical_summary
from ocr_toolkit.telemetry.publications.summary import parse_publication
from tests.support import gitlab_config, native_range_input
from tests.test_posting_freshness import _commit, _git
from tests.test_posting_v11_flow import _result


@pytest.mark.parametrize(
    "scenario",
    [
        "",
        "unreadable",
        "duplicate",
        "foreign",
        "wrong_position",
        "edited_inline",
        "edited_fallback",
        "edited_summary",
        "fallback_missing",
        "summary_missing",
        "paginated",
        "default_limit",
        "outside",
        "empty",
        "restricted",
    ],
)
def test_visible_draft_delivery(tmp_path, monkeypatch, capsys, scenario, set_post_mode):
    listing = scenario if scenario in {"outside", "empty", "restricted"} else ""
    failure = "" if listing else scenario
    if listing:
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "init", "-q")
    source = tmp_path / "module.py"
    source.write_text("before\nafter\ntail\nend\n")
    _git(tmp_path, "add", "module.py")
    base = _commit(tmp_path, "base")
    source.write_text("before\nadded\nafter\ntail\nend\n")
    _git(tmp_path, "add", "module.py")
    extra = [f"extra-{i}.py" for i in range(7)]
    if listing:
        for name in extra:
            (tmp_path / name).write_text("one\ntwo\n")
        _git(tmp_path, "add", *extra)
    head = _commit(tmp_path, "change")
    version = {"id": 5, "head_commit_sha": head, "base_commit_sha": base, "start_commit_sha": base}
    patch = "@@ -1,2 +1,3 @@\n before\n+added\n after\n"
    entry = {"new_path": "module.py", "old_path": "previous.py", "diff": patch}
    diffs = [] if listing == "empty" else [entry]
    flags = ("collapsed", "too_large", "deleted_file")
    if listing == "restricted":
        diffs.extend({"new_path": extra[i], flag: True} for i, flag in enumerate(flags))
    versions_read = []
    # Model independent Analysis state owned by the same bot. The normal
    # review transaction must never publish, count or adopt either identity.
    reservation = {
        "id": 91,
        "author": {"id": 7},
        "note": "<!-- open-code-review-analysis-attempt -->",
    }
    prior = {
        "id": 92,
        "author": {"id": 7},
        "body": "<!-- open-code-review-analysis -->\nPrior impact",
        "type": None,
    }
    drafts, visible, positions = {91: reservation.copy()}, [prior.copy()], []
    pages = set()
    cleanup = []
    draft_ids = sequence(100)
    set_post_mode("draft")
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_: None)
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_: None)
    finalize = workflow.finalize_previous_review_state

    def cleanup_previous(config, refs, *args, **kwargs):
        assert 91 in refs.all_draft_note_ids and 91 not in refs.draft_note_ids
        assert 92 in refs.all_plain_note_ids and 92 not in refs.plain_note_ids
        cleanup.append(1)
        return finalize(config, refs, *args, **kwargs)

    monkeypatch.setattr(workflow, "finalize_previous_review_state", cleanup_previous)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, obj, code=200):
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(obj).encode())

        def page(self, items):
            query = parse_qs(urlsplit(self.path).query)
            size = int(query["per_page"][0])
            number = int(query["page"][0])
            pages.add((urlsplit(self.path).path.rsplit("/", 1)[-1], number))
            end = number * size
            return self.respond(items[end - size : end])

        def do_GET(self):
            endpoint = urlsplit(self.path).path
            if endpoint.endswith("/versions"):
                return self.respond([version])
            if endpoint.endswith("/versions/5"):
                versions_read.append(5)
                return self.respond({**version, "diffs": diffs})
            if endpoint.endswith("/discussions"):
                threads = [
                    {"id": f"{note['id']:040x}", "notes": [note]}
                    for note in visible
                    if note["type"] == "DiffNote"
                ]
                if failure == "paginated":
                    if "page=2" in self.path:
                        return self.respond([])
                    threads.extend(
                        {"notes": [{"body": "other note"}]} for _ in range(100 - len(threads))
                    )
                if failure == "unreadable" and positions:
                    return self.respond({"unexpected": "page"})
                if failure == "duplicate":
                    threads += threads[:1]
                return self.page(threads)
            if endpoint.endswith("/draft_notes"):
                return self.page(list(drafts.values()))
            if endpoint.endswith("/notes"):
                return self.page(visible)
            return self.respond({}, 404)

        def do_POST(self):
            if not self.path.endswith("/draft_notes"):
                return self.respond({}, 404)
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            note_id = next(draft_ids)
            drafts[note_id] = payload
            if "position" in payload:
                positions.append(payload["position"])
            self.respond({"id": note_id}, 201)

        def do_PUT(self):
            draft = drafts.pop(int(self.path.split("/")[-2]))
            if "drop this draft" in draft["note"] and "position" in draft:
                return self.respond({})
            if failure == "fallback_missing" and "fallback comments (" in draft["note"]:
                return self.respond({})
            if failure == "summary_missing" and "- Posting:" in draft["note"]:
                return self.respond({})
            if failure == "wrong_position" and "position" in draft:
                draft["position"] = {**draft["position"], "new_line": 99}
            if (
                (failure == "edited_inline" and "position" in draft)
                or (failure == "edited_fallback" and "fallback comments (" in draft["note"])
                or (failure == "edited_summary" and "- Posting:" in draft["note"])
            ):
                draft["note"] += " edited"
            visible.append(
                {
                    "body": draft["note"],
                    "author": {"id": 8 if failure == "foreign" else 7},
                    "id": len(visible) + 1,
                    "type": "DiffNote" if "position" in draft else None,
                    "position": draft.get("position"),
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                }
            )
            return self.respond({})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        comments = [
            {"path": "module.py", "line": line, "content": body}
            for line, body in (
                (2, "added line"),
                (3, "context line"),
                (5, "outside line"),
                (4, "drop this draft"),
                (20, "past EOF"),
            )
        ]
        if scenario == "default_limit":
            monkeypatch.delenv("OCR_MAX_POST_COMMENTS", raising=False)
            comments = [
                {"path": "module.py", "line": 2, "content": f"Check item {i}."}
                for i in range(1, 102)
            ]
        if listing:
            paths = extra[:3] if listing == "restricted" else [*extra, extra[0], "unchanged.py"]
            comments = [
                {"path": name, "line": 1, "content": f"Check item {i}."}
                for i, name in enumerate(paths)
            ]
            if listing == "outside":
                monkeypatch.setenv("OCR_MAX_POST_COMMENTS", str(len(comments)))
                comments.insert(0, {"path": extra[0], "line": 2, "content": "TBD"})
                comments.append({"path": extra[0], "line": 2, "content": "Over the cap."})
        result = _result("clean")
        result["comments"] = comments
        result["manifest"]["input"] = native_range_input(base, head)
        result["_ocr_toolkit"]["range"].update(
            base_sha=base, head_sha=head, exact_range=f"{base}..{head}"
        )
        result["_ocr_toolkit"]["review"].update(
            source_sha=head,
            diff_head_sha=head,
            diff_base_sha=base,
            diff_start_sha=base,
            diff_version_id=5,
        )
        config = replace(gitlab_config(), server_url=f"http://127.0.0.1:{server.server_port}")
        status = workflow.post_results(config, result)
        if not listing and failure in ("", "summary_missing"):
            refs = snapshot.collect_previous_bot_comment_refs(config)
            assert 91 in refs.all_draft_note_ids and 91 not in refs.draft_note_ids
            assert 92 in refs.all_plain_note_ids and 92 not in refs.plain_note_ids
            assert parse_publication(prior["body"]) is None
            _, count = snapshot.filter_previously_published_comments(comments[-2:], refs)
            assert count == 2
            changed = [{**comments[-1], "content": comments[-1]["content"].upper()}]
            assert snapshot.filter_previously_published_comments(changed, refs)[1] == 0
            next(note for note in visible if "fallback comments (" in note["body"])[
                "last_edited_by"
            ] = {"id": 8}
            edited = snapshot.collect_previous_bot_comment_refs(config)
            assert snapshot.filter_previously_published_comments(comments[-2:], edited)[1] == 0
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    output, errors = capsys.readouterr()
    assert drafts.get(91) == reservation
    assert visible.pop(0) == prior
    assert all("open-code-review-analysis-attempt" not in note["body"] for note in visible)
    if scenario == "default_limit":
        assert status == 0 and cleanup and drafts == {91: reservation}
        assert {("discussions", 2), ("notes", 2)} <= pages
        assert len(positions) == 100
        inline = [note["body"] for note in visible if note["type"] == "DiffNote"]
        assert len(inline) == 100
        assert all(f"Check item {i}." in body for i, body in enumerate(inline, 1))
        omitted, summary = [note["body"] for note in visible if note["type"] is None]
        assert "Check item 101." not in omitted
        metrics = parse_publication(summary)
        assert metrics["posting"]["inline"] == 100
        assert metrics["posting"]["omitted"] == 1
        return
    if listing:
        assert status == 0 and cleanup and not positions and versions_read == [5]
        fallback, *omissions, summary = [note["body"] for note in visible]
        assert fallback.count("Check item") == len(paths)
        assert "Комментарии Open Code Review" in fallback
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
        metrics = parse_publication(summary)
        assert metrics["posting"]["fallback"] == len(paths)
        technical = technical_summary([metrics], {}, prices={}, costs=False)
        assert technical["counts"]["fallback_reasons"] == metrics["fallback_reasons"]
        if listing == "outside":
            assert "TBD" not in fallback and "Over the cap." not in fallback
            assert metrics["posting"]["omitted"] == 1
            assert len(omissions) == 1
            assert omissions[0].count("**Пропущенные комментарии Open Code Review**") == 1
            assert metrics["fallback_reasons"] == {"outside_gitlab_diff": 8, "invalid_position": 1}
            assert "не попали в diff GitLab" in fallback and "— 8" in fallback
            assert errors.count("reason=outside_gitlab_diff") == 1
            assert "comments=8 paths=7" in errors and "extra-4.py" in errors
            assert "extra-5.py" not in errors and "unchanged.py" in errors
        elif listing == "restricted":
            assert metrics["fallback_reasons"] == dict.fromkeys(flags, 1)
            assert all(text in fallback for text in ("свернул", "слишком велики", "удалён"))
        else:
            assert metrics["fallback_reasons"] == {"invalid_position": len(comments)}
            assert "outside_gitlab_diff" not in errors and "лимита" not in fallback
        return
    assert [(p["new_line"], p.get("old_line")) for p in positions] == [
        (2, None),
        (3, 2),
        (5, 4),
        (4, 3),
    ]
    assert all(p["old_path"] == "previous.py" and p["head_sha"] == head for p in positions)
    if failure:
        assert status == 1 and not cleanup and "Posted OCR comments" not in output
        assert any("- Posting:" in note["body"] for note in visible) == (
            failure == "edited_summary"
        )
        return
    assert status == 0 and cleanup and drafts == {91: reservation}
    assert "inline=3, fallback=2, omitted=0, total=5" in output
    fallback, summary = [note["body"] for note in visible if note["type"] is None]
    assert fallback.count("drop this draft") == fallback.count("past EOF") == 1
    from ocr_toolkit.posting.markers import published_fallback_identities

    assert len(published_fallback_identities(fallback)) == 2
    assert not published_fallback_identities(fallback.replace("past EOF", "edited finding"))
    assert "- Posting: 3 inline, 2 fallback" in summary
    metrics = parse_publication(summary)
    assert metrics["posting"]["inline"] == 3 and metrics["posting"]["fallback"] == 2
    assert metrics["fallback_reasons"] == {"invalid_position": 1, "missing_published_note": 1}


@pytest.mark.parametrize(
    ("patch", "line", "expected"),
    [
        ("@@ -1,2 +1,0 @@\n-a\n-b\n", 1, (False, None)),
        ("@@ -1,2 +0,0 @@\n-a\n-b\n", 1, (True, 3)),
        ("@@ -2,0 +3 @@\n+x\n@@ -4 +5,0 @@\n-y\n", 4, (False, None)),
        ("@@ -2,0 +3 @@\n+x\n@@ -4 +4,0 @@\n-y\n", 4, (True, 3)),
        ("@@ -1 +1 @@\n", 1, (False, None)),
        ("@@ -1 +1 @@\n@@ -2 +2 @@\n same\n", 2, (False, None)),
        ("@@ -1 +1 @@\n same\n+extra\n", 1, (False, None)),
        ("@@ -1 +1 @@\n same\ninvalid\n", 1, (False, None)),
        ("@@ -1 +1 @@\n same\n\\ No newline at end of file\n", 1, (True, 1)),
    ],
)
def test_patch_gaps_and_malformed_hunks(patch, line, expected):
    assert patch_coordinate(patch, line, new_file=False, file_lines=10) == expected
