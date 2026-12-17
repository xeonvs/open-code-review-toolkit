"""Reviewed MCP input names. Only the installed package supplies this policy."""

from __future__ import annotations

import hashlib
import json
import re
from functools import cache
from importlib.resources import files
from typing import Any, NamedTuple

_SCHEMA = "ocr.mcp-schema-words/v1"
_MAX_BYTES = 8192


class Vocabulary(NamedTuple):
    words: frozenset[str]
    digest: str


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate vocabulary key")
    return dict(pairs)


def _parse(raw: bytes) -> frozenset[str]:
    document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if (
        not isinstance(document, dict)
        or set(document) != {"schema", "groups"}
        or document["schema"] != _SCHEMA
        or not isinstance(document["groups"], dict)
        or set(document["groups"]) != {"review", "source", "query", "data"}
    ):
        raise ValueError("invalid vocabulary schema")
    words: set[str] = set()
    for group in document["groups"].values():
        if not isinstance(group, list) or not group:
            raise ValueError("invalid vocabulary group")
        for word in group:
            if (
                not isinstance(word, str)
                or not re.fullmatch("[a-z]{3,23}", word)
                or word in words
                or len(words) >= 128
            ):
                raise ValueError("invalid vocabulary entry")
            words.add(word)
    return frozenset(words)


def read_vocabulary() -> Vocabulary:
    """Invalid or missing policy leaves every field subject to strict matching."""
    try:
        with files(__package__).joinpath("schema_words.json").open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError("oversized vocabulary")
        return Vocabulary(_parse(raw), hashlib.sha256(raw).hexdigest())
    except (OSError, ValueError, RecursionError):
        return Vocabulary(frozenset(), "")


vocabulary = cache(read_vocabulary)
