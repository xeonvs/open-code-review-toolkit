"""Conservative vetoes for provisional GitLab groups. No graph grants completion."""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from time import monotonic
from typing import Any

from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryObject
from ocr_toolkit.local_reuse_session import MAX_IMPACT_TOKENS, _portable_names, impact_batches

Witness = tuple[set[str], str, set[str]]


def component_callers(
    components: Iterable[set[str]],
    mentions: Mapping[str, set[str]],
    seeds: set[str],
    active: set[str],
    inventory: set[str],
    owner: str,
) -> list[Witness]:
    """Bound each component by explicit path references before comparing content."""
    witnesses = []
    for component in components:
        inputs = component & seeds
        # Only the diagram has a designated owner. Elsewhere the graph
        # cannot distinguish consumers, so never select one by path order.
        consumers = {owner} if owner in component else (component & active) - seeds
        if not consumers:
            return []
        callers: dict[str, set[str]] = defaultdict(set)
        for path in component - inventory:
            targets = mentions.get(path, set())
            if inputs <= targets:
                for consumer in consumers & targets:
                    callers[consumer].add(path)
        if callers.keys() != consumers:
            return []
        witnesses.extend((inputs, target, paths) for target, paths in callers.items())
    # A disconnected first file need not witness an unrelated component.
    # Every affected component still has to supply its own callers above.
    return witnesses


def connected(
    blobs: Mapping[str, bytes],
    seeds: set[str],
    selected: set[str],
    deadline: float | None = None,
    *,
    witnesses: tuple[Witness, ...] = (),
    companions: frozenset[str] = frozenset(),
) -> set[str]:
    """Find opaque links and narrow the optional set of common callers in place."""
    if not seeds <= blobs.keys():
        raise ValueError("missing seed")
    index: dict[str, set[str]] = defaultdict(set)
    keys: dict[str, set[str]] = defaultdict(set)
    bindings: set[str] = set()
    remaining = MAX_IMPACT_TOKENS
    for name, raw in blobs.items():
        if deadline is not None and monotonic() >= deadline:
            raise TimeoutError
        if b"\0" in raw:
            raise ValueError("binary input")
        text = raw.decode("utf-8")
        if name in selected:
            bindings.update(_portable_names(text))
        for match in re.finditer(r"\w+", text):
            remaining -= 1
            if remaining < 0:
                raise ValueError("token budget")
            key = match.group().casefold()
            if 1 <= len(key) <= 128 and not key.isdecimal():
                index[key].add(name)
                keys[name].add(key)
    # A read is attributed to the whole OCR group. Also follow opaque
    # dependencies of its other members, without using them as witnesses.
    reached = seeds.union(companions)
    required: set[frozenset[str]] = set()
    confirmed: set[frozenset[str]] = set()
    for inputs, owner, bridges in witnesses:
        # Components partition the changed paths. The diagram component has
        # just its owner as a witness, so another component cannot cover it.
        component = frozenset(inputs)
        required.add(component)
        # A missing term cannot make a consumer or its neighbours reusable.
        # Traverse from every candidate even before a later revision reveals a gap.
        reached.add(owner)
        # Require the same outside file to share distinct terms with each
        # endpoint throughout the chain. A path inventory alone is insufficient.
        names = set(re.findall(r"\w+", " ".join([owner, *inputs]).casefold()))
        for seed in inputs:
            if deadline is not None and monotonic() >= deadline:
                raise TimeoutError
            origin = keys[seed] - keys[owner] - names
            destination = keys[owner] - keys[seed] - names
            bridges.intersection_update(
                {
                    path
                    for path in bridges
                    if path not in selected
                    and not keys[path].isdisjoint(origin)
                    and not keys[path].isdisjoint(destination)
                }
            )
            if not bridges:
                break
        if bridges:
            confirmed.add(component)
    # Caller sets only shrink across revisions. Alternating consumers can
    # never replace a single continuous link for the same component.
    if confirmed != required:
        raise ValueError("unconfirmed diagram dependency")
    # A selected caller can lead into an unchanged bridge, then back to
    # another selected caller. Traverse both kinds of link in one pass.
    # Shared syntax alone still cannot link two selected files.
    for key in list(index):
        if key not in bindings and index[key] <= selected:
            del index[key]
    queue = list(reached)
    while queue:
        if deadline is not None and monotonic() >= deadline:
            raise TimeoutError
        for key in keys[queue.pop()]:
            for path in index.pop(key, ()):
                if path not in reached:
                    reached.add(path)
                    queue.append(path)
    return reached - seeds


def affected_paths(
    reader: GitRepositoryReader,
    current: Mapping[str, RepositoryObject],
    previous: Mapping[str, RepositoryObject],
    changed: set[str],
    selected: set[str],
    *,
    witnesses: list[Witness] | None = None,
    companions: set[str] | None = None,
    ignored: str | None = None,
    versions: tuple[dict[str, RepositoryObject], ...] = (),
    removals: tuple[set[str], ...] = (),
    isolated: set[str] | None = None,
    prose: Mapping[str, bytes] | None = None,
    parent_impact: set[str] | None = None,
) -> set[str]:
    """Check all snapshots, optionally collecting the immediate edge separately.

    Renewed completions only need the current and parent snapshots. Reuse
    the same bounded reads and invalidate both results on incomplete evidence.
    """
    try:
        if (
            not changed
            or not previous.keys() <= current.keys()
            or not current.keys() - previous.keys() <= changed
            or not selected <= current.keys()
        ):
            raise ValueError("incomplete tree")
        blobs: dict[str, bytes] = {}
        added = current.keys() - previous.keys()
        seeds = (changed - added).union(*versions)
        shared = frozenset(companions or ())
        callers = tuple(
            (inputs, owner, bridges.copy()) for inputs, owner, bridges in witnesses or ()
        )
        if isolated is not None:
            if (
                (not isolated and parent_impact is None)
                or not isolated < selected
                or witnesses
                or companions
            ):
                raise ValueError("invalid isolated selection")
            if not isolated.isdisjoint(changed | seeds):
                raise ValueError("isolated path changed in signed history")
        elif (versions or witnesses is not None) and (
            not seeds <= selected or set().union(*(inputs for inputs, _, _ in callers)) != seeds
        ):
            raise ValueError("unverified producer")
        affected = seeds - changed if isolated is None else selected - isolated
        # Roll back each edge atomically. Check every producer
        # in every reconstructed tree, including versions later overwritten.
        for tree, paths, absent in (
            (current, set(current), set()),
            (previous, changed - added, added),
            *(
                (delta, set(delta), absent)
                for delta, absent in zip(
                    versions, removals or tuple(set() for _ in versions), strict=True
                )
            ),
        ):
            for path in absent:
                blobs.pop(path)
            for batch in impact_batches(reader, tree, paths):
                blobs.update(batch)
            if prose and tree is current:
                if not prose.keys() <= blobs.keys() - selected:
                    raise ValueError("invalid incidental source")
                blobs.update(prose)
            if ignored is not None and ignored not in selected | changed:
                blobs.pop(ignored, None)
            if isolated is not None:
                # Replay each complete tree. Earlier snapshots can predate an
                # addition, but every retained candidate must always be present.
                if not isolated <= blobs.keys():
                    raise ValueError("missing isolated candidate")
                active = selected & blobs.keys()
                if parent_impact is not None and (tree is current or tree is previous):
                    parent_impact.update(connected(blobs, changed, active, reader.deadline))
                if isolated:
                    affected.update(connected(blobs, active - isolated, active, reader.deadline))
                continue
            if tree is current and added:
                affected.update(connected(blobs, added, selected, reader.deadline))
            affected.update(
                connected(
                    blobs, seeds, selected, reader.deadline, witnesses=callers, companions=shared
                )
            )
        return affected
    except (KeyError, ValueError, TimeoutError):
        if parent_impact is not None:
            parent_impact.update(selected)
        return set(selected)


def readers(
    groups: list[dict[str, Any]],
    changed: set[str],
    by_tag: dict[str, str],
    *,
    older: list[dict[str, Any]] | None = None,
    isolated: set[str] | None = None,
    require_reader: bool = True,
) -> set[str]:
    """Older inputs may widen impact but cannot supply the required parent reader."""
    reached = set(changed)
    todo = list(changed)
    # Visit a group once. Pairwise edges between its inputs would be quadratic.
    reverse: dict[str, list[int]] = defaultdict(list)
    pending = {}
    has_reader = False
    for index, group in enumerate(groups + (older or [])):
        members = {by_tag[tag] for tag in group["members"]}
        inputs = {by_tag[tag] for key in ("reads", "diffs") for tag in group[key]}
        if index < len(groups) and inputs & changed and members - changed:
            has_reader = True
        paths = members | inputs
        # Leave every input in the reverse index so a changed supplier
        # still reaches its readers. Do not travel back from a reader to
        # a supplier proven standalone on every signed edge.
        pending[index] = members | (inputs - isolated) if isolated else paths
        for path in paths:
            reverse[path].append(index)
    if require_reader and not has_reader:
        # A changed group's own inputs cannot stand in for an independent reader.
        return set()
    while todo:
        for index in reverse[todo.pop()]:
            if index in pending:
                new = pending.pop(index) - reached
                reached.update(new)
                todo.extend(new)
    return reached - changed
