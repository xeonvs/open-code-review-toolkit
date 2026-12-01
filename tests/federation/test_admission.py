"""Bounded validator and nested argument authorization through their production owners."""

import mcp_types as types
import pytest

from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.federation import FederationError, ToolPolicy
from ocr_toolkit.federation.admission import (
    arguments,
    check_provenance,
    compile_argument_schema,
    compile_schema,
    publication_strings,
    result_strings,
    schema_publication_strings,
)

MATCHER = ForbiddenMatcher.compile(())


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "object", "$ref": "https://synthetic.invalid/schema"},
        {"type": "object", "properties": {"value": {"type": "string", "pattern": "(a+)+$"}}},
        {
            "type": "object",
            "properties": {"value": {"type": "string", "x-mcp-header": "X-Authority"}},
        },
        {"type": "object", "$schema": "https://synthetic.invalid/draft"},
        {"type": "object", "properties": {str(i): {} for i in range(65)}},
        {"type": "object", "anyOf": [{}] * 9},
    ],
)
def test_unsupported_schema_constraints_are_rejected(schema: object) -> None:
    with pytest.raises(FederationError, match="schema_invalid"):
        compile_schema(schema, MATCHER)


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "object", "properties": {"query": {"type": "string"}}},
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {"key": {"type": ["string", "null"]}},
        },
        {
            "type": "object",
            "properties": {"filters": {"type": "object", "properties": {}}},
            "additionalProperties": False,
        },
        {
            "type": "object",
            "oneOf": [{"type": "object", "properties": {}, "additionalProperties": False}],
            "additionalProperties": False,
        },
    ],
)
def test_operator_argument_schema_must_close_every_object(schema: object) -> None:
    """Reject interfaces that leave undeclared model-selected data fields reachable."""
    with pytest.raises(FederationError, match="schema_invalid"):
        compile_argument_schema(schema, MATCHER)


def test_operator_argument_schema_preserves_declared_nested_values() -> None:
    """Accept a closed useful interface and preserve its ordinary declared arguments."""
    schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "maxLength": 80},
            "filters": {
                "type": "object",
                "properties": {"state": {"type": "string", "enum": ["open", "closed"]}},
                "additionalProperties": False,
            },
        },
        "required": ["query"],
        "additionalProperties": False,
    }
    validator = compile_argument_schema(schema, MATCHER)
    value = {"query": "controlled issue", "filters": {"state": "open"}}
    admitted, _ = arguments(value, ToolPolicy("lookup", "synthetic__lookup"), validator, MATCHER)
    assert admitted == value
    with pytest.raises(FederationError, match="arguments_invalid"):
        arguments(
            {**value, "repository_source": "private"},
            ToolPolicy("lookup", "synthetic__lookup"),
            validator,
            MATCHER,
        )


def test_nested_origins_and_dlp_are_independent_of_schema() -> None:
    validator = compile_schema({"type": "object"}, MATCHER)
    policy = ToolPolicy(
        "lookup", "synthetic__lookup", resource_origins=("https://synthetic.invalid",)
    )
    values = {"nested": [{"link": "https://synthetic.invalid/document"}]}
    assert arguments(values, policy, validator, MATCHER)[0] == values
    for url in (
        "https://foreign.invalid/document",
        "http://synthetic.invalid",
        "//synthetic.invalid",
        "ftp://synthetic.invalid",
        "https://user@synthetic.invalid",
    ):
        with pytest.raises(FederationError, match="origin_denied"):
            arguments({"nested": [{"link": url}]}, policy, validator, MATCHER)
    with pytest.raises(FederationError, match="dlp_rejected"):
        arguments(
            {"nested": ["controlled protected phrase"]},
            policy,
            validator,
            ForbiddenMatcher.compile(("controlled protected phrase",)),
        )


def test_unicode_hostname_cannot_alias_ascii_resource_origin() -> None:
    validator = compile_schema({"type": "object"}, MATCHER)
    policy = ToolPolicy(
        "lookup",
        "synthetic__lookup",
        resource_origins=("https://fass.invalid", "https://xn--fa-hia.invalid"),
    )
    for url in ("https://fass.invalid/document", "https://xn--fa-hia.invalid/document"):
        value = {"link": url}
        assert arguments(value, policy, validator, MATCHER)[0] == value
    with pytest.raises(FederationError, match="origin_denied"):
        arguments({"link": "https://faß.invalid/document"}, policy, validator, MATCHER)


def test_deep_and_oversized_arguments_fail_before_validation_work() -> None:
    validator = compile_schema({"type": "object"}, MATCHER)
    value = {"leaf": "controlled"}
    for _ in range(17):
        value = {"nested": value}
    with pytest.raises(FederationError, match="oversized"):
        arguments(value, ToolPolicy("echo", "synthetic__echo"), validator, MATCHER)
    with pytest.raises(FederationError, match="oversized"):
        arguments({"text": "x" * 32768}, ToolPolicy("echo", "synthetic__echo"), validator, MATCHER)


def test_schema_dlp_rejection_has_closed_boundary_without_tool_attempt() -> None:
    with pytest.raises(FederationError, match="dlp_rejected") as captured:
        compile_schema({"type": "object", "description": "person@example.test"}, MATCHER)
    assert captured.value.boundary == "schema"
    assert captured.value.detector == "pii"
    assert "person@example.test" not in str(captured.value)


def test_result_provenance_includes_structured_keys_and_values() -> None:
    result = types.CallToolResult(
        content=[types.TextContent(type="text", text="controlled text")],
        structured_content={"controlled key": {"nested": "controlled value"}},
    )

    material = set(result_strings(result))
    assert material == {
        "controlled text",
        "controlled key",
        "nested",
        "controlled value",
    }
    with pytest.raises(FederationError, match="dlp_rejected") as captured:
        check_provenance(
            {"controlled key": "ordinary argument"},
            ForbiddenMatcher.compile(tuple(material)),
        )
    assert (captured.value.boundary, captured.value.detector) == (
        "arguments",
        "forbidden",
    )


def test_publication_projection_includes_structured_keys_and_values() -> None:
    projected = set(
        publication_strings(
            {"controlled structured key": ["controlled structured value", {"nested key": "leaf"}]}
        )
    )
    assert projected == {
        "controlled structured key",
        "controlled structured value",
        "nested key",
        "leaf",
    }


def test_schema_publication_projection_tracks_model_visible_external_data() -> None:
    projected = set(
        schema_publication_strings(
            {
                "type": "object",
                "title": "controlled title",
                "description": "controlled description",
                "default": {"controlled default key": "controlled default value"},
                "examples": [{"controlled example key": "controlled example value"}],
                "enum": ["controlled enum"],
                "properties": {
                    "controlled property": {
                        "type": "string",
                        "description": "controlled property description",
                    }
                },
                "required": ["controlled property"],
            }
        )
    )
    assert {
        "controlled title",
        "controlled description",
        "controlled default key",
        "controlled default value",
        "controlled example key",
        "controlled example value",
        "controlled enum",
        "controlled property",
        "controlled property description",
    } <= projected


def test_schema_publication_safe_keys_are_contextual() -> None:
    fixed = set(
        schema_publication_strings(
            {"type": "object", "properties": {"controlled property": {"type": "string"}}}
        )
    )
    assert fixed == {"controlled property"}

    dynamic = set(
        schema_publication_strings(
            {
                "default": {"type": "controlled default", "string": "object"},
                "properties": {"description": {"type": "string"}},
            }
        )
    )
    assert {"type", "description", "controlled default", "string", "object"} <= dynamic
