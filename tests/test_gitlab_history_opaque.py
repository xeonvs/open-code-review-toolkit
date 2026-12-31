"""Conservative bounds on indirect GitLab dependency signals."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ocr_toolkit.gitlab_history_impact import affected_paths, component_callers, connected
from ocr_toolkit.local_reuse_session import linked_components


def test_independent_first_file_need_not_be_a_consumer():
    active = {"first", "supplier", "consumer"}
    mentions = {"route": {"supplier", "consumer"}}
    seeds = {"supplier"}
    assert component_callers(
        linked_components(mentions, seeds, None), mentions, seeds, active, active, "first"
    ) == [(seeds, "consumer", {"route"})]


@pytest.mark.parametrize(
    "case",
    [
        "separate",
        "shared",
        "missing",
        "old_gap",
        "swap",
        "link",
        "gap_link",
        "companion_link",
        "alternating",
        "owner_gap",
        "incomplete",
    ],
)
def test_price_gap_reopens_consumers_but_requires_one_stable_route_per_component(case):
    mentions = {
        "caller": {"supply", "owner"},
        "billing": {"rate", "invoice"},
        "quotes": {"rate", "estimate"},
    }
    active = {"owner", "supply", "rate", "invoice", "estimate", "stock", "panel"}
    changed = {"supply", "rate"}
    if case == "shared":
        mentions["billing"].update(mentions.pop("quotes"))
    if case == "missing":
        del mentions["quotes"]
        mentions["estimate"] = {"rate"}
    if case == "swap":
        mentions["quotes"].update({"invoice"})
        mentions["billing"].update({"estimate"})
    witnesses = component_callers(
        linked_components(mentions, changed, None), mentions, changed, active, active, "owner"
    )
    if case == "missing":
        assert not witnesses
        return
    assert {target for _, target, _ in witnesses} == {"owner", "invoice", "estimate"}
    blobs = {
        "supply": b"units",
        "owner": b"render",
        "caller": b"units render",
        "rate": b"charge preview",
        "invoice": b"total",
        "estimate": b"quote",
        "billing": b"charge total",
        "quotes": b"preview quote",
        "stock": b"unused",
        "panel": b"isolated",
    }
    if case == "shared":
        blobs["billing"] += b" preview quote"
        del blobs["quotes"]
    if case == "swap":
        blobs["billing"] = b"charge total quote"
        blobs["quotes"] = b"oldterm total quote"
    previous = {
        "supply": b"units",
        "rate": {"old_gap": b"charge", "swap": b"oldterm", "link": b"charge preview legacy"}.get(
            case, b"charge preview"
        ),
    }
    if case == "link":
        blobs["past"] = b"legacy unused"
    if case == "gap_link":
        # Neither revision connects the producer to this consumer by terms.
        # The unconfirmed consumer itself exposes a link to another chain.
        blobs["rate"] = previous["rate"] = b"charge"
        blobs["past"] = b"quote unused"
    if case == "alternating":
        blobs["rate"] = b"charge"
        previous["rate"] = b"preview"
    if case == "companion_link":
        blobs["outside"] = b"isolated unused"
    if case == "owner_gap":
        previous["supply"] = b"unrelated"
    if case == "incomplete":
        previous.pop("rate")
    tree = {k: SimpleNamespace(mode="100644", object_type="blob") for k in blobs}
    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = [blobs, previous]
    result = affected_paths(
        reader,
        tree,
        tree,
        changed,
        active,
        witnesses=witnesses,
        companions={"invoice", "panel"} if case == "companion_link" else None,
    )
    if case in {"swap", "alternating", "owner_gap", "incomplete"}:
        assert result == active
    elif case == "companion_link":
        assert result & active == active - changed
    else:
        assert result & active == {"owner", "invoice", "estimate"} | (
            {"stock"} if case in {"link", "gap_link"} else set()
        )


@pytest.mark.parametrize(
    "case", ["stable", "missing", "ambiguous", "joined", "old_link", "old_gap", "short_read"]
)
def test_each_changed_component_requires_its_own_stable_caller(case):
    mentions = {
        "route": {"a", "owner"},
        "dispatch": {"b", "invoice"},
        "other": {"stock", "warehouse"},
    }
    active = {"a", "owner", "b", "invoice", "stock", "warehouse"}
    changed = {"a", "b"}
    if case == "missing":
        del mentions["dispatch"]
    if case == "ambiguous":
        mentions["dispatch"].add("stock")
    if case == "joined":
        mentions["dispatch"].add("a")
    witnesses = component_callers(
        linked_components(mentions, changed, None), mentions, changed, active, active, "owner"
    )
    if case in {"missing", "ambiguous", "joined"}:
        assert not witnesses
        return
    assert len(witnesses) == 2
    blobs = {
        "a": b"units",
        "owner": b"render",
        "b": b"price",
        "invoice": b"total",
        "stock": b"count",
        "warehouse": b"available",
        "route": b"units render",
        "dispatch": b"price total",
        "other": b"count available",
        "past": b"legacy count",
    }
    tree = {k: SimpleNamespace(path=k, mode="100644", object_type="blob") for k in blobs}
    earlier = {"a": b"units 1", "b": b"price 1"}
    if case == "old_link":
        earlier["b"] = b"price legacy"
    if case == "old_gap":
        earlier["b"] = b"unknown"
    if case == "short_read":
        del earlier["b"]
    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = [blobs, {"a": b"units 2", "b": b"price 2"}, earlier]
    result = affected_paths(
        reader,
        tree,
        tree,
        changed,
        active,
        witnesses=witnesses,
        versions=({p: tree[p] for p in changed},),
    )
    assert [[v.path for v in call.args[0]] for call in reader.read_blobs.call_args_list[1:]] == [
        ["a", "b"],
        ["a", "b"],
    ]
    if case == "stable":
        assert result & active == {"owner", "invoice"}
    elif case == "old_link":
        assert result & active == active - changed
    else:
        assert result == active


def test_transitive_opaque_ids_with_no_path_or_language_overlap():
    data = {"p": b"15AE", "q": b"34DB", "r": b"9CF", "s": b"15ae = 44FF", "t": b"44ff/34db"}
    selected = {"p", "q", "r"}
    assert connected(data, {"p"}, selected) & selected == {"q"}
    data["s"] = b"15AE = ignored"
    assert not connected(data, {"p"}, selected) & selected


def test_prior_only_reference():
    tree = {k: SimpleNamespace(mode="100644", object_type="blob") for k in ("a", "b", "c", "d")}
    parent = dict(tree, a=SimpleNamespace(mode="100644", object_type="blob"))
    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = [
        {"a": b"newID", "b": b"otherID", "c": b"thirdID", "d": b"oldID otherID"},
        {"a": b"oldID"},
    ]
    assert affected_paths(reader, tree, parent, {"a"}, {"a", "b", "c"}) & {"b", "c"} == {"b"}


@pytest.mark.parametrize("case", ["same", "paths", "split", "old_only", "new_only", "absent"])
def test_quiet_diagram_needs_one_common_caller_on_both_revisions(case):
    blobs = {
        "a": b"a newkey",
        "b": b"b resultkey",
        "c": b"unrelated",
        "route": b"a b resultkey oldkey newkey",
        "other": b"a b",
    }
    if case == "paths":
        blobs["route"] = b"a b"
    if case in {"split", "old_only"}:
        blobs["route"] = b"a b resultkey oldkey"
    if case == "split":
        blobs["other"] = b"a b resultkey newkey"
    if case == "new_only":
        blobs["route"] = b"a b resultkey newkey"
    tree = {k: SimpleNamespace(mode="100644", object_type="blob") for k in blobs}
    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = [blobs, {"a": b"a oldkey"}]
    bridges = set() if case == "absent" else {"route", "other"}
    selected = {"a", "b", "c"}
    result = affected_paths(reader, tree, tree, {"a"}, selected, witnesses=[({"a"}, "b", bridges)])
    assert result & selected == ({"b"} if case == "same" else selected)


@pytest.mark.parametrize("case", ["stable", "split", "old_link", "lost", "excluded"])
def test_rotating_producers_require_the_same_caller_throughout(case):
    current = {
        "first": b"units 2",
        "second": b"count 3",
        "third": b"value 4",
        "owner": b"render",
        "panel": b"panel_key",
        "relay": b"deprecated panel_key",
        "route": b"render units count value",
        "alternate": b"render count value",
    }
    if case == "split":
        current["route"] = b"render units"
    tree = {k: SimpleNamespace(path=k, mode="100644", object_type="blob") for k in current}
    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = [
        current,
        {"third": b"value 3"},
        {"second": b"count 2"},
        {"first": {"old_link": b"units deprecated", "lost": b"other"}.get(case, b"units 1")},
    ]
    selected = {"first", "second", "third", "owner", "panel"}
    if case == "excluded":
        selected.remove("first")
    affected = affected_paths(
        reader,
        tree,
        tree,
        {"third"},
        selected,
        witnesses=[({"first", "second", "third"}, "owner", {"route", "alternate"})],
        versions=({"second": tree["second"]}, {"first": tree["first"]}),
    )
    if case == "stable":
        assert affected & selected == {"first", "second", "owner"}
        assert [
            [e.path for e in call.args[0]] for call in reader.read_blobs.call_args_list[1:]
        ] == [["third"], ["second"], ["first"]]
    else:
        assert "panel" in affected


@pytest.mark.parametrize("failure", ["expired", "missing", "symlink", "new", "incomplete"])
def test_unavailable_graph_keeps_all(failure):
    tree = {k: SimpleNamespace(mode="100644", object_type="blob") for k in ("a", "b", "c")}
    parent = tree.copy()
    reader = Mock(deadline=0 if failure == "expired" else None)
    reader.read_blobs.return_value = {"a": b"x", "b": b"y", "c": b"z"}
    if failure == "missing":
        reader.read_blobs.return_value.pop("c")
    elif failure == "symlink":
        tree["c"].mode = "120000"
    elif failure == "new":
        parent.pop("c")
    elif failure == "incomplete":
        reader.read_blobs.side_effect = TimeoutError
    assert affected_paths(reader, tree, parent, {"a"}, {"a", "b"}) == {"a", "b"}


@pytest.mark.parametrize("bad", [b"\x00", b"\xff", b"x " * 120001])
def test_bad_input_keeps_all(bad):
    tree = {k: SimpleNamespace(mode="100644", object_type="blob") for k in ("a", "b", "c", "d")}
    reader = Mock(deadline=None)
    reader.read_blobs.return_value = {"a": b"aa", "b": b"bb", "c": bad, "d": b"aa bb"}
    assert affected_paths(reader, tree, tree, {"a"}, {"a", "b", "c"}) & {"b", "c"} == {"b", "c"}


def test_misleading_reference_is_not_a_proof_of_independence():
    # A dormant caller mentions only a decoy. The active binding is outside the tree.
    data = {"a": b"k12", "b": b"h86", "c": b"t53", "d": b"k12 t53"}
    assert connected(data, {"a"}, {"a", "b", "c"}) & {"b", "c"} == {"c"}


def test_reader_closure_with_cycles_and_whole_groups():
    from ocr_toolkit.gitlab_history_impact import readers

    groups = [
        dict(members=["y", "v"], reads=["x"], diffs=[]),
        dict(members=["z"], reads=[], diffs=["v"]),
        dict(members=["x"], reads=["z"], diffs=[]),
    ]
    assert readers(groups, {"1"}, dict(x="1", y="2", v="3", z="4")) == {"2", "3", "4"}


def test_changed_input_keeps_sibling_reads_and_their_readers_fresh():
    from ocr_toolkit.gitlab_history_impact import readers

    groups = [
        dict(members=["owner"], reads=["changed", "other"], diffs=["patch"], eligible=False),
        dict(members=["consumer"], reads=["other"], diffs=[]),
        dict(members=["unrelated"], reads=[], diffs=[]),
    ]
    paths = {name: name for name in ("owner", "changed", "other", "patch", "consumer", "unrelated")}
    assert readers(groups, {"changed"}, paths) == {"owner", "other", "patch", "consumer"}
    assert not readers(groups, {"consumer"}, paths)


def test_agreement_does_not_rule_out_an_unseen_runtime_binding():
    from ocr_toolkit.gitlab_history_impact import readers

    groups = [dict(members=["b"], reads=["a"], diffs=[])]
    known = readers(groups, {"a"}, dict(a="a", b="b"))
    data = {"a": b"k12", "b": b"h86", "c": b"t53", "d": b"k12 h86", "e": b"v93"}
    found = connected(data, {"a"}, {"a", "b", "c", "e"})
    assert known <= found
    assert "e" not in found


@pytest.mark.parametrize("old_link", [False, True])
def test_isolation_replays_old_links_and_keeps_unobserved_inputs_fresh(old_link):
    tree = {
        k: SimpleNamespace(mode="100644", object_type="blob")
        for k in ("consumer", "producer", "metric")
    }
    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = [
        {"producer": b"units()", "consumer": b"report()", "metric": b"total()"},
        {"consumer": b"prior()"},
        {"producer": b"total()" if old_link else b"previous()"},
    ]
    affected = affected_paths(
        reader,
        tree,
        tree,
        {"consumer"},
        set(tree),
        versions=({"producer": tree["producer"]},),
        isolated={"metric"},
    )
    assert affected == (set(tree) if old_link else {"consumer", "producer"})


@pytest.mark.parametrize("case", ["changed", "parent", "older", "unavailable", "only_fresh"])
def test_origin_scoped_impact_shares_snapshot_reads(case):
    tree = {
        k: SimpleNamespace(mode="100644", object_type="blob")
        for k in ("edited", "fresh", "carried")
    }
    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = [
        {
            "edited": b"signal()" if case == "changed" else b"latest()",
            "fresh": b"signal()",
            "carried": b"stable()",
        },
        {"edited": b"signal()" if case == "parent" else b"previous()"},
        {} if case == "unavailable" else {"edited": b"signal() stable()"},
    ]
    recent = set()
    affected = affected_paths(
        reader,
        tree,
        dict(tree),
        {"edited"},
        set(tree),
        versions=({"edited": tree["edited"]},),
        isolated=set() if case == "only_fresh" else {"carried"},
        parent_impact=recent,
    )
    assert ("fresh" in recent) == (case in {"changed", "parent", "unavailable"})
    assert "carried" in affected
    assert reader.read_blobs.call_count == 3


@pytest.mark.parametrize("incomplete", [False, True])
def test_impact_follows_last_batch_under_one_revision_budget(incomplete):
    from ocr_toolkit.evidence.repository import MAX_BATCH_BLOB_BYTES, MAX_BATCH_BLOB_ENTRIES

    data = {"a": b"supplier", "b": b"consumer", "c": b"independent"}
    data.update({f"pad{i}": b" " * 410 for i in range(MAX_BATCH_BLOB_ENTRIES - len(data))})
    data["z"] = b"supplier consumer"
    tree = {k: SimpleNamespace(path=k, mode="100644", object_type="blob") for k in data}
    budgets = []

    def read(entries, *, max_total_bytes):
        budgets.append(max_total_bytes)
        return {e.path: data[e.path] for e in entries if not incomplete or e.path != "z"}

    reader = Mock(deadline=None)
    reader.read_blobs.side_effect = read
    selected = {"a", "b", "c"}
    affected = affected_paths(reader, tree, tree.copy(), {"a"}, selected)
    assert affected & {"b", "c"} == ({"b", "c"} if incomplete else {"b"})
    spent = sum(len(raw) for name, raw in data.items() if name != "z")
    assert budgets[:2] == [MAX_BATCH_BLOB_BYTES, MAX_BATCH_BLOB_BYTES - spent]
    if not incomplete:
        assert budgets[2:] == [MAX_BATCH_BLOB_BYTES]
