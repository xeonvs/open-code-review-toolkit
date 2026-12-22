"""Static external action uses on immutable, direct GitHub workflow files."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

import yaml
from yaml.events import (
    DocumentEndEvent,
    DocumentStartEvent,
    Event,
    MappingEndEvent,
    MappingStartEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
    StreamEndEvent,
    StreamStartEvent,
)

from ocr_toolkit.common.redaction import redact_sensitive
from ocr_toolkit.evidence.model import (
    Confidence,
    CoverageRecord,
    CoverageState,
    EvidenceRecord,
    RefRole,
    TrustClass,
)
from ocr_toolkit.evidence.store.values import redact_value

MAX_BYTES = 131072
MAX_EVENTS = 8192
MAX_DEPTH = 24
MAX_SCALAR = 32768
MAX_USES = 128
MAX_WORKFLOWS = 48
MAX_TOTAL_BYTES = 524288
MAX_TOTAL_USES = 256
KIND = "ci.action"
DIRECT = re.compile(r"\.github/workflows/[^/]+\.ya?ml\Z")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,99}\Z")
_TARGET = re.compile(
    r"([a-zA-Z0-9-]{1,39})/([a-zA-Z0-9_.-]{1,100})((?:/[a-zA-Z0-9_.-]+)*)@([a-zA-Z0-9_][a-zA-Z0-9_./-]{0,127})\Z"
)
_WORKFLOW = re.compile(r"/\.github/workflows/[^/]+\.ya?ml\Z")


@dataclass(frozen=True, slots=True, order=True)
class Use:
    role: str
    job: str
    target: str
    ref: str


def _events(raw: bytes) -> Iterator[Event]:
    if len(raw) > MAX_BYTES:
        raise ValueError
    for index, event in enumerate(yaml.parse(raw.decode("utf-8"), Loader=yaml.BaseLoader)):
        if index >= MAX_EVENTS or getattr(event, "anchor", None) or getattr(event, "tag", None):
            raise ValueError
        yield event


def _node(first: Event, events: Iterator[Event], depth: int) -> object:
    if depth > MAX_DEPTH:
        raise ValueError
    if isinstance(first, ScalarEvent) and len(first.value) <= MAX_SCALAR:
        return first.value
    if isinstance(first, MappingStartEvent):
        mapping: dict[str, object] = {}
        keys: set[str] = set()
        while not isinstance(key := next(events), MappingEndEvent):
            if (
                not isinstance(key, ScalarEvent)
                or not key.value
                or key.value == "<<"
                or len(key.value) > 256
                or key.value.casefold() in keys
            ):
                raise ValueError
            keys.add(key.value.casefold())
            mapping[key.value] = _node(next(events), events, depth + 1)
        return mapping
    if isinstance(first, SequenceStartEvent):
        items = []
        while not isinstance(child := next(events), SequenceEndEvent):
            items.append(_node(child, events, depth + 1))
        return items
    raise ValueError


def _jobs(raw: bytes) -> dict[str, object]:
    events = _events(raw)
    if not isinstance(next(events), StreamStartEvent) or not isinstance(
        next(events), DocumentStartEvent
    ):
        raise ValueError
    root = _node(next(events), events, 0)
    if not isinstance(next(events), DocumentEndEvent) or not isinstance(
        next(events), StreamEndEvent
    ):
        raise ValueError
    if not isinstance(root, dict) or not isinstance(jobs := root.get("jobs"), dict) or not jobs:
        raise ValueError
    return jobs


def _use(role: str, job: str, value: object) -> Use | None:
    if not isinstance(value, str) or len(value) > 384:
        raise ValueError
    if value.startswith(("./", "$/", "docker://")):
        return None
    match = _TARGET.fullmatch(value)
    if not match or ".." in value or any(part in ("", ".") for part in value.split("/")):
        raise ValueError
    owner, repo, path, ref = match.groups()
    if (role == "workflow") != bool(_WORKFLOW.fullmatch(path)):
        raise ValueError
    target = owner.lower() + "/" + repo.lower() + path
    if any(redact_sensitive(text) != text for text in (job, target, ref)):
        raise ValueError
    return Use(role, job, target, ref)


def parse(raw: bytes) -> tuple[Use, ...] | None:
    """Retain no payload or parser error when the supported structure is ambiguous."""
    try:
        found = []
        for job, spec in _jobs(raw).items():
            if not _NAME.fullmatch(job) or not isinstance(spec, dict):
                raise ValueError
            if "uses" in spec:
                if "steps" in spec:
                    raise ValueError
                if use := _use("workflow", job, spec["uses"]):
                    found.append(use)
            else:
                steps = spec.get("steps")
                if not isinstance(steps, list):
                    raise ValueError
                for step in steps:
                    if not isinstance(step, dict) or ("uses" in step and "run" in step):
                        raise ValueError
                    if "uses" in step and (use := _use("action", job, step["uses"])):
                        found.append(use)
            if len(found) > MAX_USES:
                raise ValueError
        return tuple(sorted(found))
    except (ValueError, StopIteration, RecursionError, yaml.YAMLError):
        return None


def collect_sources(paths: list[str], blobs: dict[str, bytes]) -> dict[str, tuple[Use, ...]] | None:
    """Require a bounded complete inventory before comparing either revision."""
    if (
        len(paths) > MAX_WORKFLOWS
        or sum(len(blobs.get(path, b"")) for path in paths) > MAX_TOTAL_BYTES
    ):
        return None
    result = {}
    count = 0
    for path in paths:
        if path not in blobs or redact_sensitive(path) != path:
            return None
        uses = parse(blobs[path])
        if uses is None:
            return None
        count += len(uses)
        if count > MAX_TOTAL_USES:
            return None
        result[path] = uses
    return result


def group_uses(
    sources: dict[str, tuple[Use, ...]], targets: set[tuple[str, str]]
) -> dict[tuple[str, str, str, str], list[str]]:
    groups: dict[tuple[str, str, str, str], list[str]] = defaultdict(list)
    for path, uses in sources.items():
        for use in uses:
            if (use.role, use.target) in targets:
                groups[path, use.role, use.job, use.target].append(use.ref)
    return dict(groups)


def paired_records(
    inventories: dict[RefRole, dict[str, tuple[Use, ...]] | None],
    changed: set[str],
    base_sha: str,
    head_sha: str,
    base_coverage: list[CoverageRecord],
    head_coverage: list[CoverageRecord],
) -> list[EvidenceRecord]:
    """Select the union of affected targets before comparing unchanged peers."""
    if not inventories:
        return []
    records: list[EvidenceRecord] = []
    endpoints = (
        (RefRole.BASE, base_sha, base_coverage, TrustClass.TARGET_REPOSITORY),
        (RefRole.HEAD, head_sha, head_coverage, TrustClass.SOURCE_REPOSITORY),
    )
    complete = all(inventories.get(role) is not None for role, *_ in endpoints)
    targets: set[tuple[str, str]] = set()
    before = inventories.get(RefRole.BASE) or {}
    after = inventories.get(RefRole.HEAD) or {}
    for path in changed & (before.keys() | after.keys()):
        old = Counter(before.get(path, ()))
        new = Counter(after.get(path, ()))
        targets.update(
            (use.role, use.target) for use in old.keys() | new.keys() if old[use] != new[use]
        )
    if complete and not targets:
        return []
    for role, sha, _, trust in endpoints:
        if not complete:
            break
        for (path, kind, job, target), refs in group_uses(inventories[role] or {}, targets).items():
            identity = f"{path}:{kind}:{job}:{target}"
            value = {
                "identity": identity,
                "fact": {
                    "role": kind,
                    "job": job,
                    "name": target,
                    "pins": [
                        {"version": ref, "full_sha": bool(re.fullmatch(r"[a-fA-F0-9]{40}", ref))}
                        for ref in refs
                    ],
                },
            }
            if redact_value(value) != value:
                complete = False
                break
            records.append(
                EvidenceRecord(
                    kind=KIND,
                    component="github-actions",
                    source_path=path,
                    ref=role,
                    commit_sha=sha,
                    value=value,
                    provenance="typed parser:workflow uses",
                    confidence=Confidence.EXACT,
                    trust=trust,
                )
            )
    for role, sha, coverage, _ in endpoints:
        coverage.append(
            CoverageRecord(
                component="github-actions",
                domain=KIND,
                scope="changed-targets",
                state=CoverageState.COMPLETE if complete else CoverageState.UNAVAILABLE,
                reasons=("bounded-workflows" if complete else "workflow-inventory-unavailable",),
                ref=role,
                commit_sha=sha,
            )
        )
    return records if complete else []
