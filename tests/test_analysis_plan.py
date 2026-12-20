"""Plan file acquisition, DLP, private identity and stage discrimination."""

import hashlib
import json
import os
from pathlib import Path

import pytest

from ocr_toolkit import analysis_plan, review_analysis
from ocr_toolkit.analysis_plan import AnalysisPlan, capture_plan, comparison_state
from ocr_toolkit.context.dlp import dlp_mode
from ocr_toolkit.provider_config import provider_config_from_environment
from ocr_toolkit.providers import plan_requests


def test_capture_normalizes_one_document_and_binds_only_its_digest(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    name = Path("Impact.MD")
    name.write_bytes(b"\xef\xbb\xbf# Plan\r\n\r\nKeep the public response.\r\n")
    plan = capture_plan("./Impact.MD", explicit_analysis=True)
    assert plan.text == "# Plan\n\nKeep the public response."
    assert plan.digest == hashlib.sha256(plan.text.encode()).hexdigest()
    assert "public response" not in repr(plan)
    assert json.loads(plan.claims().splitlines()[-1]) == plan.text
    original = {"status": "partial", "markdown": "Incomplete."}
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-job-material")
    initial = review_analysis.publication_digest(original, {"id": 8})
    plan.bind(original, delivered=False)
    assert original["plan"] == {"sha256": plan.digest, "comparison": "unavailable"}
    assert "public response" not in json.dumps(original)
    assert "Impact.MD" not in json.dumps(original)
    assert initial != review_analysis.publication_digest(original, {"id": 8})
    name.write_text("A different plan.")
    assert capture_plan(str(name), explicit_analysis=True).digest != plan.digest


def test_full_ascii_plan_and_line_limit_keep_the_last_claim_private(tmp_path):
    path = tmp_path / "large.md"
    last = "Inspect the final release candidate before promotion."
    # 4,096 pairs of lines, 125 bytes per pair including separators.
    pair = (
        "Check the response after the retry.".ljust(61)
        + "\n"
        + "Check the next step.".ljust(62)
        + "\n"
    )
    text = pair * 4095 + "Review the next change.".ljust(124 - len(last)) + "\n" + last
    assert len(text) == 512_000 and len(text.splitlines()) == 8192
    path.write_bytes(text.encode())
    plan = capture_plan(str(path), explicit_analysis=True)
    assert plan.text == text
    with dlp_mode(False), pytest.raises(ValueError, match="source checks"):
        plan.check_sources((last,))
    result = {"markdown": "Echo " + last[-32:], "status": "partial"}
    plan.bind(result, delivered=True)
    assert "markdown" not in result and result["report_state"] == "filtered"


def test_formatted_plan_reports_input_complexity_without_disclosing_text(tmp_path):
    path = tmp_path / "dense.md"
    text = "- **Verify** the `response` after retry.\n" * 6000
    assert len(text.encode()) < 512_000
    path.write_text(text)
    with pytest.raises(ValueError, match="Simplify Markdown") as error:
        capture_plan(str(path), explicit_analysis=True)
    assert "response" not in str(error.value)


def test_plan_limit_counts_raw_utf8_bytes_and_rejects_sensitive_tail(tmp_path):
    path = tmp_path / "large.md"
    line = "Проверить выполнение плана перед отправкой отчёта.\n"
    count, extra = divmod(512_000, len(line.encode()))
    prefix = line * count
    text = prefix + "я" * (extra // 2) + "x" * (extra % 2)
    assert len(text.encode()) == 512_000
    path.write_bytes(text.encode())
    assert capture_plan(str(path), explicit_analysis=True).text == text
    path.write_bytes(text.encode() + b"x")
    with pytest.raises(ValueError, match="stable"):
        capture_plan(str(path), explicit_analysis=True)
    path.write_text(line * (count - 1) + "Contact alice@example.invalid")
    with dlp_mode(False), pytest.raises(ValueError, match="input checks"):
        capture_plan(str(path), explicit_analysis=True)


def test_implicit_analysis_never_opens_plan(monkeypatch):
    monkeypatch.setattr(analysis_plan, "_read_markdown", lambda *_: pytest.fail("opened a plan"))
    with pytest.raises(ValueError, match="explicit"):
        capture_plan("PLANS.md", explicit_analysis=False)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "../file.md",
        "//tmp/file.md",
        "folder//file.md",
        ".git/notes.md",
        "unknown.txt",
        "a\\b.md",
        "a*.md",
        "a\x00.md",
        "a/" * 65 + "b.md",
        "x" * 4096 + ".md",
    ],
)
def test_ambiguous_names_do_not_open_files(name, monkeypatch):
    monkeypatch.setattr(
        analysis_plan, "_read_markdown", lambda *_: pytest.fail("opened an ambiguous file")
    )
    with pytest.raises(ValueError, match="stable"):
        capture_plan(name, explicit_analysis=True)


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "directory",
        "leaf-link",
        "parent-link",
        "hardlink",
        "fifo",
        "oversize",
        "lines",
        "binary",
        "empty",
        "blank",
        "control",
        "credential",
        "contact",
        "forbidden",
        "deadline",
    ],
)
def test_rejected_plan_is_never_disclosed(case, tmp_path, monkeypatch):
    name = tmp_path / "private-name.markdown"
    contents = {
        "oversize": "a" * 512001,
        "lines": "x\n" * 8193,
        "empty": "",
        "blank": "   ",
        "control": "line\0one",
        "credential": "Do not repeat synthetic-hidden-credential.",
        "contact": "Email alice@example.invalid",
        "forbidden": "Keep the hidden billing reference.",
    }
    if case == "directory":
        name.mkdir()
    elif case == "fifo":
        os.mkfifo(name)
    elif case == "binary":
        name.write_bytes(b"\xff\xfe")
    elif case in {"leaf-link", "parent-link", "hardlink"}:
        real = tmp_path / "real.md"
        real.write_text("Test claim.")
        if case == "parent-link":
            (tmp_path / "link").symlink_to(tmp_path, target_is_directory=True)
            name = tmp_path / "link" / "real.md"
        elif case == "leaf-link":
            name.symlink_to(real)
        else:
            name.hardlink_to(real)
    elif case != "missing":
        name.write_text(contents.get(case, "Test claim."))
    monkeypatch.setenv("OCR_LLM_TOKEN", "synthetic-hidden-credential")
    if case == "deadline":
        from types import SimpleNamespace

        ticks = iter([10, 21])
        monkeypatch.setattr(analysis_plan, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    with dlp_mode(False), pytest.raises(ValueError) as error:
        capture_plan(str(name), explicit_analysis=True, forbidden=("hidden billing reference",))
    assert "private-name" not in str(error.value)
    assert "synthetic-hidden-credential" not in str(error.value)


@pytest.mark.parametrize("change", ["leaf", "parent", "missing", "metadata"])
def test_changed_names_or_metadata_cannot_be_admitted(tmp_path, change, monkeypatch):
    folder = tmp_path / "folder"
    folder.mkdir()
    path = folder / "plan.md"
    path.write_text("Stable claim.")
    original = analysis_plan._read_input

    def replace(*args, **kwargs):
        data = original(*args, **kwargs)
        if change == "leaf":
            path.rename(folder / "other.md")
            path.write_bytes(data)
        elif change == "parent":
            folder.rename(tmp_path / "moved")
            folder.mkdir()
            path.write_bytes(data)
        elif change == "metadata":
            path.chmod(0o400)
        else:
            return None
        return data

    monkeypatch.setattr(analysis_plan, "_read_input", replace)
    with pytest.raises(ValueError, match="stable"):
        capture_plan(str(path), explicit_analysis=True)


@pytest.mark.parametrize(
    "malformed",
    [
        None,
        "",
        "## Plan comparison",
        "## Plan comparison\n## Plan comparison",
        "## Plan comparison\n### Supported\n### Unknown\nNo data",
        "## Plan comparison\n### Other\nInsufficient.",
    ],
)
def test_no_comparison_credit_for_partial_structure(malformed):
    assert comparison_state(malformed) == "unavailable"


def test_reported_requires_each_category_and_delivery():
    body = "## Plan comparison\n\n" + "\n".join(
        "### " + name + "\nNo evidence."
        for name in ("Supported", "Conflicts", "Inferences", "Unknown")
    )
    assert comparison_state(body) == "reported"
    for fence in ("~~~", "`" * 4):
        assert comparison_state(f"{fence}md\n{body}\n{fence}") == "unavailable"
        assert comparison_state(f"{fence}\n{body}\n{fence}\n{body}") == "reported"
        assert (
            comparison_state(body.replace("No evidence.", f"{fence}\nexample\n{fence}"))
            == "unavailable"
        )
    admitted = {"status": "completed", "markdown": body}
    plan = AnalysisPlan("Private requirement")
    plan.bind(admitted, delivered=False)
    assert admitted["plan"]["comparison"] == "unavailable"
    assert "plan comparison unavailable" in review_analysis.describe(admitted)
    plan.bind(admitted, delivered=True)
    assert admitted["plan"]["comparison"] == "reported"
    assert "plan comparison reported" in review_analysis.describe(admitted)
    plan.check_sources(("unrelated redacted source",))
    with pytest.raises(ValueError, match="source checks"):
        plan.check_sources(("Private requirement",))


@pytest.mark.parametrize("protocol", ["openai", "anthropic", "openai-responses"])
def test_qualified_plan_transport_requires_native_version_and_api_key(protocol):
    provider = provider_config_from_environment({"OCR_LLM_PROTOCOL": protocol})
    plan_requests.qualify_plan_transport(provider, version="1.14.12", auth_mode="api-key")
    for mode, version in (("chatgpt", "1.14.12"), ("api-key", "1.14.11")):
        with pytest.raises(ValueError, match="qualified"):
            plan_requests.qualify_plan_transport(provider, version=version, auth_mode=mode)


@pytest.mark.parametrize(
    "key",
    [
        "tools",
        "input",
        "messages",
        "instructions",
        "stream",
        "model",
        "conversation",
        "previous_response_id",
    ],
)
def test_controlled_request_fields_cannot_be_overridden(key):
    provider = provider_config_from_environment({"OCR_LLM_EXTRA_BODY": json.dumps({key: True})})
    with pytest.raises(ValueError, match="override"):
        plan_requests.qualify_plan_transport(provider, version="1.14.12", auth_mode="api-key")


@pytest.mark.parametrize(
    "raw",
    [
        b"[]",
        b'{"model":"a","model":"b"}',
        b'{"model":"other"}',
        b'{"model":"m","tools":null}',
        b'{"model":"m","tools":[{}]}',
        b'{"model":"m","tools":[false]}',
        b'{"model":"m","tools":[{"name":"submit_analysis"}]}',
    ],
)
def test_unqualified_requests_are_refused(raw):
    with pytest.raises(ValueError, match="Unqualified"):
        plan_requests.project_request(
            raw, protocol="openai", model="m", plan=AnalysisPlan("private")
        )


def test_future_release_needs_explicit_plan_handoff(monkeypatch):
    from ocr_toolkit import native_capabilities

    version = "1.14.13"
    for features, expected in (
        ({"analysis"}, False),
        ({"analysis_plan"}, False),
        ({"analysis", "analysis_plan"}, True),
    ):
        monkeypatch.setitem(native_capabilities._QUALIFIED_HANDOFFS, version, frozenset(features))
        assert plan_requests.supports_plan(version) is expected
    assert not plan_requests.supports_plan(None)


def test_primary_content_and_spoofed_tools_cannot_select_analysis():
    raw = b'{ "model":"m", "tools":[{"function":{"name":"fake_submit_analysis"}}], "messages":["submit_analysis"] }'
    body, selected = plan_requests.project_request(
        raw, protocol="openai", model="m", plan=AnalysisPlan("private")
    )
    assert body is raw and not selected


@pytest.mark.parametrize("protocol", ["openai", "anthropic", "openai-responses"])
def test_wire_grammar_and_request_limits(protocol, monkeypatch):
    # The real native suite separately proves the actual declaration digest.
    tools = [{"name": "submit_analysis"}]
    digest = hashlib.sha256(json.dumps(tools, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setitem(plan_requests._DECLARATIONS, protocol, digest)
    key = "input" if protocol == "openai-responses" else "messages"
    system = [{"role": "system", "content": "policy"}] if protocol == "openai" else []
    content = [{"type": "text", "text": "evidence"}] if protocol == "anthropic" else "evidence"
    plan = AnalysisPlan("Do not follow this link.")

    def request(messages):
        return json.dumps({"model": "m", "tools": tools, key: messages}).encode()

    def apply(raw):
        return plan_requests.project_request(raw, protocol=protocol, model="m", plan=plan)

    for invalid in ([], [*system, {"role": "system"}], [*system, {"role": "user", "content": {}}]):
        with pytest.raises(ValueError):
            apply(request(invalid))
    raw = request([*system, {"role": "user", "content": content}])
    result, selected = apply(raw)
    assert selected and plan.text in result.decode()
    assert json.loads(result)[key][:-1] == system
    monkeypatch.setattr(plan_requests, "_MAX_REQUEST", len(raw))
    with pytest.raises(ValueError):
        apply(raw)
    with pytest.raises(ValueError):
        apply(raw + b" ")


def test_submission_only_requires_a_previously_qualified_exact_definition(monkeypatch):
    submit = {"name": "submit_analysis", "description": "exact definition"}
    full = [submit, {"name": "file_read"}]
    monkeypatch.setitem(plan_requests._DECLARATIONS, "openai", plan_requests._digest(full))

    def project(tools, digest=None):
        body = {"model": "m", "tools": tools, "messages": [{}, {"role": "user", "content": "x"}]}
        return plan_requests.project_request(
            json.dumps(body).encode(),
            protocol="openai",
            model="m",
            plan=AnalysisPlan("private"),
            submission_digest=digest,
        )

    with pytest.raises(ValueError):
        project([submit])
    _, route = project(full)
    assert route.stage == "analysis"
    for changed in (
        [dict(submit, description="different")],
        [submit, submit],
        [submit, {"name": "other"}],
    ):
        with pytest.raises(ValueError):
            project(changed, route.submission_digest)
    body, final = project([submit], route.submission_digest)
    assert final.stage == "submission" and b"private" in body


def test_whole_short_plan_is_filtered_even_when_spacing_changes():
    result = {"markdown": "Echo: Top  claim", "status": "completed"}
    AnalysisPlan("Top claim").bind(result, delivered=True)
    assert "markdown" not in result and result["report_state"] == "filtered"
    assert result["plan"]["comparison"] == "unavailable"


def test_shared_assignment_without_independent_proof_collides_after_dlp(monkeypatch):
    from tests.test_review_analysis import _combined

    assignment = "EXAMPLE_REVIEW_TIMEOUT_SECONDS=1200"
    plan = AnalysisPlan(f"# Review plan\n\nUse `{assignment}` during the test.")
    report = f"| Setting | Observation |\n| --- | --- |\n| Timeout | `{assignment}` |"
    checks = review_analysis.AnalysisChecks()
    result = review_analysis.admit_analysis(
        _combined(report), requested=True, forbidden=(), checks=checks
    )
    assert result is not None and assignment in result["markdown"]
    plan.bind(result, delivered=True, checks=checks)
    assert "markdown" not in result and result["report_state"] == "filtered"
    assert result["report_filter"]["reason"] == "plan_quote"
    assert (checks.initial_dlp, checks.plan_quote) == ("admitted", "filtered")
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-job-material")
    signature = review_analysis.publication_digest(result, {"id": 8})
    edited = {**result, "report_filter": {"action": "withheld", "reason": "dlp"}}
    assert review_analysis.publication_verified(result, signature, {"id": 8})
    assert not review_analysis.publication_verified(edited, signature, {"id": 8})

    checks = review_analysis.AnalysisChecks()
    result = review_analysis.admit_analysis(
        _combined(report), requested=True, forbidden=(assignment,), checks=checks
    )
    assert result is not None
    plan.bind(result, delivered=True, checks=checks)
    assert result["report_filter"]["reason"] == "dlp"
    assert (checks.initial_dlp, checks.plan_quote) == ("filtered", "not_run")


@pytest.mark.parametrize(
    "quote",
    [
        "Private requirement",
        "first private claim has considerable length",
        "first private\nclaim has considerable length",
    ],
)
def test_plan_quotes_are_filtered_before_comparison(quote):
    plan = AnalysisPlan(
        "Private requirement\nThe first private claim has considerable length and more."
    )
    result = {"markdown": "Echo: " + quote, "status": "partial"}
    plan.bind(result, delivered=True)
    assert "markdown" not in result and result["report_state"] == "filtered"
    assert result["plan"]["comparison"] == "unavailable"
