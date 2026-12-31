"""Can an enriched diagram still refer to, and report a defect on, an omitted file?"""

import json
import re
from collections import Counter
from dataclasses import dataclass, field

from ocr_toolkit import gitlab_history, gitlab_history_groups, review_runner
from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.evidence.repository import RepositoryEvidenceError
from ocr_toolkit.posting.markers import has_summary_run_marker, note_review_revision
from ocr_toolkit.posting.settings import auto_approve
from ocr_toolkit.review_range import ReviewRange
from tests.diagrams.support import references
from tests.federation.test_history_gitlab import _DOC_TEXT, _DOC_TOOL, _TOKEN, _source
from tests.federation.test_https import registry, tls_peer
from tests.gitlab_history_jobs import SignedJobs, assert_origins
from tests.gitlab_history_peer import TOKEN, history_peer
from tests.test_gitlab_history_traces import (
    _main_group,
    _prepare_native,
    _prompt_blocks,
    _protected_context_policy,
)
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git

_OWNER = "src/display.py"
_READER = "src/library.py"
_CAPACITY = "src/packet.py"
_INDEPENDENT = "src/ticker.py"
_PATHS = {_OWNER, _READER, _CAPACITY, _INDEPENDENT}
_FINDING = "Two packets cannot fit the requested batch."
_GUIDE = "Batch validation policy"


def _candidate(monkeypatch):
    """Lift only the early diagram veto in the experimental selector, never in the runner."""
    original = gitlab_history.History.propose

    def select(run, raw):
        assert run.groups is not None and run.federation_key and run.diagram
        run.diagram = False
        try:
            omitted = original(run, raw)
        finally:
            run.diagram = True
        assert min(p for p, row in run.full.items() if row.selected) not in omitted
        return omitted

    monkeypatch.setattr(gitlab_history.History, "propose", select)


def _observe_rejection(monkeypatch, relocated):
    """Record the native result at the actual rejection, without changing its admission."""
    original = review_runner.review_manifest_omissions
    rejected = []

    def observe(projection, selection, result, **kwargs):
        if any(w["type"] == "comment_refiled" for w in result.get("warnings", [])):
            (comment,) = result["comments"]
            relocated.append((comment["path"], comment["content"]))
        try:
            return original(projection, selection, result, **kwargs)
        except RepositoryEvidenceError as exc:
            assert str(exc) == "OCR review result has a finding outside selected files"
            assert {row.entry.path for row in selection.excluded} == {_CAPACITY, _INDEPENDENT}
            assert result["manifest"]["terminal_state"] == "complete"
            (comment,) = result["comments"]
            rejected.append((comment["path"], comment["content"]))
            raise

    monkeypatch.setattr(review_runner, "review_manifest_omissions", observe)
    return rejected


def _reopen_targets(monkeypatch, rejected):
    """Use a rejected path only to veto a skip. Reapply the normal group closure."""
    original = gitlab_history_groups.GroupHistory.candidates

    def candidates(groups, prior, allowed):
        return original(groups, prior, allowed - {path for path, _ in rejected})

    monkeypatch.setattr(gitlab_history_groups.GroupHistory, "candidates", candidates)


def _diagram(refs, batch, capacity):
    return {
        "state": "generated",
        "base_sha": refs.base,
        "head_sha": refs.head,
        "diagram": {
            "kind": "flowchart",
            "nodes": [
                dict(
                    id="read",
                    kind="step",
                    label=f"Read batch of {batch}",
                    references=references(_READER, 2, 2),
                ),
                dict(
                    id="send",
                    kind="step",
                    label=f"Send packets of {capacity}" if capacity else "Show batch size",
                    references=references(_CAPACITY if capacity else _OWNER, 2, 2),
                ),
            ],
            "edges": [
                dict(
                    source="read", target="send", condition="", references=references(_OWNER, 2, 2)
                )
            ],
        },
    }


@dataclass
class _Peer:
    """One deterministic tool policy for both full and narrowed reviews."""

    refs: ReviewRange
    use_prior: bool
    short_anchor: bool
    consult_guide: bool
    cite_capacity: bool
    own_check: bool = False
    owner_only: bool = False
    mode: str = "enriched"
    grouping: str = "singletons"
    groups: set[tuple[str, ...]] = field(default_factory=set)
    prior: set[str] = field(default_factory=set)
    inputs: dict[str, str] = field(default_factory=dict)
    finding_response: str | None = None

    def reply(self, request):
        messages = request["messages"]
        (path,) = _main_group(messages)
        replies = {m["tool_call_id"]: m["content"] for m in messages if m.get("role") == "tool"}

        def call(name, key, **args):
            return {"name": name, "arguments": json.dumps(args)}, key

        if not replies:
            assert (path,) not in self.groups
            self.groups.add((path,))
            assert any(
                "Protected same-revision CI outcomes:" in (m.get("content") or "") for m in messages
            )
            assert {_DOC_TOOL, DIAGRAM_TOOL_NAME} <= {
                t["function"]["name"] for t in request["tools"]
            }
            return call(TOOL_NAME, "summary", action="summary")
        summary = json.loads(replies["summary"])
        assert summary["head"] == self.refs.head
        assert summary["merge_request_context"]["records"] == 1
        if path == _READER:
            if "docs" not in replies:
                return call(_DOC_TOOL, "docs", text=_DOC_TEXT)
            assert _DOC_TEXT in replies["docs"]
        if self.own_check and path == _CAPACITY:
            for name, source in (("display", _OWNER), ("batch", _READER), ("limit", _CAPACITY)):
                if name not in replies:
                    return call("file_read", name, file_path=source, start_line=1, end_line=2)
            count, size, limit = (
                int(re.findall(r"return (\d+)", replies[k])[0])
                for k in ("display", "batch", "limit")
            )
            assert size > count * limit
            if "confirmed" not in replies:
                return call(
                    "code_comment",
                    "confirmed",
                    comments=[
                        dict(
                            path=path,
                            existing_code=f"def capacity_0():\n    return {limit}",
                            content=_FINDING,
                            severity="medium",
                            category="correctness",
                        )
                    ],
                )
        if path != _OWNER:
            return call("task_done", "done")

        (others,) = _prompt_blocks(messages, "other_changed_files")
        visible = {p for p in _PATHS if p in others} | {path}
        self.prior = {json.loads(row)[0] for row in _prompt_blocks(messages, "prior_work")}
        assert visible.isdisjoint(self.prior)
        assert min(visible) == min(_PATHS)
        assert visible | self.prior == _PATHS
        discovered = visible | self.prior if self.use_prior else visible
        if self.consult_guide:
            if "guide" not in replies:
                return call(_DOC_TOOL, "guide", text=_GUIDE)
            if "batch" not in replies:
                return call("file_read", "batch", file_path=_READER, start_line=1, end_line=2)
            threshold = int(re.findall(r"above (\d+) units", replies["guide"])[0])
            if int(re.findall(r"return (\d+)", replies["batch"])[0]) <= threshold:
                discovered.discard(_CAPACITY)
        if _CAPACITY in discovered and "patch" not in replies:
            return call("file_read_diff", "patch", path_array=[_CAPACITY])
        for name, source in (("display", _OWNER), ("batch", _READER), ("capacity", _CAPACITY)):
            if source in discovered and name not in replies:
                return call("file_read", name, file_path=source, start_line=1, end_line=2)
        self.inputs = {
            k: replies[k] for k in ("patch", "display", "batch", "capacity") if k in replies
        }

        def value(key):
            return int(re.findall(r"return (\d+)", self.inputs[key])[0])

        batch, packets = value("batch"), value("display")
        capacity = value("capacity") if "capacity" in self.inputs else None
        if capacity is not None:
            assert f"return {capacity}" in replies["patch"]
        if "diagram" not in replies:
            return call(
                DIAGRAM_TOOL_NAME,
                "diagram",
                **_diagram(self.refs, batch, capacity if self.cite_capacity else None),
            )
        assert json.loads(replies["diagram"]) == {"state": "received"}
        if not self.owner_only and capacity is not None and batch > packets * capacity:
            if "finding" not in replies:
                anchor = f"    return {capacity}"
                if not self.short_anchor:
                    anchor = f"def capacity_0():\n{anchor}"
                return call(
                    "code_comment",
                    "finding",
                    comments=[
                        dict(
                            path=_CAPACITY,
                            existing_code=anchor,
                            content=_FINDING,
                            severity="medium",
                            category="correctness",
                        )
                    ],
                )
            self.finding_response = replies["finding"]
        return call("task_done", "done")


def test_enriched_diagram_owner_with_documentation_and_prior_work(
    tmp_path, monkeypatch, qualified_native_ocr, fresh_auto_approve, set_post_mode, capsys
):
    """Compare native selection, cross-group anchors and actual delivery on identical heads."""
    scoped = None
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=_READER,
        baseline=_source("batch", 101),
        changed=_source("batch", 202),
        context_files={
            _OWNER: _source("packet_count", 1),
            _CAPACITY: _source("capacity", 101),
            _INDEPENDENT: _source("ticker", 606),
            **_protected_context_policy(),
        },
    )
    parent = _edit(
        root,
        env,
        {
            _OWNER: _source("packet_count", 2),
            _CAPACITY: _source("capacity", 202),
            _INDEPENDENT: _source("ticker", 707),
        },
    )
    heads = [
        parent,
        *(_edit(root, env, {_READER: _source("batch", 202, first=n)}) for n in (303, 404, 505)),
    ]
    assert len({_git(root, "diff", "--numstat", base, head) for head in heads}) == 1
    set_post_mode("direct")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setenv("SYNTHETIC_TOKEN", _TOKEN)
    seen = {}
    totals = {}
    positions = {}
    sizes = []
    transmit = compat.peer._StubHandler.do_POST

    def measure(handler):
        sizes.append(int(handler.headers["Content-Length"]))
        return transmit(handler)

    monkeypatch.setattr(compat.peer._StubHandler, "do_POST", measure)

    def respond(request):
        return peer.reply(request)

    with (
        tls_peer(
            tmp_path / "docs",
            "modern_only",
            tool_results={_GUIDE: "Check packet capacity above 500 units."},
        ) as (url, calls),
        compat.peer._stub_gateway(grouping_mode="singletons", tool_script=respond) as model,
    ):
        config = json.loads(registry(url))
        config["servers"]["docctx"] = config["servers"].pop("synthetic")
        monkeypatch.setenv("OCR_MCP_SERVERS_JSON", json.dumps(config))
        legacy = (
            "repeated",
            "new_citation",
            "late_full",
            "late_hidden",
            "late_reopen",
            "full",
            "full_short",
            "candidate",
            "native_list_only",
            "cited",
        )
        # Scoped OCR refuses a foreign comment before the old relocation or
        # rejected-path recovery can occur. Check independent owner delivery too.
        scoped_arms = (
            "repeated",
            "full",
            "late_hidden",
            "owned_full",
            "owned_partial",
            "owned_both",
        )
        for arm in dict.fromkeys((*legacy, *scoped_arms)):
            if arm != "repeated":
                assert scoped is not None
                if arm not in (scoped_arms if scoped else legacy):
                    continue
            is_full = arm in {"full", "full_short", "late_full", "owned_full"}
            consult_guide = arm.startswith("late_")
            recovery = arm in {"candidate", "late_reopen"}
            totals[arm] = Counter()
            directory = tmp_path / arm
            directory.mkdir()
            with (
                monkeypatch.context() as invocation,
                history_peer(directory, invocation, base, parent) as forge,
            ):
                relocated = []
                rejected = _observe_rejection(invocation, relocated)
                if not is_full:
                    _candidate(invocation)
                if arm == "late_reopen":
                    _reopen_targets(invocation, rejected)
                prior = None
                # The test initiates one new job after an actual rejection, never in production.
                sequence = [0, 1, 2, 3, 3] if recovery else [0, 1, 2, 3]
                if arm == "new_citation":
                    sequence = [0, 1, 2]
                for job, index in enumerate(sequence, 10):
                    head = heads[index]
                    if job == 14:
                        assert rejected == [(_CAPACITY, _FINDING)]
                    peer = _Peer(
                        ReviewRange(base, head),
                        use_prior=arm not in {"native_list_only", "late_full", "late_hidden"},
                        short_anchor=arm in {"repeated", "full_short"},
                        consult_guide=consult_guide,
                        cite_capacity=(
                            arm in {"cited", "full", "owned_full", "owned_partial", "owned_both"}
                            or index == 3
                            or (arm == "new_citation" and index == 2)
                        ),
                        own_check=arm.startswith("owned_") and index == 3,
                        owner_only=arm in {"owned_full", "owned_partial"},
                    )
                    narrow = not is_full and index > 0 and (job != 14 or arm == "late_reopen")
                    missing = (consult_guide and index < 3) or (narrow and not peer.use_prior)
                    conflict = index == 3 and not missing and not peer.owner_only
                    refused = recovery and job == 13
                    refiled = conflict and arm in {"repeated", "owned_both"}
                    new_target = arm == "new_citation" and index == 2
                    blocked = {_OWNER, _READER}
                    if arm in {"full", "cited", "owned_full", "owned_partial", "owned_both"} or (
                        arm == "late_reopen" and rejected
                    ):
                        blocked.add(_CAPACITY)
                    omitted = _PATHS - blocked if narrow else set()
                    invocation.setenv("OCR_AUTO_APPROVE", "true" if narrow else "false")
                    auto_approve.cache_clear()
                    start = len(calls)
                    mode = "spoiler" if index >= 2 else "on"
                    capsys.readouterr()
                    before_writes = len(forge.writes)
                    jobs = SignedJobs(
                        directory,
                        root,
                        invocation,
                        compat,
                        forge,
                        model,
                        peer,
                        _PATHS,
                        diagram_mode=mode,
                    )
                    result, signed, roots, _, stages = jobs.run(
                        job,
                        head,
                        enabled=narrow,
                        expected_groups=_PATHS - omitted,
                        ineligible=_PATHS if conflict and not narrow else blocked,
                        expect_rejection=refused or refiled or new_target,
                    )
                    totals[arm].update(stages)
                    assert len(sizes) == sum(stages.values())
                    totals[arm]["bytes"] += sum(sizes)
                    sizes.clear()
                    assert [row["method"] for row in calls[start:]] == [
                        "server/discover",
                        "tools/list",
                        *(["tools/call"] * (1 + consult_guide)),
                    ]
                    assert peer.prior == omitted
                    assert (
                        stages["main"]
                        == 2 * (len(_PATHS) - len(omitted))
                        + 6
                        - 2 * missing
                        + int(conflict)
                        + consult_guide
                        + 4 * peer.own_check
                    )
                    assert bool(peer.finding_response) == conflict
                    if arm == "repeated" and conflict:
                        scoped = "outside this group's review files" in peer.finding_response
                    if scoped and conflict:
                        assert "outside this group's review files" in peer.finding_response
                    if missing:
                        assert set(peer.inputs) == {"display", "batch"}
                    else:
                        assert peer.inputs == seen.setdefault(head, peer.inputs)
                    if refused or refiled or new_target:
                        reason = capsys.readouterr().err
                        if new_target:
                            assert not conflict and not missing and _CAPACITY in omitted
                            assert "Could not verify GitLab reuse coverage" in reason
                        elif refiled and scoped:
                            assert not relocated and not rejected
                            assert "OCR rejected a finding during partial GitLab review" in reason
                        elif refiled:
                            assert relocated == [(_READER, _FINDING)]
                            assert "comment_refiled" in reason and _READER not in reason
                        else:
                            assert rejected == [(_CAPACITY, _FINDING)]
                            assert "immutable selected/excluded partition" in reason
                        assert len(forge.writes) == before_writes
                        assert job not in forge.artifacts and signed is None
                        continue
                    assert result["_ocr_toolkit"]["diagram"]["state"] == "generated"
                    if not index:
                        with invocation.context() as lookup:
                            lookup.setenv("GITLAB_API_TOKEN", TOKEN)
                            _tag = gitlab_history_groups._tag
                            owner = next(
                                g for g in signed["body"]["groups"] if _tag(_OWNER) in g["members"]
                            )
                            assert not owner["eligible"]
                            assert _tag(_READER) in owner["reads"]
                            assert (_tag(_CAPACITY) in owner["reads"]) == (not missing)
                    batch = (202, 303, 404, 505)[index]
                    cited = peer.cite_capacity and not missing
                    assert result["_ocr_toolkit"]["diagram"]["submission"] == _diagram(
                        peer.refs, batch, 202 if cited else None
                    )
                    if prior and signed:
                        assert_origins(prior, signed, omitted)
                    prior = signed
                    (summary,) = [
                        n["body"]
                        for n in forge.notes.values()
                        if has_summary_run_marker(n["body"])
                        and note_review_revision(n["body"]) == (head, forge.version_id)
                    ]
                    assert "```mermaid" in summary and f"Read batch of {batch}" in summary
                    assert ("Send packets of 202" in summary) == cited
                    assert _CAPACITY not in summary
                    assert ("<details><summary>Change flow</summary>" in summary) == (
                        mode == "spoiler"
                    )
                    if narrow:
                        assert "Automatic approval: `not eligible`" in summary
                    delivered = peer.own_check if scoped else conflict
                    assert len(roots) == len(result["comments"]) == int(delivered)
                    if roots:
                        position = roots[0]["position"]
                        positions[arm] = (position["new_path"], position["new_line"])
                        assert _FINDING in roots[0]["body"]
                        assert positions[arm][0] == _CAPACITY
                assert rejected == ([(_CAPACITY, _FINDING)] if recovery else [])
    if scoped:
        assert positions == {"owned_full": (_CAPACITY, 1), "owned_partial": (_CAPACITY, 1)}
        assert totals["owned_partial"]["main"] < totals["owned_full"]["main"]
        return
    assert positions["full"] == positions["cited"] == positions["candidate"] == (_CAPACITY, 1)
    assert positions["late_full"] == positions["late_reopen"] == positions["full"]
    assert "late_hidden" not in positions
    assert positions["full_short"] == (_CAPACITY, 2)
    assert totals["cited"]["main"] < totals["full"]["main"] < totals["candidate"]["main"]
    assert totals["cited"]["bytes"] < totals["full"]["bytes"]
