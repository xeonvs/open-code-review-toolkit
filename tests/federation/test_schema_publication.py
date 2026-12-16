"""Publication controls for operator input names and independent private material."""

import mcp_types
import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue, check_text
from ocr_toolkit.context.dlp import admission as dlp
from ocr_toolkit.federation import FederationError
from ocr_toolkit.federation.admission import (
    compile_argument_schema,
    index_result,
    publication_values,
)


def _schema(*names: str, required: bool = True) -> dict[str, object]:
    return {
        "type": "object",
        "properties": {name: {"type": "string"} for name in names},
        "required": list(names) if required else [],
        "additionalProperties": False,
    }


def _project(content: str, *registered: ForbiddenValue):
    return review_runner._publication_projection(
        {
            "status": "success",
            "comments": [{"content": content}, {"content": "Check the fallback."}],
            "warnings": [],
        },
        forbidden=registered,
        allowed_tools=frozenset(),
    )


@pytest.mark.parametrize("required", [True, False])
@pytest.mark.parametrize("wrapped", [True, False])
def test_common_nested_words_do_not_suppress_prose(required, wrapped):
    schema = _schema("version", "line", "path", "limit", "query", "text", required=required)
    if wrapped:
        schema = {
            "type": "object",
            "properties": {"entries": {"type": "array", "items": schema}},
            "additionalProperties": False,
        }
    compile_argument_schema(schema, ForbiddenMatcher.compile(()))
    wording = "Version and path differ. Check the query limit, line and text."
    projected, receipt, filtered = _project(wording, *publication_values(schema, schema=True))
    assert not filtered and receipt["state"] == "passed"
    assert projected["comments"][0] == {"content": wording}


@pytest.mark.parametrize(
    "content",
    [
        "Check the `version` field.",
        "Check the ` version ` field.",
        'Use {"version": 1}.',
        "Read config.version first.",
        "Set version = 1.",
        "The version differs from `version`.",
        "Check &#96;version&#96;.",
    ],
)
def test_copied_field_references_still_filter_only_the_affected_unit(content):
    projected, receipt, filtered = _project(
        content, *publication_values(_schema("version"), schema=True)
    )
    assert filtered and projected["comments"] == [{"content": "Check the fallback."}]
    assert receipt["source_attribution"]["counts"]["external_context"] == 1


@pytest.mark.parametrize(
    "name", ["password", "token", "api_key", "tenant", "privateScope", "Version", "\uff56ersion"]
)
def test_sensitive_unknown_and_noncanonical_names_remain_protected(name):
    wording = (
        "The version is wrong." if name in {"Version", "\uff56ersion"} else f"Check the {name} now."
    )
    projected, receipt, filtered = _project(
        wording, *publication_values(_schema(name), schema=True)
    )
    assert filtered and projected["comments"] == [{"content": "Check the fallback."}]
    assert receipt["source_attribution"]["counts"]["external_context"] == 1


@pytest.mark.parametrize(
    "annotation",
    [
        {"description": "version"},
        {"title": "version"},
        {"default": {"version": 1}},
        {"examples": [{"properties": {"version": "other"}}]},
        {"enum": [{"required": ["version"]}]},
        {"const": {"other": "version"}},
    ],
)
def test_schema_data_has_independent_provenance(annotation):
    schema = {**_schema("version"), **annotation}
    projected, receipt, filtered = _project(
        "The version is wrong.", *publication_values(schema, schema=True)
    )
    assert filtered and projected["comments"] == [{"content": "Check the fallback."}]
    assert receipt["source_attribution"]["counts"]["external_context"] == 1


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("source", ["operator_secret", "forge_discussions", "external_context"])
def test_independent_registration_survives_schema_collision_in_either_order(source, reverse):
    values = [
        *publication_values(_schema("version"), schema=True),
        ForbiddenValue("version", source),
    ]
    if reverse:
        values.reverse()
    projected, receipt, filtered = _project("The version is wrong.", *values)
    assert filtered and projected["comments"] == [{"content": "Check the fallback."}]
    counts = receipt["source_attribution"]["counts"]
    assert counts[source] == sum(counts.values()) == 1


@pytest.mark.parametrize("data", [{"version": 1}, {"entry": "version"}])
def test_result_registration_stays_strict_in_gateway_set(data):
    registered = set(publication_values(_schema("version"), schema=True))
    delivered = mcp_types.CallToolResult(content=[], structured_content=data)
    registered.update(index_result(delivered).publication)
    projected, receipt, filtered = _project("The version is wrong.", *registered)
    assert filtered and projected["comments"] == [{"content": "Check the fallback."}]
    assert receipt["source_attribution"]["counts"]["external_context"] == 1


def test_schema_word_does_not_relax_literal_or_model_checks(monkeypatch):
    matcher = ForbiddenMatcher.compile(tuple(publication_values(_schema("version"), schema=True)))
    assert matcher.matches("The version is wrong.")
    for sink in (TextSink.LITERAL_CODE, TextSink.DIAGRAM_LABEL):
        checked = check_text(
            "The version is wrong.",
            budgets=TextBudgets(100, 400, 10),
            publication=True,
            sink=sink,
            forbidden_matcher=matcher,
        )
        assert not checked.admitted and checked.source_classes == ("external_context",)
    monkeypatch.setattr(dlp, "MAX_FORBIDDEN_MATCH_WORK", 8)
    assert matcher.match_details("The version is wrong.", publication_prose=True) == ("limit", ())


def test_secret_cannot_be_registered_as_a_schema_word():
    with pytest.raises(ValueError, match="schema word"):
        ForbiddenValue("version", "operator_secret", structural_key=True, schema_word=True)


def test_required_name_cannot_borrow_a_declaration_from_another_object():
    schema = {
        "type": "object",
        "properties": {"record": _schema("version")},
        "required": ["version"],
        "additionalProperties": False,
    }
    registered = tuple(publication_values(schema, schema=True))
    assert _project("The version is wrong.", *registered)[2]
    assert not _project("Check the conversion.", *registered)[2]


@pytest.mark.parametrize(
    ("material", "reason"),
    [
        ({"properties": {1: "version"}}, "protocol_invalid"),
        ({"default": float("inf")}, "protocol_invalid"),
        ({"default": object()}, "protocol_invalid"),
        ({"examples": [None] * 512}, "oversized"),
        ({"properties": {str(n): {} for n in range(512)}}, "oversized"),
    ],
)
def test_invalid_or_excessive_schema_material_stops_registration(material, reason):
    with pytest.raises(FederationError, match=reason):
        tuple(publication_values(material, schema=True))


def test_unknown_schema_keyword_is_never_public_vocabulary():
    assert tuple(publication_values({"version": True}, schema=True)) == (
        ForbiddenValue("version", "external_context", structural_key=True),
    )
