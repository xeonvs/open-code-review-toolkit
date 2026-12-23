"""Static workflow dependencies, bounded admission and immutable peer comparison."""

import pytest

from ocr_toolkit.evidence.collect import collect_repository_evidence
from ocr_toolkit.evidence.collectors import actions
from ocr_toolkit.evidence.mcp import COVERAGE_TOOL_NAME, call_named_tool, call_tool
from ocr_toolkit.evidence.store import EvidenceStore
from tests.test_evidence_framework_plugins import commit, git, mcp_payload


@pytest.fixture
def workflows(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "demo@example.invalid")
    git(tmp_path, "config", "user.name", "Synthetic")
    directory = tmp_path / ".github/workflows"
    directory.mkdir(parents=True)
    return directory


def _workflow(ref):
    return f"""jobs:
  build:
    runs-on: ubuntu-latest
    container:
      image: example/unit:2
    steps:
      - uses: 'Example/Build/check@{ref}'
      - uses: example/build/check@{ref}
      - run: |
          echo 'uses: decoy/action@main'
      - uses: docker://example:latest
      - uses: ./local
      - uses: $/shared
  share:
    uses: example/shared/.github/workflows/main.yml@v1
    secrets: inherit
"""


def _facts(store):
    return [r for r in store.records if r.kind == actions.KIND]


def _coverage(store):
    return mcp_payload(
        call_named_tool(
            store,
            COVERAGE_TOOL_NAME,
            {
                "component": "github-actions",
                "kind": actions.KIND,
                "path": "changed-targets",
                "ref": "head",
            },
        )
    )


def test_changed_pin_and_unchanged_peer_survive_readback(workflows, tmp_path):
    a = workflows / "a.yml"
    b = workflows / "b.yaml"
    a.write_text(_workflow("v1"))
    b.write_text("jobs: {other: {steps: [{uses: example/build/check@v1}]}}")
    base = commit(tmp_path, "before")
    a.write_text(_workflow("a" * 40).replace("main.yml@v1", "main.yml@v2"))
    head = commit(tmp_path, "after")
    b.write_text("not committed")
    store = collect_repository_evidence(tmp_path, base_ref=base, head_ref=head)
    path = tmp_path / "store.json"
    store.write(path)
    restored = EvidenceStore.read(path)
    assert len(_facts(restored)) == 6
    assert {r.source_path for r in _facts(restored)} == {
        ".github/workflows/a.yml",
        ".github/workflows/b.yaml",
    }
    assert any(r.kind == "container.image" for r in restored.records)
    assert {r.commit_sha for r in _facts(restored)} == {base, head}
    assert _coverage(restored)["matches"] == 3 and _coverage(restored)["state"] == "complete"
    deltas = [d for d in restored.deltas if d.kind == actions.KIND]
    assert len(deltas) == 2 and all(d.change == "changed" for d in deltas)
    build = next(
        r for r in _facts(restored) if r.commit_sha == head and r.value["fact"]["job"] == "build"
    )
    fact = build.to_dict()["value"]["fact"]
    assert fact["pins"] == [{"version": "a" * 40, "full_sha": True}] * 2
    assert fact["name"] == "example/build/check"
    assert {r.value["fact"]["role"] for r in _facts(restored)} == {"action", "workflow"}
    assert "decoy/action" not in restored.to_json()
    assert "inherit" not in restored.to_json()
    assert "example/build/check" in str(
        mcp_payload(call_tool(restored, {"action": "get", "id": build.id}))
    )


@pytest.mark.parametrize(
    "bad",
    [
        b"jobs: [",
        b"jobs: {}\n---\njobs: {}",
        b"jobs: &a {x: *a}",
        b"jobs: !!map {build: {steps: []}}",
        b"jobs: {<<: {}}",
        b"jobs: {x: {steps: [], steps: []}}",
        b"jobs: {x: {steps: [{uses: dynamic}]}}",
        b"jobs: {x: {uses: wrong/place@v1}}",
        b"jobs: {x: {steps: [{uses: a/b@v1, run: x}]}}",
        b"jobs: {x: {steps: [{uses: 'a/b@${{ secrets.KEY }}'}]}}",
        b"jobs: " + b"[" * 40 + b"]" * 40,
        b"jobs: {x: {steps: []}}\nname: " + b"x" * 33000,
        b"x" * 131073,
        b"\xff",
        b"jobs: {x: {steps: [" + b"{uses: a/b@v1}," * 129 + b"]}}",
        b"jobs: {x: {steps: []}}\nextra: [" + b"x," * 8193 + b"]",
    ],
)
def test_unsupported_workflow_is_not_an_empty_inventory(bad):
    assert actions.parse(bad) is None


def test_unavailable_peer_suppresses_deltas_without_losing_images(workflows, tmp_path):
    main = workflows / "main.yml"
    main.write_text(_workflow("v1"))
    (workflows / "peer.yml").write_text(_workflow("v1"))
    base = commit(tmp_path, "before")
    main.write_text(_workflow("v2"))
    (workflows / "peer.yml").write_text("jobs: {x: {steps: [")
    head = commit(tmp_path, "after")
    store = collect_repository_evidence(tmp_path, base_ref=base, head_ref=head)
    assert not _facts(store)
    assert not any(d.kind == actions.KIND for d in store.deltas)
    assert not _coverage(store)["absence_authoritative"]
    assert any(r.kind == "container.image" for r in store.records)


def test_unrelated_change_does_not_activate_pack(workflows, tmp_path, monkeypatch):
    (workflows / "main.yml").write_text(_workflow("v1"))
    base = commit(tmp_path, "before")
    (tmp_path / "file.py").write_text("x = 2")
    head = commit(tmp_path, "after")
    monkeypatch.setattr(actions, "parse", lambda raw: pytest.fail("unrelated YAML parsed"))
    store = collect_repository_evidence(tmp_path, base_ref=base, head_ref=head)
    assert not _facts(store) and not any(r.domain == actions.KIND for r in store.coverage)


def test_reorder_and_comment_do_not_activate_pack(workflows, tmp_path):
    path = workflows / "one.yml"
    path.write_text("jobs: {x: {steps: [{uses: a/b@v1}, {uses: a/c@v2}]}}")
    base = commit(tmp_path, "before")
    path.write_text("jobs: {x: {steps: [{uses: a/c@v2}, {uses: a/b@v1}]}} # uses: a/d@v3")
    head = commit(tmp_path, "after")
    store = collect_repository_evidence(tmp_path, base_ref=base, head_ref=head)
    assert not _facts(store) and not any(r.domain == actions.KIND for r in store.coverage)


def test_symlink_peer_cannot_establish_an_empty_inventory(workflows, tmp_path):
    path = workflows / "one.yml"
    path.write_text(_workflow("v1"))
    (workflows / "linked.yml").symlink_to("one.yml")
    base = commit(tmp_path, "before")
    path.write_text(_workflow("v2"))
    head = commit(tmp_path, "after")
    store = collect_repository_evidence(tmp_path, base_ref=base, head_ref=head)
    states = [r.state.value for r in store.coverage if r.domain == actions.KIND]
    assert states == ["unavailable", "unavailable"]
    assert not _facts(store) and _coverage(store)["state"] == "unknown"
    assert not _coverage(store)["absence_authoritative"]


def test_loss_at_admission_cancels_the_comparison(workflows, tmp_path, monkeypatch):
    path = workflows / "one.yml"
    path.write_text(_workflow("v1"))
    base = commit(tmp_path, "before")
    path.write_text(_workflow("v2"))
    head = commit(tmp_path, "after")
    admit = EvidenceStore.add_optional

    def omit_head(self, record):
        if record.kind == actions.KIND and record.commit_sha == head:
            return False
        return admit(self, record)

    monkeypatch.setattr(EvidenceStore, "add_optional", omit_head)
    store = collect_repository_evidence(tmp_path, base_ref=base, head_ref=head)
    assert _facts(store) and not any(d.kind == actions.KIND for d in store.deltas)
    assert _coverage(store)["state"] == "unknown"
    assert not _coverage(store)["absence_authoritative"]


def test_inventory_constraints():
    blob = _workflow("v1").encode()
    assert actions.collect_sources(["missing"], {}) is None
    assert actions.collect_sources(["x"] * 49, {"x": blob}) is None
    assert actions.collect_sources(["x"], {"x": b" " * (actions.MAX_TOTAL_BYTES + 1)}) is None
    many = b"jobs: {x: {steps: [" + b"{uses: a/b@v1}," * 128 + b"]}}"
    assert actions.collect_sources(["a", "b"], {"a": many, "b": many})
    assert actions.collect_sources(["a", "b", "c"], {"a": many, "b": many, "c": blob}) is None
    assert actions.parse(b"jobs: {x: {steps: [], Steps: []}}") is None


def test_only_changed_target_and_peer_are_visible_through_stdio(workflows, tmp_path):
    import json
    import subprocess

    from ocr_toolkit import mcp_config
    from ocr_toolkit.evidence.artifacts import repository_artifacts
    from ocr_toolkit.evidence.mcp import TOOL_NAME

    path = workflows / "one.yml"
    path.write_text(_workflow("v1"))
    (workflows / "peer.yml").write_text(_workflow("v1"))
    base = commit(tmp_path, "before")
    path.write_text(_workflow("v2"))
    head = commit(tmp_path, "after")
    store = collect_repository_evidence(tmp_path, base_ref=base, head_ref=head)
    assert len(_facts(store)) == 4
    peer = next(
        r for r in _facts(store) if r.source_path.endswith("peer.yml") and r.commit_sha == head
    )
    store.write(repository_artifacts(tmp_path).store)
    config = mcp_config.compose_mcp_servers([], replace=True)
    builtin = config.payload[mcp_config.BUILTIN_EVIDENCE_SERVER]
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": TOOL_NAME, "arguments": {"action": "get", "id": peer.id}},
    }
    result = subprocess.run(
        [str(builtin["command"]), *map(str, builtin["args"])],
        cwd=tmp_path,
        env={"PATH": "", "HOME": str(tmp_path)},
        input=json.dumps(request) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    payload = mcp_payload(json.loads(result.stdout)["result"])
    assert "example/build/check" in str(payload) and "v1" in str(payload)
