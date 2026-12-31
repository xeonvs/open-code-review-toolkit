"""Compare observed command inputs with the same signed enriched review."""

import json
import re
from dataclasses import dataclass, field

import pytest

from ocr_toolkit.evidence.mcp import TOOL_NAME
from tests.gitlab_history_jobs import SignedJobs, assert_origins
from tests.gitlab_history_peer import PROJECT, history_peer
from tests.test_gitlab_history_impact import _DIRECT_DRIVER, _observe_shell
from tests.test_gitlab_history_traces import (
    _RULES,
    _main_group,
    _prepare_native,
    _prompt_blocks,
    _protected_context_policy,
)
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git

_PATHS = {"packet", "report", "panel"}
_BINDINGS = {"packet", "archive"}
_FINDING = "Column 1 now produces different values for packet and archive. Check the source selected by dispatch."


def _remaining(candidates, changed, declared, before, after):
    """Require the declared scenarios on both heads, then veto observed links."""
    if before.keys() != declared or after.keys() != declared:
        return set()
    remaining = candidates.copy()
    for binding in declared:
        inputs = before[binding][1] | after[binding][1]
        if inputs & changed:
            remaining.difference_update(inputs)
    return remaining


@dataclass
class _BindingPeer:
    """Derive a conditional finding from the assigned patch and native reads only."""

    mode: str = "enriched"
    grouping: str = "singletons"
    groups: set = field(default_factory=set)
    investigate: bool = False

    def reply(self, request):
        messages = request["messages"]
        members = _main_group(messages)
        responses = {r["tool_call_id"]: r["content"] for r in messages if "tool_call_id" in r}

        def call(name, key, **args):
            return {"name": name, "arguments": json.dumps(args)}, key

        if not responses:
            self.groups.add(members)
            return call(TOOL_NAME, "summary", action="summary")
        if self.investigate and members == ("report",):
            for path in ("dispatch", "packet", "archive"):
                if path not in responses:
                    return call("file_read", path, file_path=path, start_line=1, end_line=1)
            assert _DIRECT_DRIVER in responses["dispatch"]
            (patch,) = _prompt_blocks(messages, "review_files")
            (column,) = re.findall(r"(?m)^\+(\d+)$", patch)
            values = []
            for path in ("packet", "archive"):
                (record,) = re.findall(r"\b\d+,\d+\b", responses[path])
                values.append(record.split(",")[int(column) - 1])
            if values[0] != values[1] and "finding" not in responses:
                return call(
                    "code_comment",
                    "finding",
                    comments=[
                        dict(
                            path="report",
                            existing_code=column,
                            content=_FINDING,
                            category="correctness",
                            severity="medium",
                        )
                    ],
                )
        return call("task_done", "done")


@pytest.mark.parametrize("listed", [True, False])
def test_native_enriched_runtime_bindings(
    tmp_path, monkeypatch, capsys, qualified_native_ocr, fresh_auto_approve, set_post_mode, listed
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    set_post_mode("direct")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")

    # Keep both executable revisions identical to the small shell control.
    # The larger original deletions let OCR form separate groups. Protected
    # A protected literal inventory and a wildcard select the same changes.
    initial = "".join(f"{n},{n + 1}\n" for n in range(150))
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path="packet",
        baseline=initial,
        changed="5,73\n",
        context_files={
            "report": initial,
            "panel": initial,
            "dispatch": _DIRECT_DRIVER,
            "archive": "5,73\n",
            _RULES: json.dumps({"include": sorted(_PATHS) if listed else ["*"]}),
            **_protected_context_policy(),
        },
    )
    parent = _edit(root, env, {"report": "1\n", "panel": "unrelated\n"})
    child = _edit(root, env, {"packet": "73,5\n"})
    sibling = tmp_path / "sibling"
    _git(root, "worktree", "add", "--detach", str(sibling), parent)
    panel = _edit(sibling, env, {"panel": "amended\n"})
    cases = (
        ("static", _PATHS, 10),
        ("all_bindings", {"packet", "report"}, 8),
        ("archive_only", {"packet"}, 2),
        ("incomplete", _PATHS, 10),
        ("panel_full", _PATHS, 9),
        ("panel_static", _PATHS, 9),
        ("panel_verified", {"panel"}, 2),
        ("packet_verified", {"packet", "report"}, 8),
    )
    if listed:
        cases = (("listed_full", _PATHS, 10), ("listed_bindings", {"packet", "report"}, 8))
    for mode, expected, requests in cases:
        arm = tmp_path / mode
        arm.mkdir()
        followup = panel if mode.startswith("panel_") else child
        projection = followup == panel or mode == "packet_verified"
        peer = _BindingPeer(investigate=projection)
        observations = {}
        # Negative control: a wrong scenario declaration can be fully observed.
        declared = {"archive"} if mode == "archive_only" else _BINDINGS

        def observe(runner, head):
            bindings = {"archive"} if mode == "incomplete" and head == child else declared
            observations[head] = {
                name: _observe_shell(runner, env, _DIRECT_DRIVER, name, "report")
                for name in sorted(bindings)
            }

        def measured_selection(reader, old_head, head, selected, changed, *, candidates, **kwargs):
            # Test substitute for the static dependency decision only. Every
            # other check, including the signed group closure, remains active.
            assert (old_head, head) == (parent, followup)
            if head == panel:
                assert changed == {"panel"} and candidates == {"report", "packet"}
            else:
                assert changed == {"packet"}
                assert candidates == ({"panel"} if projection else {"report", "panel"})
            return _remaining(
                candidates, changed, declared, observations[old_head], observations[head]
            )

        with (
            history_peer(arm, monkeypatch, base, parent) as forge,
            compat.peer._stub_gateway(grouping_mode=peer.grouping, tool_script=peer.reply) as model,
        ):
            jobs = SignedJobs(
                arm,
                root,
                monkeypatch,
                compat,
                forge,
                model,
                peer,
                _PATHS,
                rules=True,
            )
            _, origin, roots, _, _ = jobs.run(
                10, parent, enabled=False, expected_groups=_PATHS, ineligible=set(), observe=observe
            )
            assert not roots and origin["body"]["eligible"]
            if projection:
                (consumer,) = [g for g in origin["body"]["groups"] if g["reads"]]
                assert len(consumer["reads"]) == 1
                assert all(key not in json.dumps(origin) for key in ("dispatch", "archive"))
            peer.investigate = True
            peer.groups.clear()
            capsys.readouterr()
            result, signed, roots, endpoints, stages = jobs.run(
                11,
                followup,
                enabled=mode not in {"panel_full", "listed_full"},
                expected_groups=expected,
                observe=observe,
                guard=None
                if mode in {"static", "panel_static", "panel_full", "listed_full"}
                else measured_selection,
            )
            log = capsys.readouterr().err
            assert (f"{PROJECT}/jobs/10/artifacts/.ocr-ci-history.json" in endpoints) == (
                mode not in {"panel_full", "listed_full"}
            )
            assert_origins(origin, signed, _PATHS - expected)
            if mode in {"static", "panel_static"}:
                assert "reason=dependencies_unverified" in log
            if mode == "incomplete":
                assert "reason=no_independent_files" in log
            if followup == panel:
                assert not roots and not result["comments"]
                assert observations[parent] == observations[panel]
                assert (consumer in signed["body"]["groups"]) == (mode == "panel_verified")
            elif "report" in expected:
                (note,) = roots
                assert _FINDING in note["body"] and note["position"]["new_path"] == "report"
                assert note["position"]["new_line"] == 1 and note["resolved"] is False
            else:
                assert not roots and not result["comments"]
            if mode in {"all_bindings", "listed_bindings"}:
                assert (
                    observations[parent]["packet"][0] == observations[parent]["archive"][0] == "5\n"
                )
                assert observations[child]["archive"][0] == "5\n"
                assert observations[child]["packet"][0] == "73\n"
            assert stages == {"main": requests}, (mode, stages)
