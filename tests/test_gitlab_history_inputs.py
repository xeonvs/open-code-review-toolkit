"""Compare the same protected GitLab head with and without a native exclusion."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ocr_toolkit import gitlab_history, local_reuse_session, review_runner
from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.evidence.actions import read_execution_receipt
from ocr_toolkit.evidence.gitlink_projection import manifest_item_id
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.evidence.project import MAX_BOOTSTRAP_MAX_BYTES, MAX_BOOTSTRAP_MAX_CHARS
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.local_reuse_dependencies import dependency_path
from ocr_toolkit.local_reuse_files import exclusion_patterns
from ocr_toolkit.local_reuse_replay import ReplayVerifier
from ocr_toolkit.local_reuse_state import CachedFile, ReviewCache
from ocr_toolkit.ocr_result import load_ocr_result
from ocr_toolkit.review_coverage import parse_review_coverage
from ocr_toolkit.review_range import ReviewRange
from tests.test_gitlab_history_traces import (
    _C_SHARP,
    _F_SHARP,
    _PYTHON,
    _main_group,
    _measure,
    _mixed_repository,
    _prepare_native,
    _prompt_blocks,
    _run_review,
    _TraceInventory,
)
from tests.test_local_reuse_session import _edit


@dataclass
class _ComparisonPeer:
    """Compare two synthetic counters when OCR identifies the other changed file."""

    mode: str = "enriched"
    grouping: str = "singletons"
    inputs: dict = field(default_factory=dict)
    counters: tuple[int, int] | None = None
    reads: dict[str, str] = field(default_factory=dict)

    def reply(self, request):
        messages = request["messages"]
        members = _main_group(messages)
        steps = sum(len(message.get("tool_calls") or ()) for message in messages)
        if not steps:
            assert members not in self.inputs
            self.inputs[members] = (
                _prompt_blocks(messages, "review_files"),
                _prompt_blocks(messages, "other_changed_files"),
                request["tools"],
                _prompt_blocks(messages, "prior_work"),
            )
            return {"name": TOOL_NAME, "arguments": '{"action":"summary"}'}, "summary"
        patches, others, _, prior = self.inputs[members]
        if _PYTHON in members and any(_C_SHARP in row for row in others + prior):
            if steps == 1:
                args = {"path_array": [_C_SHARP]}
                return {"name": "file_read_diff", "arguments": json.dumps(args)}, "diff"
            if steps == 2:
                (diff,) = (row["content"] for row in messages if row.get("tool_call_id") == "diff")
                assert "Rows0 = 1;" in diff
                self.reads["diff"] = diff
                args = {"file_path": _C_SHARP, "start_line": 1, "end_line": 3}
                return {"name": "file_read", "arguments": json.dumps(args)}, "comparison"
            if steps == 3:
                (response,) = (
                    row["content"] for row in messages if row.get("tool_call_id") == "comparison"
                )
                self.reads["head"] = response
                (expected,) = re.findall(r"Rows0 = (\d+);", response)
                assert f"Rows0 = {expected};" in self.reads["diff"]
                (actual,) = re.findall(r"\+amount_0 = (\d+)", patches[0])
                self.counters = int(actual), int(expected)
                if actual != expected:
                    finding = {
                        "path": _PYTHON,
                        "existing_code": f"amount_0 = {actual}",
                        "content": "The reconciliation count differs from the report count.",
                        "category": "correctness",
                        "severity": "medium",
                    }
                    return {
                        "name": "code_comment",
                        "arguments": json.dumps({"comments": [finding]}),
                    }, "mismatch"
        return {"name": "task_done", "arguments": "{}"}, "done"


def _include_prior_work(monkeypatch, refs, origins):
    """Test only. Feed omitted rows from the same head's original preview to native OCR."""
    qualify = review_runner._qualify_review_background

    def supplement(args, **kwargs):
        full_args, excluded = local_reuse_session._option(args, "--exclude")
        kwargs["retain_preview"] = True
        full = qualify(full_args, **kwargs)
        preview = local_reuse_session._preview(full.preview_stdout)
        assert excluded == exclusion_patterns(preview, set(origins), None)
        entries = {entry.path: entry for entry in full.selected_diff}
        fingerprints = dict(kwargs["projection"].fingerprints)
        background = Path(args[args.index("--background-file") + 1])
        supplemented = background.read_text()
        for path, row in preview.items():
            if path not in origins:
                continue
            assert row.selected
            item = manifest_item_id(entries[path])
            assert (item, fingerprints[item]) == origins[path]
            data = json.dumps([path, row.status, row.insertions, row.deletions])
            supplemented += f"\n<prior_work>{data}</prior_work>\n"
        assert len(supplemented) <= MAX_BOOTSTRAP_MAX_CHARS
        assert len(supplemented.encode()) <= MAX_BOOTSTRAP_MAX_BYTES
        background.write_text(supplemented)
        narrowed = qualify(args, **kwargs)
        check = gitlab_history.History(refs, "test", ForbiddenMatcher.compile(()), full=preview)
        assert origins.keys() <= entries.keys()
        assert check.confirm(narrowed.preview_stdout, set(origins))
        return narrowed

    monkeypatch.setattr(review_runner, "_qualify_review_background", supplement)


def _observed_review(
    tmp_path, monkeypatch, compat, refs, peer, job, omitted, *, forge=None, model=None, select=None
):
    """Cross-check a synthetic selection with original native groups, reads and wire requests."""
    review = review_runner._run_background_qualified_review
    gateway = compat.peer._StubHandler
    before = gateway.request_count if model else 0
    respond = gateway.do_POST
    observations = []
    requests = []

    def measure(handler):
        requests.append(int(handler.headers["Content-Length"]))
        return respond(handler)

    def inspect(result_path, stderr, args, **kwargs):
        nonlocal omitted
        identity = kwargs["identity"]
        assert identity.context_mode == "enriched" and identity.target_protection == "protected"
        assert identity.has_protected_policy
        if select is not None:
            assert not omitted and not requests
            omitted = select(kwargs["artifacts"], kwargs["projection"])
            if omitted:
                _include_prior_work(invocation, refs, omitted)
                patterns = exclusion_patterns(omitted, set(omitted), None)
                args = [*args[:-2], "--exclude", patterns, *args[-2:]]
        status, selection = review(result_path, stderr, args, **kwargs)
        assert status == 0
        artifacts = kwargs["artifacts"]
        native, trace = _TraceInventory.inspect(kwargs["session_home"], Path.cwd(), refs)
        assert native is not None, trace.status
        actions, _ = read_execution_receipt(artifacts.action_receipt)
        groups, scopes, counts = _measure(
            native,
            load_ocr_result(result_path),
            EvidenceStore.read(artifacts.store),
            actions,
            {entry.path for entry in selection.selected_diff},
            selection.excluded_diff,
            kwargs["composition"].secret_values,
            None,
        )
        assert groups == scopes.keys(), counts
        if select is not None:
            assert not counts["context"] and not counts["other_evidence"]
        observations.append(scopes)
        return status, selection

    folder = tmp_path / str(job)
    folder.mkdir(mode=0o700)
    with monkeypatch.context() as invocation:
        invocation.setattr(gateway, "do_POST", measure)
        invocation.setattr(review_runner, "_run_background_qualified_review", inspect)
        patterns = None
        if omitted:
            _include_prior_work(invocation, refs, omitted)
            patterns = exclusion_patterns(omitted, set(omitted), None)
        result, endpoints, stages, _ = _run_review(
            folder,
            invocation,
            compat,
            refs,
            peer,
            job=job,
            exclude=patterns,
            forge=forge,
            gateway=model,
            reuse=False,
        )
    assert f"/api/v4/projects/7/pipelines/{job - 1}/jobs" in endpoints
    assert len(requests) == gateway.request_count - before == stages.total()
    assert gitlab_history.KEY not in result
    coverage = parse_review_coverage(result["_ocr_toolkit"]["review_coverage"])
    assert coverage.state == ("partial" if omitted else "complete")
    proof = result["manifest"]["coverage"]
    assert {row["path"] for row in proof["excluded"]} == set(omitted or ())
    items = local_reuse_session._manifest_paths(proof, "completed")
    (scopes,) = observations
    assert {p for group in scopes for p in group} == items.keys()
    return items, scopes, result["comments"], requests


def test_prior_finding_survives_unrelated_push_but_its_reader_sees_an_indirect_fix(
    tmp_path, monkeypatch, qualified_native_ocr
):
    """A prior finding is not itself a changed input. Its observed dependency can be."""
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, refs, edits = _mixed_repository(tmp_path, env, compat.execution)
    monkeypatch.chdir(root)
    (other_path, unrelated), (consumer_path, mismatch) = edits[:2]
    reader = GitRepositoryReader(root, local_only=True)

    def run(job, omitted=None):
        peer = _ComparisonPeer()
        items, scopes, comments, requests = _observed_review(
            tmp_path, monkeypatch, compat, refs, peer, job, omitted
        )
        assert scopes.keys() == peer.inputs.keys() == {(p,) for p in items}
        return items, scopes, comments, peer, requests

    def remember(job, scopes, comments):
        # In-memory observations only. Never put findings or tool arguments in CI artifacts.
        result = load_ocr_result(tmp_path / str(job) / "result.json")
        tree = {item.path: item for item in reader.list_objects(refs.head)}
        return {
            path: CachedFile(
                tree[path].mode,
                tree[path].object_sha,
                refs.head,
                result["manifest"]["run_id"],
                tuple(c for c in comments if c["path"] == path),
                scope,
            )
            for members, scope in scopes.items()
            for path in members
        }

    def candidates(previous, files):
        old = {item.path: item for item in reader.list_objects(previous.head)}
        new = {item.path: item for item in reader.list_objects(refs.head)}
        changed = local_reuse_session._changed_paths(old, new)
        # Exercise only the existing per-group proof. The global context and static
        # gates of a production decision are intentionally outside this experiment.
        cache = ReviewCache(previous, "test-inputs", "test-rules", files)
        verifier = ReplayVerifier(reader, refs, None, lambda _: True)
        return local_reuse_session._scoped_candidates(
            cache, files.keys() - changed, changed, verifier
        )

    refs = ReviewRange(refs.base, _edit(root, env, {consumer_path: mismatch}))
    original, groups, findings, parent, _ = run(10)
    assert parent.counters == (3, 2)
    (finding,) = findings
    assert finding["path"] == _PYTHON
    consumer = groups[(_PYTHON,)]
    assert consumer.head_paths == (dependency_path(_C_SHARP),)
    (diff,) = consumer.replays
    assert diff.tool == "file_read_diff"

    # Check the model's actual reads against both subsequent heads in memory.
    # The explicit exclusions below test dispatch, not signed CI history.
    history = remember(10, groups, findings)
    original_refs = refs
    refs = ReviewRange(refs.base, _edit(root, env, {other_path: unrelated}))
    assert ReplayVerifier(reader, refs, None, lambda _: True).verifies(diff)
    eligible = candidates(original_refs, history)
    assert eligible == {_PYTHON, _C_SHARP}
    kept = {p: original[p] for p in eligible}
    before_fix, _, repeated, control, full_requests = run(11)
    assert repeated == findings and control.reads == parent.reads
    assert {p for p in original if original[p] != before_fix[p]} == {_F_SHARP}
    fresh, scopes, new, narrowed, requests = run(12, kept)
    assert fresh == {_F_SHARP: before_fix[_F_SHARP]} and not new
    assert len(requests) < len(full_requests) and sum(requests) < sum(full_requests)
    patch, others, tools, prior_rows = narrowed.inputs[(_F_SHARP,)]
    full_patch, full_others, full_tools, _ = control.inputs[(_F_SHARP,)]
    assert (patch, tools) == (full_patch, full_tools)
    assert others != full_others
    assert {json.loads(row)[0] for row in prior_rows} == kept.keys()
    # Deliberately test the proposed chain. A prior_work row is not a production
    # proof that the original other_changed_files context has been restored.
    history.update(remember(12, scopes, new))
    assert history[_PYTHON].source_head == original_refs.head
    assert history[_PYTHON].findings == (finding,)
    assert history[_F_SHARP].source_head == refs.head
    assert history[_F_SHARP].source_run != history[_PYTHON].source_run

    # Changing only the producer fixes the discrepancy on the byte-identical consumer.
    source = reader.read_blob(refs.head, _C_SHARP).decode()
    fixed = source.replace("Rows0 = 2;", "Rows0 = 3;")
    previous_refs = refs
    refs = ReviewRange(refs.base, _edit(root, env, {_C_SHARP: fixed}))
    assert not ReplayVerifier(reader, refs, None, lambda _: True).verifies(diff)
    eligible = candidates(previous_refs, history)
    assert eligible == {_F_SHARP}
    current, _, resolved, control, full_requests = run(13)
    assert {p for p in current if current[p] != before_fix[p]} == {_C_SHARP}
    assert current[_PYTHON] == original[_PYTHON]
    assert control.counters == (3, 3) and not resolved
    checked, _, updated, affected, narrowed_requests = run(14, {p: fresh[p] for p in eligible})
    assert checked == {p: current[p] for p in (_C_SHARP, _PYTHON)}
    assert affected.reads == control.reads and affected.counters == (3, 3)
    assert not updated
    assert len(narrowed_requests) < len(full_requests)
    assert sum(narrowed_requests) < sum(full_requests)


def test_enriched_exclusion_changes_discovery_in_a_fresh_group(
    tmp_path, monkeypatch, qualified_native_ocr
):
    """A fresh group can lose a finding even when its own diff and tools remain available."""
    compat, environment = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, refs, edits = _mixed_repository(tmp_path, environment, compat.execution)
    monkeypatch.chdir(root)
    (first, content), (second, changed) = edits[:2]

    def run(job, *, exclude=None, origin=None):
        run_dir = tmp_path / f"job-{job}"
        run_dir.mkdir(mode=0o700)
        peer = _ComparisonPeer()
        with monkeypatch.context() as invocation:
            if origin is not None:
                _include_prior_work(invocation, refs, {exclude: origin})
            result, endpoints, _, _ = _run_review(
                run_dir, invocation, compat, refs, peer, job=job, exclude=exclude, reuse=False
            )
        assert f"/api/v4/projects/7/pipelines/{job - 1}/jobs" in endpoints
        assert gitlab_history.KEY not in result
        coverage = parse_review_coverage(result["_ocr_toolkit"]["review_coverage"])
        assert coverage.changed == 3 and coverage.excluded == int(exclude is not None)
        assert coverage.state == ("partial" if exclude else "complete")
        proof = result["manifest"]["coverage"]
        assert [row["path"] for row in proof["excluded"]] == ([exclude] if exclude else [])
        completed = local_reuse_session._manifest_paths(proof, "completed")
        paths = {_F_SHARP, _PYTHON, _C_SHARP} - {exclude}
        assert set(completed) == paths
        assert set(peer.inputs) == {(path,) for path in paths}
        return peer, completed, [comment["path"] for comment in result["comments"]]

    original, baseline, findings = run(10)
    assert original.counters == (2, 2) and not findings
    origin = baseline[_C_SHARP]
    refs = ReviewRange(refs.base, _edit(root, environment, {first: content}))
    prior_peer, prior, findings = run(11, exclude=_C_SHARP, origin=origin)
    assert prior_peer.counters == (2, 2) and not findings
    assert prior[_F_SHARP] != baseline[_F_SHARP] and prior[_PYTHON] == baseline[_PYTHON]
    refs = ReviewRange(refs.base, _edit(root, environment, {second: changed}))
    full, current, findings = run(12)
    assert current[_C_SHARP] == origin
    assert {path for path in prior if current[path] != prior[path]} == {_PYTHON}
    assert full.counters == (3, 2) and findings == [_PYTHON]

    # Deliberate user exclusion in a test. This is not a signed history decision.
    narrowed, fresh, findings = run(13, exclude=_C_SHARP)
    assert fresh == {path: current[path] for path in fresh}
    assert narrowed.counters is None and not findings
    patches, others, tools, prior_rows = full.inputs[(_PYTHON,)]
    new_patches, new_others, new_tools, new_rows = narrowed.inputs[(_PYTHON,)]
    assert not prior_rows and not new_rows
    assert patches == new_patches and tools == new_tools
    assert _C_SHARP in others[0] and _C_SHARP not in new_others[0]
    assert _F_SHARP in others[0] and _F_SHARP in new_others[0]

    # Distinguish discoverability in the prompt from actual access to the excluded blob.
    restored, checked, findings = run(14, exclude=_C_SHARP, origin=origin)
    assert checked == fresh
    for members, (diff, inventory, definitions, rows) in restored.inputs.items():
        assert (diff, inventory, definitions) == narrowed.inputs[members][:3]
        (extra,) = rows
        assert json.loads(extra) == [_C_SHARP, "modified", 100, 100]
    assert restored.counters == (3, 2) and findings == [_PYTHON]
    assert full.reads.keys() == {"head", "diff"}
    assert full.reads == restored.reads
