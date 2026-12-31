"""Measure the native two-push GitLab history and diagram paths together."""

import json
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, gitlab_history, gitlab_history_groups, provider_config, review_runner
from ocr_toolkit.diagrams.mcp import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.ocr_result import load_ocr_result
from ocr_toolkit.posting.markers import has_summary_run_marker, note_review_revision
from ocr_toolkit.review_range import ReviewRange
from tests.analysis_peer import source_probe
from tests.diagrams.support import references
from tests.gitlab_history_jobs import start_runner
from tests.gitlab_history_peer import PROJECT, GitLabHistoryPeer, _reply, history_peer
from tests.test_gitlab_history_traces import (
    _job_environment,
    _main_group,
    _prepare_native,
    _prompt_blocks,
    _protected_context_policy,
)
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import BOT, MR, _git

_METER = "src/meter.py"
_CATALOG = "src/reference_catalog.py"
_TARGET = "src/threshold.py"
_PATHS = {_METER, _CATALOG}
_APPROVAL = f"{MR}/approve"
_FINDING = "The meter threshold exceeds the configured maximum."


def _source(prefix, threshold, *, first=None, functions=90):
    return "\n".join(
        f"def {prefix}_{index}():\n    return {first if index == 0 and first is not None else threshold}\n"
        for index in range(functions)
    )


def _diagram(refs):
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
                    label="Read meter threshold",
                    references=references(_METER),
                ),
                dict(
                    id="return",
                    kind="step",
                    label="Return configured value",
                    references=references(_METER, 2, 2),
                ),
            ],
            "edges": [
                dict(
                    source="read",
                    target="return",
                    condition="",
                    references=references(_METER, 2, 2),
                )
            ],
        },
    }


@dataclass
class _ReviewPeer:
    expected_paths: set[str]
    enabled: bool = False
    submits: bool = False
    wrong_owner: bool = False
    refs: ReviewRange | None = None
    paths: set[str] = field(default_factory=set)
    groups: set[tuple[str, ...]] = field(default_factory=set)
    context_records: dict[str, int] = field(default_factory=dict)
    owner: tuple[str, ...] | None = None
    received: list[tuple[str, ...]] = field(default_factory=list)

    def reply(self, request):
        messages = request["messages"]
        members = _main_group(messages)
        assert members and self.expected_paths.issuperset(members) and self.refs is not None
        tools = {tool["function"]["name"] for tool in request["tools"]}
        assert (DIAGRAM_TOOL_NAME in tools) is self.enabled
        owns_diagram = False
        if self.enabled:
            assert any(
                "the group containing the case-sensitive lexically first"
                in (m.get("content") or "")
                for m in messages
            )
            (others,) = _prompt_blocks(messages, "other_changed_files")
            other_paths = {path for path in self.expected_paths if path in others}
            prior = {json.loads(row)[0] for row in _prompt_blocks(messages, "prior_work")}
            assert other_paths.isdisjoint(prior)
            assert other_paths | prior == self.expected_paths - set(members)
            owns_diagram = min(other_paths | set(members)) in members
            if owns_diagram:
                self.owner = members
        replies = {
            message["tool_call_id"]: json.loads(message["content"])
            for message in messages
            if message.get("role") == "tool"
        }
        if not replies:
            assert self.paths.isdisjoint(members)
            self.paths.update(members)
            self.groups.add(members)
            return {"name": TOOL_NAME, "arguments": '{"action":"summary"}'}, "summary"

        summary = replies["summary"]
        self.context_records.update(
            dict.fromkeys(members, summary["merge_request_context"]["records"])
        )
        assert ("diagram_output" in summary) is self.enabled
        if self.submits and owns_diagram != self.wrong_owner:
            assert summary["diagram_output"] == {"state": "pending"}
            if "diagram" not in replies:
                submission = _diagram(self.refs)
                if _TARGET in self.expected_paths:
                    submission["diagram"]["edges"][0]["references"] = references(_TARGET, 2, 2)
                return {
                    "name": DIAGRAM_TOOL_NAME,
                    "arguments": json.dumps(submission),
                }, "diagram"
            assert replies["diagram"] == {"state": "received"}
            self.received.append(members)
        return {"name": "task_done", "arguments": "{}"}, "done"


@pytest.fixture
def approval_peer(monkeypatch):
    """Emulate exact-head approval and readback through the existing HTTPS fixture."""
    approved = set()
    original_get = GitLabHistoryPeer._get
    original_mutate = GitLabHistoryPeer._mutate

    def get(peer, request, path, query, fallback):
        if path == MR:
            return _reply(
                request,
                {
                    "id": 80,
                    "project_id": 7,
                    "iid": 9,
                    "sha": peer.head,
                    "state": "opened",
                    "detailed_merge_status": "mergeable",
                    "source_project_id": 7,
                    "target_project_id": 7,
                    "target_branch": "main",
                    "diff_refs": {
                        "base_sha": peer.base,
                        "start_sha": peer.base,
                        "head_sha": peer.head,
                    },
                    "author": {"id": 41},
                    "title": "Deploy synthetic service",
                    "description": "The broad rollout is intentional.",
                    "labels": getattr(peer, "mr_labels", ["rollout", "reviewed"]),
                    "source_branch": "feature/synthetic-rollout",
                },
            )
        if path == f"{MR}/approvals":
            return _reply(
                request, {"approved_by": [{"user": BOT}] if peer.head in approved else []}
            )
        return original_get(peer, request, path, query, fallback)

    def mutate(peer, request, method, path):
        if method == "POST" and path == _APPROVAL:
            body = json.loads(request.rfile.read(int(request.headers["Content-Length"])))
            if body.get("sha") != peer.head:
                return _reply(request, status=409)
            approved.add(peer.head)
            return _reply(request, {"approved_by": [{"user": BOT}]})
        return original_mutate(peer, request, method, path)

    monkeypatch.setattr(GitLabHistoryPeer, "_get", get)
    monkeypatch.setattr(GitLabHistoryPeer, "_mutate", mutate)
    return approved


@pytest.mark.parametrize(
    ("context_mode", "modes", "scenario", "wrong_owner"),
    [
        pytest.param(context, (diagram, diagram), "singletons", False, id=f"{context}-{diagram}")
        for context in ("off", "enriched", "metadata")
        for diagram in ("off", "on", "spoiler")
    ]
    + [
        pytest.param("off", ("off", "off"), "analysis", False, id="analysis-baseline"),
        pytest.param("metadata", ("on", "on"), "intent", False, id="metadata-edited"),
        pytest.param("off", ("off", None, "off"), "singletons", False, id="off-default-off"),
        pytest.param("off", ("on", "off"), "singletons", False, id="on-off"),
        pytest.param("off", ("on", "off"), "cross-reference", False, id="cited-on-off"),
        pytest.param("off", ("spoiler", "off"), "singletons", False, id="spoiler-off"),
        pytest.param("off", ("on", "off"), "singletons", True, id="wrong-owner"),
        pytest.param("enriched", ("on",), "combined", False, id="combined-owner"),
    ],
)
def test_native_gitlab_reuse_with_diagrams(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    fresh_auto_approve,
    set_post_mode,
    approval_peer,
    context_mode,
    modes,
    scenario,
    wrong_owner,
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    grouping = "combined" if scenario == "combined" else "singletons"
    # Native grouping needs a nontrivial inventory of small files.
    stems = (
        {f"src/side_{i:02}.py": f"side_{i:02}" for i in range(15)} if grouping == "combined" else {}
    )
    if scenario == "cross-reference":
        stems[_TARGET] = "limit"
    paths = _PATHS | stems.keys()
    stems[_CATALOG] = "catalog"
    functions = 12 if grouping == "combined" else 90
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=_METER,
        baseline=_source("meter", 501, functions=functions),
        changed=_source("meter", 502, functions=functions),
        context_files={
            **{path: _source(stem, 501, functions=functions) for path, stem in stems.items()},
            **_protected_context_policy(),
        },
    )
    heads = [
        _edit(
            root,
            env,
            {path: _source(stem, 502, functions=functions) for path, stem in stems.items()},
        )
    ]
    for value in range(503, 502 + len(modes)):
        head = _edit(root, env, {_METER: _source("meter", 502, first=value)})
        assert _git(root, "diff", "--name-only", heads[-1], head) == _METER
        assert _git(root, "diff", "--numstat", base, heads[-1]) == _git(
            root, "diff", "--numstat", base, head
        )
        heads.append(head)
    set_post_mode("direct")
    peer = _ReviewPeer(paths, wrong_owner=wrong_owner)

    with (
        history_peer(tmp_path / "forge", monkeypatch, base, heads[0]) as forge,
        compat.peer._stub_gateway(
            grouping_mode=grouping,
            tool_script=peer.reply,
            analysis_script=source_probe(_METER, [], "The meter value changed.", end_line=2),
        ) as model,
    ):
        parse_url = provider_config._parse_https_url
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda url, name: urlsplit(url) if url == model else parse_url(url, name),
        )
        for job, (head, mode) in enumerate(zip(heads, modes, strict=True), start=10):
            runner = tmp_path / f"runner-{job}"
            result = tmp_path / f"result-{job}.json"
            stderr = tmp_path / f"review-{job}.stderr"
            diffs = []
            for path in sorted(paths):
                patch = _git(root, "diff", base, head, "--", path)
                diffs.append(dict(old_path=path, new_path=path, diff=patch[patch.index("@@") :]))
            forge.advance(head, _git(root, "rev-parse", f"{head}^"), job, diffs)
            peer.refs = ReviewRange(base, head)
            peer.paths.clear()
            peer.groups.clear()
            peer.context_records.clear()
            peer.received.clear()
            peer.owner = None
            peer.enabled = mode != "off"
            peer.submits = mode in {"on", "spoiler"}
            enriched = context_mode == "enriched"
            compare_parent = job > 10
            narrowed = compare_parent and not wrong_owner
            selected = paths - {_CATALOG} if narrowed else paths
            unverified = peer.submits and wrong_owner
            expected_artifact = enriched or not unverified
            start = len(forge.events)
            with monkeypatch.context() as invocation:
                start_runner(invocation, compat, root, runner, head)
                analysis = scenario == "analysis" and job == 10
                if analysis:
                    invocation.setenv("OCR_ANALYSIS", "true")
                    invocation.setenv("CI_JOB_TOKEN", "synthetic-job-token")
                if mode is not None:
                    invocation.setenv("OCR_REVIEW_DIAGRAM_MODE", mode)
                for name, value in {
                    **_job_environment(forge.api, peer.refs, job),
                    "OCR_AUTO_APPROVE": "true",
                    "OCR_EXIT_CODE": "0",
                    "OCR_LLM_MODEL": "openai/synthetic-model",
                    "OCR_LLM_PROTOCOL": "openai",
                    "OCR_LLM_TIMEOUT": "5",
                    "OCR_LLM_TOKEN": "synthetic-provider-token",
                    "OCR_LLM_URL": model,
                    "OCR_REVIEW_CONTEXT_MODE": context_mode,
                    "OCR_REVIEW_EFFORT": "low",
                    "OCR_REVIEW_LANGUAGE": "English",
                    "OCR_REVIEW_PROGRESS": "false" if grouping == "combined" else "true",
                }.items():
                    invocation.setenv(name, value)
                assert (
                    cli.main(
                        [
                            "review",
                            "--reuse",
                            "--result",
                            str(result),
                            "--stderr",
                            str(stderr),
                            "--",
                            "--from",
                            base,
                            "--to",
                            head,
                            "--no-filter",
                            "--format",
                            "json",
                            "--audience",
                            "agent",
                            "--concurrency",
                            "1",
                            "--timeout",
                            "1",
                        ]
                    )
                    == 0
                )
                review_log = capsys.readouterr().err
                review = load_ocr_result(result)
                if analysis:
                    assert review["toolkit_analysis"]["status"] == "completed", review_log
                receipt = review["_ocr_toolkit"]
                diagram = receipt["diagram"]
                assert receipt["context"]["mode"] == context_mode
                assert diagram["mode"] == (mode or "on")
                assert (
                    diagram["state"]
                    == {
                        None: "not-generated",
                        "off": "disabled",
                        "on": "generated",
                        "spoiler": "generated",
                    }[mode]
                )
                (owner,) = [members for members in peer.groups if _METER in members]
                if grouping == "combined":
                    assert 1 < len(owner) < len(paths)
                else:
                    assert owner == (_METER,)
                assert peer.owner == (owner if peer.enabled else None)
                submitted = (_CATALOG,) if wrong_owner else owner
                assert peer.received == ([submitted] if peer.submits else [])
                assert diagram["calls"] == len(peer.received)
                assert diagram["failed_calls"] == 0
                assert peer.paths == set(peer.context_records) == selected, review_log
                assert all(
                    bool(count) == (context_mode != "off")
                    for count in peer.context_records.values()
                )
                assert {
                    row["path"] for row in review["manifest"]["coverage"]["completed"]
                } == selected
                assert {
                    row["path"] for row in review["manifest"]["coverage"]["excluded"]
                } == paths - selected
                assert not review["manifest"]["coverage"]["reused"] and not review["comments"]
                if unverified:
                    assert "GitLab history: no inventory, reason=unverified_trace" in review_log
                assert not gitlab_history.ARTIFACT.exists()
                if scenario == "intent" and narrowed:
                    invocation.setattr(
                        GitLabHistoryPeer, "mr_labels", ["changed-after-review"], raising=False
                    )
                    assert cli.main(["post", "--result", str(result)]) == 1
                    assert "GitLab history changed" in capsys.readouterr().err
                    assert not gitlab_history.ARTIFACT.exists() and head not in approval_peer
                    continue
                assert cli.main(["post", "--result", str(result)]) == 0
                (summary,) = [
                    note["body"]
                    for note in forge.notes.values()
                    if has_summary_run_marker(note["body"])
                    and note_review_revision(note["body"]) == (head, forge.version_id)
                ]
                artifact = gitlab_history.ARTIFACT
                raw = artifact.read_bytes() if artifact.exists() else None
                (selection,) = [
                    line
                    for line in review_log.splitlines()
                    if line.startswith("GitLab history:") and "no inventory" not in line
                ]
                if narrowed:
                    kind = "previously reviewed" if enriched else "clean"
                    assert selection == f"GitLab history: reusing 1 {kind} files."
                else:
                    reason = {
                        "off": "parent_unavailable" if compare_parent else "no_parent_job",
                        "enriched": "no_independent_files" if compare_parent else "no_parent_job",
                        "metadata": "parent_unavailable" if compare_parent else "no_parent_job",
                    }[context_mode]
                    if analysis:
                        reason = "analysis"
                    assert selection == f"GitLab history: full review, reason={reason}"
                assert (raw is not None) is expected_artifact
                assert ("```mermaid" in summary) is peer.submits
                assert ("<details><summary>Change flow</summary>" in summary) is (mode == "spoiler")
                events = forge.events[start:]
                assert events.count(("POST", _APPROVAL)) == int(not narrowed)
                assert (head in approval_peer) is (not narrowed)
                approval = "not eligible" if narrowed else "approved"
                assert f"Automatic approval: `{approval}`" in summary
                reads = [
                    path
                    for verb, path in events
                    if verb == "GET" and path.endswith("/.ocr-ci-history.json")
                ]
                expected_reads = 2 if narrowed else int(compare_parent)
                chain = range(job - 1, 9, -1)
                assert (
                    reads
                    == [
                        f"{PROJECT}/jobs/{origin}/artifacts/.ocr-ci-history.json"
                        for origin in chain
                    ]
                    * expected_reads
                )
                if raw is not None:
                    inventory = json.loads(raw)
                    domain = (
                        gitlab_history_groups.DOMAIN if context_mode == "enriched" else "inventory"
                    )
                    assert inventory["mac"] == gitlab_history._mac(domain, inventory["body"])
                    body = inventory["body"]
                    assert body["job"] == gitlab_history._job()
                    # The submitted diagram cites the meter and possibly the
                    # target. A pending request alone does not consume inputs.
                    clean = paths - set(owner) - {_TARGET} if peer.submits else paths
                    if context_mode == "enriched":
                        members = {
                            tuple(group["members"]): group["eligible"] for group in body["groups"]
                        }
                        expected_members = {
                            tuple(
                                gitlab_history_groups._tag(path) for path in group
                            ): clean.issuperset(group)
                            for group in peer.groups
                        }
                        if narrowed:
                            expected_members[(gitlab_history_groups._tag(_CATALOG),)] = True
                        assert members == expected_members
                    else:
                        if narrowed:
                            previous = json.loads(forge.artifacts[job - 1])
                            assert body["parent"] == previous["mac"]
                            assert body["carried"] == gitlab_history._paths({_CATALOG})
                            assert body["clean"] == sorted(
                                set(gitlab_history._paths(clean)) & set(previous["body"]["clean"])
                            )
                        else:
                            assert body["clean"] == gitlab_history._paths(clean)
                forge.finish(raw)


def test_gitlab_rejects_standalone_diagram_mode(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "9")
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "local")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    result = tmp_path / "result.json"
    stderr = tmp_path / "review.stderr"
    assert cli.main(["review", "--reuse", "--result", str(result), "--stderr", str(stderr)]) == 2
    assert (
        "OCR_REVIEW_DIAGRAM_MODE=local requires standalone --local review"
        in capsys.readouterr().err
    )
    assert cli.main(["post", "--result", str(result)]) == 1
    assert (
        "OCR_REVIEW_DIAGRAM_MODE=local requires standalone --local review"
        in capsys.readouterr().err
    )
    assert not result.exists() and not gitlab_history.ARTIFACT.exists()


@pytest.mark.parametrize(
    ("context", "mode"),
    [
        pytest.param(
            context,
            mode,
            marks=() if (context, mode) == ("enriched", "on") else pytest.mark.reuse_extended,
        )
        for context in ("off", "metadata", "enriched")
        for mode in ("off", "on", "spoiler")
    ]
    + [
        pytest.param(context, mode, marks=pytest.mark.reuse_extended)
        for context in ("local", "local-dlp-off", "local-sensitive")
        for mode in ("off", "local")
    ],
)
def test_exact_gitlab_repeat(
    tmp_path, monkeypatch, qualified_native_ocr, set_post_mode, approval_peer, context, mode
):
    """Compare two edits and three repeats with independent full reviews."""
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=_METER,
        baseline=_source("meter", 501),
        changed=_source("meter", 502, first=999),
        context_files={_CATALOG: _source("catalog", 501), **_protected_context_policy()},
    )
    first = _edit(root, env, {_CATALOG: _source("catalog", 502)})
    second = _edit(root, env, {_METER: _source("meter", 502, first=503)})
    set_post_mode("direct" if mode != "spoiler" else "draft")
    peer = _ReviewPeer(_PATHS, enabled=mode != "off", submits=mode != "off")
    peer.grouping = "singletons"
    peer.mode = context
    sensitive = context == "local-sensitive"
    marker = "synthetic@example.invalid"

    def reply(request):
        if any(m.get("tool_call_id") == "finding" for m in request["messages"]):
            return {"name": "task_done", "arguments": "{}"}, "done"
        message, key = peer.reply(request)
        messages = request["messages"]
        if key == "diagram":
            submission = json.loads(message["arguments"])
            submission["diagram"]["edges"][0]["condition"] = (
                "High" if "return 999" in str(messages) else "Normal"
            )
            message["arguments"] = json.dumps(submission)
        if key == "done" and peer.refs.head == first and _METER in _main_group(messages):
            comment = dict(
                path=_METER,
                existing_code="    return 999",
                content=marker if sensitive and peer.sensitive_run else _FINDING,
                category="correctness",
                severity="medium",
            )
            return {
                "name": "code_comment",
                "arguments": json.dumps({"comments": [comment]}),
            }, "finding"
        return message, key

    heads = (first, first, first, second, second)
    if sensitive:
        heads = heads[:2]
    baseline = []
    with compat.peer._stub_gateway(grouping_mode=peer.grouping, tool_script=reply) as model:
        for reuse in (False, True):
            arm = tmp_path / ("reuse" if reuse else "full")
            arm.mkdir()
            if context.startswith("local"):
                baseline.append(
                    _local_series(
                        monkeypatch,
                        root,
                        base,
                        heads,
                        mode,
                        model,
                        peer,
                        arm,
                        reuse,
                        compat,
                        marker=marker if sensitive else None,
                    )
                )
                continue
            with history_peer(arm / "forge", monkeypatch, base, first) as forge:
                baseline.append(
                    _gitlab_series(
                        compat, monkeypatch, root, base, heads, mode, model, peer, arm, reuse, forge
                    )
                )
    assert baseline[0] == baseline[1]


def _gitlab_series(
    compat, monkeypatch, root, base, heads, mode, model, peer, tmp_path, reuse, forge
):
    from copy import deepcopy

    from tests.test_gitlab_history_traces import _run_review

    outcomes = []
    counts = []
    for job, head in enumerate(heads, 10):
        diffs = []
        for path in sorted(_PATHS):
            patch = _git(root, "diff", base, head, "--", path)
            diffs.append(dict(old_path=path, new_path=path, diff=patch[patch.index("@@") :]))
        forge.advance(head, _git(root, "rev-parse", f"{head}^"), job, diffs)
        start = len(forge.events)
        output = tmp_path / f"output-{job}"
        output.mkdir()
        peer.refs = ReviewRange(base, head)
        peer.paths.clear()
        peer.groups.clear()
        with monkeypatch.context() as invocation:
            start_runner(invocation, compat, root, tmp_path / f"runner-{job}", head)
            invocation.setenv("OCR_EXIT_CODE", "0")
            if reuse and job == 12:
                # Even a full background budget must allow an exact zero-task repeat.
                def no_room(*args):
                    raise gitlab_history.Fallback(gitlab_history.FullReason.HISTORY_LIMIT)

                invocation.setattr(review_runner, "_prior_work", no_room)
            result, _, stages, _ = _run_review(
                output,
                invocation,
                compat,
                peer.refs,
                peer,
                job=job,
                forge=forge,
                gateway=model,
                diagram_mode=mode,
                reuse=reuse,
            )
            counts.append((len(peer.groups), sum(stages.values())))
            repeat = reuse and job in (11, 12, 14)
            if repeat:
                assert not stages and not peer.paths
                command = ["post", "--result", str(output / "result.json")]
                if job == 11:
                    publication = next(
                        n for n in forge.notes.values() if has_summary_run_marker(n["body"])
                    )
                    previous = publication["body"]
                    publication["body"] = (
                        previous.replace("Read meter", "Edit meter")
                        if mode != "off"
                        else previous + " edited"
                    )
                    assert publication["body"] != previous
                    assert cli.main(command) == 1
                    publication["body"] = previous
                elif job == 12:
                    artifact = forge.artifacts.pop(10)
                    assert cli.main(command) == 1
                    forge.artifacts[10] = artifact
                    finding = next(n for n in forge.notes.values() if n.get("position"))
                    finding["resolved"] = True
                    assert cli.main(command) == 1
                    finding["resolved"] = False
                assert not gitlab_history.ARTIFACT.exists()
            assert cli.main(["post", "--result", str(output / "result.json")]) == 0
            summaries = [
                n["body"]
                for n in forge.notes.values()
                if has_summary_run_marker(n["body"])
                and note_review_revision(n["body"]) == (head, forge.version_id)
            ]
            (summary,) = summaries
            roots = [
                (n["position"], n["resolved"], _FINDING in n["body"])
                for n in forge.notes.values()
                if n.get("position")
            ]
            assert len(roots) == 1 and roots[0][2]
            outcomes.append((_drawing(summary, mode, job), roots))
            if not reuse:
                assert peer.paths == _PATHS
                forge.finish(None)
                continue
            if job == 10:
                assert len(result["comments"]) == 1
                original = deepcopy(forge.notes)
                assert any(n.get("position") for n in original.values())
                assert any("```mermaid" in n["body"] for n in original.values()) == (mode != "off")
            elif repeat:
                assert forge.notes == original
                assert all(method == "GET" for method, _ in forge.events[start:])
            else:
                assert f"{PROJECT}/jobs/10/artifacts/.ocr-ci-history.json" in [
                    p for _, p in forge.events[start:]
                ]
                assert peer.paths == {_METER}
                original = deepcopy(forge.notes)
            forge.finish(gitlab_history.ARTIFACT.read_bytes())
    assert [n for n, _ in counts] == ([2, 0, 0, 1, 0] if reuse else [2] * 5)
    print("GITLAB", peer.mode, mode, reuse, counts)
    return outcomes


def _drawing(text, mode, job):
    if mode == "off":
        assert "```mermaid" not in text
        return None
    drawing = text.split("```mermaid")[1].split("```")[0]
    assert ("High" if job < 13 else "Normal") in drawing
    return drawing


def _local_series(monkeypatch, root, base, heads, mode, model, peer, arm, reuse, compat, *, marker):
    from os import environ
    from pathlib import Path

    from ocr_toolkit.local_reuse_state import cache_path_for

    outcomes, counts, requests = [], [], []
    stages = compat.peer._StubHandler.request_stages
    cache = cache_path_for(Path(environ["HOME"]), root)
    signed = cache.with_suffix(".reuse.json")
    with monkeypatch.context() as invocation:
        invocation.chdir(root)
        parse_url = provider_config._parse_https_url
        invocation.setattr(
            provider_config,
            "_parse_https_url",
            lambda url, name: urlsplit(url) if url == model else parse_url(url, name),
        )
        for key, value in dict(
            OCR_LLM_URL=model,
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_PROTOCOL="openai",
            OCR_REVIEW_EFFORT="low",
            OCR_REVIEW_DIAGRAM_MODE=mode,
        ).items():
            invocation.setenv(key, value)
        for job, head in enumerate(heads, 10):
            if marker:
                peer.sensitive_run = job == 10
            disabled = peer.mode == "local-dlp-off" or bool(marker and job == 10)
            invocation.setenv("OCR_DLP_ENABLED", "false" if disabled else "true")
            _git(root, "checkout", "--detach", head)
            peer.refs = ReviewRange(base, head)
            peer.groups.clear()
            peer.paths.clear()
            result, report = arm / f"{job}.json", arm / f"{job}.md"
            before = len(stages)
            assert (
                cli.main(
                    [
                        "local",
                        "range",
                        base,
                        head,
                        *(["--reuse"] if reuse else []),
                        "--report",
                        str(report),
                        "--result",
                        str(result),
                        "--",
                        "--no-filter",
                        "--concurrency",
                        "1",
                    ]
                )
                == 0
            )
            payload = json.loads(result.read_text())
            counts.append(len(peer.groups))
            requests.append(len(stages) - before)
            findings = list(payload["comments"])
            assert ("DLP admission: **disabled**" in report.read_text()) == disabled
            if marker:
                assert (marker in report.read_text()) == (job == 10)
                assert (marker in result.read_text()) == (job == 10)
                if reuse:
                    assert cache.exists() and signed.exists()
                    assert all(
                        marker.encode() not in p.read_bytes() for p in cache.parent.glob("*.json")
                    )
                    if job == 11:
                        assert peer.paths == {_METER}
            if reuse:
                carry = payload["toolkit_incremental"]
                if mode == "local" and not marker:
                    if job in (10, 13):
                        saved = cache.read_bytes(), signed.read_bytes()
                        origins = {item["path"]: item["source_run"] for item in carry["reused"]}
                        origins.update(dict.fromkeys(peer.paths, payload["manifest"]["run_id"]))
                    else:
                        assert (cache.read_bytes(), signed.read_bytes()) == saved
                        assert carry["assignment"]["decision"] == "no_fresh_work"
                        assert not requests[-1] and not payload["tool_calls"]["total"]
                        assert {
                            item["path"]: item["source_run"] for item in carry["reused"]
                        } == origins
                        assert not carry["dropped_findings"] and not payload["comments"]
                        assert "`reused`" in report.read_text()
                for carried in carry["reused"]:
                    findings.extend(dict(c, path=carried["path"]) for c in carried["findings"])
            assert (_FINDING in report.read_text()) == (job < 13 and not (marker and job == 10))
            outcomes.append(
                (
                    _drawing(report.read_text(), mode, job),
                    [(c["path"], c["start_line"], c["end_line"], c["content"]) for c in findings],
                )
            )
    expected = [2, 1] if marker else [2, 0, 0, 1, 0]
    assert counts == (expected if reuse else [2] * len(heads))
    print("LOCAL", peer.mode, mode, reuse, counts, requests)
    return outcomes
