"""Bounded JSON Schema, argument authorization, and atomic result admission."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Literal

import mcp_types as types
from jsonschema import Draft202012Validator
from referencing import Registry as SchemaRegistry

from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue, check_text
from ocr_toolkit.context.dlp.decoding import RepresentationLimit
from ocr_toolkit.context.dlp.provenance import ResultProvenance

from .contracts import (
    ARGUMENT_BYTES,
    RESPONSE_BYTES,
    RESPONSE_CHARS,
    RESPONSE_ITEMS,
    SCHEMA_BYTES,
    FederationError,
    ToolPolicy,
)
from .registry import origin

_KEYWORDS = frozenset(
    {
        "$schema",
        "type",
        "title",
        "description",
        "default",
        "examples",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "prefixItems",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "minProperties",
        "maxProperties",
        "enum",
        "const",
        "allOf",
        "anyOf",
        "oneOf",
    }
)
_SCHEMA_CHILDREN = frozenset({"items", "additionalProperties"})
_SCHEMA_LIST_CHILDREN = frozenset({"prefixItems", "allOf", "anyOf", "oneOf"})
_URL = re.compile(r"(?:[A-Za-z][A-Za-z0-9+.-]*:)?//[^\s<>\"']+")
_TEXT_BUDGETS = TextBudgets(RESPONSE_CHARS, RESPONSE_BYTES, RESPONSE_CHARS)
_COMBINATORS = frozenset({"allOf", "anyOf", "oneOf", "prefixItems"})
_JSON_TYPES = frozenset({"array", "boolean", "integer", "null", "number", "object", "string"})

# Public review and query terminology only. Do not infer this role from
# identifier length, normalized spelling, tool usage or the absence of secrets.
_SCHEMA_WORDS = frozenset(
    [
        "branch",
        "code",
        "column",
        "comment",
        "comments",
        "content",
        "count",
        "data",
        "default",
        "description",
        "directory",
        "error",
        "field",
        "file",
        "files",
        "filter",
        "format",
        "input",
        "language",
        "limit",
        "line",
        "lines",
        "message",
        "method",
        "name",
        "number",
        "offset",
        "order",
        "output",
        "page",
        "path",
        "pattern",
        "query",
        "range",
        "ref",
        "result",
        "results",
        "revision",
        "search",
        "size",
        "sort",
        "source",
        "status",
        "success",
        "target",
        "text",
        "title",
        "type",
        "value",
        "version",
        "warning",
        "warnings",
    ]
)


def encode(value: object) -> bytes:
    """Produce exact canonical finite JSON for bounds and run-local cache identity."""
    try:
        return json.dumps(
            value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise FederationError("protocol_invalid") from None


def _string_material(
    value: object, *, depth: int, nodes: int, schema_keywords_safe: bool
) -> Iterator[tuple[str, Literal["value", "key", "property"]]]:
    """Walk one bounded external JSON tree under the selected key-provenance policy."""
    pending = [(value, 0, "schema" if schema_keywords_safe else "data")]
    count = 0
    while pending:
        item, level, context = pending.pop()
        count += 1
        if count > nodes or level > depth:
            raise FederationError("oversized")
        if isinstance(item, str):
            if context == "property_name":
                yield item, "property"
            else:
                yield item, "key" if context == "unpaired_name" else "value"
        elif isinstance(item, dict):
            if len(item) > nodes - count:
                raise FederationError("oversized")
            for key, child in item.items():
                if not isinstance(key, str):
                    raise FederationError("protocol_invalid")
                child_context = "data"
                if context == "schema":
                    # Preserve the distinction between declared names and data
                    # keys, including data under defaults, examples and enums.
                    if key not in _KEYWORDS:
                        yield key, "key"
                    if key == "type" and isinstance(child, str) and child in _JSON_TYPES:
                        # The validator fixes this vocabulary. The same word in a
                        # property name, example or result still has source provenance.
                        continue
                    if key == "properties":
                        child_context = "properties"
                    elif key == "required":
                        # JSON Schema permits required names absent from the
                        # local property map. Keep an unpaired list strict.
                        declared = item.get("properties")
                        paired = (
                            isinstance(declared, dict)
                            and isinstance(child, list)
                            and len(child) <= nodes - count
                            and all(isinstance(name, str) and name in declared for name in child)
                        )
                        child_context = "required" if paired else "unpaired"
                    elif key in _SCHEMA_CHILDREN:
                        child_context = "schema"
                    elif key in _SCHEMA_LIST_CHILDREN:
                        child_context = "schema_list"
                elif context == "properties":
                    yield key, "property"
                    child_context = "schema"
                else:
                    yield key, "key"
                pending.append((child, level + 1, child_context))
        elif isinstance(item, list):
            if len(item) > nodes - count:
                raise FederationError("oversized")
            child_context = {
                "schema_list": "schema",
                "required": "property_name",
                "unpaired": "unpaired_name",
            }.get(context, "data")
            pending.extend((child, level + 1, child_context) for child in item)
        elif item is None or isinstance(item, bool):
            pass
        elif isinstance(item, int | float):
            if abs(item) > 1e100 or not math.isfinite(item):
                raise FederationError("protocol_invalid")
        else:
            raise FederationError("protocol_invalid")


def strings(
    value: object, *, depth: int = 16, nodes: int = 1024, include_keys: bool = True
) -> Iterator[str]:
    """Walk a finite JSON tree with bounds before recursively visiting descendants."""
    for text, role in _string_material(value, depth=depth, nodes=nodes, schema_keywords_safe=False):
        if include_keys or role == "value":
            yield text


def publication_values(value: object, *, schema: bool = False) -> Iterator[ForbiddenValue]:
    """Project visible external keys and values, excluding fixed schema vocabulary."""
    depth, nodes = (12, 512) if schema else (16, 1024)
    for text, role in _string_material(
        value, depth=depth, nodes=nodes, schema_keywords_safe=schema
    ):
        yield ForbiddenValue(
            text,
            "external_context",
            structural_key=role != "value",
            schema_word=role == "property" and text in _SCHEMA_WORDS,
        )


def check_dlp(
    value: object,
    matcher: ForbiddenMatcher,
    *,
    boundary: str,
    dlp_enabled: bool = True,
) -> None:
    """Reject a complete JSON value if any string discloses protected content."""
    chars = 0
    for text in strings(value):
        chars += len(text)
        if chars > RESPONSE_CHARS:
            raise FederationError("oversized")
        if not dlp_enabled:
            continue
        checked = check_text(
            text, budgets=_TEXT_BUDGETS, forbidden_matcher=matcher, allow_horizontal_tabs=True
        )
        if not checked.admitted:
            raise FederationError(
                "oversized" if checked.reason == "limit" else "dlp_rejected",
                boundary=boundary,
                detector=checked.reason,
            )


def check_provenance(value: object, sources: tuple[ResultProvenance, ...]) -> None:
    """Check model-selected values after the closed argument schema has admitted the keys."""
    values = set(strings(value, include_keys=False))
    try:
        matched = ResultProvenance.matches(values, sources)
    except (RepresentationLimit, TimeoutError):
        raise FederationError("oversized", boundary="arguments", detector="limit") from None
    if matched:
        raise FederationError("dlp_rejected", boundary="arguments", detector="forbidden")


def compile_schema(
    schema: object, matcher: ForbiddenMatcher, *, dlp_enabled: bool = True
) -> Draft202012Validator:
    """Compile only the closed, nonrecursive, nonregex draft-2020-12 profile."""
    if not isinstance(schema, dict) or len(encode(schema)) > SCHEMA_BYTES:
        raise FederationError("schema_invalid")
    try:
        list(strings(schema, depth=12, nodes=512))
        pending: list[tuple[object, int]] = [(schema, 1)]
        while pending:
            node, work = pending.pop()
            if isinstance(node, bool):
                continue
            if not isinstance(node, dict) or set(node) - _KEYWORDS:
                raise FederationError("schema_invalid")
            if (
                "$schema" in node
                and node["$schema"] != "https://json-schema.org/draft/2020-12/schema"
            ):
                raise FederationError("schema_invalid")
            properties = node.get("properties", {})
            if not isinstance(properties, dict) or len(properties) > 64:
                raise FederationError("schema_invalid")
            pending.extend((child, work) for child in properties.values())
            for key in ("items", "additionalProperties"):
                if key in node:
                    pending.append((node[key], work))
            if "enum" in node and (not isinstance(node["enum"], list) or len(node["enum"]) > 32):
                raise FederationError("schema_invalid")
            for key in ("prefixItems", "allOf", "anyOf", "oneOf"):
                if key not in node:
                    continue
                branches = node[key]
                limit = 64 if key == "prefixItems" else 8
                if not isinstance(branches, list) or not branches or len(branches) > limit:
                    raise FederationError("schema_invalid")
                multiplied = work * (len(branches) if key != "prefixItems" else 1)
                if multiplied > 64:
                    raise FederationError("schema_invalid")
                pending.extend((child, multiplied) for child in branches)
        check_dlp(schema, matcher, boundary="schema", dlp_enabled=dlp_enabled)
        Draft202012Validator.check_schema(schema)
        return Draft202012Validator(schema, registry=SchemaRegistry())
    except FederationError:
        raise
    except Exception:
        raise FederationError("schema_invalid") from None


def compile_argument_schema(
    schema: object, matcher: ForbiddenMatcher, *, dlp_enabled: bool = True
) -> Draft202012Validator:
    """Compile an explicit closed operator-owned argument data contract."""
    validator = compile_schema(schema, matcher, dlp_enabled=dlp_enabled)
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise FederationError("schema_invalid")
    pending = [schema]
    while pending:
        node = pending.pop()
        if not isinstance(node, dict) or set(node) & _COMBINATORS:
            raise FederationError("schema_invalid")
        kind = node.get("type")
        if not isinstance(kind, str) or kind not in _JSON_TYPES:
            raise FederationError("schema_invalid")
        if kind == "object":
            properties = node.get("properties", {})
            if (
                not isinstance(properties, dict)
                or node.get("additionalProperties") is not False
                or "items" in node
            ):
                raise FederationError("schema_invalid")
            pending.extend(properties.values())
        elif kind == "array":
            if "properties" in node or "additionalProperties" in node:
                raise FederationError("schema_invalid")
            items = node.get("items")
            if items is False:
                continue
            if not isinstance(items, dict):
                raise FederationError("schema_invalid")
            pending.append(items)
        elif any(key in node for key in ("properties", "additionalProperties", "items")):
            raise FederationError("schema_invalid")
    return validator


def arguments(
    value: object,
    policy: ToolPolicy,
    validator: Draft202012Validator,
    matcher: ForbiddenMatcher,
    *,
    dlp_enabled: bool = True,
) -> tuple[dict[str, Any], bytes]:
    """Validate and authorize every nested model-selected argument before dispatch."""
    if not isinstance(value, dict):
        raise FederationError("arguments_invalid")
    leaves = list(strings(value))
    canonical = encode(value)
    if len(canonical) > ARGUMENT_BYTES:
        raise FederationError("oversized")
    if next(validator.iter_errors(value), None) is not None:
        raise FederationError("arguments_invalid")
    for leaf in leaves:
        for match in _URL.finditer(leaf):
            try:
                candidate = origin(match.group(0), endpoint=True)
            except FederationError:
                raise FederationError("origin_denied") from None
            if candidate not in policy.resource_origins:
                raise FederationError("origin_denied")
    check_dlp(value, matcher, boundary="arguments", dlp_enabled=dlp_enabled)
    return value, canonical


def result(
    value: types.CallToolResult,
    validator: Draft202012Validator | None,
    matcher: ForbiddenMatcher,
    *,
    dlp_enabled: bool = True,
) -> types.CallToolResult:
    """Return text/structured data only after whole-result schema, limits and DLP admission."""
    if value.is_error:
        raise FederationError("tool_failed")
    if len(value.content) > RESPONSE_ITEMS or any(
        not isinstance(block, types.TextContent) for block in value.content
    ):
        raise FederationError("protocol_invalid")
    content = [types.TextContent(type="text", text=block.text) for block in value.content]
    structured = value.structured_content
    candidate = {"content": [block.text for block in content], "structured": structured}
    check_dlp(candidate, matcher, boundary="result", dlp_enabled=dlp_enabled)
    if len(encode(candidate)) > RESPONSE_BYTES:
        raise FederationError("oversized")
    if validator is not None and (
        structured is None or next(validator.iter_errors(structured), None) is not None
    ):
        raise FederationError("protocol_invalid")
    return types.CallToolResult(content=content, structured_content=structured, is_error=False)


@dataclass(frozen=True, slots=True)
class IndexedResult:
    """Hold admitted result material until a caller consumes its delivery budget."""

    response: types.CallToolResult
    publication: frozenset[ForbiddenValue]
    provenance: ResultProvenance


def index_result(value: types.CallToolResult) -> IndexedResult:
    """Index text plus every structured key and value before caching an admitted result."""
    material = [
        *(block.text for block in value.content if isinstance(block, types.TextContent)),
        value.structured_content,
    ]
    publication = frozenset(publication_values(material))
    try:
        provenance = ResultProvenance.compile(item.value for item in publication)
    except (RepresentationLimit, TimeoutError):
        raise FederationError("oversized", boundary="result", detector="limit") from None
    return IndexedResult(value, publication, provenance)
