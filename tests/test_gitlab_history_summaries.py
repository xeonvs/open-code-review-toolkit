"""Observe which GitLab notes survive pushes and same-revision partial reruns."""

import json
import os
from copy import deepcopy
from dataclasses import replace
from itertools import count
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, gitlab_history
from ocr_toolkit.context.policy import parse_policy
from ocr_toolkit.evidence.gitlink_projection import (
    gitlink_selection_proof,
    make_gitlink_projection,
    manifest_item_id,
    receipted_manifest_selection,
)
from ocr_toolkit.evidence.gitlinks import plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.posting import gitlab, markers, workflow
from ocr_toolkit.posting.settings import auto_approve
from ocr_toolkit.providers.gitlab_discussions import acquire_gitlab_context
from ocr_toolkit.review_coverage import coverage_from_selection
from ocr_toolkit.review_range import ReviewRange, range_payload
from tests.support import gitlab_config, native_range_input
from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab
from tests.test_posting_timing import BOT, MR, _git, _result


def _posting_result(root, base, head, result, version_id, *, excluded_path=None):
    """Bind synthetic native completions and any user exclusion to the immutable diff."""

    output = deepcopy(result)
    reader = GitRepositoryReader(root, local_only=True)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    fingerprints = dict(projection.fingerprints)
    entries = {entry.path: entry for entry in projection.ordinary_diff}
    selected = tuple(entry for path, entry in entries.items() if path != excluded_path)
    completed = []
    for entry in selected:
        item_id = manifest_item_id(entry)
        completed.append(
            {"item_id": item_id, "path": entry.path, "fingerprint": fingerprints[item_id]}
        )
    excluded = (
        [
            {
                "item_id": manifest_item_id(entries[excluded_path]),
                "path": excluded_path,
                "exclude_reason": "user_exclude",
            }
        ]
        if excluded_path is not None
        else []
    )
    output["manifest"]["input"] = {
        **native_range_input(base, head),
        "source_artifact_sha256": gitlink_selection_proof(projection, selected)[
            "source_artifact_sha256"
        ],
    }
    output["manifest"]["coverage"].update(
        selected=completed, completed=completed, excluded=excluded
    )
    receipt = output["_ocr_toolkit"]
    receipt["range"] = range_payload(ReviewRange(base, head))
    receipt["review"].update(source_sha=head, diff_head_sha=head, diff_version_id=version_id)
    selection = receipted_manifest_selection(projection, output)
    receipt["review_coverage"] = coverage_from_selection(projection, selection).payload()
    return output


@pytest.mark.parametrize("mode", ["direct", "draft"])
@pytest.mark.parametrize(
    "scenario", ["clean-exclusion", "open-stale", "open-projected", "open-without-reply"]
)
def test_summary_transition_across_push_and_same_revision_replacements(
    tmp_path, monkeypatch, capsys, set_post_mode, request, mode, scenario
):
    """Read visible summaries and findings separately from successful cleanup responses."""

    omits_open = scenario != "clean-exclusion"
    projected = scenario in {"open-projected", "open-without-reply"}
    has_reply = scenario in {"open-stale", "open-projected"}
    excluded_path = "module.py" if omits_open else "clean.py"
    changed_path = "clean.py" if omits_open else "fresh.py"
    human_reply = "I can still reproduce this in the current change."
    root = tmp_path / "repository"
    root.mkdir()
    path, base, _ = _result(root, finding=True)
    template = json.loads(path.read_text())
    example = Path(__file__).parents[1] / "examples/gitlab/context/policy-discussions.json"
    policy = parse_policy(example.read_bytes())
    (root / "clean.py").write_text("clean = 1\n")
    _git(root, "add", "clean.py")
    _git(root, "commit", "-qm", "include the clean file in the first review")
    first_head = _git(root, "rev-parse", "HEAD")
    baseline = _posting_result(root, base, first_head, template, 17)
    if omits_open:
        baseline["comments"][0].update(severity="high", category="bug")
    monkeypatch.chdir(root)
    set_post_mode(mode)
    auto_approve.cache_clear()
    request.addfinalizer(auto_approve.cache_clear)
    monkeypatch.delenv("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA", raising=False)
    for key, value in {
        "NO_PROXY": "localhost,127.0.0.1",
        "CI_PROJECT_ID": "7",
        "CI_MERGE_REQUEST_IID": "9",
        "CI_PIPELINE_SOURCE": "merge_request_event",
        "CI_MERGE_REQUEST_EVENT_TYPE": "detached",
        "CI_MERGE_REQUEST_DIFF_BASE_SHA": base,
        "GITLAB_API_TOKEN": "synthetic-token",
        "OCR_STRICT_POSTING": "true",
        "OCR_EXIT_CODE": "0",
        "OCR_AUTO_APPROVE": "true" if omits_open else "false",
        "OCR_REVIEW_LANGUAGE": "English",
        "OCR_GITLAB_TARGET_PROTECTION_MODE": "auto",
    }.items():
        monkeypatch.setenv(key, value)

    version_id = 17
    stale_delete = None
    expected_prior_thread = None
    notes, drafts, discussions = {}, {}, {}
    summaries = []
    events = []
    note_ids, draft_ids = count(100), count(200)
    peer_get = _GitLabHandler.do_GET

    def reply(peer, obj=None, code=200):
        body = b"" if obj is None else json.dumps(obj).encode()
        peer.send_response(code)
        peer.send_header("Content-Type", "application/json")
        peer.send_header("Content-Length", str(len(body)))
        peer.end_headers()
        peer.wfile.write(body)

    def publish(body, position):
        note = {
            "id": next(note_ids),
            "author": BOT,
            "body": body,
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
        }
        notes[note["id"]] = note
        discussion_id = f"{note['id']:040x}"
        discussion = {"id": discussion_id, "notes": [note], "individual_note": position is None}
        discussions[discussion_id] = discussion
        if position is not None:
            note.update(type="DiffNote", position=position, resolvable=True, resolved=False)
            return discussion
        if markers.has_summary_run_marker(body):
            summaries.append((note["id"], body))
        return note

    def serve(peer):
        endpoint = urlsplit(peer.path).path
        method = peer.command
        events.append((method, endpoint))
        assert peer.headers["PRIVATE-TOKEN"] == "synthetic-token"
        version = {
            "id": version_id,
            "base_commit_sha": base,
            "start_commit_sha": base,
            "head_commit_sha": type(peer).source_sha,
        }
        if method == "GET":
            if endpoint == "/api/v4/user":
                return reply(peer, BOT)
            if endpoint == f"{MR}/versions":
                return reply(peer, [version])
            if endpoint == f"{MR}/versions/{version_id}":
                diffs = [
                    {
                        "new_path": "module.py",
                        "old_path": "module.py",
                        "diff": "@@ -1 +1 @@\n-value = 1\n+value = 2\n",
                    },
                    {
                        "new_path": "clean.py",
                        "old_path": "clean.py",
                        "new_file": True,
                        "diff": f"@@ -0,0 +1 @@\n+clean = {2 if omits_open and version_id == 18 else 1}\n",
                    },
                ]
                if version_id == 18 and not omits_open:
                    diffs.append(
                        {
                            "new_path": "fresh.py",
                            "old_path": "fresh.py",
                            "new_file": True,
                            "diff": "@@ -0,0 +1 @@\n+fresh = 1\n",
                        }
                    )
                return reply(peer, {**version, "diffs": diffs})
            if endpoint == f"{MR}/notes":
                return reply(peer, list(reversed(notes.values())))
            if endpoint == f"{MR}/discussions":
                return reply(peer, list(discussions.values()))
            if endpoint == f"{MR}/draft_notes":
                return reply(peer, list(drafts.values()))
            if endpoint.startswith(f"{MR}/notes/"):
                note = notes.get(int(endpoint.rsplit("/", 1)[-1]))
                return reply(peer, note, 200 if note else 404)
            return peer_get(peer)
        if method == "POST":
            body = json.loads(peer.rfile.read(int(peer.headers["Content-Length"])))
            if endpoint in {f"{MR}/notes", f"{MR}/discussions"}:
                return reply(peer, publish(body["body"], body.get("position")), 201)
            if endpoint == f"{MR}/draft_notes":
                draft = {"id": next(draft_ids), "author": BOT, **body}
                drafts[draft["id"]] = draft
                return reply(peer, draft, 201)
        if method == "PUT" and endpoint.endswith("/publish"):
            draft = drafts.pop(int(endpoint.split("/")[-2]))
            publish(draft["note"], draft.get("position"))
            return reply(peer, {})
        if method == "DELETE" and endpoint.startswith(f"{MR}/notes/"):
            note_id = int(endpoint.rsplit("/", 1)[-1])
            assert note_id in notes
            if note_id != stale_delete:
                del notes[note_id]
                del discussions[f"{note_id:040x}"]
            return reply(peer, code=204)
        return reply(peer, {}, 404)

    for method in ("GET", "POST", "PUT", "DELETE"):
        monkeypatch.setattr(_GitLabHandler, f"do_{method}", serve, raising=False)

    with _https_gitlab(
        tmp_path / "tls",
        source_sha=first_head,
        target_sha=base,
        diff_base_sha=base,
        diff_start_sha=base,
    ) as api:
        server = api.removesuffix("/api/v4")
        monkeypatch.setenv("CI_SERVER_URL", server)
        monkeypatch.setenv("CI_API_V4_URL", api)
        config = replace(
            gitlab_config(BOT["id"], BOT["username"]),
            server_url=server,
            project_id="7",
            merge_request_iid="9",
            api_token="synthetic-token",
        )

        def verify_context(head, *, summaries_seen):
            """Read the actual posted threads twice through the enrichment adapter."""
            snapshot = acquire_gitlab_context(
                os.environ,
                project_id="7",
                merge_request_iid="9",
                source_sha=head,
                run_id="synthetic_run_0001",
                discussion_policy=policy.forge_discussions,
                remediation_policy=policy.remediation_threads,
                now=1_767_225_660,  # One minute after the peer's fixed creation time.
            )
            general, remediation = snapshot.discussions, snapshot.remediation_threads
            outdated = int(head != first_head and not projected)
            assert general.state == "partial" and general.omitted == summaries_seen
            assert remediation.state == ("partial" if outdated else "complete")
            assert remediation.omitted == outdated
            assert not general.dlp_rejected and not remediation.dlp_rejected
            assert not general.records
            if has_reply and projected and head != first_head:
                (record,) = remediation.records
                assert record.anchor_state == "current" and not record.resolved_count
                assert "Check the updated value." in record.root_body
                assert [(reply.author_class, reply.body) for reply in record.replies] == [
                    ("user", human_reply)
                ]
            else:
                assert not remediation.records

        def post(result, job, expected_deletes=()):
            review = result["_ocr_toolkit"]["review"]
            review["ci_job_id"] = str(job)
            monkeypatch.setenv("CI_COMMIT_SHA", review["source_sha"])
            monkeypatch.setenv("CI_JOB_ID", str(job))
            path.write_text(json.dumps(result))
            before = len(events)
            previous_writes = len(summaries)
            status = cli.main(["post", "--result", str(path)])
            captured = capsys.readouterr()
            assert status == 0, captured.err
            assert "provider did not confirm the mutation" not in captured.err
            steps = events[before:]
            assert [endpoint for method, endpoint in steps if method == "DELETE"] == [
                f"{MR}/notes/{note_id}" for note_id in expected_deletes
            ]
            assert len(summaries) == previous_writes + 1 and not drafts
            current, body = summaries[-1]
            assert markers.note_review_revision(body) == (review["source_sha"], version_id)
            if omits_open and job > 10:
                assert auto_approve().enabled
                assert (
                    "Automatic approval: `not eligible` — "
                    "one or more immutable changed paths were excluded from review."
                ) in body
                assert ("previous findings remain open on this revision" in body) == (
                    projected or job > 11
                )
            # The current marker is unique even when an older summary remains visible.
            run_marker = markers.SUMMARY_RUN_MARKER_RE.search(body)
            assert run_marker is not None
            run = run_marker[0].split("run=")[1].removesuffix(" -->")
            assert workflow.find_current_summary_note(config, run, body) == current
            visible = gitlab.api_get_paginated(config, "/notes?sort=desc&order_by=created_at")
            threads = gitlab.api_get_paginated(config, "/discussions")
            assert visible is not None and threads is not None
            standalone = {
                row["id"]: row
                for thread in threads
                if thread["individual_note"]
                for row in thread["notes"]
            }
            assert standalone == {
                row["id"]: row for row in visible if markers.has_summary_run_marker(row["body"])
            }
            written = dict(summaries)
            assert all(
                row["author"] == BOT and row["body"] == written[note_id]
                for note_id, row in standalone.items()
            )
            discussion_notes = {
                row["id"]: row
                for thread in threads
                if not thread["individual_note"]
                for row in thread["notes"]
            }
            assert discussion_notes == {
                row["id"]: row for row in visible if row["id"] not in standalone
            }
            findings = {
                note_id: row
                for note_id, row in discussion_notes.items()
                if row.get("type") == "DiffNote"
            }
            assert all(row["author"] == BOT for row in findings.values())
            if expected_prior_thread is not None:
                assert [
                    thread for thread in threads if thread["id"] == expected_prior_thread["id"]
                ] == [expected_prior_thread]
            verify_context(review["source_sha"], summaries_seen=len(standalone))
            return current, set(standalone), findings

        original, visible, prior_findings = post(baseline, 10)
        assert visible == {original} and len(prior_findings) == 1
        (root / changed_path).write_text("clean = 2\n" if omits_open else "fresh = 1\n")
        _git(root, "add", changed_path)
        _git(root, "commit", "-qm", "next push")
        next_head = _git(root, "rev-parse", "HEAD")
        assert _git(root, "rev-parse", f"{first_head}:{excluded_path}") == _git(
            root, "rev-parse", f"{next_head}:{excluded_path}"
        )
        monkeypatch.setattr(_GitLabHandler, "source_sha", next_head)
        version_id = 18
        if omits_open:
            (old_id,) = prior_findings
            if projected:
                original_position = prior_findings[old_id]["position"]
                projected_position = {**original_position, "head_sha": next_head}
                for note in (notes[old_id], prior_findings[old_id]):
                    note.update(
                        original_position=deepcopy(original_position),
                        position=deepcopy(projected_position),
                    )
            thread_id = f"{old_id:040x}"
            expected_prior_thread = {
                "id": thread_id,
                "individual_note": False,
                "notes": [prior_findings[old_id]],
            }
            if has_reply:
                response = {
                    "id": next(note_ids),
                    "type": "DiscussionNote",
                    "body": human_reply,
                    "author": {"id": 41, "username": "reviewer"},
                    "created_at": "2026-01-01T00:00:15Z",
                    "updated_at": "2026-01-01T00:00:15Z",
                }
                discussions[thread_id]["notes"].append(response)
                notes[response["id"]] = response
                expected_prior_thread["notes"].append(deepcopy(response))

        verify_context(next_head, summaries_seen=1)
        # A manual native selection exclusion. No signed Toolkit history is supplied.
        next_result = deepcopy(baseline)
        next_result["comments"] = [
            {"path": changed_path, "line": 1, "content": "Check the new value."}
        ]
        if omits_open:
            next_result["comments"][0].update(severity="low", category="maintainability")
        partial = _posting_result(
            root, base, next_head, next_result, 18, excluded_path=excluded_path
        )
        assert gitlab_history.KEY not in partial
        baseline_completed = baseline["manifest"]["coverage"]["completed"]
        partial_coverage = partial["manifest"]["coverage"]
        (skipped,) = partial_coverage["excluded"]
        assert any(
            row["item_id"] == skipped["item_id"] and row["path"] == excluded_path
            for row in baseline_completed
        )
        completed = {row["path"]: row for row in partial_coverage["completed"]}
        assert completed.keys() == ({changed_path} if omits_open else {"module.py", changed_path})
        if omits_open:
            previous = {row["path"]: row for row in baseline_completed}
            assert previous.keys() == completed.keys() | {excluded_path}
            assert previous[changed_path]["fingerprint"] != completed[changed_path]["fingerprint"]
        assert skipped["path"] == excluded_path and skipped["exclude_reason"] == "user_exclude"
        assert not partial_coverage["reused"]
        current, visible, expected_findings = post(partial, 11)
        assert visible == {original, current} and len(expected_findings) == 2
        assert expected_findings.keys() > prior_findings.keys()
        assert all(expected_findings[note_id] == row for note_id, row in prior_findings.items())
        assert {
            (row["position"]["new_path"], row["position"]["head_sha"], row["resolved"])
            for row in expected_findings.values()
        } == {
            ("module.py", next_head if projected else first_head, False),
            (changed_path, next_head, False),
        }

        partial["comments"] = []
        for job in (12, 13):
            current, visible, findings = post(partial, job, (current,))
            assert visible == {original, current} and findings == expected_findings

        if not omits_open:
            stale_delete = current
            current, visible, findings = post(partial, 14, (stale_delete,))
            assert visible == {original, stale_delete, current} and findings == expected_findings

    assert not any(endpoint.endswith("/approve") for _, endpoint in events)
    assert not gitlab_history.ARTIFACT.exists()
