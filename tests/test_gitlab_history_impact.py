"""Controls for the limits of name-based invalidation outside the review range."""

import hashlib
import shlex
import subprocess
from time import monotonic

import pytest

from ocr_toolkit import gitlab_history_impact, local_reuse_session
from ocr_toolkit.evidence.repository import (
    MAX_BATCH_BLOB_BYTES,
    GitRepositoryReader,
    RepositoryEvidenceError,
    RepositoryReadBudget,
)
from ocr_toolkit.local_reuse_session import _MAX_SYNTAX_BYTES, connected_paths
from ocr_toolkit.local_reuse_state import (
    DependencyReason,
    DependencyRefusal,
    ReuseError,
)
from tests.test_local_reuse_session import _edit
from tests.test_ocr_compat import load_script

_DIRECT_DRIVER = 'cut -d, -f "$(cat "$2")" "$1"'
_READ_BOTH_DRIVER = """\
packet_data=$(cat "$1")
archive_data=$(cat "$2")
case "$4" in
    packet) chosen=$packet_data ;;
    archive) chosen=$archive_data ;;
    *) exit 2 ;;
esac
cut -d, -f "$(cat "$3")" <<EOF
$chosen
EOF
"""


def _trees(root, parent, head):
    reader = GitRepositoryReader(root, local_only=True, max_file_bytes=_MAX_SYNTAX_BYTES)
    old, new = ({entry.path: entry for entry in reader.list_objects(ref)} for ref in (parent, head))
    return reader, new, old


@pytest.mark.parametrize("before", ["shared old", "shared()", "old"])
def test_link_caption_preserves_bindings_and_prior_differences(tmp_path, before):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, head = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="left",
        baseline=before,
        changed="shared new",
        context_files={"right": "shared stable", "route": "[shared](left)\n"},
    )
    reader, new, old = _trees(root, parent, head)
    links = local_reuse_session.repository_links(
        reader, new, old, {"left"}, selected={"left", "right"}
    )
    assert "left" in links["route"]
    assert ("route" in links.prose) == (before == "shared old")


@pytest.mark.parametrize("case", ["inventory", "copy", "different", "old_ref", "new_ref", "mixed"])
def test_only_bound_unreferenced_selection_layer_can_be_removed(tmp_path, case):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    path = "policy/selection.custom"
    content = '{"include":["emitter","display"]}'
    if case == "mixed":
        content = '{"include":["emitter","display"],"rules":[{"rule":"inspect"}]}'
    files = {path: content, "display": "isolated"}
    if case == "copy":
        files["alternate"] = content
    root, parent, child = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="emitter",
        baseline=path if case == "old_ref" else "before",
        changed=path if case == "new_ref" else "after",
        context_files=files,
    )
    digest = hashlib.sha256(content.encode()).hexdigest()
    reader, new, old = _trees(root, parent, child)
    links = local_reuse_session.repository_links(
        reader,
        new,
        old,
        {"emitter"},
        selection_rule=(path, "0" * 64 if case == "different" else digest),
    )
    affected = local_reuse_session.linked_component(links, {"emitter"}, None)
    assert ("display" in affected) == (case != "inventory")


@pytest.mark.parametrize("removed", [False, True])
def test_outside_chain_and_cycle_survive_dirty_checkout(tmp_path, removed):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    linked, isolated = "ingress.route", "unbound"
    root, parent, head = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="emitter.newtype",
        baseline=linked if removed else isolated,
        changed=isolated if removed else linked,
        context_files={
            "ingress.route": "relay",
            "relay": "ingress.route display.view",
            "display.view": "output",
            "unrelated": "separate",
        },
    )
    (root / "relay").write_text("unrelated", encoding="utf-8")
    assert connected_paths(*_trees(root, parent, head), {"emitter.newtype"}) == {
        "emitter.newtype",
        "ingress.route",
        "relay",
        "display.view",
    }


@pytest.mark.parametrize(
    ("content", "error"), [("x" * 64_001, RepositoryReadBudget), ("a\0b", ReuseError)]
)
def test_unreadable_outside_input_cannot_return_a_partial_graph(tmp_path, content, error):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, head = execution._synthetic_repo(
        tmp_path, env, context_files={"outside": content}
    )
    with pytest.raises(error):
        connected_paths(*_trees(root, parent, head), {"example.py"})


@pytest.mark.parametrize("limit", [4, 5])
def test_impact_blob_byte_budget_spans_batches_within_each_revision(tmp_path, monkeypatch, limit):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, head = execution._synthetic_repo(
        tmp_path, env, baseline="cccc", changed="aa", context_files={"outside": "bbb"}
    )
    reader, new, old = _trees(root, parent, head)
    monkeypatch.setattr(local_reuse_session, "MAX_BATCH_BLOB_ENTRIES", 1)
    monkeypatch.setattr(local_reuse_session, "MAX_BATCH_BLOB_BYTES", limit)
    read_contents = reader._batch_contents
    bytes_read = []

    def observe(entries, sizes):
        result = read_contents(entries, sizes)
        bytes_read.append(sum(map(len, result.values())))
        return result

    monkeypatch.setattr(reader, "_batch_contents", observe)
    if limit == 4:
        with pytest.raises(RepositoryEvidenceError, match="batch blob content exceeds 2 bytes"):
            connected_paths(reader, new, old, {"example.py"})
        assert bytes_read == [2]
    else:
        assert connected_paths(reader, new, old, {"example.py"}) == {"example.py"}
        assert bytes_read == [2, 3, 4]


def test_strict_read_blobs_keeps_the_caller_budget_within_the_hard_limit(tmp_path):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, head = execution._synthetic_repo(tmp_path, env, changed="")
    reader, new, _ = _trees(root, parent, head)
    empty = (new["example.py"],)
    assert reader.read_blobs(empty, max_total_bytes=0) == {"example.py": b""}
    for limit in (True, -1, MAX_BATCH_BLOB_BYTES + 1):
        with pytest.raises(RepositoryEvidenceError, match="invalid batch blob byte budget"):
            reader.read_blobs(empty, max_total_bytes=limit)


def test_impact_edge_budget_spans_batches_and_revisions(tmp_path, monkeypatch):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, head = execution._synthetic_repo(
        tmp_path, env, baseline="z", changed="z.doc", context_files={"z.doc": "z.doc"}
    )
    reader, new, old = _trees(root, parent, head)
    monkeypatch.setattr(local_reuse_session, "MAX_BATCH_BLOB_ENTRIES", 1)
    assert connected_paths(reader, new, old, {"example.py"}) == {"example.py", "z.doc"}
    monkeypatch.setattr(local_reuse_session, "MAX_TREE_ENTRIES", 1)
    with pytest.raises(DependencyRefusal, match="impact edge limit") as exc:
        connected_paths(reader, new, old, {"example.py"})
    assert exc.value.reason == DependencyReason.BUDGET


@pytest.mark.parametrize("before_expiry", [1, 2])
def test_impact_graph_cannot_authorize_reuse_after_the_deadline(
    tmp_path, monkeypatch, before_expiry
):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, head = execution._synthetic_repo(tmp_path, env)
    reader, new, old = _trees(root, parent, head)
    reader.deadline = monotonic() + 60
    checks = iter([0] * before_expiry)
    monkeypatch.setattr(local_reuse_session, "monotonic", lambda: next(checks, reader.deadline))
    with pytest.raises(TimeoutError):
        connected_paths(reader, new, old, {"example.py"})


def _observe_shell(root, env, driver, *arguments):
    """Observe expanded commands in a fixed synthetic script, without syscall tracing."""

    assert driver in {_DIRECT_DRIVER, _READ_BOTH_DRIVER}
    result = subprocess.run(  # nosec B603
        ["/bin/sh", "-ex", "-c", driver, "dispatch", *arguments],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    trace = tuple(tuple(shlex.split(line.lstrip("+ "))) for line in result.stderr.splitlines())
    inputs = set()
    for words in trace:
        if words[:1] == ("cat",):
            assert len(words) == 2
            inputs.add(words[1])
        elif words[:1] == ("cut",):
            assert words[:4] == ("cut", "-d,", "-f", "1") and len(words) in {4, 5}
            inputs.update(words[4:])
    return result.stdout, inputs, trace


def test_catalog_use_is_not_observable_from_names_or_reads(tmp_path):
    """The same index can be documentation or routing, even with identical read sets."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, _, parent = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="reader",
        baseline="column = 2\n",
        changed="column = 1\n",
        context_files={"backup": "amount = 2\n", "index": "reader column backup amount\n"},
    )
    head = _edit(root, env, {"packet": "3,5\n"})
    reader, new, old = _trees(root, parent, head)
    assert reader.changed_paths(parent, head) == ("packet",)
    # Scan the current inventory. The added packet has no prior blob to examine.
    links = local_reuse_session.repository_links(reader, new, old, set())
    assert links["index"] == {"reader", "backup"}
    assert local_reuse_session.linked_component(links, {"packet"}, None) == {"packet"}

    values = {p: reader.read_blob(head, p).decode() for p in ("reader", "backup", "packet")}

    def output(index, use_index):
        first, symbol, second, other = index.split()
        positions = {}
        for path, key in ((first, symbol), (second, other)):
            name, _, number = values[path].split()
            assert name == key
            positions[path] = int(number)
        target = first if use_index else "backup"
        return values["packet"].strip().split(",")[positions[target] - 1]

    catalog = reader.read_blob(head, "index").decode()
    reversed_catalog = "backup amount reader column\n"
    # Intervene on the order in memory only. Production never runs a project to infer this.
    assert [output(index, True) for index in (catalog, reversed_catalog)] == ["3", "5"]
    assert [output(index, False) for index in (catalog, reversed_catalog)] == ["5", "5"]


def test_same_immutable_inputs_different_runtime_bindings(tmp_path):
    """Two invocations see the same Git objects and different effects of the same edit."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    # Only the test's fixed command executes. The repository provides data.
    source, consumer, other = "packet", "report", "archive"
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=source,
        baseline="0,0\n",
        changed="5,73\n",
        context_files={consumer: "2", other: "5,73\n", "dispatch": _DIRECT_DRIVER},
    )
    parent = _edit(root, env, {consumer: "1"})

    before = {
        path: _observe_shell(root, env, _DIRECT_DRIVER, path, consumer) for path in (source, other)
    }
    before_both = {
        path: _observe_shell(root, env, _READ_BOTH_DRIVER, source, other, consumer, path)
        for path in (source, other)
    }
    head = _edit(root, env, {source: "73,5\n"})
    after = {
        path: _observe_shell(root, env, _DIRECT_DRIVER, path, consumer) for path in (source, other)
    }
    after_both = {
        path: _observe_shell(root, env, _READ_BOTH_DRIVER, source, other, consumer, path)
        for path in (source, other)
    }

    for observations in (before, before_both):
        assert {path: run[0] for path, run in observations.items()} == {source: "5\n", other: "5\n"}
    for observations in (after, after_both):
        assert {path: run[0] for path, run in observations.items()} == {
            source: "73\n",
            other: "5\n",
        }

    for observations in (before, after):
        for path, (_, inputs, trace) in observations.items():
            assert inputs == {path, consumer}
            assert ("cat", consumer) in trace
            assert ("cut", "-d,", "-f", "1", path) in trace

    for observations, packet_data in ((before_both, "5,73"), (after_both, "73,5")):
        for _, inputs, trace in observations.values():
            assert inputs == {source, other, consumer}
            assert ("cat", source) in trace and ("cat", other) in trace
            assert (f"packet_data={packet_data}",) in trace
            assert ("archive_data=5,73",) in trace
            assert ("cut", "-d,", "-f", "1") in trace
    assert after_both[source][1] == after_both[other][1]
    assert after_both[source][0] != after_both[other][0]

    reader, new, old = _trees(root, parent, head)
    changed = {path for path in new if new[path] != old.get(path)}
    assert changed == {source}
    # Observing just the archive binding misses the packet behavior entirely.
    assert not changed & (before[other][1] | after[other][1])
    assert before[other][0] == after[other][0] and before[source][0] != after[source][0]
    # A switched binding may hide the changed input on either side of the push.
    # Consider both sets even when this particular pair prints the same value.
    for earlier, later in ((source, other), (other, source)):
        old_inputs, new_inputs = before[earlier][1], after[later][1]
        assert bool(changed & old_inputs) == (earlier == source)
        assert bool(changed & new_inputs) == (later == source)
        assert changed & (old_inputs | new_inputs) == {source}
    assert before[source][0] == after[other][0]
    assert before[other][0] != after[source][0]

    assert reader.changed_paths(base, head) == (source, consumer)
    assert reader.read_blob(head, "dispatch") == _DIRECT_DRIVER.encode()
    assert connected_paths(reader, new, old, {source}) == {source}


@pytest.mark.parametrize("suffix", ["cpp", "unknown"])
@pytest.mark.parametrize("baseline", ["int alpha() { return 1; }", ""])
def test_portable_edit_follows_callers_without_shared_syntax(tmp_path, suffix, baseline):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    a, b, c, d = (f"{name}.{suffix}" for name in "abcd")
    root, parent, child = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=a,
        baseline=baseline,
        changed="int alpha() { return (2 +\n 3); }",
        context_files={
            b: "int beta() { return 3; }",
            c: "int total() { return alpha(); }",
            d: "int display() { return total(); }",
        },
    )
    reader, new, old = _trees(root, parent, child)
    assert local_reuse_session._independent_paths(
        reader,
        parent,
        child,
        {a, b, c, d},
        {a},
        current_tree=new,
        previous_tree=old,
        portable_impact=lambda: gitlab_history_impact.affected_paths(
            reader, new, old, {a}, {a, b, c, d}
        ),
    ) == {b}


def test_portable_edit_reopens_both_sides_and_callers(tmp_path):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    context = {
        "b": "int independent() { return 3; }",
        "c": "int total() { return previous(); }",
        "d": "int display() { return total(); }",
        "e": "int first() { return 2; }",
        "f": "int second() { return 4; }",
        "g": "int listener() { return replacement(); }",
    }
    root, parent, child = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="a",
        baseline="int previous() { return first(); }",
        changed="int replacement() {\n if (active) { return second(); }\n return 0; }",
        context_files=context,
    )
    reader, new, old = _trees(root, parent, child)
    assert local_reuse_session._independent_paths(
        reader,
        parent,
        child,
        set(context) | {"a"},
        {"a"},
        current_tree=new,
        previous_tree=old,
        portable_impact=lambda: gitlab_history_impact.affected_paths(
            reader, new, old, {"a"}, set(context) | {"a"}
        ),
    ) == {"b"}


@pytest.mark.parametrize("name", ["стоимость", "unit_cost"])
def test_portable_spaced_binding_and_unchanged_bridge(tmp_path, name):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, child = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="entry.raw",
        baseline=f"let {name} (value) = floor(value)",
        changed=f"let {name} (value) = round(value)",
        context_files={
            "caller.raw": f"send({name})",
            "bridge": "floor -> raw_bound",
            "bound.raw": "raw_bound = lower()",
            "other.raw": "send_other(remaining)",
        },
    )
    reader, new, old = _trees(root, parent, child)
    selected = {"entry.raw", "caller.raw", "bound.raw", "other.raw"}
    changed = {"entry.raw"}
    assert local_reuse_session._independent_paths(
        reader,
        parent,
        child,
        selected,
        changed,
        current_tree=new,
        previous_tree=old,
        portable_impact=lambda: gitlab_history_impact.affected_paths(
            reader, new, old, changed, selected
        ),
    ) == {"other.raw"}


def test_portable_call_then_outside_route_then_selected_consumer(tmp_path):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, child = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="origin.raw",
        baseline="let measure() = before()",
        changed="let measure() = after()",
        context_files={
            "adapter.raw": "let emit() = encode(measure())",
            "routing": "emit -> ingest",
            "sink.raw": "let ingest() = publish()",
            "viewer.raw": "let render() = ingest()",
            "unrelated.raw": "let stay() = visible()",
        },
    )
    reader, new, old = _trees(root, parent, child)
    selected = {path for path in new if path.endswith(".raw")}
    changed = {"origin.raw"}
    assert local_reuse_session._independent_paths(
        reader,
        parent,
        child,
        selected,
        changed,
        current_tree=new,
        previous_tree=old,
        portable_impact=lambda: gitlab_history_impact.affected_paths(
            reader, new, old, changed, selected
        ),
    ) == {"unrelated.raw"}


def test_grouped_expression_does_not_bind_shared_syntax():
    blobs = {
        "producer": b"def pack():\n    return (left, right)",
        "consumer": b"let present (data) = pack()",
        "caller": b"render(present)",
        "independent": b"def view():\n    return items",
    }
    assert gitlab_history_impact.connected(blobs, {"producer"}, set(blobs)) == {
        "consumer",
        "caller",
    }


@pytest.mark.parametrize(
    "case", ["names", "one_symbol", "both_symbols", "changed_route", "new_binding"]
)
def test_addition_uses_stable_references_per_candidate(tmp_path, case):
    """Two symbols in prose document the accepted limit of textual selection."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    route = "receiver.opaque accepts"
    text = "receiver.opaque and calendar.other"
    if case in {"one_symbol", "both_symbols"}:
        text += " next_value"
    if case == "both_symbols":
        text += " accepts"
    root, base, parent = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="receiver.opaque",
        baseline="accepts(1)",
        changed="renamed(2)" if case == "new_binding" else "accepts(2)",
        context_files={
            "calendar.other": "next_value(1)",
            "notes": text,
            "route": "before" if case == "changed_route" else route,
        },
    )
    parent = _edit(root, env, {"calendar.other": "next_value(2)", "route": route})
    head = _edit(root, env, {"producer": "opaque payload"})
    reader, tree, previous = _trees(root, parent, head)
    links = local_reuse_session.repository_links(reader, tree, previous, {"producer"})
    candidates = {"receiver.opaque", "calendar.other"}
    held = local_reuse_session.addition_candidates(
        reader, base, tree, candidates, links, selected=candidates
    )
    if case == "both_symbols":
        assert held == candidates
    elif case in {"changed_route", "new_binding"}:
        assert not held
    else:
        assert held == {"receiver.opaque"}


@pytest.mark.parametrize("filename", ["reader.py", "reader.opaque"])
def test_assignment_edit_invalidates_readers_but_not_unrelated_groups(tmp_path, filename):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    source = "answer = consume(rows)[0]\ndef helper(): return answer\n"
    root, parent, head = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=filename,
        baseline=source,
        changed=source.replace("[0]", "[2]"),
        context_files={"client": "def read(): return answer", "metric": "def count(): return 42"},
    )
    reader, new, old = _trees(root, parent, head)
    selected = {filename, "client", "metric"}
    assert local_reuse_session._independent_paths(
        reader,
        parent,
        head,
        selected,
        {filename},
        current_tree=new,
        previous_tree=old,
        portable_impact=lambda: gitlab_history_impact.affected_paths(
            reader, new, old, {filename}, selected
        ),
    ) == {"metric"}


@pytest.mark.parametrize(
    "case",
    [
        "sentence",
        "plain",
        "caller",
        "bindings",
        "route",
        "opaque",
        "duplicate",
        "budget",
        "selected",
        "old_term",
        "prior_ref",
    ],
)
def test_incidental_names_do_not_join_independent_components(tmp_path, case, monkeypatch):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    left, right = ("alpha", "beta") if case == "plain" else ("alpha.one", "beta.two")
    text = f"Ранее использовали {left} через read_value затем выбрали {right}."
    if case == "bindings":
        text = f"Compare {left} with read_value and {right} with emit_value."
    if case == "route":
        text = f"{left} -> {right}"
    if case == "opaque":
        text = f"Compare {left} with read_value and {right} with remote_key."
    files = {"guide": text, right: "emit_value(remote_key)", "channel": f"{right} emit_value"}
    if case == "duplicate":
        files[f"other/{right}"] = "unused"
    root, parent, child = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=left,
        baseline="read_value(guide)" if case == "caller" else "read_value(1)",
        changed="read_value(2)",
        context_files=files,
    )
    reader, new, old = _trees(root, parent, child)
    selected = {left, right}
    if case == "selected":
        selected.add("guide")
    if case == "budget":
        monkeypatch.setattr(local_reuse_session, "MAX_IMPACT_TOKENS", 1)
    versions = ()
    if case in {"old_term", "prior_ref"}:
        earlier = _edit(root, env, {right: "read_value(0)" if case == "old_term" else "use(guide)"})
        versions = (
            {entry.path: entry for entry in reader.list_objects(earlier) if entry.path == right},
        )
    links = local_reuse_session.repository_links(
        reader, new, old, {left}, selected=selected, versions=versions
    )
    paths = local_reuse_session.linked_component(links, {left}, None)
    affected = gitlab_history_impact.affected_paths(
        reader, new, old, {left}, selected, prose=links.prose
    )
    if case in {"sentence", "plain"}:
        assert right not in paths
        assert right not in affected
    elif case == "opaque":
        assert right in affected
    else:
        assert right in paths


def test_recent_impact_still_follows_real_consumers_without_reparsing(tmp_path, monkeypatch):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, parent, head = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="edit",
        baseline="change(1)",
        changed="change(2)",
        context_files={"reader": "use(rate())", "supplier": "rate(1)", "other": "alone(1)"},
    )
    reader, new, old = _trees(root, parent, head)
    from unittest.mock import Mock

    sources = Mock(wraps=local_reuse_session._dependency_sources)
    monkeypatch.setattr(local_reuse_session, "_dependency_sources", sources)
    for recent, expected in [(set(), {"supplier", "other"}), ({"reader"}, {"other"})]:
        retained = local_reuse_session._independent_paths(
            reader,
            parent,
            head,
            {"edit", "reader", "supplier", "other"},
            {"edit"},
            current_tree=new,
            previous_tree=old,
            candidates={"supplier", "other"},
            portable_impact=lambda: {"reader"},
            renewed_impact=({"supplier"}, recent),
        )
        assert retained == expected
        assert sources.call_count == 2
        sources.reset_mock()


@pytest.mark.parametrize("case", ["subset", "shared", "path_only", "alias", "qualified"])
def test_addition_requires_independent_evidence_before_filtering_candidates(tmp_path, case):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    first, second = "left.entry", "right.unit"
    left = "entry" if case == "path_only" else "consume"
    right = "consume" if case == "shared" else "supply"
    if case == "alias":
        first, left = "left-side.entry", "left_side"
    text = f"Read {first} and {second}"
    if case == "alias":
        text += " left_side supply"
    if case != "path_only":
        text += " consume"
    if case in {"path_only", "qualified"}:
        text += " supply"
    root, base, parent = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=first,
        baseline=f"{left}(1)",
        changed=f"{left}(2)",
        context_files={second: f"{right}(1)", "notes": text},
    )
    parent = _edit(root, env, {second: f"{right}(2)"})
    head = _edit(root, env, {"new": "payload"})
    reader, tree, previous = _trees(root, parent, head)
    links = local_reuse_session.repository_links(reader, tree, previous, {"new"})
    candidates = {first} if case in {"subset", "qualified"} else {first, second}
    held = local_reuse_session.addition_candidates(
        reader, base, tree, candidates, links, selected={first, second, "new"}
    )
    assert held == ({first} if case == "qualified" else set())
