"""Exercise production enriched GitLab history through review, post and later jobs."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from ocr_toolkit import cli, gitlab_history, native_capabilities, review_runner
from ocr_toolkit.posting import gitlab, history, markers
from ocr_toolkit.providers import gitlab_discussions
from ocr_toolkit.review_coverage import parse_review_coverage
from ocr_toolkit.review_range import ReviewRange
from tests.analysis_peer import source_probe
from tests.gitlab_history_jobs import start_runner
from tests.gitlab_history_peer import BOT, MR, PROJECT, TOKEN, history_peer
from tests.support import gitlab_config
from tests.test_gitlab_history_inputs import _ComparisonPeer
from tests.test_gitlab_history_traces import (
    _C_SHARP,
    _EXCLUDED,
    _PYTHON,
    _RULES,
    _job_environment,
    _main_group,
    _prepare_native,
    _protected_context_policy,
    _run_review,
)
from tests.test_gitlab_provider import _GitLabHandler
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git

_METER = "src/independent_meter.py"
_PATHS = {_PYTHON, _C_SHARP, _METER}
_FINDING = "The reconciliation count differs from the report count."


def _meter(first_value, remaining_value=202):
    return "".join(
        f"def meter_{index}():\n    return {remaining_value if index else first_value}\n\n"
        for index in range(100)
    )


def _repo(tmp_path, execution, env, *, with_finding, rule_exclusion, limited=False):
    """Keep the comparison files independent of the later function-body edits."""

    python = "".join(f"amount_{index} = 1\n" for index in range(100))
    csharp = (
        "public static class ReportValues {\n"
        + "".join(f"    public const int Rows{index} = 1;\n" for index in range(100))
        + "}\n"
    )
    context = _protected_context_policy()
    if limited:
        (key,) = context
        policy = json.loads(context[key])
        policy["forge_discussions"]["max_threads"] = 1
        context[key] = json.dumps(policy)
    changes = {}
    if rule_exclusion:
        context[_EXCLUDED] = "# Operations\n\nBefore.\n"
        context[_RULES] = json.dumps({"include": ["*.md"], "exclude": [_EXCLUDED]})
        changes[_EXCLUDED] = "# Operations\n\nAfter.\n"
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=_METER,
        baseline=_meter(101, 101),
        changed=_meter(202),
        context_files={_PYTHON: python, _C_SHARP: csharp, **context},
    )
    updated = python.replace(" = 1", " = 2")
    if with_finding:
        updated = updated.replace("amount_0 = 2", "amount_0 = 3", 1)
    head = _edit(root, env, {_PYTHON: updated, _C_SHARP: csharp.replace(" = 1", " = 2"), **changes})
    return root, ReviewRange(base, head)


def _inventory(raw, job, refs):
    envelope = json.loads(raw)
    assert envelope.keys() - {"relays"} == {"body", "mac"}
    body = envelope["body"]
    if "published" in body:
        publication = body["published"]
        assert publication.keys() == {"inputs", "discussion"}
        assert publication["discussion"] == body["discussion"]
        assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in publication.values())
    assert body.keys() - {"published"} == {
        "job",
        "scope",
        "version",
        "groups",
        "eligible",
        "parent",
        "discussion",
        "partition",
        "unlinked",
        "created",
    }
    assert envelope["mac"] == gitlab_history._mac("groups-v2", body)
    assert body["version"] == 2 and body["job"] == gitlab_history._job()
    assert body["job"]["head"] == refs.head and body["job"]["job"] == job
    assert len(body["groups"]) == len(_PATHS)
    assert all(value.encode() not in raw for value in (*_PATHS, _FINDING, "Rows0", TOKEN))
    member_ids = []
    for group in body["groups"]:
        assert group.keys() == {
            "members",
            "job",
            "origin",
            "reads",
            "diffs",
            "findings",
            "inputs",
            "eligible",
        }
        (member,) = group["members"]
        assert re.fullmatch(r"[0-9a-f]{64}", member)
        assert re.fullmatch(r"[0-9a-f]{64}", group["origin"])
        member_ids.append(member)
    assert len(set(member_ids)) == len(_PATHS)
    return envelope


@pytest.mark.parametrize(
    ("mode", "with_finding", "fault"),
    [
        ("direct", True, None),
        ("draft", True, None),
        ("direct", False, None),
        ("direct", True, "before_review"),
        ("direct", True, "before_post"),
        ("direct", True, "after_post"),
        ("draft", True, "retried_check"),
        ("direct", True, "intent"),
        ("direct", True, "label"),
        ("draft", True, "label"),
        ("direct", False, "displacement"),
        ("draft", False, "displacement"),
        ("direct", False, "displacement-reversed"),
        ("draft", False, "displacement-reversed"),
        ("direct", True, "stale"),
        ("draft", True, "stale"),
        ("direct", True, "moved"),
        ("draft", True, "moved"),
    ],
)
def test_enriched_reuse_across_detached_jobs(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    fresh_auto_approve,
    set_post_mode,
    mode,
    with_finding,
    fault,
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    position_fault = fault if fault in {"stale", "moved"} else None
    if position_fault:
        fault = None
    reversed_roots = fault == "displacement-reversed"
    displacement = fault == "displacement" or reversed_roots
    if displacement:
        fault = None
    label = fault == "label"
    if label:
        # A GitLab runner has no local reuse session. The Analysis
        # baseline and subsequent skips must work without that capability.
        for capabilities in native_capabilities._QUALIFIED_LOCAL_ASSETS.values():
            monkeypatch.delitem(capabilities, "local_review_incremental", raising=False)
        fault = None
        monkeypatch.setenv("OCR_ANALYSIS", "label")
        monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-job-token")
        monkeypatch.setattr(_GitLabHandler, "mr_labels", ["rollout", "reviewed"], raising=False)
    rule_exclusion = mode == "draft" and fault is None
    changed = _PATHS | ({_EXCLUDED} if rule_exclusion else set())
    root, refs = _repo(
        tmp_path,
        compat.execution,
        env,
        with_finding=with_finding,
        rule_exclusion=rule_exclusion,
        limited=displacement,
    )
    set_post_mode(mode)
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true" if with_finding else "false")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    peer = _ComparisonPeer()
    original_root = None
    parent_path = f"{PROJECT}/jobs/10/artifacts/.ocr-ci-history.json"

    def reply(request):
        messages = request["messages"]
        if (
            fault
            and forge.job == 11
            and _main_group(messages) == (_METER,)
            and sum(len(message.get("tool_calls") or ()) for message in messages) == 1
        ):
            finding = dict(
                path=_METER,
                existing_code="    return 303",
                content="The meter uses the wrong scale.",
                category="correctness",
                severity="medium",
            )
            return {
                "name": "code_comment",
                "arguments": json.dumps({"comments": [finding]}),
            }, "scale"
        return peer.reply(request)

    def run(job, expected, *, value=None):
        nonlocal refs, original_root
        if value is not None:
            refs = ReviewRange(refs.base, _edit(root, env, {_METER: _meter(value)}))
        runner = tmp_path / f"runner-{job}"
        output = tmp_path / f"output-{job}"
        output.mkdir(mode=0o700)
        diffs = []
        for path in sorted(changed):
            patch = _git(root, "diff", refs.base, refs.head, "--", path)
            diffs.append(dict(old_path=path, new_path=path, diff=patch[patch.index("@@") :] + "\n"))
        forge.advance(refs.head, _git(root, "rev-parse", f"{refs.head}^"), job, diffs)
        invalid_position = position_fault and job == 12
        if invalid_position:
            old_note = forge.notes[original_root[1]]
            if position_fault == "stale":
                old_note["position"]["head_sha"] = original_root[3]["head_sha"]
            else:
                old_note["position"]["new_line"] = 2
        if label and job in (10, 13):
            forge.analysis_label("add")
        peer.inputs.clear()
        peer.reads.clear()
        peer.counters = None
        with monkeypatch.context() as invocation:
            start_runner(invocation, compat, root, runner, refs.head)
            for name, setting in _job_environment(forge.api, refs, job).items():
                invocation.setenv(name, setting)
            outage = fault if job == 11 else None
            if outage == "before_review":
                forge.unavailable[parent_path] = 429
            dispatched = []
            native = review_runner.run_review

            def measure(result_path, stderr_path, args, **kwargs):
                path = Path(args[args.index("--background-file") + 1])
                dispatched.append((path.name, len(path.read_bytes())))
                return native(result_path, stderr_path, args, **kwargs)

            invocation.setattr(review_runner, "run_review", measure)
            result, endpoints, _, _ = _run_review(
                output,
                invocation,
                compat,
                refs,
                peer,
                job=job,
                forge=forge,
                gateway=model,
                rule_exclusion=rule_exclusion,
            )
            log = capsys.readouterr().err
            if label:
                assert ("toolkit_analysis" in result) == (job in (10, 13)), log
                if job in (10, 13):
                    assert result["toolkit_analysis"]["status"] == "completed", log
                    assert not any("/artifacts/" in p for p in endpoints)
            coverage = parse_review_coverage(result["_ocr_toolkit"]["review_coverage"])
            omitted = _PATHS - expected
            ((filename, size),) = dispatched
            assert (filename == "prior-work.md") == bool(omitted), log
            assert result["_ocr_toolkit"]["review_runtime"]["instructions_bytes"] == size
            assert coverage.changed == len(changed) and coverage.selected == len(expected), log
            assert (
                coverage.excluded
                == coverage.exclusion_reasons["user_exclude"]
                == len(changed - expected)
            )
            manifest = result["manifest"]["coverage"]
            assert {item["path"] for item in manifest["completed"]} == expected
            assert {item["path"] for item in manifest["excluded"]} == changed - expected
            assert not manifest["reused"]
            assert set(peer.inputs) == {(path,) for path in expected}
            findings = {_PYTHON} if with_finding and _PYTHON in expected else set()
            if outage:
                findings.add(_METER)
            assert {comment["path"] for comment in result["comments"]} == findings
            assert gitlab_history.KEY in result and not gitlab_history.ARTIFACT.exists(), log
            assert result[gitlab_history.KEY]["proof"].get("relocation_checked", False) is bool(
                omitted
            )
            if outage == "before_post":
                forge.unavailable[parent_path] = 429
            if outage == "retried_check":
                forge.failed_check = "package"
            if outage == "intent":
                invocation.setattr(
                    _GitLabHandler, "mr_labels", ["rollout", "changed"], raising=False
                )
            if outage == "after_post":
                verify_delivery = history.after_post

                def unavailable(*args, **kwargs):
                    forge.unavailable[f"{MR}/discussions"] = 503
                    return verify_delivery(*args, **kwargs)

                invocation.setattr(history, "after_post", unavailable)
            lost = outage in {"before_post", "retried_check", "intent"}
            start = len(forge.events)
            extra = ["--include-analysis"] if label else []
            assert cli.main(["post", *extra, "--result", str(output / "result.json")]) == int(lost)
            if label:
                assert _GitLabHandler.mr_labels == ["rollout", "reviewed"]
            assert not forge.drafts
            if invalid_position:
                assert "reason=context_changed" in log
                assert not any("/artifacts/" in path for path in endpoints)
                assert not gitlab_history.ARTIFACT.exists()
                assert not old_note["resolved"] and old_note["id"] in forge.notes
                assert not any(path.endswith("/approve") for _, path in forge.events)
                current = [
                    n
                    for n in forge.notes.values()
                    if _FINDING in n["body"]
                    and n["position"]["head_sha"] == refs.head
                    and n["position"]["new_line"] == 1
                ]
                assert len(current) == 1
                assert current[0]["position"]["new_path"] == _PYTHON
                return None
            if outage:
                post_log = capsys.readouterr().err
                assert len([body for body, _ in forge.writes if "wrong scale" in body]) == 1
                assert len([note for note in forge.notes.values() if _FINDING in note["body"]]) == 1
                assert not any(path.endswith("/approve") for _, path in forge.events)
                (summary,) = [
                    n["body"]
                    for n in forge.notes.values()
                    if markers.has_summary_run_marker(n["body"])
                    and markers.note_review_revision(n["body"]) == (refs.head, forge.version_id)
                ]
                if outage == "before_review":
                    assert endpoints.count(parent_path) == 1 and "reason=parent_unavailable" in log
                    assert (
                        _inventory(gitlab_history.ARTIFACT.read_bytes(), job, refs)["body"][
                            "parent"
                        ]
                        is None
                    )
                else:
                    assert not gitlab_history.ARTIFACT.exists()
                    assert "Automatic approval: `not eligible`" in summary
                    assert forge.events[start:].count(("GET", parent_path)) == 1
                    if lost:
                        assert "Run a full review" in summary and "Run a full review" in post_log
                    else:
                        assert "reason=unverified_publication" in post_log
                        assert forge.events[-1] == ("GET", f"{MR}/discussions")
                return None
            raw = gitlab_history.ARTIFACT.read_bytes()
            envelope = _inventory(raw, job, refs)
            notes = gitlab.api_get_paginated(config, "/notes?sort=desc&order_by=created_at")
            threads = gitlab.api_get_paginated(config, "/discussions")
            assert len(notes) == len({n["id"] for t in threads for n in t["notes"]})
            (summary,) = [
                note["body"]
                for note in notes
                if note["author"] == BOT
                and markers.has_summary_run_marker(note["body"])
                and markers.note_review_revision(note["body"]) == (refs.head, forge.version_id)
            ]
            roots = [(t["id"], t["notes"][0]) for t in threads if not t["individual_note"]]
            if with_finding:
                ((thread_id, note),) = roots
                assert note["author"] == BOT and note["resolved"] is False
                assert _FINDING in note["body"] and thread_id.encode() not in raw
                assert note["position"]["head_sha"] == refs.head
                original = note.get("original_position", note["position"])
                assert original["new_path"] == _PYTHON and original["new_line"] == 1
                root_identity = (thread_id, note["id"], note["body"], original)
                if original_root is None:
                    original_root = root_identity
                assert root_identity == original_root
                if omitted:
                    assert "Automatic approval: `not eligible`" in summary
            else:
                assert not roots
            if omitted:
                assert "GitLab history" in summary
            forge.finish(raw)
            return envelope, endpoints, log

    with (
        history_peer(tmp_path, monkeypatch, refs.base, refs.head) as forge,
        compat.peer._stub_gateway(
            grouping_mode=peer.grouping,
            tool_script=reply,
            analysis_script=source_probe(_METER, [], "The meter value changed.", end_line=2),
        ) as model,
    ):
        config = replace(
            gitlab_config(BOT["id"], BOT["username"]),
            server_url=forge.api.removesuffix("/api/v4"),
            project_id="7",
            merge_request_iid="9",
            api_token=TOKEN,
        )
        first, _, _ = run(10, _PATHS)
        assert first["body"]["parent"] is None
        assert first["body"]["eligible"]
        assert sum(group["findings"] for group in first["body"]["groups"]) == int(with_finding)
        if displacement:
            # The same two human roots compete for one slot. Observe the actual
            # provider projection before either review dispatches.
            projections = []
            project = gitlab_discussions._project_discussions

            def observe(*args, **kwargs):
                snapshot = project(*args, **kwargs)
                projections.append((tuple(r.body for r in snapshot.records), snapshot.omitted))
                return snapshot

            monkeypatch.setattr(gitlab_discussions, "_project_discussions", observe)
            original = next(iter(forge.notes.values()))["body"]
            alternate = "Preserve the previous maintenance window."
            other = forge._publish(alternate, author={"id": 42, "username": "operator"})
            if reversed_roots:
                key = f"{other['id']:040x}"
                forge.discussions = {key: forge.discussions[key], **forge.discussions}
            inventory, endpoints, log = run(11, _PATHS, value=303)
            assert projections == [((alternate if reversed_roots else original,), 2)]
            assert "reason=context_changed" in log
            assert not any("/artifacts/" in path for path in endpoints)
            assert not inventory["body"]["eligible"] and inventory["body"]["parent"] is None
            return
        if fault:
            run(11, _PATHS if fault == "before_review" else {_METER}, value=303)
            return
        second, _, _ = run(11, {_METER}, value=303)
        assert second["body"]["parent"] == first["mac"]
        held = [group for group in second["body"]["groups"] if group["job"] == 10]
        assert len(held) == 2 and all(group in first["body"]["groups"] for group in held)
        assert sum(group["findings"] for group in held) == int(with_finding)

        if position_fault:
            run(12, _PATHS, value=404)
            return
        if with_finding:
            third, _, _ = run(12, {_METER}, value=404)
            assert third["body"]["parent"] == second["mac"]
            assert all(group in third["body"]["groups"] for group in held)
            if label:
                final, _, _ = run(13, _PATHS, value=505)
                assert final["body"]["parent"] is None
                assert [e["action"] for e in forge.label_events] == ["add", "remove"] * 2
                return
            del forge.artifacts[11]
            recovered, endpoints, log = run(13, _PATHS, value=505)
            assert "GitLab history: full review, reason=parent_unavailable" in log
            expected_reads = [f"/jobs/{job}/artifacts/.ocr-ci-history.json" for job in (12, 11)]
            reads = [path for path in endpoints if "/artifacts/" in path]
            assert len(reads) == 2 and all(
                path.endswith(end) for path, end in zip(reads, expected_reads, strict=True)
            )
        else:
            (human,) = [note for note in forge.notes.values() if note["author"] != BOT]
            human["body"] = "The rollout now requires a separate maintenance window."
            recovered, _, log = run(12, _PATHS, value=404)
            assert "GitLab history: full review, reason=" in log

        assert recovered["body"]["parent"] is None
        assert {group["job"] for group in recovered["body"]["groups"]} == {forge.job}
        if not with_finding or mode == "draft":
            # Without the current artifact an exact repeat must fall back
            # to fresh review and replace only its own summary.
            del forge.artifacts[forge.job]
            revision = (refs.head, forge.version_id)
            (old_summary,) = [
                note["id"]
                for note in forge.notes.values()
                if markers.has_summary_run_marker(note["body"])
                and markers.note_review_revision(note["body"]) == revision
            ]
            start = len(forge.events)
            rerun, _, log = run(forge.job + 1, _PATHS)
            assert "reason=parent_unavailable" in log
            assert (refs.head, forge.version_id) == revision
            assert old_summary not in forge.notes
            assert [event for event in forge.events[start:] if event[0] == "DELETE"] == [
                ("DELETE", f"{MR}/notes/{old_summary}")
            ]
            assert rerun["body"]["parent"] is None
            assert rerun["body"]["discussion"] != recovered["body"]["discussion"]
        assert not any(path.endswith("/approve") for _, path in forge.events)
