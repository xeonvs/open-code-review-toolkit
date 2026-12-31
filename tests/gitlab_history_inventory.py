"""Experimental signed group inventory for the loopback jobs only."""

from __future__ import annotations

import hmac
import os
from pathlib import Path
from time import monotonic

from ocr_toolkit import gitlab_history as history
from ocr_toolkit.evidence.gitlink_projection import manifest_item_id
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.gitlab_history import _mac
from ocr_toolkit.local_reuse_dependencies import dependency_path
from ocr_toolkit.local_reuse_replay import ReplayVerifier, _diff_blocks
from ocr_toolkit.local_reuse_session import _changed_paths
from ocr_toolkit.local_reuse_state import canonical_json, unique_json

_DOMAIN = "probe-chain-v2"


def _tag(path):
    return _mac("probe-path", path)


def _require(condition):
    if not condition:
        raise history.Fallback(history.FullReason.INVALID_PROOF)


def _ancestors(scope):
    """Walk every live edge to the last full job. Never resume mid-chain."""
    child = history._job()
    previous = None
    deadline = monotonic() + 30
    for _ in range(4):
        body = history.read_parent_inventory(child, scope, domain=_DOMAIN, deadline=deadline)
        _require(body["version"] == 2 and monotonic() < deadline)
        if previous is not None:
            _require(_mac(_DOMAIN, body) == previous["parent"])
            for group in previous["groups"]:
                if group["job"] != previous["job"]["job"]:
                    _require(group in body["groups"])
        yield body
        if body["parent"] is None:
            _require(all(group["job"] == body["job"]["job"] for group in body["groups"]))
            return
        previous = body
        child = body["job"]
    raise history.Fallback(history.FullReason.INVALID_PROOF)


def _unaffected(groups, changed):
    """Invalidate the entire group and all its observed consumers, including cycles."""
    affected = set(changed)
    while True:
        before = len(affected)
        for group in groups:
            if not affected.isdisjoint(group["members"] + group["reads"] + group["diffs"]):
                affected.update(group["members"])
        if len(affected) == before:
            return [group for group in groups if affected.isdisjoint(group["members"])]


class Inventory:
    """Compare only observed immutable inputs. No claim about implicit dependencies."""

    def __init__(self, refs, projection, context):
        self.refs = refs
        self.reader = GitRepositoryReader(Path.cwd(), local_only=True)
        self.scope = _mac(
            "probe-scope",
            [
                context,
                {k: v for k, v in os.environ.items() if k.startswith(("OCR_LLM_", "OCR_REVIEW_"))},
            ],
        )
        assert not projection.gitlink_diff and not projection.binary_paths
        fingerprints = dict(projection.fingerprints)
        self.paths = {_tag(e.path): e.path for e in projection.ordinary_diff}
        self.items = {
            _tag(e.path): (item, fingerprints[item])
            for e in projection.ordinary_diff
            if (item := manifest_item_id(e))
        }
        self.tree = {e.path: e for e in self.reader.list_objects(refs.head)}
        self.diff = _diff_blocks(self.reader.review_patch(refs.base, refs.head))
        self.parent = None
        self.kept = []
        self.reason = None
        self.open_finding = None

    def _inputs(self, group):
        return _mac(
            "probe-inputs",
            [
                [self.items[tag] for tag in group["members"]],
                [
                    (self.tree[p].mode, self.tree[p].object_sha)
                    for tag in group["reads"]
                    for p in (self.paths[tag],)
                ],
                [self.diff[self.paths[tag]] for tag in group["diffs"]],
            ],
        )

    def select(self, discussion):
        assert self.parent is None and not self.kept
        self.reason = None
        try:
            parent, *older = _ancestors(self.scope)
            _require(parent["discussion"] == discussion)
            child = self.refs.head
            for body in (parent, *older):
                head = body["job"]["head"]
                _require(self.reader.is_sole_parent(head, child))
                child = head
            tags = [tag for group in parent["groups"] for tag in group["members"]]
            _require(len(tags) == len(set(tags)))
            if set(tags) != self.items.keys():
                raise history.Fallback(history.FullReason.FILE_SET_CHANGED)
            old = {e.path: e for e in self.reader.list_objects(parent["job"]["head"])}
            changed = {_tag(p) for p in _changed_paths(old, self.tree)}
            _require(changed <= self.items.keys())
            if parent["unlinked"] is not None:
                # Current visibility cannot recover the missing original review.
                changed.add(parent["unlinked"])
            for group in parent["groups"]:
                if self._inputs(group) != group["inputs"]:
                    changed.update(group["members"])
            kept = _unaffected(parent["groups"], changed)
            if not kept or kept == parent["groups"]:
                return {}
            self.parent = _mac(_DOMAIN, parent)
            self.open_finding = parent["open_finding"]
            self.kept = kept
            return {self.paths[tag]: self.items[tag] for g in kept for tag in g["members"]}
        except history.Fallback as exc:
            self.reason = exc.reason
            return {}
        except (KeyError, TypeError, ValueError):
            self.reason = history.FullReason.INVALID_PROOF
            return {}

    def seal(self, scopes, result, discussion):
        return _mac(
            "probe-handoff",
            [
                history._job(),
                self.scope,
                self.parent,
                self.kept,
                self.open_finding,
                [scope.payload() for scope in scopes.values()],
                result,
                discussion,
            ],
        )

    def verify(self, receipt, scopes, result, discussion):
        _require(hmac.compare_digest(receipt, self.seal(scopes, result, discussion)))
        if self.parent is not None:
            (parent, *_) = _ancestors(self.scope)
            _require(_mac(_DOMAIN, parent) == self.parent)

    def record(self, scopes, result, discussion, root):
        job = history._job()
        groups = list(self.kept)
        by_digest = {dependency_path(p): tag for tag, p in self.paths.items()}
        verify = ReplayVerifier(self.reader, self.refs, None, lambda _: True)
        for members, scope in scopes.items():
            reads = [by_digest[key] for key in scope.head_paths]
            diffs = []
            for replay in scope.replays:
                assert replay.tool == "file_read_diff" and verify.verifies(replay)
                args = unique_json(replay.arguments.encode())
                assert args.keys() == {"path_array"}
                diffs.extend(_tag(p) for p in args["path_array"])
            findings = [c for c in result["comments"] if c["path"] in members]
            group = dict(
                members=[_tag(p) for p in members],
                reads=reads,
                diffs=diffs,
                job=job["job"],
                origin=_mac("probe-origin", [job, result["manifest"]["run_id"], members]),
                finding=_mac("probe-finding", [findings, root]) if findings else None,
            )
            group["inputs"] = self._inputs(group)
            groups.append(group)
            if findings:
                assert self.open_finding is None
                self.open_finding = dict(origin=group["origin"], finding=group["finding"])
        tags = [tag for group in groups for tag in group["members"]]
        assert sorted(tags) == sorted(self.items)
        body = dict(
            version=2,
            job=job,
            scope=self.scope,
            parent=self.parent,
            groups=groups,
            open_finding=self.open_finding,
            unlinked=(
                _tag(root["notes"][0]["position"]["new_path"])
                if self.open_finding is None
                else None
            ),
            discussion=discussion,
        )
        raw = canonical_json(dict(body=body, mac=_mac(_DOMAIN, body)))
        assert len(raw) < 64 * 1024
        assert all(p.encode() not in raw for p in self.paths.values())
        with history.ARTIFACT.open("xb") as stream:
            stream.write(raw)
        return history.ARTIFACT.read_bytes()
