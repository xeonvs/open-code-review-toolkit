"""Private group observations and the authenticated GitLab enriched inventory."""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ocr_toolkit import gitlab_history as history
from ocr_toolkit import gitlab_history_impact, gitlab_history_replay
from ocr_toolkit import local_reuse_session as local
from ocr_toolkit.evidence.gitlink_projection import GitlinkProjection, manifest_item_id
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryObject
from ocr_toolkit.gitlab_history import Fallback, FullReason, _mac
from ocr_toolkit.local_reuse_dependencies import _groups, dependency_path
from ocr_toolkit.local_reuse_state import DependencyScope, canonical_json, unique_json
from ocr_toolkit.ocr_result import encode_ocr_result, max_result_bytes
from ocr_toolkit.providers.gitlab_ci import MAX_PAGE_BYTES
from ocr_toolkit.review_limits import MAX_FILES, MAX_GROUP_MEMBERS
from ocr_toolkit.review_range import ReviewRange

if TYPE_CHECKING:
    from ocr_toolkit.gitlab_history_context import Capture
    from ocr_toolkit.review_runner import EnrichmentReceipt, ReviewIdentity

DOMAIN = "groups-v2"
MAX_AGE = 7 * 86400
Group = dict[str, Any]
Inventory = dict[str, Any]


def _tag(path: str) -> str:
    return _mac("group-path-v2", path)


def _require(condition: bool) -> None:
    if not condition:
        raise Fallback(FullReason.INVALID_PROOF)


def _validate(body: dict[str, Any], now: int) -> None:
    """Check the closed producer schema separately from token and job authentication."""
    _require(
        body.keys() - {"published", "unchanged"}
        == {
            "version",
            "job",
            "scope",
            "partition",
            "discussion",
            "groups",
            "eligible",
            "parent",
            "created",
            "unlinked",
        }
        and body["version"] == 2
        and type(body["eligible"]) is bool
        and type(body["created"]) is int
        and isinstance(body["groups"], list)
        and isinstance(body["unlinked"], list)
    )
    if not body["eligible"]:
        raise Fallback(FullReason.CONTEXT_CHANGED)
    if not 0 <= now - body["created"] <= MAX_AGE:
        raise Fallback(FullReason.HISTORY_LIMIT)
    _require(0 < len(body["groups"]) <= MAX_FILES)
    seen: set[str] = set()
    for group in body["groups"]:
        _require(
            isinstance(group, dict)
            and group.keys() - {"fragments", "outside"}
            == {"members", "job", "origin", "reads", "diffs", "eligible", "inputs", "findings"}
            and ("fragments" not in group or gitlab_history_replay.valid_tags(group["fragments"]))
            and ("outside" not in group or group["outside"] is True)
        )
        members = group["members"]
        _require(0 < len(members) <= MAX_GROUP_MEMBERS and len(set(members)) == len(members))
        _require(seen.isdisjoint(members))
        seen.update(members)
        _require(len(seen) <= MAX_FILES and type(group["eligible"]) is bool)
        if body["parent"] is None:
            _require(group["job"] == body["job"]["job"])
        elif group["job"] == body["job"]["job"] and group["eligible"]:
            _require(_isolated(group))
    _require(set(body["unlinked"]) <= seen)
    _require(seen.isdisjoint(body.get("unchanged", ())))


def _isolated(group: Group) -> bool:
    """A partial origin must have an independently completed, clean singleton."""
    return len(group["members"]) == 1 and not (
        group["reads"]
        or group["diffs"]
        or group["findings"]
        or group.get("fragments")
        or group.get("outside")
    )


def _can_renew(body: Inventory, group: Group) -> bool:
    """An unmatched open thread also disqualifies a clean-looking parent."""
    if _isolated(group) and group["members"][0] in body.get("unchanged", ()):
        return True
    return set(group["members"]).isdisjoint(body["unlinked"]) and any(
        g["members"] == group["members"] and g["eligible"] and _isolated(g) for g in body["groups"]
    )


def _chain(
    scope: str,
    *,
    deadline: float | None = None,
    older: list[Inventory] | None = None,
    export: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Prove every edge, including the original full job, under one lookup deadline."""
    child = history._job()
    previous = first = None
    if deadline is None:
        deadline = time.monotonic() + history.LOOKUP_SECONDS
    reader = GitRepositoryReader(Path.cwd(), local_only=True, deadline=deadline, command_timeout=5)
    now = int(time.time())
    lookup = history.HistoryLookup(deadline, export=export)
    while True:
        body = lookup.parent(child, scope, DOMAIN)
        _validate(body, now)
        lookup.observe(body)
        same_head = previous is None and body["job"]["head"] == child["head"]
        if not same_head and not reader.is_sole_parent(body["job"]["head"], str(child["head"])):
            raise Fallback(FullReason.PARENT_UNAVAILABLE)
        if time.monotonic() >= deadline:
            raise TimeoutError
        if previous is not None:
            _require(_mac(DOMAIN, body) == previous["parent"])
            if body["partition"] != previous["partition"]:
                old_tags = {p for g in body["groups"] for p in g["members"]}
                new_tags = {p for g in previous["groups"] for p in g["members"]}
                old_tags.update(body.get("unchanged", ()))
                new_tags.update(previous.get("unchanged", ()))
                _require(old_tags < new_tags)
                old_paths = {e.path for e in reader.list_objects(body["job"]["head"])}
                new_paths = {e.path for e in reader.list_objects(previous["job"]["head"])}
                _require(
                    old_paths < new_paths
                    and {_tag(p) for p in new_paths - old_paths} == new_tags - old_tags
                )
            for group in previous["groups"]:
                if group["job"] != previous["job"]["job"]:
                    _require(
                        group["eligible"]
                        and group in body["groups"]
                        and set(group["members"]).isdisjoint(body["unlinked"])
                    )
                elif group["eligible"]:
                    _require(_can_renew(body, group))
            if older is not None:
                older.append(body)
        else:
            first = body
        if body["parent"] is None:
            assert first is not None
            return first
        previous = body
        child = body["job"]


def verify_producer(
    proof: dict[str, Any], *, deadline: float | None = None, export: dict[str, Any] | None = None
) -> bool:
    """Reacquire the chain during posting. A changed parent cannot authorize delivery."""
    body = proof["body"]
    parent = _chain(body["scope"], deadline=deadline, export=export)
    return proof["producer"] == body["parent"] == _mac(DOMAIN, parent)


def _partition(preview: dict[str, local.PreviewFile]) -> str:
    # Counts describe the current patch. Exact content and patch fingerprints
    # still bind every member and dependency that is actually carried.
    # Actual assignments are authenticated separately by the signed group members.
    inputs = ((path, row.as_input()) for path, row in preview.items())
    return _mac("group-partition-v3", [(p, r.status, r.selected, r.reason) for p, r in inputs])


@dataclass
class GroupHistory:
    """Keep immutable file identities private and export only keyed comparisons."""

    items: dict[str, tuple[str, str]] = field(repr=False)
    discussion: str | None
    eligible: bool
    live: dict[str, str] = field(repr=False)
    fresh: list[Group] = field(default_factory=list)
    retained: list[Group] = field(default_factory=list)
    observed: bool = False
    older: list[Inventory] = field(default_factory=list, init=False, repr=False)

    @classmethod
    def prepare(
        cls,
        refs: ReviewRange,
        projection: GitlinkProjection,
        admitted: Capture,
        identity: ReviewIdentity,
        enrichment: EnrichmentReceipt,
    ) -> GroupHistory:
        from ocr_toolkit.posting.history import snapshot

        fingerprints = dict(projection.fingerprints)
        items = {}
        for entry in projection.ordinary_diff:
            item = manifest_item_id(entry)
            items[entry.path] = (item, fingerprints[item])
        digest = None
        if admitted.threads is not None:
            try:
                digest = snapshot(admitted.threads, head=refs.head, base=refs.base)
            except history.UNAVAILABLE:
                pass
        live = {
            "policy": identity.policy_sha,
            "inputs": _mac(
                "post-inputs-v2",
                [
                    identity.context.evidence_value() if identity.context is not None else None,
                    identity.mr_author_id,
                    enrichment.policy_digest,
                    enrichment.history_checks,
                ],
            ),
        }
        return cls(items, digest, admitted.eligible and digest is not None, live)

    def parent(self, run: history.History) -> dict[str, Any]:
        if not self.eligible:
            raise Fallback(FullReason.CONTEXT_CHANGED)
        older: list[Inventory] = []
        prior = _chain(run.scope, older=older)
        # Compare with the last verified post. Earlier snapshots include
        # their own summaries and are authenticated through the parent MAC.
        if prior["discussion"] != self.discussion:
            raise Fallback(FullReason.CONTEXT_CHANGED)
        # Compare inventories, not just assignments. A restored file and a
        # genuinely new path can arrive together on the same push.
        tags = {
            p: _tag(p) for p, row in run.full.items() if row.selected or row.reason == "unchanged"
        }
        expected = set(tags.values())
        partition = _partition(run.full)
        for body in (prior, *older):
            observed = {p for g in body["groups"] for p in g["members"]}
            observed.update(body.get("unchanged", ()))
            if not observed <= expected:
                raise Fallback(FullReason.FILE_SET_CHANGED)
            if body["partition"] == partition:
                # Header-only paths can lack a group without leaving the signed inventory.
                continue
            if observed != expected:
                reduced = {
                    p: r for p, r in run.full.items() if p not in tags or tags[p] in observed
                }
                if any(row.status != "added" for p, row in run.full.items() if p not in reduced):
                    raise Fallback(FullReason.FILE_SET_CHANGED)
                partition = _partition(reduced)
            if body["partition"] != partition:
                raise Fallback(FullReason.FILE_SET_CHANGED)
            expected = observed
        self.older = older
        return prior

    @staticmethod
    def previous_members(
        prior: Inventory, preview: dict[str, local.PreviewFile], added: set[str], changed: set[str]
    ) -> set[str]:
        """Require previous assignments for every unchanged candidate."""
        original = {p for g in prior["groups"] for p in g["members"]}
        previous = {p: _tag(p) for p, row in preview.items() if row.selected and p not in changed}
        context = {_tag(p) for p, row in preview.items() if row.reason == "unchanged"}
        if original - context - {_tag(p) for p in changed - added} != set(previous.values()):
            raise Fallback(FullReason.FILE_SET_CHANGED)
        if not added:
            return set(previous)
        isolated = {p for g in prior["groups"] if _isolated(g) for p in g["members"]}
        return {p for p, tag in previous.items() if tag in isolated}

    def _inputs(self, group: Group, by_tag: dict[str, str]) -> str:
        # Recheck each in-range read and diff. Off-selection changes are
        # rejected on every edge before a candidate can reach dispatch.
        return _mac(
            "group-inputs-v2",
            [
                self.items[by_tag[tag]]
                for field_name in ("members", "reads", "diffs")
                for tag in group[field_name]
            ],
        )

    def consumer_groups(
        self, prior: Inventory, consumers: set[str], selected: set[str]
    ) -> set[str]:
        """Expand only explicit consumers, never infer a caller from co-membership."""
        by_tag = {_tag(p): p for p in selected}
        result: set[str] = set()
        for body in (prior, *self.older):
            for group in body["groups"]:
                members = {by_tag[tag] for tag in group["members"]}
                if members & consumers:
                    result.update(members)
        return result

    def previous_readers(
        self,
        prior: dict[str, Any],
        changed: set[str],
        selected: set[str],
        *,
        isolated: set[str] | None = None,
    ) -> set[str]:
        """Include ineligible groups when checking the observed impact of a push."""
        return gitlab_history_impact.readers(
            prior["groups"],
            changed,
            {_tag(p): p for p in selected},
            older=[g for body in self.older for g in body["groups"]],
            isolated=isolated,
        )

    def restored_tags(self) -> set[str]:
        """A carried completion cannot predate a signed gap in its assignments."""
        gaps = {tag for body in self.older for tag in body.get("unchanged", ())}
        return (
            gaps.intersection(tag for g in self.retained for tag in g["members"]) if gaps else set()
        )

    def renewed_candidates(
        self, prior: Inventory, candidates: set[str], changed: set[str]
    ) -> set[str]:
        """Check fresh origins and uninterrupted carries since a header-only gap."""
        if prior["parent"] is None:
            return set()
        restored = self.restored_tags()
        renewed = {
            g["members"][0]
            for g in prior["groups"]
            if g["eligible"]
            and _isolated(g)
            and (g["job"] == prior["job"]["job"] or g["members"][0] in restored)
        }
        renewed.difference_update(prior["unlinked"])
        # A changed consumer's own inputs cannot prove a common caller,
        # but their joint use can veto a sibling on this edge.
        by_tag = {_tag(p): p for p in self.items}
        related = gitlab_history_impact.readers(
            prior["groups"], changed, by_tag, require_reader=False
        )
        return {by_tag[tag] for tag in renewed} & (candidates - related)

    def isolated_candidates(self, prior: Inventory, candidates: set[str]) -> set[str]:
        """Require clean standalone completions across the signed chain.

        A lone read is an input to its reader. It does not by itself make
        the supplier depend on the reader. Co-reads, diff inspection and
        group-wide observations can relate several files, so retain their veto.
        """
        by_tag = {_tag(p): p for p in self.items}
        tags = {tag: p for tag, p in by_tag.items() if p in candidates}
        for body in (prior, *self.older):
            # Carried groups did not participate in this job's diagram.
            owner = min(
                (m for g in body["groups"] if g["job"] == body["job"]["job"] for m in g["members"]),
                key=by_tag.__getitem__,
                default=None,
            )
            standalone = {
                p for g in body["groups"] if g["eligible"] and _isolated(g) for p in g["members"]
            }
            standalone.difference_update(body["unlinked"])
            for group in body["groups"]:
                if (
                    len(group["members"]) != 1
                    or owner in group["members"]
                    or group["diffs"]
                    or len(group["reads"]) != 1
                    or group["findings"]
                    or group.get("outside")
                    or group.get("fragments")
                ):
                    standalone.difference_update(group["reads"], group["diffs"])
            tags = {tag: path for tag, path in tags.items() if tag in standalone}
        return set(tags.values())

    def impact_versions(
        self,
        prior: Inventory,
        reader: GitRepositoryReader,
        parent: dict[str, RepositoryObject],
        changed: set[str],
        active: set[str],
        *,
        observed: bool,
        isolated: bool = False,
    ) -> tuple[tuple[dict[str, RepositoryObject], ...], tuple[set[str], ...]]:
        """Restore all edits from one authenticated edge together, newest first."""
        chain = [prior, *self.older]
        # Isolation scans every non-candidate, including the diagram owner.
        # Only the common-caller proof needs a separate unchanged owner.
        producers = active if isolated else active - {min(active)}
        if (
            not changed
            or not changed <= producers
            or chain[-1]["parent"] is not None
            or (
                not isolated
                and any(
                    body["unlinked"]
                    or (not observed and any(g["reads"] or g["diffs"] for g in body["groups"]))
                    for body in chain
                )
            )
        ):
            raise Fallback(FullReason.NO_INDEPENDENT_FILES)
        versions = []
        removals = []
        for body in self.older:
            tree = {e.path: e for e in reader.list_objects(body["job"]["head"])}
            delta = local._changed_paths(tree, parent)
            if (
                not tree.keys() <= parent.keys()
                or not delta
                or not delta <= producers
                or any(
                    not local._regular(tree[p]) or tree[p].mode != parent[p].mode
                    for p in delta & tree.keys()
                )
            ):
                raise Fallback(FullReason.NO_INDEPENDENT_FILES)
            removals.append(parent.keys() - tree.keys())
            versions.append({p: tree[p] for p in delta & tree.keys()})
            parent = tree
        return tuple(versions), tuple(removals)

    def candidates(self, prior: dict[str, Any], allowed: set[str]) -> set[str]:
        """Close both the static and the observed dependency sets over entire groups."""
        by_tag = {_tag(p): p for p in self.items}
        tags = {_tag(p) for p in allowed} - set(prior["unlinked"])
        groups = [
            g for g in prior["groups"] if g["eligible"] and self._inputs(g, by_tag) == g["inputs"]
        ]
        while True:
            kept = [g for g in groups if tags.issuperset(g["members"] + g["reads"] + g["diffs"])]
            surviving = {tag for group in kept for tag in group["members"]}
            if surviving == tags:
                self.retained = kept
                return {by_tag[tag] for tag in tags}
            tags = surviving

    def search_veto(
        self,
        run: history.History,
        reader: GitRepositoryReader,
        old: dict[str, RepositoryObject],
        new: dict[str, RepositoryObject],
        changed: set[str],
    ) -> set[str]:
        """Check both versions on every edge before forwarding an origin."""
        pairs = {(a, b) for g in self.retained for a, b in g.get("fragments", ())}
        hits = gitlab_history_replay.possible_hits(run.scope, pairs, reader, old, new, changed)
        if not hits:
            return set()
        rejected = {
            m
            for g in self.retained
            if hits.intersection(map(tuple, g.get("fragments", ())))
            for m in g["members"]
        }
        return {p for p in self.items if _tag(p) in rejected}

    def observe(
        self,
        run: history.History,
        payload: dict[str, Any],
        done: dict[str, tuple[str, str]],
        scopes: dict[str, DependencyScope],
        *,
        diagram_reads: frozenset[str] = frozenset(),
    ) -> None:
        """Record even ineligible completions. Unknown observations never grant credit."""
        _require(all(self.items[path] == item for path, item in done.items()))
        expected = run.exclusions()
        excluded = payload["manifest"]["coverage"]["excluded"]
        _require(
            len(excluded) == len(expected)
            and all(
                row["item_id"] == self.items[row["path"]][0]
                and row["exclude_reason"] == expected[row["path"]]
                for row in excluded
            )
            and {row["path"] for row in excluded} == expected.keys()
        )
        paths = {dependency_path(p): p for p in self.items}
        by_tag = {_tag(p): p for p in self.items}
        job = history._job()
        run_id = payload["manifest"]["run_id"]
        observed = []
        diagram_owner = min(done) if run.diagram and done else None
        for members in _groups(payload.get("groups"), set(done)).values():
            scope = scopes.get(members[0])
            eligible = self.eligible and scope is not None
            fragments = set()
            reads: set[str] = set()
            diffs: set[str] = set()
            if diagram_owner in members:
                reads.update(_tag(p) for p in diagram_reads if p in done and p not in members)
            if scope is not None:
                _require(scope.members == members and all(scopes[p] == scope for p in members))
                # External tool calls already invalidate the group's native
                # scope. A configured gateway does not invalidate built-in reads.
                if run.skipped and (len(members) != 1 or scope.head_paths or scope.replays):
                    eligible = False
                for key in scope.head_paths:
                    # Every tree edit must be inside the same selected inventory
                    # on each signed edge. Other verified head reads cannot change.
                    if key in paths:
                        reads.add(_tag(paths[key]))
                    elif len(members) != 1:
                        eligible = False
                for replay in scope.replays:
                    if replay.tool == "code_search" and len(members) == 1 and eligible:
                        pair = gitlab_history_replay.search_tag(run.scope, replay)
                        if pair is not None:
                            fragments.add(pair)
                            continue
                    if replay.tool != "file_read_diff":
                        eligible = False
                        continue
                    args = unique_json(replay.arguments.encode())
                    if (
                        not isinstance(args, dict)
                        or args.keys() != {"path_array"}
                        or not isinstance(args["path_array"], list)
                        or not self.items.keys() >= set(args["path_array"])
                    ):
                        eligible = False
                        continue
                    diffs.update(_tag(path) for path in args["path_array"])
            group = dict(
                members=[_tag(p) for p in members],
                job=job["job"],
                origin=_mac("group-origin-v2", [job, run_id, members]),
                reads=sorted(reads),
                diffs=sorted(diffs),
                eligible=eligible,
                findings=0,
            )
            if fragments and eligible:
                group["fragments"] = [list(pair) for pair in sorted(fragments)]
            if eligible and scope and any(key not in paths for key in scope.head_paths):
                group["outside"] = True
            if run.skipped and eligible:
                group["eligible"] = bool(run.previous and _can_renew(run.previous, group))
            group["inputs"] = self._inputs(group, by_tag)
            observed.append(group)
        self.fresh = observed
        self.observed = True

    def seal(self, run: history.History, result: dict[str, Any], *, exit_code: int) -> None:
        """A missing trace may disable export, but must never erase the partial-job guard."""
        from ocr_toolkit.federation.history import completed_calls

        metadata = result["_ocr_toolkit"]
        excluded = {p for p, row in run.full.items() if not row.selected} | run.skipped
        if run.skipped:
            coverage = metadata["review_coverage"]
            _require(
                coverage["excluded"] == len(excluded)
                and coverage["exclusion_reasons"]["user_exclude"] >= len(run.skipped)
            )
        usable = (
            self.observed
            and not exit_code
            and not result.get("warnings")
            and metadata["publication"]["state"] == "passed"
            and (
                "federation" not in self.live or completed_calls(metadata["mcp"].get("federation"))
            )
        )
        if not usable and not run.skipped:
            print("GitLab history: no inventory, reason=unverified_completion", file=sys.stderr)
            return
        producer = None
        groups = list(self.fresh)
        if run.skipped:
            _require(
                {_tag(p) for p in run.skipped} == {p for g in self.retained for p in g["members"]}
            )
            producer = _mac(DOMAIN, run.previous)
            groups.extend(self.retained)
        by_member = {tag: g for g in self.fresh for tag in g["members"]}
        # A reference may identify a finding target outside the owner's group.
        for path in run.diagram_targets(metadata):
            if group := by_member.get(_tag(path)):
                group["eligible"] = False
        for comment in result.get("comments", []):
            owner = by_member.get(_tag(comment["path"]))
            if owner is None:
                usable = False
            else:
                owner["findings"] += 1
                if "federation" in self.live or run.skipped:
                    owner["eligible"] = False
        body = dict(
            version=2,
            job=history._job(),
            scope=run.scope,
            partition=_partition(run.full),
            parent=producer,
            groups=groups,
            discussion=self.discussion,
            eligible=self.eligible,
            unlinked=[],
            created=int(time.time()),
        )
        if unchanged := [_tag(p) for p, row in run.full.items() if row.reason == "unchanged"]:
            body["unchanged"] = unchanged
        proof = dict(
            body=body,
            skipped=history._paths(run.skipped),
            producer=producer,
            export=usable,
            live=self.live,
        )
        envelope = run.handoff(result, proof)
        if (
            len(canonical_json(envelope)) > MAX_PAGE_BYTES
            or len(encode_ocr_result({**result, history.KEY: envelope})) > max_result_bytes()
        ):
            if run.skipped:
                raise Fallback(FullReason.HISTORY_LIMIT)
            print("GitLab history: no inventory, reason=history_limit", file=sys.stderr)
            return
        result[history.KEY] = envelope


def publish(
    body: dict[str, Any],
    discussion: str,
    open_paths: set[str] | None,
    *,
    relays: dict[str, Any] | None = None,
) -> None:
    """Unlinked existing roots are never evidence of a reviewed finding."""
    linked = {
        tag
        for g in body["groups"]
        if g["findings"] and g["job"] != body["job"]["job"]
        for tag in g["members"]
    }
    members = {tag for g in body["groups"] for tag in g["members"]}
    if "unchanged" in body:
        blocked = {_tag(p) for p in open_paths or ()}
        body = {**body, "unchanged": sorted(set(body["unchanged"]) - blocked)}
    unlinked = sorted(({_tag(p) for p in open_paths or ()} & members) - linked)
    body = {
        **body,
        "discussion": discussion,
        "unlinked": unlinked,
        "eligible": body["eligible"] and open_paths is not None,
    }
    history.write_signed_inventory(DOMAIN, body, relays)
