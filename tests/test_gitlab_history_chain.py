"""One real OCR review -> post -> signed inventory -> next enriched review loop."""

import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import pytest

from ocr_toolkit import cli
from ocr_toolkit import gitlab_history as history
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.gitlab_history import _mac
from ocr_toolkit.ocr_result import load_ocr_result
from ocr_toolkit.posting import gitlab, markers
from ocr_toolkit.posting.reconciliation import published_writes
from ocr_toolkit.review_range import ReviewRange
from tests.gitlab_history_context import check_omissions, context_proof
from tests.gitlab_history_inventory import Inventory, _unaffected
from tests.gitlab_history_peer import BOT, TOKEN, history_peer
from tests.support import gitlab_config
from tests.test_gitlab_history_inputs import _ComparisonPeer, _observed_review
from tests.test_gitlab_history_traces import (
    _C_SHARP,
    _F_SHARP,
    _PYTHON,
    _SHELL,
    _job_environment,
    _mixed_repository,
    _prepare_native,
)
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git


def _snapshot(config, refs):
    notes = gitlab.api_get_paginated(config, "/notes?sort=desc&order_by=created_at")
    threads = gitlab.api_get_paginated(config, "/discussions")
    assert notes and threads
    raw_digest = _mac("probe-raw", threads)
    flat = [n for thread in threads for n in thread["notes"]]
    assert len(flat) == len(notes) == len({n["id"] for n in flat})
    assert sorted(flat, key=lambda n: n["id"]) == sorted(notes, key=lambda n: n["id"])
    summaries = {}
    roots = []
    for thread in threads:
        note = thread["notes"][0]
        if thread["individual_note"]:
            if note["author"] == BOT:
                assert markers.has_summary_run_marker(note["body"])
                summaries[note["id"]] = note["body"]
            continue
        assert note["author"] == BOT and note["type"] == "DiffNote"
        position = note["position"]
        original = note.pop("original_position", position)
        if position != {**original, "head_sha": refs.head}:
            raise history.Fallback(history.FullReason.INVALID_PROOF)
        assert original["start_sha"] == original["base_sha"] == refs.base
        assert original["new_path"] == original["old_path"] == _PYTHON
        assert original["new_line"] == 1
        reader = GitRepositoryReader(Path.cwd(), local_only=True)
        assert reader.read_blob(original["head_sha"], _PYTHON) == reader.read_blob(
            refs.head, _PYTHON
        )
        assert reader.read_blob(refs.head, _PYTHON).startswith(b"amount_0 = 3\n")
        assert reader.read_blob(refs.base, _PYTHON).startswith(b"amount_0 = 1\n")
        note["position"] = original
        roots.append(thread)
    return _mac("probe-threads", threads), summaries, roots, raw_digest


def _check_post(config, forge, refs, before, writes, comments):
    digest, summaries, roots, _ = _snapshot(config, refs)
    (root,) = roots
    (note,) = root["notes"]
    assert note["resolved"] is False
    if before[2]:
        assert roots == before[2] and not comments
    else:
        (finding,) = comments
        assert finding["path"] == _PYTHON
        assert finding["content"] in note["body"]
        assert markers.occurrence_comment_fingerprint(
            finding, 0
        ) in markers.finding_fingerprints_from_marked_body(note["body"])
        assert (note["body"], note["position"]) in writes
        marker = markers.write_id_from_body(note["body"])
        assert marker and published_writes(
            config,
            {marker},
            inline=True,
            bodies={marker: note["body"]},
            positions={marker: note["position"]},
        ) == {marker}
    assert [body for body, pos in writes if pos] == ([] if before[2] else [note["body"]])
    (current,) = summaries.keys() - before[1].keys()
    assert summaries == {**before[1], current: summaries[current]}
    assert (summaries[current], None) in writes
    assert markers.note_review_revision(summaries[current]) == (refs.head, forge.version_id)
    return digest, root, summaries[current]


def test_unchanged_member_and_indirect_consumers_follow_their_group():
    groups = [
        dict(members=["d"], reads=["c"], diffs=[]),
        dict(members=["c"], reads=[], diffs=["b"]),
        dict(members=["a", "b"], reads=["d"], diffs=[]),
        dict(members=["e"], reads=[], diffs=[]),
    ]
    assert _unaffected(groups, {"a"}) == [groups[-1]]
    assert _unaffected(groups, {"e"}) == groups[:-1]


def _reject_changes(forge, config, refs, inventory, before, monkeypatch):
    """Keep the live root marker but change other evidence independently."""
    (thread,) = before[2]
    original = forge.discussions[thread["id"]]
    (note,) = original["notes"]
    summary = forge.notes[next(iter(before[1]))]
    for data, key, value in (
        (note, "body", note["body"] + " edited"),
        (note, "resolved", True),
        (summary, "body", summary["body"] + " edited"),
    ):
        with monkeypatch.context() as patch:
            patch.setitem(data, key, value)
            changed, *_ = _snapshot(config, refs)
            assert inventory.select(changed) == {}
            assert inventory.reason == history.FullReason.INVALID_PROOF
    with monkeypatch.context() as patch:
        patch.setitem(note, "position", note["original_position"])
        with pytest.raises(history.Fallback, match="invalid_proof"):
            _snapshot(config, refs)
    with monkeypatch.context() as patch:
        reply = dict(id=909, body="This is still broken.", author=dict(id=41, username="reviewer"))
        patch.setitem(forge.notes, reply["id"], reply)
        patch.setitem(original, "notes", [note, reply])
        assert inventory.select(_snapshot(config, refs)[0]) == {}
        assert inventory.reason == history.FullReason.INVALID_PROOF
    with monkeypatch.context() as patch:
        patch.setattr(
            forge,
            "discussions",
            {k: v for k, v in forge.discussions.items() if k != original["id"]},
        )
        patch.setattr(forge, "notes", {k: v for k, v in forge.notes.items() if k != note["id"]})
        assert inventory.select(_snapshot(config, refs)[0]) == {}
        assert inventory.reason == history.FullReason.INVALID_PROOF
    with monkeypatch.context() as patch:
        artifact = json.loads(forge.artifacts[10])
        artifact["body"]["groups"][0]["origin"] = "0" * 64
        patch.setitem(forge.artifacts, 10, json.dumps(artifact).encode())
        assert inventory.select(before[0]) == {}
        assert inventory.reason == history.FullReason.INVALID_PROOF
    assert _snapshot(config, refs) == before


@pytest.mark.parametrize("mode", ["direct", "draft"])
def test_signed_enriched_pushes(
    tmp_path, monkeypatch, qualified_native_ocr, fresh_auto_approve, set_post_mode, mode
):
    """Use only the authenticated GitLab readback between isolated runners."""
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, initial, edits = _mixed_repository(tmp_path, env, compat.execution)
    set_post_mode(mode)
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_REVIEW_CONTEXT_MODE", "enriched")
    other, unrelated = edits[0]
    csharp = (root / _C_SHARP).read_text().replace("Rows0 = 2;", "Rows0 = 3;")
    all_files = {_F_SHARP, _PYTHON, _C_SHARP}
    peer = _ComparisonPeer()

    def push(job, change, *, compare=False):
        head = _edit(root, env, {change[0]: change[1]})
        refs = ReviewRange(initial.base, head)
        runner = tmp_path / f"runner-{job}"
        _git(root, "worktree", "add", "--detach", str(runner), head)
        monkeypatch.chdir(runner)
        diffs = []
        for path in sorted(all_files):
            patch = _git(root, "diff", initial.base, head, "--", path)
            diffs.append(dict(old_path=path, new_path=path, diff=patch[patch.index("@@") :] + "\n"))
        forge.advance(head, _git(runner, "rev-parse", "HEAD^"), job, diffs)
        for key, value in _job_environment(forge.api, refs, job).items():
            monkeypatch.setenv(key, value)
        assert not history.ARTIFACT.exists()
        before = _snapshot(config, refs)
        summaries = len(before[1])
        selected = []
        proofs = []

        def select(artifacts, projection):
            proof = context_proof(artifacts, refs, summaries=summaries)
            proofs.append(proof)
            assert _snapshot(config, refs) == before
            inventory = Inventory(refs, projection, proof)
            selected.append(inventory)
            return inventory.select(before[0])

        def run(folder, selector):
            peer.inputs.clear()
            peer.reads.clear()
            peer.counters = None
            with check_omissions(monkeypatch, summaries=summaries, raw_digest=before[3]):
                return _observed_review(
                    folder,
                    monkeypatch,
                    compat,
                    refs,
                    peer,
                    job,
                    None,
                    forge=forge,
                    model=model,
                    select=selector,
                )

        def inspect_full(artifacts, projection):
            proof = context_proof(artifacts, refs, summaries=summaries)
            proofs.append(proof)
            if job == 11 and mode == "direct":
                # Exercise refusal without contaminating either arm's timing.
                probes.append(Inventory(refs, projection, proof))
            return {}

        if compare:
            probes = []
            control = tmp_path / f"full-{job}"
            _git(root, "worktree", "add", "--detach", str(control), head)
            monkeypatch.chdir(control)
            started = perf_counter()
            full, _, repeated, baseline = run(control, inspect_full)
            elapsed = perf_counter() - started
            full_inputs = peer.inputs.copy()
            assert full.keys() == all_files and not history.ARTIFACT.exists()
            for probe in probes:
                _reject_changes(forge, config, refs, probe, before, monkeypatch)
            monkeypatch.chdir(runner)
        started = perf_counter()
        events = len(forge.events)
        items, scopes, comments, requests = run(tmp_path, select)
        duration = perf_counter() - started
        (inventory,) = selected
        assert set(peer.inputs) == scopes.keys() == {(p,) for p in items}
        assert not history.ARTIFACT.exists()
        path = tmp_path / str(job) / "result.json"
        result = load_ocr_result(path)
        assert result["comments"] == comments
        assert not result.get("warnings")
        assert result["_ocr_toolkit"]["publication"]["state"] == "passed"
        receipt = inventory.seal(scopes, result, before[0])
        inventory.verify(receipt, scopes, load_ocr_result(path), _snapshot(config, refs)[0])
        artifact_reads = sum("/artifacts/" in url for _, url in forge.events[events:])
        if job == 12:
            with monkeypatch.context() as patch:
                root_id = before[2][0]["notes"][0]["id"]
                patch.setitem(forge.notes[root_id], "resolved", True)
                with pytest.raises(history.Fallback):
                    inventory.verify(receipt, scopes, result, _snapshot(config, refs)[0])
            with monkeypatch.context() as patch:
                patch.delitem(forge.artifacts, 10)
                with pytest.raises(history.Fallback, match="parent_unavailable"):
                    inventory.verify(receipt, scopes, result, before[0])
            with pytest.raises(history.Fallback):
                inventory.verify(receipt, scopes, {**result, "status": "modified"}, before[0])
            with monkeypatch.context() as patch:
                # A separately valid replacement of the earlier job still
                # breaks the pointer in the immediate parent's inventory.
                replacement = json.loads(forge.artifacts[10])
                replacement["body"]["discussion"] = "a" * 64
                replacement["mac"] = _mac("probe-chain-v2", replacement["body"])
                patch.setitem(forge.artifacts, 10, json.dumps(replacement).encode())
                with pytest.raises(history.Fallback, match="invalid_proof"):
                    inventory.verify(receipt, scopes, result, before[0])
            assert not history.ARTIFACT.exists()
            inventory.verify(receipt, scopes, load_ocr_result(path), _snapshot(config, refs)[0])
        if compare:
            assert proofs[0] == proofs[1]
            assert len(requests) < len(baseline) and sum(requests) < sum(baseline)
            assert items == {p: full[p] for p in items}
            for members, (patches, other_files, tools, prior) in peer.inputs.items():
                complete, others, available, _ = full_inputs[members]
                assert (patches, tools) == (complete, available)
                assert other_files != others
                assert {json.loads(row)[0] for row in prior} == all_files - items.keys()
            if inventory.open_finding is not None and _PYTHON not in items:
                assert (
                    _mac("probe-finding", [repeated, before[2][0]])
                    == inventory.open_finding["finding"]
                )
            else:
                assert comments == repeated
            print(
                f"{mode} job={job} full/selected requests={len(baseline)}/{len(requests)} "
                f"bytes={sum(baseline)}/{sum(requests)} review_s={elapsed:.2f}/{duration:.2f} "
                f"artifact_reads={artifact_reads}"
            )
        start = len(forge.writes)
        assert cli.main(["post", "--result", str(path)]) == 0
        assert not forge.drafts and not history.ARTIFACT.exists()
        digest, thread, summary = _check_post(
            config, forge, refs, before, forge.writes[start:], comments
        )
        if inventory.kept:
            assert "one or more immutable changed paths were excluded" in summary
            assert "previous findings remain open" in summary
        raw = inventory.record(scopes, result, digest, thread)
        assert all(
            value.encode() not in raw
            for value in (TOKEN, thread["id"], "Rows0", "reconciliation count")
        )
        forge.finish(raw)
        return set(items), inventory.reason, json.loads(raw)["body"], len(requests)

    with (
        history_peer(tmp_path, monkeypatch, initial.base, initial.head) as forge,
        compat.peer._stub_gateway(grouping_mode=peer.grouping, tool_script=peer.reply) as model,
    ):
        config = replace(
            gitlab_config(BOT["id"], BOT["username"]),
            server_url=forge.api.removesuffix("/api/v4"),
            project_id="7",
            merge_request_iid="9",
            api_token=TOKEN,
        )
        fresh, reason, first, count = push(10, edits[1])
        assert fresh == all_files and reason == history.FullReason.NO_PARENT_JOB
        assert peer.counters == (3, 2)
        (original,) = (g for g in first["groups"] if g["finding"])
        for job, value in ((11, 3), (12, 4)):
            fresh, reason, body, calls = push(
                job, (other, unrelated.replace("amount0 = 3", f"amount0 = {value}")), compare=True
            )
            assert fresh == {other} and reason is None and calls < count
            assert original in body["groups"] and body["parent"]
        fresh, reason, fixed, calls = push(13, (_C_SHARP, csharp), compare=True)
        assert fresh == {_C_SHARP, _PYTHON} and reason is None
        assert peer.counters == (3, 3)
        assert not any(g["finding"] for g in fixed["groups"])
        assert fixed["open_finding"] == first["open_finding"]
        del forge.artifacts[11]
        fresh, reason, recovered, _ = push(
            14, (other, unrelated.replace("amount0 = 3", "amount0 = 5"))
        )
        assert fresh == all_files and reason == history.FullReason.PARENT_UNAVAILABLE
        assert recovered["parent"] is None
        assert recovered["unlinked"] and recovered["open_finding"] is None
        fresh, reason, last, _ = push(
            15, (other, unrelated.replace("amount0 = 3", "amount0 = 6")), compare=True
        )
        assert fresh == {other, _PYTHON} and reason is None and last["parent"]
        all_files.add(_SHELL)
        fresh, reason, added, _ = push(16, edits[2])
        assert fresh == all_files and reason == history.FullReason.FILE_SET_CHANGED
        assert added["parent"] is None
        fresh, reason, following, _ = push(17, edits[3], compare=True)
        assert fresh == {_SHELL, _PYTHON} and reason is None and following["parent"]
        assert not any(path.endswith("/approve") for _, path in forge.events)
