"""Compare enriched history dispatch across an unchanged, out-of-MR driver."""

import json
import re
import sys
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

from ocr_toolkit import local_reuse_session
from ocr_toolkit.context.mcp import GET_TOOL, LIST_TOOL
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.evidence.repository import GitRepositoryReader
from tests.gitlab_history_jobs import SignedJobs, assert_origins
from tests.gitlab_history_peer import PROJECT, history_peer
from tests.test_gitlab_history_traces import (
    _main_group,
    _prepare_native,
    _prompt_blocks,
    _protected_context_policy,
)
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git

_PRODUCER = "src/packet_source.py"
_CONSUMER = "src/booking_report.py"
_INDEPENDENT = "src/spare_panel.py"
_DRIVER = "src/bridge_runner.py"
_PATHS = {_PRODUCER, _CONSUMER, _INDEPENDENT}
_DRIVER_SOURCE = """from packet_source import issue_packet
from booking_report import summarize_booking

expected_weeks = 5
registered_members = 73
print(summarize_booking(issue_packet(expected_weeks, registered_members)))
"""
_FINDING = "The booking report returns the member count in place of the requested weeks."


def _padding(label, value):
    return "".join(f"\ndef {label}_{index}():\n    return {value}\n" for index in range(100))


def _producer(order, value):
    return f"def issue_packet(weeks, member):\n    return {order}\n" + _padding("packet", value)


def _consumer(index, value):
    return f"def summarize_booking(incoming):\n    return incoming[{index}]\n" + _padding(
        "booking", value
    )


def _series(tmp_path, execution, env, *, extra_context=None, padding=()):
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=_PRODUCER,
        baseline=_producer("(member, member)", 101),
        changed=_producer("(weeks, member)", 202),
        context_files={
            _CONSUMER: _consumer(1, 101),
            _INDEPENDENT: _padding("panel", 101),
            _DRIVER: _DRIVER_SOURCE,
            **_protected_context_policy(),
            **(extra_context or {}),
        },
    )
    parent = _edit(root, env, {_CONSUMER: _consumer(0, 202), _INDEPENDENT: _padding("panel", 202)})
    heads = [parent]
    for value in padding:
        heads.append(_edit(root, env, {_PRODUCER: _producer("(weeks, member)", value)}))
    child = _edit(root, env, {_PRODUCER: _producer("(member, weeks)", 202)})
    heads.append(child)
    stats = _git(root, "diff", "--numstat", base, parent)
    for previous, head in pairwise(heads):
        assert _git(root, "diff", "--name-only", previous, head) == _PRODUCER
    for head in heads:
        assert set(_git(root, "diff", "--name-only", base, head).splitlines()) == _PATHS
        assert _git(root, "show", f"{head}:{_DRIVER}") == _DRIVER_SOURCE.strip()
        assert _git(root, "diff", "--numstat", base, head) == stats
    return root, base, heads


def _repo(tmp_path, execution, env):
    root, base, (parent, child) = _series(tmp_path, execution, env)
    return root, base, parent, child


def _execution_inputs(directory, execution, env, root, base, parent, child):
    """Measure output sensitivity on this trusted example, independently of OCR."""
    reader = GitRepositoryReader(root, local_only=True)
    paths = _PATHS | {_DRIVER}
    trees = {}
    for ref in (base, parent, child):
        entries = [item for item in reader.list_objects(ref) if item.path in paths]
        trees[ref] = reader.read_blobs(tuple(entries))
        assert trees[ref].keys() == paths and trees[ref][_DRIVER] == _DRIVER_SOURCE.encode()

    def run(files):
        for path, data in files.items():
            target = directory / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return execution._run([sys.executable, "-B", "-S", _DRIVER], cwd=directory, env=env)

    # Replace only one input at a time in the disposable synthetic program.
    # No history, expected dependency or finding participates in this selection.
    affected = set()
    for ref, expected in ((parent, "5\n"), (child, "73\n")):
        current = trees[ref]
        result = run(current)
        assert result == expected
        replacements = {path: run({**current, path: trees[base][path]}) for path in sorted(_PATHS)}
        inputs = {path for path, value in replacements.items() if value != result}
        # On the child the original producer also returns 73 in column zero.
        # Comparing only to the MR base on this head would miss the producer.
        assert inputs == ({_PRODUCER, _CONSUMER} if ref == parent else {_CONSUMER})
        affected.update(inputs)
    delta = {p for p in paths if trees[parent][p] != trees[child][p]}
    assert delta == {_PRODUCER}
    assert run({**trees[child], **{p: trees[parent][p] for p in delta}}) == "5\n"
    return affected


@dataclass
class _IndirectPeer:
    """Read the child's driver and producer before diagnosing the consumer's index."""

    investigate: bool
    read_check: bool = False
    stop_at_driver: bool = False
    mode: str = "enriched"
    grouping: str = "singletons"
    groups: set[tuple[str, ...]] = field(default_factory=set)
    reads: list[str] = field(default_factory=list)
    first: dict = field(default_factory=dict)
    replies: dict = field(default_factory=dict)

    def reply(self, request):
        messages = request["messages"]
        members = _main_group(messages)
        responses = {
            row["tool_call_id"]: row["content"] for row in messages if "tool_call_id" in row
        }

        def call(name, key, **arguments):
            return {"name": name, "arguments": json.dumps(arguments)}, key

        if not responses:
            assert members not in self.groups
            self.groups.add(members)
            self.first[members] = request
            return call(TOOL_NAME, "summary", action="summary")
        self.replies[members] = responses
        if self.read_check and members == (_INDEPENDENT,):
            if "checks" not in responses:
                return call(LIST_TOOL, "checks", resource_class="ci_outcome")
            if "outcome" not in responses:
                records = json.loads(responses["checks"])["records"]
                assert len(records) == 2
                return call(GET_TOOL, "outcome", handle=records[0]["handle"])
        if not self.investigate or members != (_CONSUMER,):
            return call("task_done", "done")
        (patch,) = _prompt_blocks(messages, "review_files")
        (consumer,) = re.findall(r"\bdef ([a-z_]+)\(incoming\):", patch)
        (index,) = re.findall(r"(?m)^\+    return incoming\[(\d+)\]$", patch)
        if "callers" not in responses:
            return call("code_search", "callers", search_text=consumer)
        callers = {
            section.splitlines()[0]
            for section in responses["callers"].split("File: ")[1:]
            if f"{consumer}(" in section
        }
        (driver,) = callers - {_CONSUMER}
        if "driver" not in responses:
            self.reads.append(driver)
            return call("file_read", "driver", file_path=driver, start_line=1, end_line=6)
        if self.stop_at_driver:
            return call("task_done", "done")
        imports = re.findall(r"\bfrom ([a-z_]+) import ([a-z_]+)\b", responses["driver"])
        assert (Path(_CONSUMER).stem, consumer) in imports
        ((module, function),) = (
            (module, function) for module, function in imports if function != consumer
        )
        producer = str(Path(driver).with_name(f"{module}.py"))
        if "producer" not in responses:
            self.reads.append(producer)
            return call("file_read", "producer", file_path=producer, start_line=1, end_line=2)
        assert f"{consumer}({function}(expected_weeks, registered_members))" in responses["driver"]
        ((first, second),) = re.findall(
            rf"\bdef {function}\(([a-z_]+), ([a-z_]+)\):", responses["producer"]
        )
        (returned,) = re.findall(r"\breturn (\([a-z_, ]+\))", responses["producer"])
        positions = returned.strip("()").split(", ")
        if "finding" not in responses and positions[int(index)] == second and first != second:
            return call(
                "code_comment",
                "finding",
                comments=[
                    {
                        "path": _CONSUMER,
                        "existing_code": f"    return incoming[{index}]",
                        "content": _FINDING,
                        "category": "correctness",
                        "severity": "medium",
                    }
                ],
            )
        return call("task_done", "done")


def _compare_consumer(first, replies, peer, parent, child, *, omitted, swapped):
    """Compare selected prompt blocks and replies, without normalizing the full prompt."""
    key = (_CONSUMER,)
    previous, current = first[key], peer.first[key]
    assert previous["tools"] == current["tools"]
    assert previous["messages"] != current["messages"]
    assert _prompt_blocks(previous["messages"], "review_files") == _prompt_blocks(
        current["messages"], "review_files"
    )
    old_rows = _prompt_blocks(previous["messages"], "other_changed_files")
    new_rows = _prompt_blocks(current["messages"], "other_changed_files")
    assert (old_rows != new_rows) == bool(omitted)
    if omitted:
        (path,) = omitted
        assert path in old_rows[0] and path not in new_rows[0]
        (prior,) = _prompt_blocks(current["messages"], "prior_work")
        assert json.loads(prior)[0] == path
    before, after = replies[key], peer.replies[key]
    assert parent in before["summary"] and child in after["summary"]
    assert list(before) == ["summary", "callers", "driver", "producer"]
    assert list(after) == ([*before, "finding"] if swapped else list(before))
    assert before["callers"] == after["callers"] and before["driver"] == after["driver"]
    assert "return (weeks, member)" in before["producer"]
    if swapped:
        assert "return (member, weeks)" in after["producer"]
    else:
        assert before["producer"] == after["producer"]


def test_native_enriched_history_with_an_unchanged_driver(
    tmp_path, monkeypatch, capsys, qualified_native_ocr, fresh_auto_approve, set_post_mode
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, base, parent, child = _repo(tmp_path, compat.execution, env)
    set_post_mode("direct")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    runtime_inputs = _execution_inputs(
        tmp_path / "example", compat.execution, env, root, base, parent, child
    )
    sibling = tmp_path / "control"
    _git(root, "worktree", "add", "--detach", str(sibling), parent)
    unrelated = _edit(sibling, env, {_INDEPENDENT: _padding("panel", 303)})
    assert _git(root, "diff", "--name-only", parent, unrelated) == _INDEPENDENT
    original = local_reuse_session._independent_paths

    def runtime_veto(reader, old_head, head, selected, changed, **kwargs):
        assert (old_head, head) == (parent, child)
        allowed = original(reader, old_head, head, selected, changed, **kwargs)
        assert allowed == {_CONSUMER, _INDEPENDENT}
        return allowed - runtime_inputs if changed & runtime_inputs else allowed

    child_runs = (
        ("full", _PATHS, 10),
        ("narrowed", {_PRODUCER, _CONSUMER}, 8),
        ("execution_guard", {_PRODUCER, _CONSUMER}, 8),
        ("observed", {_PRODUCER, _CONSUMER}, 8),
        ("observed_ci", _PATHS, 12),
        ("unrelated", {_INDEPENDENT}, 2),
    )
    for mode, expected, requests in child_runs:
        arm = tmp_path / mode
        arm.mkdir()
        head = unrelated if mode == "unrelated" else child
        same_inquiry = mode in {"observed", "observed_ci", "unrelated"}
        peer = _IndirectPeer(same_inquiry, read_check=mode == "observed_ci")
        with (
            history_peer(arm, monkeypatch, base, parent) as forge,
            compat.peer._stub_gateway(grouping_mode=peer.grouping, tool_script=peer.reply) as model,
        ):
            jobs = SignedJobs(arm, root, monkeypatch, compat, forge, model, peer, _PATHS)

            def observe(runner, head):
                observed = compat.execution._run(
                    [sys.executable, "-B", "-S", _DRIVER], cwd=runner, env=env
                )
                assert observed == ("73\n" if head == child else "5\n")

            unverified = {_INDEPENDENT} if peer.read_check else set()
            baseline, signed, roots, _, _ = jobs.run(
                10,
                parent,
                enabled=False,
                expected_groups=_PATHS,
                ineligible=unverified,
                observe=observe,
            )
            assert not baseline["comments"] and not roots
            assert signed["body"]["parent"] is None and signed["body"]["eligible"]
            assert len(signed["body"]["groups"]) == len(_PATHS)
            if not same_inquiry:
                assert all(
                    group["eligible"]
                    and not (group["reads"] or group["diffs"] or group["findings"])
                    for group in signed["body"]["groups"]
                )
            first, replies = peer.first.copy(), peer.replies.copy()
            peer.investigate = True
            peer.groups.clear()
            peer.reads.clear()
            peer.first.clear()
            peer.replies.clear()
            capsys.readouterr()
            result, after, roots, endpoints, stages = jobs.run(
                11,
                head,
                enabled=mode != "full",
                observe=observe,
                expected_groups=expected,
                guard=runtime_veto if mode == "execution_guard" else None,
            )
            parent_artifact = f"{PROJECT}/jobs/10/artifacts/.ocr-ci-history.json"
            assert (parent_artifact in endpoints) == (mode != "full")
            assert_origins(signed, after, _PATHS - expected)
            if same_inquiry and head != unrelated:
                _compare_consumer(
                    first,
                    replies,
                    peer,
                    parent,
                    head,
                    omitted=_PATHS - expected,
                    swapped=head == child,
                )
            if peer.read_check:
                assert "reason=no_clean_match" in capsys.readouterr().err
                key = (_INDEPENDENT,)
                previous = json.loads(replies[key]["outcome"])
                current = json.loads(peer.replies[key]["outcome"])
                assert current["handle"] != previous["handle"]
                old_check, new_check = (
                    value["record"]["ci_outcome"] for value in (previous, current)
                )
                assert old_check["status"] == new_check["status"] == "passed"
                assert old_check["check"] == new_check["check"]
                assert old_check["completed_at"] != new_check["completed_at"]
            if head == unrelated:
                assert not peer.reads
                assert not result["comments"] and not roots
            else:
                assert peer.reads == [_DRIVER, _PRODUCER]
                (comment,) = result["comments"]
                assert comment["path"] == _CONSUMER
                assert comment["existing_code"].strip() == "return incoming[0]"
                (note,) = roots
                assert _FINDING in note["body"]
                assert note["position"]["new_path"] == _CONSUMER
                assert note["position"]["new_line"] == 2 and note["resolved"] is False
            assert sum(stages.values()) == requests, (mode, stages)
