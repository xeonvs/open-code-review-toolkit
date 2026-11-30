import pytest

from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import check_text
from ocr_toolkit.evidence.opaque_code import prove_opaque_code


@pytest.mark.parametrize(
    ("source", "admitted"),
    [
        ("token => FetchAsync(id, token),", True),
        ("token => Task.Run(() => Load(id), token),", True),
        ('token => FetchAsync(token = "synthetic-value")', False),
        ('token = "synthetic-value"', False),
        ('token: "synthetic-value"', False),
        ('token => FetchAsync("synthetic-value", token),', False),
        ("token => FetchAsync(token = unknown, token)", False),
        ("token => StoredValue", False),
    ],
)
def test_lambda_binder_keeps_independent_material_checks(source: str, admitted: bool) -> None:
    comment = {"start_line": 1, "end_line": 1, "existing_code": source}
    for path in ("review.cs", "review.pl", "snippet"):
        proof = prove_opaque_code(comment, path, lambda _: source)
        result = check_text(
            source,
            budgets=TextBudgets(4000, 16000, 100),
            publication=True,
            sink=TextSink.LITERAL_CODE,
            allow_opaque_code=proof.existing_verified,
            code_context=proof.existing_context,
        )
        assert result.admitted is admitted


@pytest.mark.parametrize(
    "source",
    [
        'def description():\n    """example\ntoken => FetchAsync(id, token),\n"""',
        "/* example\ntoken => FetchAsync(id, token),\n*/",
        "mapping = {\ntoken => FetchAsync(id, token),\n}",
    ],
)
def test_surrounding_text_cannot_grant_a_forwarding_parameter_role(source):
    excerpt = source.splitlines()[-2]
    line = len(source.splitlines()) - 1
    proof = prove_opaque_code(
        {"start_line": line, "end_line": line, "existing_code": excerpt}, "source", lambda _: source
    )
    assert proof.existing_verified
    assert not check_text(
        excerpt,
        budgets=TextBudgets(4000, 16000, 100),
        publication=True,
        sink=TextSink.LITERAL_CODE,
        allow_opaque_code=True,
        code_context=proof.existing_context,
    ).admitted


@pytest.mark.parametrize(
    ("before", "after", "admitted"),
    [
        ("return jobs.Schedule(", "fallback);", True),
        ('Log("namespace Spoof; class False", jobs.Schedule(', "fallback));", True),
        ("/* return Schedule(", "*/", False),
        ('var text = """', '""";', False),
        ("return input switch {", "};", False),
        ("return items[", "];", False),
        ("if (", ") {}", False),
        ("return (", ");", False),
        ("// quoted\u2028/*", "*/", False),
    ],
)
def test_forwarding_requires_an_enclosing_source_call(before, after, admitted):
    excerpt = "token => FetchAsync(id, token),"
    source = "\n".join(
        ("namespace Demo;", "class Jobs {", "void Run() {", before, excerpt, after, "}", "}")
    )
    proof = prove_opaque_code(
        {"start_line": 5, "end_line": 5, "existing_code": excerpt}, "source", lambda _: source
    )
    assert (
        check_text(
            excerpt,
            budgets=TextBudgets(4000, 16000, 100),
            publication=True,
            sink=TextSink.LITERAL_CODE,
            allow_opaque_code=True,
            code_context=proof.existing_context,
        ).admitted
        is admitted
    )
