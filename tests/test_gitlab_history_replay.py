"""Can unchanged native reads and searches survive a detached enriched push?"""

import json
from dataclasses import replace
from time import monotonic
from types import SimpleNamespace

import pytest

from ocr_toolkit import gitlab_history, local_reuse_session
from ocr_toolkit import gitlab_history_replay as projection
from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.gitlab_history_replay import possible_hits, search_tag
from ocr_toolkit.local_reuse_replay import ReplayVerifier, observed_replay
from ocr_toolkit.review_range import ReviewRange
from tests.gitlab_history_jobs import SignedJobs, assert_origins
from tests.gitlab_history_peer import PROJECT, history_peer
from tests.test_gitlab_history_impact import _trees
from tests.test_gitlab_history_indirect import (
    _CONSUMER,
    _DRIVER,
    _FINDING,
    _INDEPENDENT,
    _PATHS,
    _PRODUCER,
    _IndirectPeer,
    _padding,
    _producer,
    _repo,
)
from tests.test_gitlab_history_traces import _prepare_native
from tests.test_local_reuse_session import _edit, _review_preview
from tests.test_ocr_compat import load_script
from tests.test_posting_timing import _git


def test_search_witness_against_exact_git_replay(tmp_path, monkeypatch):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    monkeypatch.setenv("GITLAB_API_TOKEN", "synthetic-project-token")
    root, base, parent = execution._synthetic_repo(
        tmp_path, env, source_path="panel", baseline="initial\n", changed="second\n"
    )
    query = {"search_text": "summarize_booking"}
    miss = observed_replay("code_search", query, "No matches found")
    tag = search_tag("scope", miss)
    assert tag and tag != search_tag("other-scope", miss)
    assert search_tag("scope", replace(miss, capped_search=True)) is None
    for args in ({"search_text": "short"}, {**query, "use_perl_regexp": True}):
        assert search_tag("scope", observed_replay("code_search", args, "No matches found")) is None

    def compare(old, new, replay, *, stable, veto):
        reader, current, previous = _trees(root, old, new)
        before, after = (
            ReplayVerifier(reader, ReviewRange(base, ref), None, lambda _: True)
            for ref in (old, new)
        )
        assert before.verifies(replay)
        assert after.verifies(replay) == stable
        assert search_tag("scope", replay) == tag
        hits = possible_hits("scope", {tag}, reader, previous, current, {"panel"})
        assert bool(hits) == veto

    unchanged = _edit(root, env, {"panel": "unrelated\n"})
    prefix = _edit(root, env, {"panel": "summariz_other\n"})
    separated = _edit(root, env, {"panel": "summariz_something_else_booking\n"})
    added = _edit(root, env, {"panel": "SUMMARIZE_BOOKING\n"})
    moved = _edit(root, env, {"panel": "\nSUMMARIZE_BOOKING\n"})
    removed = _edit(root, env, {"panel": "unrelated\n"})
    (root / "panel").write_text("dirty", encoding="utf-8")
    compare(parent, unchanged, miss, stable=True, veto=False)
    compare(unchanged, prefix, miss, stable=True, veto=False)
    compare(unchanged, separated, miss, stable=True, veto=True)
    compare(unchanged, added, miss, stable=False, veto=True)
    hit = observed_replay(
        "code_search", query, "File: panel\nMatch lines: 1\n1|SUMMARIZE_BOOKING\n\n"
    )
    compare(added, moved, hit, stable=False, veto=True)
    compare(added, removed, hit, stable=False, veto=True)

    for data in ("not ASCII é\n", "binary\0data"):
        changed = _edit(root, env, {"panel": data})
        reader, current, previous = _trees(root, unchanged, changed)
        assert possible_hits("scope", {tag}, reader, previous, current, {"panel"}) == {tag}
    reader, current, previous = _trees(root, parent, unchanged)
    assert possible_hits("scope", {tag}, reader, previous, current, {".gitattributes"}) == {tag}
    monkeypatch.setattr(projection, "_MAX_BYTES", len("second\nunrelated\n") - 1)
    assert possible_hits("scope", {tag}, reader, previous, current, {"panel"}) == {tag}
    reader = GitRepositoryReader(root, local_only=True, deadline=monotonic() + 10)
    monkeypatch.setattr(projection, "monotonic", lambda: float("inf"))
    with pytest.raises(TimeoutError):
        possible_hits("scope", {tag}, reader, current, previous, {"panel"})


def test_changed_driver_cannot_hide_behind_the_previous_selection(tmp_path, monkeypatch):
    """Isolate History.propose's tree check after successful parent lookup."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, base, parent, _ = _repo(tmp_path, execution, env)
    sibling = tmp_path / "sibling"
    _git(root, "worktree", "add", "--detach", str(sibling), parent)
    assert _DRIVER not in _git(sibling, "diff", "--name-only", base, parent).splitlines()
    head = _edit(sibling, env, {_DRIVER: "print(0)\n", _INDEPENDENT: _padding("panel", 303)})
    assert _DRIVER in _git(sibling, "diff", "--name-only", base, head).splitlines()
    monkeypatch.chdir(sibling)
    prior = SimpleNamespace(parent=lambda run: {"job": {"head": parent}})
    run = gitlab_history.History(
        ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()), groups=prior
    )
    for selection in (dict.fromkeys(_PATHS, True), {**dict.fromkeys(_PATHS, True), _DRIVER: False}):
        assert run.narrow(_review_preview(selection), []) is None
        assert run.fallback == gitlab_history.FullReason.FILE_SET_CHANGED


@pytest.mark.parametrize(
    ("case", "fresh", "requests"),
    [
        ("panel_full", _PATHS, 9),
        ("panel", {_INDEPENDENT}, 2),
        ("panel_hit", {_INDEPENDENT, _CONSUMER}, 7),
        ("panel_prefix", {_INDEPENDENT}, 2),
        ("panel_both", {_INDEPENDENT, _CONSUMER}, 7),
        ("panel_tampered", _PATHS, 9),
        ("producer", {_CONSUMER, _PRODUCER}, 8),
        ("unread", {_CONSUMER, _PRODUCER}, 8),
    ],
)
def test_signed_search_and_external_read(
    case,
    fresh,
    requests,
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    fresh_auto_approve,
    set_post_mode,
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, base, parent, swap = _repo(tmp_path, compat.execution, env)
    set_post_mode("direct")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    panel_only = case.startswith("panel")
    unread = case == "unread"
    head = swap
    if panel_only:
        sibling = tmp_path / "sibling"
        _git(root, "worktree", "add", "--detach", str(sibling), parent)
        panel = _padding("panel", 303)
        extra = {
            "panel_hit": "SUMMARIZE_BOOKING",
            "panel_prefix": "SUMMARIZ_OTHER",
            "panel_both": "SUMMARIZ_OTHER_BOOKING",
        }.get(case)
        if extra:
            panel = panel.replace("return 303", f"return 303  # {extra}", 1)
        head = _edit(sibling, env, {_INDEPENDENT: panel})
    peer = _IndirectPeer(True, stop_at_driver=unread)

    with (
        history_peer(tmp_path, monkeypatch, base, parent) as forge,
        compat.peer._stub_gateway(grouping_mode=peer.grouping, tool_script=peer.reply) as model,
    ):
        jobs = SignedJobs(tmp_path, root, monkeypatch, compat, forge, model, peer, _PATHS)
        _, origin, notes, _, _ = jobs.run(
            10, parent, enabled=False, expected_groups=_PATHS, ineligible=set()
        )
        assert not notes
        assert peer.reads == ([_DRIVER] if unread else [_DRIVER, _PRODUCER])
        (consumer,) = [g for g in origin["body"]["groups"] if g.get("fragments")]
        assert len(consumer["fragments"]) == 1 and len(consumer["reads"]) == int(not unread)
        serialized = json.dumps(origin)
        assert all(t not in serialized for t in (*_PATHS, _DRIVER, "summariz", "expected_weeks"))
        before = peer.replies[(_CONSUMER,)]
        query = observed_replay(
            "code_search", {"search_text": "summarize_booking"}, before["callers"]
        )
        reader = GitRepositoryReader(root, local_only=True)
        # Exact replay is the independent oracle. Selection only sees the signed artifact.
        for ref in (parent, head):
            verifier = ReplayVerifier(reader, ReviewRange(base, ref), None, lambda _: True)
            assert verifier.verifies(query) == (ref == parent or case != "panel_hit")
        assert reader.read_blob(parent, _DRIVER) == reader.read_blob(head, _DRIVER)
        assert (
            reader.read_blob(parent, _PRODUCER) == reader.read_blob(head, _PRODUCER)
        ) == panel_only

        peer.groups.clear()
        peer.reads.clear()
        peer.stop_at_driver = False
        original = local_reuse_session._independent_paths
        static = []

        def capture_selection(*args, **kwargs):
            allowed = original(*args, **kwargs)
            static.append(allowed.copy())
            return allowed

        if case == "panel_tampered":
            modified = json.loads(forge.artifacts[10])
            for record in modified["body"]["groups"]:
                record["fragments"] = []
            forge.artifacts[10] = json.dumps(modified).encode()
        capsys.readouterr()
        result, signed, notes, endpoints, stages = jobs.run(
            11,
            head,
            enabled=case != "panel_full",
            expected_groups=fresh,
            guard=capture_selection,
        )
        assert (f"{PROJECT}/jobs/10/artifacts/.ocr-ci-history.json" in endpoints) == (
            case != "panel_full"
        )
        assert stages == {"main": requests}
        if case in {"panel", "panel_hit", "panel_prefix", "panel_both"}:
            assert static == [{_PRODUCER, _CONSUMER}]
        if case == "panel_tampered":
            assert "reason=invalid_proof" in capsys.readouterr().err
        assert_origins(origin, signed, _PATHS - fresh)
        if _CONSUMER in fresh:
            after = peer.replies[(_CONSUMER,)]
            assert (after["callers"] != before["callers"]) == (case == "panel_hit")
            assert after["driver"] == before["driver"]
            if not unread:
                assert (after["producer"] == before["producer"]) == panel_only
        else:
            assert not peer.reads and consumer in signed["body"]["groups"]
        if panel_only:
            assert not result["comments"] and not notes
        else:
            (note,) = notes
            assert _FINDING in note["body"] and note["position"]["new_path"] == _CONSUMER
            assert note["position"]["new_line"] == 2 and not note["resolved"]

        if case == "panel":
            # The next edge must still invalidate the original consumer, even though
            # job 11 never ran it. The clean panel retains its own job 11 origin.
            next_head = _edit(sibling, env, {_PRODUCER: _producer("(member, weeks)", 202)})
            peer.groups.clear()
            _, rebuilt, notes, endpoints, stages = jobs.run(
                12, next_head, enabled=True, expected_groups={_PRODUCER, _CONSUMER}
            )
            for job in (10, 11):
                assert f"{PROJECT}/jobs/{job}/artifacts/.ocr-ci-history.json" in endpoints
            assert_origins(signed, rebuilt, {_INDEPENDENT})
            assert sorted(g["job"] for g in rebuilt["body"]["groups"]) == [11, 12, 12]
            assert stages == {"main": 8}
            (note,) = notes
            assert _FINDING in note["body"] and note["position"]["new_path"] == _CONSUMER
