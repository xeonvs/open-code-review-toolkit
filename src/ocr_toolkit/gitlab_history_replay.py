"""Veto carry-over when an edited blob may change a verified literal search."""

import re
from collections.abc import Mapping
from pathlib import PurePosixPath
from time import monotonic

from ocr_toolkit import gitlab_history as history
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryObject
from ocr_toolkit.local_reuse_state import ToolReplay, validated_replay_arguments
from ocr_toolkit.review_limits import MAX_GROUP_REPLAYS

_WIDTH = 8
_MAX_BYTES = 128_000
Pair = tuple[str, str]


def _tag(scope: str, fragment: str) -> str:
    return history._mac("enriched-search-v1", [scope, fragment.lower()])


def valid_tags(tags: object) -> bool:
    return (
        isinstance(tags, list)
        and 0 < len(tags) <= MAX_GROUP_REPLAYS
        and all(
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(t, str) and re.fullmatch("[a-f0-9]{64}", t) for t in pair)
            for pair in tags
        )
        and tags == sorted(tags)
        and len(set(map(tuple, tags))) == len(tags)
    )


def search_tag(scope: str, replay: ToolReplay) -> Pair | None:
    """Only complete default literal searches verified against the origin Git tree."""
    if replay.tool != "code_search" or replay.capped_search:
        return None
    args = validated_replay_arguments(replay.tool, replay.arguments.encode())
    if args.keys() != {"search_text"}:
        return None
    text = args["search_text"]
    if len(text) < _WIDTH or not text.isascii():
        return None
    return _tag(scope, text[:_WIDTH]), _tag(scope, text[-_WIDTH:])


def possible_hits(
    scope: str,
    tags: set[Pair],
    reader: GitRepositoryReader,
    old: Mapping[str, RepositoryObject],
    new: Mapping[str, RepositoryObject],
    changed: set[str],
) -> set[Pair]:
    """A literal hit needs both fragments in the same version of one blob."""
    if not tags:
        return set()
    if any(PurePosixPath(p).name == ".gitattributes" for p in changed):
        return tags
    remaining = _MAX_BYTES
    fragments = {part for pair in tags for part in pair}
    hits: set[Pair] = set()
    for tree in (old, new):
        paths = changed & tree.keys()
        if not paths:
            continue
        entries = tuple(tree[p] for p in sorted(paths))
        if remaining <= 0:
            return tags
        batch = reader.read_candidate_blobs(entries, max_total_bytes=remaining)
        if batch.diagnostics or batch.blobs.keys() != paths:
            return tags
        for data in batch.blobs.values():
            remaining -= len(data)
            if not data.isascii() or b"\0" in data:
                return tags
            text = data.decode("ascii")
            present = set()
            for index in range(len(text) - _WIDTH + 1):
                if (
                    index % 256 == 0
                    and reader.deadline is not None
                    and monotonic() >= reader.deadline
                ):
                    raise TimeoutError
                fragment = _tag(scope, text[index : index + _WIDTH])
                if fragment in fragments:
                    present.add(fragment)
            hits.update(pair for pair in tags if set(pair) <= present)
            if hits == tags:
                return hits
    return hits
