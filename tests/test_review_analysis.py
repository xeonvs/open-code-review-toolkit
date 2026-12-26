"""Exercise the qualified native Analysis handoff and its private CLI boundary."""

import http.server
import json
import os
import stat
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from ocr_toolkit import cli, native_capabilities, preflight, review_analysis, review_runner
from ocr_toolkit.common.git import local_analysis_environment
from ocr_toolkit.posting.analysis_report import render
from ocr_toolkit.reporting.analysis_failure import AnalysisFailure, DispatchStop, PrimaryFailure
from ocr_toolkit.result_contract import parse_result_outcome
from ocr_toolkit.review_range import ReviewRange, admit_native_range
from tests.analysis_peer import source_probe
from tests.test_ocr_compat import load_script

RAW_MARKER = "Synthetic raw Analysis trace only."
REPORT_TEXT = "The example returns a different value."
FORBIDDEN_REPORT = "provider credential synthetic-model-access-token"


@pytest.mark.parametrize(
    "extra",
    [
        {"GIT_CONFIG_COUNT": "2"},
        {"GIT_CONFIG_COUNT": "+1"},
        {"GIT_CONFIG_COUNT": "01"},
        {"GIT_CONFIG_COUNT": "9" * 5000},
        {"GIT_CONFIG_PARAMETERS": "'core.ignorecase=true'"},
        {"GIT_CONFIG_KEY_1": "core.ignorecase"},
        {"GIT_CONFIG_KEY_0": "credential.helper"},
        {"GIT_CONFIG_KEY_0": "credential.https://forge.invalid.helper.other"},
        {"GIT_CONFIG_KEY_0": "http.https://forge.invalid.proxy"},
        {"GIT_CONFIG_KEY_0": "include.path"},
        {"GIT_CONFIG_KEY_0": "core.attributesFile"},
        {"GIT_CONFIG_KEY_0": "credential.https://forge.invalid.helper\n"},
        {
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_1": "diff.ignoreSubmodules",
            "GIT_CONFIG_VALUE_1": "all",
        },
    ],
)
def test_local_analysis_preserves_nontransport_or_ambiguous_batches(extra):
    source = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "credential.https://forge.invalid/repo.helper",
        "GIT_CONFIG_VALUE_0": "",
        **extra,
    }
    assert local_analysis_environment(source) == {
        **source,
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_ALLOW_PROTOCOL": "",
    }


def test_local_analysis_omits_only_complete_transport_batches_from_child():
    source = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "credential.https://forge.invalid:443/repo.helper",
        "GIT_CONFIG_VALUE_0": "synthetic",
        "GIT_INDEX_FILE": "custom-index",
        "GIT_ALLOW_PROTOCOL": "https",
    }
    original = source.copy()
    assert local_analysis_environment(source) == {
        "GIT_INDEX_FILE": "custom-index",
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_NO_LAZY_FETCH": "1",
    }
    assert source == original
    assert "GIT_CONFIG_COUNT" not in local_analysis_environment({"GIT_CONFIG_COUNT": "0"})
    del source["GIT_CONFIG_VALUE_0"]
    assert local_analysis_environment(source)["GIT_CONFIG_COUNT"] == "1"


def test_native_analysis_distinguishes_local_config_from_process_overrides(
    tmp_path, monkeypatch, qualified_native_ocr
):
    """Keep both Git settings constant and vary only how the child receives them."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if not native_capabilities.supports_native_capability(version, "analysis"):
        pytest.skip("This binary has no qualified Analysis handoff")
    compat = load_script()
    git_env = compat.execution._isolated_probe_environment(tmp_path / "git-home")
    repo, base, head = compat.execution._synthetic_repo(tmp_path, git_env)
    monkeypatch.chdir(repo)
    settings = [("diff.ignoreSubmodules", "all"), ("core.attributesFile", os.devnull)]
    overrides = {"GIT_CONFIG_COUNT": str(len(settings))}
    for index, (key, value) in enumerate(settings):
        compat.execution._run(["git", "config", "--local", key, value], cwd=repo, env=git_env)
        overrides[f"GIT_CONFIG_KEY_{index}"] = key
        overrides[f"GIT_CONFIG_VALUE_{index}"] = value
    (repo / "example.py").write_text("raise RuntimeError('live workspace')\n")

    observations = []

    inspect_source = source_probe("example.py", observations, REPORT_TEXT)

    transport = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.https://forge.invalid/project.followRedirects",
        "GIT_CONFIG_VALUE_0": "false",
    }
    mixed = {
        **overrides,
        "GIT_CONFIG_COUNT": "3",
        "GIT_CONFIG_KEY_2": transport["GIT_CONFIG_KEY_0"],
        "GIT_CONFIG_VALUE_2": transport["GIT_CONFIG_VALUE_0"],
    }
    for case, extra in (
        ("local", {}),
        ("override", overrides),
        ("unfiltered", transport),
        ("transport", transport),
        ("mixed", mixed),
    ):
        observations.clear()
        child = compat.execution._isolated_probe_environment(tmp_path / case)
        result = tmp_path / f"{case}.json"
        stderr = tmp_path / f"{case}.stderr"
        with compat.peer._stub_gateway(analysis_script=inspect_source) as gateway:
            child.update(
                OCR_LLM_URL=gateway,
                OCR_LLM_TOKEN="synthetic-token",
                OCR_LLM_MODEL="synthetic-model",
                OCR_LLM_PROTOCOL="openai",
                OCR_TELEMETRY_ENABLED="false",
                **extra,
            )
            code = review_runner.run_review(
                result,
                stderr,
                [
                    "--from",
                    base,
                    "--to",
                    head,
                    "--analysis",
                    "--format",
                    "json",
                    "--audience",
                    "agent",
                ],
                ocr_binary=str(Path(binary).resolve(strict=True)),
                child_environment=child
                if case in {"local", "unfiltered"}
                else local_analysis_environment(child),
            )
            stages = compat.peer._StubHandler.request_stages
        assert code == 0, stderr.read_text()[-2000:]
        payload = json.loads(result.read_text())
        assert admit_native_range(payload, ReviewRange(base, head)) == ReviewRange(base, head)
        admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
        assert admitted and "main" in stages
        if case in {"override", "unfiltered", "mixed"}:
            assert "analysis" not in stages and not observations
            assert admitted["status"] == "skipped" and admitted["reason"] == "git_view"
        else:
            assert stages.count("analysis") == 2
            (observed,) = observations
            assert "return 2" in observed and "live workspace" not in observed
            assert admitted["status"] == "completed"
            assert admitted["declared_completion"] == "partial"
            assert REPORT_TEXT in admitted["markdown"]


def test_native_analysis_keeps_a_missing_promisor_blob_local(
    tmp_path, monkeypatch, qualified_native_ocr
):
    """Run the actual Analysis reader against a partial clone with a measured remote."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    binary = str(Path(binary).resolve(strict=True))
    release = tuple(map(int, version.split(".")))
    if release < (1, 14, 6):
        pytest.skip("This control covers the adjacent partial-clone behavior change")
    compat = load_script()
    git_env = compat.execution._isolated_probe_environment(tmp_path / "git-home")
    run_git = compat.execution._run
    unseen = "analysis-context.txt"
    marker = "CONTENT_NOT_LOCAL_TO_THE_REVIEW"
    origin, base, head = compat.execution._synthetic_repo(
        tmp_path, git_env, context_files={unseen: marker + "\n"}
    )
    run_git(["git", "config", "uploadpack.allowFilter", "true"], cwd=origin, env=git_env)
    clone = tmp_path / "partial"
    run_git(
        ["git", "clone", "--no-checkout", "--filter=blob:none", origin.as_uri(), str(clone)],
        cwd=tmp_path,
        env=git_env,
    )
    stage = tmp_path / "local-object"
    for rev in (base, head):
        stage.write_text(run_git(["git", "show", f"{rev}:example.py"], cwd=origin, env=git_env))
        run_git(["git", "hash-object", "-w", str(stage)], cwd=clone, env=git_env)
    oid = run_git(["git", "rev-parse", f"{head}:{unseen}"], cwd=origin, env=git_env).strip()
    inventory = run_git(
        ["git", "rev-list", "--objects", "--all", "--missing=print"], cwd=clone, env=git_env
    )
    assert f"?{oid}" in inventory.splitlines()

    contacts = []
    responses = []

    class Promisor(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            contacts.append(self.path)
            self.send_error(404)

        def log_message(self, _format, *_args):
            pass

    def analysis_script(request):
        if not (
            received := [
                message.get("content")
                for message in request["messages"]
                if message.get("role") == "tool" and message.get("tool_call_id") == "missing-blob"
            ]
        ):
            return {
                "name": "file_read",
                "arguments": json.dumps({"side": "new", "file_path": unseen, "start_line": 1}),
            }, "missing-blob"
        responses.extend(received)
        return {
            "name": "submit_analysis",
            "arguments": json.dumps(
                {"markdown": "Source inspection was incomplete.", "declared_completion": "partial"}
            ),
        }, "partial-analysis"

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Promisor) as server:
        worker = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        worker.start()
        try:
            remote = f"http://127.0.0.1:{server.server_port}/source.git"
            run_git(["git", "remote", "set-url", "origin", remote], cwd=clone, env=git_env)
            attempt = subprocess.run(
                ["git", "cat-file", "-p", oid],
                cwd=clone,
                env=git_env,
                capture_output=True,
                check=False,
                timeout=10,
            )
            assert attempt.returncode != 0 and contacts
            contacts.clear()
            result, stderr = tmp_path / "native.json", tmp_path / "native.stderr"
            child = compat.execution._isolated_probe_environment(tmp_path / "review-home")
            monkeypatch.chdir(clone)
            with compat.peer._stub_gateway(analysis_script=analysis_script) as gateway:
                child.update(
                    OCR_LLM_URL=gateway,
                    OCR_LLM_TOKEN="synthetic-token",
                    OCR_LLM_MODEL="synthetic-model",
                    OCR_LLM_PROTOCOL="openai",
                    OCR_TELEMETRY_ENABLED="false",
                )
                arguments = [
                    "--from",
                    base,
                    "--to",
                    head,
                    "--analysis",
                    "--format",
                    "json",
                    "--audience",
                    "agent",
                ]
                if release >= (1, 14, 7):
                    direct = subprocess.run(
                        [binary, "review", *arguments],
                        cwd=clone,
                        env=child,
                        capture_output=True,
                        check=False,
                        timeout=30,
                    )
                    assert direct.returncode == 0, direct.stderr[-2000:]
                    assert len(responses) == 1
                    assert any(path.startswith("/source.git/info/refs") for path in contacts)
                    responses.clear()
                    contacts.clear()
                child["OCR_RAW_LOGGING"] = "true"
                code = review_runner.run_review(
                    result,
                    stderr,
                    arguments,
                    ocr_binary=binary,
                    child_environment=child,
                )
        finally:
            server.shutdown()
            worker.join(timeout=5)
    assert code == 0, stderr.read_text()[-2000:]
    assert not contacts
    assert len(responses) == 1 and "Error" in responses[0] and marker not in responses[0]
    assert not list(Path(child["HOME"]).rglob("raw.jsonl"))
    payload = json.loads(result.read_text())
    assert admit_native_range(payload, ReviewRange(base, head)) == ReviewRange(base, head)
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert admitted and admitted["declared_completion"] == "partial"
    assert parse_result_outcome(payload).kind == "clean"


@pytest.mark.parametrize("prefix", ["analysis ", ""])
def test_skipped_git_view_keeps_only_the_operator_explanation(prefix):
    payload = _combined()
    payload["analysis_meta"].update(
        execution_status="skipped",
        submission_accepted=False,
        errors=[
            f"{prefix}cannot reproduce the active Git view: GIT_CONFIG_COUNT is set",
            RAW_MARKER,
        ],
    )
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert admitted and admitted["reason"] == "git_view"
    assert "Git environment overrides" in review_analysis.describe(admitted)
    assert RAW_MARKER not in json.dumps(admitted) and "GIT_CONFIG_COUNT" not in json.dumps(admitted)


def _combined(markdown: str = REPORT_TEXT) -> dict:
    return {
        "schema_version": review_analysis.COMBINED_SCHEMA,
        "status": "complete",
        "review_status": "complete",
        "analysis": markdown,
        "analysis_raw": RAW_MARKER,
        "session_id": RAW_MARKER,
        "analysis_meta": {
            "schema_version": review_analysis.METADATA_SCHEMA,
            "execution_status": "completed",
            "submission_accepted": True,
            "declared_completion": "partial",
            "usage": {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6},
            "artifact_dir": RAW_MARKER,
            "scope": [{"path": RAW_MARKER}],
        },
    }


@pytest.mark.parametrize(
    ("stop", "errors", "code", "label"),
    [
        ("token_budget", [], "token_budget", "Analysis token budget reached"),
        ("max_rounds", [], "max_rounds", "round limit reached"),
        ("empty_rounds", [], "empty_rounds", "too many empty rounds"),
        ("compression", [], "compression", "context compression limit reached"),
        ("none", ["analysis timed out"], "timeout", "Analysis timed out"),
        ("preparation", ["analysis was canceled"], "cancelled", "Analysis was cancelled"),
        (
            "none",
            ["analysis token budget exhausted"],
            "token_budget",
            "Analysis token budget reached",
        ),
        (
            "token_budget",
            ["analysis token budget exhausted"],
            "token_budget",
            "Analysis token budget reached",
        ),
    ],
)
def test_partial_stop_is_closed_and_bound_to_report(stop, errors, code, label, monkeypatch):
    payload = _combined()
    payload["analysis_meta"].update(
        execution_status="partial", stop_reason=stop, errors=errors, declared_completion="complete"
    )
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert payload == {"status": "complete"}
    assert admitted and admitted["stop_reason"] == code
    assert "errors" not in admitted and RAW_MARKER not in json.dumps(admitted)
    expected = f"partial, {label}, declared complete"
    assert expected in review_analysis.markdown_section(admitted)
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-current-job-token")
    digest = review_analysis.publication_digest(admitted, "revision")
    assert review_analysis.publication_verified(admitted, digest, "revision")
    assert label in render(admitted, "a" * 40, emoji=True)
    del admitted["stop_reason"]
    assert not review_analysis.publication_verified(admitted, digest, "revision")


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"stop_reason": RAW_MARKER},
        {"stop_reason": [RAW_MARKER]},
        {"stop_reason": "none"},
        {"stop_reason": "timeout"},
        {"errors": RAW_MARKER},
        {"errors": [None]},
        {"errors": ["analysis timed out " + RAW_MARKER]},
        {"errors": ["analysis timed out", "analysis was canceled"]},
        {"stop_reason": "max_rounds", "errors": ["analysis timed out"]},
        {"stop_reason": RAW_MARKER, "errors": ["analysis was canceled"]},
    ],
)
def test_unknown_partial_stop_never_uses_usage_or_native_prose(fields):
    payload = _combined()
    payload["analysis_meta"].update(execution_status="partial", **fields)
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert admitted and "stop_reason" not in admitted
    assert RAW_MARKER not in json.dumps(admitted)
    report = review_analysis.markdown_section(admitted, budget=1)
    assert "Usage exceeded the soft budget" in report
    assert "stop reason unavailable" in report
    assert "token budget reached" not in report
    assert RAW_MARKER not in review_analysis.describe({**admitted, **fields})


def test_partial_stop_survives_filtered_text_but_never_follows_declared_completion():
    payload = _combined(FORBIDDEN_REPORT)
    payload["analysis_meta"].update(execution_status="partial", stop_reason="max_rounds")
    admitted = review_analysis.admit_analysis(
        payload, requested=True, forbidden=(FORBIDDEN_REPORT,)
    )
    assert admitted and "markdown" not in admitted
    assert (
        review_analysis.describe(admitted) == "partial, round limit reached, declared partial, "
        "Analysis report text withheld by data protection checks"
    )
    payload = _combined()
    payload["analysis_meta"]["stop_reason"] = "max_rounds"
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert admitted and "stop_reason" not in admitted
    assert review_analysis.describe(admitted) == "completed, declared partial"


@pytest.mark.parametrize(
    ("flag", "expected"),
    [("--analysis", True), ("--analysis=false", False)],
)
def test_analysis_option_forms_keep_model_only_flags_out_of_review_args(flag, expected):
    review_args, options = review_analysis.extract_options(
        ["--from", "base", flag, "--analysis-max-tokens-budget=42", "--to", "head"],
        {"OCR_ANALYSIS": "false", "OCR_ANALYSIS_MAX_TOKENS_BUDGET": "10"},
    )
    assert options.enabled is expected
    assert options.budget == 42
    assert review_args == ["--from", "base", "--to", "head"]


@pytest.mark.parametrize(
    ("flags", "environment", "expected"),
    [
        ([], {}, []),
        (["--analysis-max-tokens-budget", "100000"], {}, []),
        (["--analysis"], {}, ["--analysis", "--analysis-max-tokens-budget", "100000"]),
        ([], {"OCR_ANALYSIS": "true"}, ["--analysis", "--analysis-max-tokens-budget", "100000"]),
        (
            ["--analysis", "--analysis-max-tokens-budget=0"],
            {},
            ["--analysis", "--analysis-max-tokens-budget", "0"],
        ),
        (
            ["--analysis"],
            {"OCR_ANALYSIS_MAX_TOKENS_BUDGET": "0"},
            ["--analysis", "--analysis-max-tokens-budget", "0"],
        ),
    ],
)
def test_analysis_default_and_explicit_unlimited_leave_primary_budget_alone(
    flags, environment, expected
):
    primary = ["--max-tokens-budget", "0"]
    remaining, options = review_analysis.extract_options([*flags, *primary], environment)
    assert remaining == primary
    assert options.native_args() == expected


def test_explicit_opt_out_keeps_configured_budget_out_of_native_execution():
    remaining, options = review_analysis.extract_options(
        ["--analysis=false", "--commit", "HEAD"],
        {"OCR_ANALYSIS": "true", "OCR_ANALYSIS_MAX_TOKENS_BUDGET": "20000"},
    )
    assert remaining == ["--commit", "HEAD"]
    assert options.native_args() == []


@pytest.mark.parametrize(
    ("arguments", "environment"),
    [(["--analysis=invalid"], {}), ([], {"OCR_ANALYSIS": "sometimes"})],
)
def test_unknown_analysis_modes_do_not_enable_spending(arguments, environment):
    with pytest.raises(ValueError, match="OCR_ANALYSIS"):
        review_analysis.extract_options(arguments, environment)


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("toolkit_analysis", "reserved Analysis field"),
        ("analysis_raw", "unsolicited native Analysis"),
        ("analysis_meta", "unsolicited native Analysis"),
    ],
)
def test_ordinary_review_rejects_injected_analysis_fields(field, message):
    payload = {"status": "complete", field: RAW_MARKER}
    with pytest.raises(ValueError, match=message):
        review_analysis.admit_analysis(payload, requested=False, forbidden=())


@pytest.mark.parametrize("body", [None, "", {"raw": RAW_MARKER}])
def test_missing_report_does_not_invent_completion_or_token_counts(body, monkeypatch):
    payload = _combined()
    payload["analysis"] = body
    meta = payload["analysis_meta"]
    del meta["usage"]
    meta["declared_completion"] = RAW_MARKER
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert admitted == {"status": "completed", "report_state": "unavailable"}
    assert payload == {"status": "complete"}
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-current-job-token")
    digest = review_analysis.publication_digest(admitted, "revision")
    assert review_analysis.publication_verified(admitted, digest, "revision")
    section = render(admitted, "a" * 40, emoji=False)
    assert "Completed" in section
    assert "No report text available." in section
    assert RAW_MARKER not in section


def test_publication_rechecks_body_and_binds_job_revision_and_content(monkeypatch):
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-current-job-token")
    value = {"status": "partial", "markdown": REPORT_TEXT}
    digest = review_analysis.publication_digest(value, "revision")
    assert review_analysis.publication_verified(value, digest, "revision")
    assert REPORT_TEXT in render(value, "a" * 40, emoji=False)
    assert not review_analysis.publication_verified(value, digest, "different-revision")
    value["markdown"] = RAW_MARKER + "x" * 64001
    assert not review_analysis.publication_verified(value, digest, "revision")
    oversized = review_analysis.publication_digest(value, "revision")
    assert review_analysis.publication_verified(value, oversized, "revision")
    section = render(value, "a" * 40, emoji=False)
    assert "Report text filtered at publication." in section
    assert RAW_MARKER not in section
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-next-job-token")
    assert not review_analysis.publication_verified(value, oversized, "revision")


def test_unknown_status_cannot_supply_a_report_heading():
    report = review_analysis.markdown_section({"status": RAW_MARKER})
    assert "Status: unavailable" in report
    assert RAW_MARKER not in report


@pytest.mark.parametrize("value", ["", "-1", "1.5", "9223372036854775808"])
def test_analysis_rejects_invalid_budget(value):
    with pytest.raises(ValueError, match="non-negative 64-bit integer"):
        review_analysis.extract_options(["--analysis-max-tokens-budget", value], {})


@pytest.mark.parametrize("field", ["execution_status", "submission_accepted", "schema_version"])
def test_invalid_analysis_metadata_degrades_without_reclassifying_review(field):
    payload = _combined()
    payload["analysis_meta"][field] = {"raw": RAW_MARKER}
    assert review_analysis.admit_analysis(payload, requested=True, forbidden=()) == {
        "status": "unavailable"
    }
    assert payload == {"status": "complete"}


def test_analysis_review_status_mismatch_rejects_result():
    payload = _combined()
    payload["review_status"] = "skipped"
    with pytest.raises(ValueError, match="primary review outcome"):
        review_analysis.admit_analysis(payload, requested=True, forbidden=())


@pytest.mark.parametrize(
    "counts",
    [
        {"total_tokens": True},
        {"input_tokens": 2**63},
        {"input_tokens": 6, "total_tokens": 5},
        {"input_tokens": 4, "output_tokens": 3, "total_tokens": 6},
    ],
)
def test_invalid_analysis_usage_is_omitted(counts):
    payload = _combined()
    payload["analysis_meta"]["usage"] = counts
    assert review_analysis.admit_analysis(payload, requested=True, forbidden=()) == {
        "status": "completed",
        "declared_completion": "partial",
        "markdown": REPORT_TEXT,
    }


@pytest.mark.parametrize("count", [None, False, -1, 2**63, "100", "private text"])
def test_missing_cost_is_never_zero_or_a_budget_exhaustion(count):
    text = review_analysis.markdown_section(
        {"status": "partial", "usage": {"total_tokens": count}}, budget=10
    )
    assert "usage is unknown" in text and "Provider cost is unknown" in text
    assert "exceeded" not in text and "private text" not in text


@pytest.mark.parametrize("budget", [0, 5, 6, 7])
def test_analysis_accounting_observes_only_verified_overshoot(budget):
    value = review_analysis.admit_analysis(_combined(), requested=True, forbidden=())
    text = review_analysis.markdown_section(value, budget=budget)
    assert "usage is 6" in text
    assert ("unlimited" in text) is (budget == 0)
    assert ("exceeded" in text) is (budget == 5)


@pytest.mark.parametrize("mode", ["auto", "advice"])
def test_local_policy_is_never_an_implicit_environment_trigger(mode):
    option = "--analysis=" + mode
    with pytest.raises(ValueError, match="local"):
        review_analysis.extract_options([option], {})
    with pytest.raises(ValueError, match="OCR_ANALYSIS"):
        review_analysis.extract_options([], {"OCR_ANALYSIS": mode}, local=True)
    with pytest.raises(ValueError, match="at most once"):
        review_analysis.extract_options([option, "--analysis"], {}, local=True)
    _, default = review_analysis.extract_options([option], {}, local=True)
    assert default.policy == mode and default.budget == 100_000 and not default.native_args()
    if mode == "auto":
        with pytest.raises(ValueError, match="positive"):
            review_analysis.extract_options(
                [option], {"OCR_ANALYSIS_MAX_TOKENS_BUDGET": "0"}, local=True
            )
    remaining, settings = review_analysis.extract_options(
        [option, "--commit", "HEAD"],
        {"OCR_ANALYSIS": "true", "OCR_ANALYSIS_MAX_TOKENS_BUDGET": "1200"},
        local=True,
    )
    assert settings.budget == 1200 and settings.policy == mode
    assert remaining == ["--commit", "HEAD"] and not settings.native_args()


@pytest.mark.parametrize("mode", ["off", "on", "true", "false"])
def test_local_explicit_boolean_overrides_environment(mode):
    enabled = mode in {"on", "true"}
    _, settings = review_analysis.extract_options(
        ["--analysis=" + mode], {"OCR_ANALYSIS": str(not enabled)}, local=True
    )
    assert settings.enabled is enabled and settings.policy is None


@pytest.mark.parametrize(
    ("exit_code", "classification", "reserved", "retained"),
    [
        (1, "provider", "", True),
        (1, "budget", "", False),
        (2, "provider", "", False),
        (1, "provider", "_ocr_toolkit", False),
        (1, "provider", "toolkit_analysis", False),
        (1, "provider", "analysis_raw", False),
    ],
)
def test_nonzero_handoff_requires_native_operational_partial_coverage(
    tmp_path, exit_code, classification, reserved, retained
):
    payload = {
        "status": "partial",
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "partial",
            "coverage": {
                "selected": [{"item_id": "done"}, {"item_id": "failed"}],
                "completed": [{"item_id": "done"}],
                "failed": [{"item_id": "failed", "classification": classification}],
                "reused": [],
                "waived": [],
            },
        },
    }
    assert parse_result_outcome(payload).operational_partial is (classification != "budget")
    if reserved:
        payload[reserved] = RAW_MARKER
    result = tmp_path / "native-result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")
    assert (
        review_runner._failed_review_result_is_partial(
            result, exit_code=exit_code, analysis_requested=False
        )
        is retained
    )
    assert result.exists() is retained


def _terminal_failure(classification="budget"):
    payload = _combined()
    payload.update(
        status="failed",
        review_status="failed",
        message=RAW_MARKER,
        summary={"budget_exceeded": classification == "budget"},
        manifest={
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "failed",
            "coverage": {
                "selected": [{"item_id": "a", "path": RAW_MARKER}],
                "completed": [],
                "failed": [
                    {"item_id": "a", "classification": classification, "reason": RAW_MARKER}
                ],
                "reused": [],
                "waived": [],
            },
        },
    )
    return payload


@pytest.mark.parametrize(
    ("classification", "run", "reason"),
    [
        ("budget", None, PrimaryFailure.BUDGET),
        ("budget", "timeout", PrimaryFailure.MIXED),
        ("provider", None, PrimaryFailure.PROVIDER),
        ("configuration", "configuration", PrimaryFailure.CONFIGURATION),
        ("input", None, PrimaryFailure.INPUT),
        ("timeout", None, PrimaryFailure.TIMEOUT),
        ("panic", None, PrimaryFailure.INTERNAL),
        ("cancelled", None, PrimaryFailure.CANCELLED),
        ("unknown", None, PrimaryFailure.UNAVAILABLE),
    ],
)
def test_local_analysis_failure_keeps_only_closed_diagnostics(
    tmp_path, classification, run, reason
):
    payload = _terminal_failure(classification)
    if run:
        payload["manifest"]["run_failure"] = {"classification": run, "reason": RAW_MARKER}
    result = tmp_path / "native.json"
    result.write_text(json.dumps(payload))
    state = review_runner.ReviewRunState(local=True)
    assert not review_runner._failed_review_result_is_partial(
        result, exit_code=1, analysis_requested=True, state=state
    )
    assert not result.exists() and not state.result_admitted
    assert state.analysis_failure == AnalysisFailure(1, reason)
    assert RAW_MARKER not in repr(state.analysis_failure)


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "malformed",
        "reserved",
        "schema",
        "status",
        "partition",
        "flag",
        "duplicate",
        "too-large",
        "exit",
        "ci",
        "ordinary",
        "run-only",
    ],
)
def test_local_analysis_does_not_infer_a_budget_stop(tmp_path, case):
    payload = _terminal_failure()
    result = tmp_path / "native.json"
    if case == "reserved":
        payload["toolkit_analysis"] = {"status": "completed"}
    if case == "schema":
        payload["schema_version"] = RAW_MARKER
    if case == "status":
        payload["review_status"] = "partial"
    if case == "partition":
        payload["manifest"]["coverage"]["completed"] = [{"item_id": "a"}]
    if case == "flag":
        payload["summary"]["budget_exceeded"] = False
    if case == "run-only":
        payload["manifest"]["coverage"] = {key: [] for key in payload["manifest"]["coverage"]}
        payload["manifest"]["run_failure"] = {"classification": "internal"}
        payload["summary"]["budget_exceeded"] = False
    if case == "too-large":
        with result.open("wb") as stream:
            stream.truncate(23_000_000)
    elif case == "malformed":
        result.write_text(RAW_MARKER)
    elif case == "duplicate":
        result.write_text('{"status":"failed",' + json.dumps(payload)[1:])
    elif case != "missing":
        result.write_text(json.dumps(payload))
    state = review_runner.ReviewRunState(local=case != "ci")
    code = 2 if case == "exit" else 1
    assert not review_runner._failed_review_result_is_partial(
        result, exit_code=code, analysis_requested=case != "ordinary", state=state
    )
    assert not result.exists()
    if case in {"ci", "ordinary"}:
        assert state.analysis_failure is None
    else:
        reason = {"too-large": PrimaryFailure.TOO_LARGE, "run-only": PrimaryFailure.INTERNAL}.get(
            case, PrimaryFailure.UNAVAILABLE
        )
        assert state.analysis_failure == AnalysisFailure(code, reason)


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "absent",
        "other",
        "duplicate",
        "mismatch",
        "malformed",
        "bad-sum",
        "under",
        "suffix",
        "oversize",
        "non-text",
        "other-stop",
    ],
)
def test_dispatch_estimate_requires_an_exact_consistent_budget_warning(tmp_path, case):
    payload = _terminal_failure()
    if case != "other-stop":
        payload["manifest"]["coverage"]["failed"][0]["reason"] = (
            "aggregate token budget reached before dispatch completed"
        )
    message = "stopped dispatch: used 10 tokens + group estimate 26000 = projected 26010 exceeds budget 25000"
    warning = {
        "type": "token_budget_reached",
        "file": RAW_MARKER,
        "message": {
            "malformed": RAW_MARKER,
            "bad-sum": message.replace("26010", "26011"),
            "under": message.replace("260", "240"),
            "suffix": message + RAW_MARKER,
            "oversize": message.replace("26000", "1" * 1000),
            "non-text": [RAW_MARKER],
        }.get(case, message),
    }
    payload["warnings"] = {
        "absent": None,
        "duplicate": [warning, warning],
        "other": [{"type": "other"}],
    }.get(case, [warning])
    result = tmp_path / "native.json"
    result.write_text(json.dumps(payload))
    state = review_runner.ReviewRunState(
        local=True, primary_budget="5" if case == "mismatch" else "25000"
    )
    assert not review_runner._failed_review_result_is_partial(
        result, exit_code=1, analysis_requested=True, state=state
    )
    assert not result.exists()
    assert state.analysis_failure == AnalysisFailure(
        1, DispatchStop(10, 26000, 25000) if case == "valid" else PrimaryFailure.BUDGET
    )
    text = state.analysis_failure.summary()
    assert RAW_MARKER not in text and message not in text
    assert ("26,000" in text and "25,000" in text) == (case == "valid")


@pytest.mark.parametrize(
    ("markdown", "exit_code", "partial", "expected_exit"),
    [
        (REPORT_TEXT, 0, False, 0),
        (FORBIDDEN_REPORT, 0, False, 0),
        ("x" * 64001, 0, False, 0),
        (REPORT_TEXT, 1, True, 1),
        (REPORT_TEXT, 0, True, 2),
        (REPORT_TEXT, 1, False, 1),
        ("primary budget", 1, False, 1),
        ("cleanup after probe exception", 1, False, 2),
        ("process cancellation during cleanup", 0, False, 2),
        ("provider reason write failed", 1, False, 2),
    ],
)
def test_analysis_cli_runs_plain_preview_and_delivers_only_admitted_private_markdown(
    tmp_path, monkeypatch, capsys, markdown, exit_code, partial, expected_exit
):
    compat = load_script()
    git_environment = compat.execution._isolated_probe_environment(tmp_path / "git-home")
    repo, base, head = compat.execution._synthetic_repo(tmp_path, git_environment)
    monkeypatch.chdir(repo)

    if markdown == "cleanup after probe exception":

        def unexpected_probe_failure(*args, **kwargs):
            raise review_runner.ReviewRunnerError("synthetic inspection failed")

        monkeypatch.setattr(
            review_runner, "_failed_review_result_is_partial", unexpected_probe_failure
        )
    previous_home = os.environ.get("HOME")
    monkeypatch.setenv("OCR_HOME", str(tmp_path / "persistent-native-store"))
    if markdown == "process cancellation during cleanup":
        import io
        import signal
        import threading

        from ocr_toolkit.review_progress import ReviewProgress

        monkeypatch.setattr(
            review_runner, "ReviewProgress", lambda _stream: ReviewProgress(io.StringIO())
        )
        monkeypatch.setenv("OCR_REVIEW_PROGRESS", "true")
        remove_artifacts = review_runner._remove_ephemeral_review_artifacts

        def cancel_during_cleanup(artifacts):
            if os.environ.get("HOME") != previous_home:
                assert any(t.name == "ocr-review-progress" for t in threading.enumerate())
                os.kill(os.getpid(), signal.SIGTERM)
            remove_artifacts(artifacts)

        monkeypatch.setattr(
            review_runner, "_remove_ephemeral_review_artifacts", cancel_during_cleanup
        )
    if markdown == "provider reason write failed":
        write = review_runner.write_private_bytes

        def fail_public_result(path, content):
            if path == tmp_path / "result.json":
                raise OSError("disk full")
            write(path, content)

        monkeypatch.setattr(review_runner, "write_private_bytes", fail_public_result)
    combined = _combined(markdown)
    combined.update(
        status="skipped",
        review_status="skipped",
        comments=[],
        tool_calls={"total": 0, "by_tool": {}},
        manifest={
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "skipped",
            "input": {
                "mode": "range",
                "requested_from": base,
                "requested_head": head,
                "resolved_base": base,
                "resolved_head": head,
                "exact_range": f"{base}..{head}",
            },
            "coverage": {
                key: [] for key in ("selected", "completed", "failed", "reused", "waived")
            },
        },
    )
    if partial:
        combined.update(status="partial", review_status="partial")
        combined["manifest"]["terminal_state"] = "partial"
        combined["manifest"]["coverage"].update(
            selected=[{"item_id": "done"}, {"item_id": "unreviewed"}],
            completed=[{"item_id": "done"}],
            failed=[{"item_id": "unreviewed", "classification": "provider"}],
        )
        combined["tool_calls"] = {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}}
    if markdown == "primary budget":
        combined = _terminal_failure()
    elif exit_code == 1 and not partial:
        from tests.test_provider_failure import _error_attempt, _request, _result

        combined["retry_report"] = _result(
            [
                _request(
                    "failed",
                    [_error_attempt(status=401, error_class="authentication", phase="http")],
                )
            ]
        )["retry_report"]
    payload = tmp_path / "native.json"
    payload.write_text(json.dumps(combined), encoding="utf-8")
    calls_path = tmp_path / "process.jsonl"
    binary = tmp_path / "ocr"
    binary.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "if args == ['--version']:\n"
        "    print('Open Code Review 1.14.2')\n"
        "    raise SystemExit(0)\n"
        "home = Path(os.environ['HOME'])\n"
        f"with open({str(calls_path)!r}, 'a', encoding='utf-8') as calls:\n"
        "    print(json.dumps({'args': args, 'home': str(home), 'leaked_env': "
        "any(key in os.environ for key in ('OCR_ANALYSIS', 'OCR_ANALYSIS_MAX_TOKENS_BUDGET', "
        "'OCR_RAW_LOGGING', 'OCR_HOME', 'GIT_CONFIG_COUNT', 'GIT_CONFIG_KEY_0', 'GIT_CONFIG_VALUE_0')), "
        "'git_fetch': [os.environ.get('GIT_NO_LAZY_FETCH'), os.environ.get('GIT_ALLOW_PROTOCOL')]}), "
        "file=calls)\n"
        "if '--preview' in args:\n"
        "    print('{\"files\": []}')\n"
        "else:\n"
        "    session = home / '.opencodereview' / 'sessions' / 'synthetic' / 'analysis'\n"
        "    session.mkdir(parents=True)\n"
        f"    session.joinpath('trace.log').write_text({RAW_MARKER!r})\n"
        f"    if {partial!r}:\n"
        "        from ocr_toolkit.evidence.actions import record_action\n"
        "        from ocr_toolkit.evidence.artifacts import repository_artifacts\n"
        "        receipt = repository_artifacts().action_receipt\n"
        "        record_action(receipt, 'summary')\n"
        "        record_action(receipt, 'summary', completed=True)\n"
        f"    print(Path({str(payload)!r}).read_text())\n"
        f"    print({RAW_MARKER!r}, file=sys.stderr)\n"
        f"    raise SystemExit({exit_code})\n",
        encoding="utf-8",
    )
    binary.chmod(0o700)
    monkeypatch.setattr(preflight, "SUPPORTED_OCR_VERSIONS", ("1.14.2",))
    monkeypatch.setitem(native_capabilities._QUALIFIED_HANDOFFS, "1.14.2", frozenset({"analysis"}))
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("OCR_LLM_URL", "https://model.example.invalid/v1")
    monkeypatch.setenv("OCR_LLM_TOKEN", "synthetic-model-access-token")
    monkeypatch.setenv("OCR_LLM_MODEL", "synthetic-model")
    monkeypatch.setenv("OCR_LLM_PROTOCOL", "openai")
    monkeypatch.setenv("OCR_ANALYSIS", "true")
    monkeypatch.setenv("OCR_ANALYSIS_MAX_TOKENS_BUDGET", "30")
    monkeypatch.setenv("OCR_RAW_LOGGING", "true")
    monkeypatch.setenv("GIT_NO_LAZY_FETCH", "0")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "https")
    for name in tuple(os.environ):
        if (
            name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
            or name == "GIT_CONFIG_PARAMETERS"
        ):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "credential.https://forge.invalid/repo.helper")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "synthetic")
    startup = []
    real_startup = review_runner.verify_startup

    def observe_startup(composition, artifacts, cwd, environment):
        startup.append({key for key in environment if key.startswith("GIT_CONFIG_")})
        assert environment["GIT_ALLOW_PROTOCOL"] == ""
        assert environment["GIT_NO_LAZY_FETCH"] == "1"
        return real_startup(composition, artifacts, cwd, environment)

    monkeypatch.setattr(review_runner, "verify_startup", observe_startup)
    monkeypatch.setenv("OCR_DLP_ENABLED", "false")
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")

    result, stderr, debug = (tmp_path / name for name in ("result.json", "stderr.log", "debug"))
    assert (
        cli.main(
            [
                "review",
                "--local",
                "--analysis",
                "--analysis-max-tokens-budget",
                "40",
                "--result",
                str(result),
                "--stderr",
                str(stderr),
                "--debug-dir",
                str(debug),
                "--",
                "--from",
                base,
                "--to",
                head,
            ]
        )
        == expected_exit
    )
    assert os.environ.get("HOME") == previous_home
    assert os.environ["OCR_HOME"] == str(tmp_path / "persistent-native-store")
    assert os.environ["GIT_CONFIG_VALUE_0"] == "synthetic"
    assert len(startup) == 1
    assert startup[0].isdisjoint({"GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"})
    preview, review = (json.loads(line) for line in calls_path.read_text().splitlines())
    assert preview["args"][-1] == "--preview"
    assert review["args"] == [
        *preview["args"][:-1],
        "--analysis",
        "--analysis-max-tokens-budget",
        "40",
    ]
    assert not (preview["leaked_env"] or review["leaked_env"])
    assert preview["git_fetch"] == ["1", ""]
    assert review["git_fetch"] == ["1", ""]
    assert preview["home"] == review["home"] and not Path(review["home"]).exists()
    serialized = result.read_text(encoding="utf-8") if result.exists() else ""
    if exit_code == int(partial) and expected_exit == exit_code:
        admitted = json.loads(serialized)
        analysis = {
            "status": "completed",
            "declared_completion": "partial",
            "usage": {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6},
        }
        assert admitted["toolkit_analysis"] == {
            "budget": 40,
            **analysis,
            **(
                {"markdown": REPORT_TEXT}
                if markdown == REPORT_TEXT
                else {
                    "report_state": "filtered",
                    "report_filter": {
                        "action": "withheld",
                        "reason": "dlp"
                        if markdown == FORBIDDEN_REPORT
                        else "verification_incomplete",
                    },
                }
            ),
        }
        assert admitted["status"] == ("partial" if partial else "skipped")
        assert not {"analysis", "analysis_raw", "analysis_meta", "session_id"} & admitted.keys()
    elif markdown == "primary budget":
        assert not serialized
    elif expected_exit == 1 and not partial:
        from ocr_toolkit.provider_failure import (
            CLOSED_PROVIDER_FAILURE_SCHEMA,
            ProviderFailureReason,
            provider_failure_reason,
        )

        assert json.loads(serialized) == {
            "schema_version": CLOSED_PROVIDER_FAILURE_SCHEMA,
            "reason": "authentication",
        }
        assert (
            provider_failure_reason(json.loads(serialized)) == ProviderFailureReason.AUTHENTICATION
        )
    else:
        assert not serialized
    if markdown == "provider reason write failed":
        assert not result.exists()
    else:
        assert stat.S_IMODE(result.stat().st_mode) == 0o600
    assert stderr.read_bytes() == b""
    assert RAW_MARKER not in serialized and FORBIDDEN_REPORT not in serialized
    journal = json.loads((debug / "journal.json").read_text())
    if exit_code == int(partial) and expected_exit == exit_code:
        expected_check = {
            REPORT_TEXT: ("admitted", None),
            FORBIDDEN_REPORT: ("filtered", "secret"),
        }.get(markdown, ("incomplete", "limit"))
        assert journal["analysis_checks"] == {
            "initial_dlp": expected_check[0],
            "initial_dlp_reason": expected_check[1],
            "plan_quote": "not_run",
            "final_dlp": "not_run",
            "final_dlp_reason": None,
            "omitted_units": 0,
        }
    assert journal["artifacts"]["raw-result.json"]["status"] == "not-run"
    assert journal["artifacts"]["raw-stderr.log"]["status"] == "not-run"
    assert not (debug / "safe-result.json").exists()
    if expected_exit in (0, 1) and markdown == REPORT_TEXT and (exit_code == 0 or partial):
        assert REPORT_TEXT in Path(str(result) + ".md").read_text()
    output = capsys.readouterr()
    if expected_exit == 1 and not partial:
        for text in (
            output.out,
            Path(str(result) + ".md").read_text(),
            (debug / "summary.md").read_text(),
        ):
            assert "Exit code 1." in text
            assert RAW_MARKER not in text and REPORT_TEXT not in text
            if markdown == "primary budget":
                assert "stopped at the primary review token budget" in text
                assert "primary budget" not in text
                assert "--max-tokens-budget" in text
            else:
                assert "provider failure (`authentication`)" in text
    for text in (output.out, output.err, (debug / "summary.md").read_text()):
        assert RAW_MARKER not in text and REPORT_TEXT not in text and FORBIDDEN_REPORT not in text


def test_wrapper_preserves_duplicate_budget_for_validation(tmp_path, monkeypatch, capsys):
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "git-home")
    repo, base, head = compat.execution._synthetic_repo(tmp_path, env)
    monkeypatch.chdir(repo)
    code = cli.main(
        [
            "review",
            "--result",
            str(tmp_path / "result"),
            "--stderr",
            str(tmp_path / "stderr"),
            "--analysis-max-tokens-budget",
            "100",
            "--analysis-max-tokens-budget",
            "0",
            "--",
            "--from",
            base,
            "--to",
            head,
        ]
    )
    assert code == 2
    assert "at most once" in capsys.readouterr().err


def test_signal_guard_outlives_raw_analysis_files():
    import signal

    previous = signal.getsignal(signal.SIGTERM)
    with pytest.raises(review_runner.ReviewRunnerError, match="interrupted"):
        with review_runner._analysis_directory() as directory:
            (directory / "stderr").write_text(RAW_MARKER)
            signal.raise_signal(signal.SIGTERM)
    assert not directory.exists()
    assert signal.getsignal(signal.SIGTERM) is previous


def test_invalid_numeric_result_becomes_a_closed_handoff_failure(tmp_path):
    from ocr_toolkit.ocr_result import OcrResultMalformed, inspect_ocr_result

    path = tmp_path / "native.json"
    path.write_text('{"bad":' + "9" * 5000 + "}")
    with pytest.raises(OcrResultMalformed):
        inspect_ocr_result(path)
    assert not review_runner._failed_review_result_is_partial(
        path, exit_code=1, analysis_requested=True
    )
    assert not path.exists()


def test_optional_analysis_yields_bytes_to_primary(tmp_path, monkeypatch):
    from ocr_toolkit.mcp_config import MCPCapability, MCPComposition
    from tests.test_review_runner import (
        BUILTIN_EVIDENCE_TOOLS,
        DEFAULT_IDENTITY,
        SUMMARY_ACTION_COUNTS,
        complete_review_payload,
    )

    path = tmp_path / "native.json"
    primary = complete_review_payload(
        tool_calls={"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}}
    )
    composition = MCPComposition(
        {}, (MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),), (), ()
    )

    def finalize(analysis):
        review_runner._finalize_ocr_result(
            path,
            composition,
            DEFAULT_IDENTITY,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
            ocr_exit_code=0,
            analysis_requested=analysis,
        )

    path.write_text(json.dumps(primary))
    finalize(False)
    expected = path.read_bytes()
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", str(len(expected)))
    path.write_text(
        json.dumps({**primary, **_combined(), "analysis_raw": "x" * (len(expected) + 1)})
    )
    assert path.stat().st_size > len(expected)
    finalize(True)
    assert path.read_bytes() == expected


def test_non_analysis_partial_probe_discards_unreadable_result(tmp_path, monkeypatch):
    path = tmp_path / "result"
    path.write_text(RAW_MARKER)

    def unreadable(*a, **kw):
        raise OSError("result unreadable")

    monkeypatch.setattr(review_runner, "inspect_ocr_result", unreadable)
    assert not review_runner._failed_review_result_is_partial(
        path, exit_code=1, analysis_requested=False
    )
    assert not path.exists()


def test_operational_partial_analysis_native_result_has_a_separate_input_budget(
    tmp_path, monkeypatch
):
    native = _combined()
    native.update(
        status="partial",
        review_status="partial",
        analysis_raw="x" * 5000,
        manifest={
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "partial",
            "coverage": {
                "selected": [{"item_id": "one"}, {"item_id": "two"}],
                "completed": [{"item_id": "one"}],
                "reused": [],
                "waived": [],
                "failed": [{"item_id": "two", "classification": "provider"}],
            },
        },
    )
    path = tmp_path / "native.json"
    path.write_text(json.dumps(native))
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", "2000")
    assert review_runner._failed_review_result_is_partial(
        path, exit_code=1, analysis_requested=True
    )


@pytest.mark.parametrize(
    ("stop", "errors", "reason"),
    [
        ("max_rounds", [], "max_rounds"),
        ("none", ["analysis timed out"], "timeout"),
        ("none", [RAW_MARKER], None),
    ],
)
def test_failed_analysis_keeps_only_verified_stop_reason(stop, errors, reason):
    payload = _combined(RAW_MARKER)
    payload["analysis_meta"].update(
        execution_status="failed", submission_accepted=False, stop_reason=stop, errors=errors
    )
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert admitted and admitted.get("stop_reason") == reason
    assert RAW_MARKER not in json.dumps(admitted)
    assert ("stop reason unavailable" in review_analysis.markdown_section(admitted)) == (
        reason is None
    )


@pytest.mark.parametrize(
    ("flag", "reason"), [(False, "provider_request"), (True, "plan_transport"), (None, None)]
)
def test_analysis_relay_error_attribution(flag, reason):
    payload = _combined(RAW_MARKER)
    payload["analysis_meta"].update(
        execution_status="failed",
        submission_accepted=False,
        submission_status="not_submitted",
        stop_reason="none",
        errors=["analysis provider returned HTTP 400"],
    )
    value = review_analysis.admit_analysis(
        payload, requested=True, forbidden=(), local_budget=1, relay_failure=flag
    )
    assert value and value.get("stop_reason") == reason
    assert value["diagnostics"]["errors"] == [reason or "unknown"]


@pytest.mark.parametrize(
    ("budget", "usage", "reached"),
    [
        (5, {"total_tokens": 6}, True),
        (6, {"total_tokens": 6}, True),
        (7, {"total_tokens": 6}, False),
        (0, {"total_tokens": 6}, None),
        (5, {"input_tokens": 6}, None),
        (5, {"total_tokens": True}, None),
        (5, {"total_tokens": 6, "input_tokens": 7}, None),
    ],
)
def test_local_missing_submission_separates_spend_from_cause(budget, usage, reached, monkeypatch):
    payload = _combined(RAW_MARKER)
    payload["analysis_meta"].update(
        execution_status="failed",
        submission_accepted=False,
        submission_status="not_submitted",
        declared_completion="unknown",
        stop_reason=RAW_MARKER,
        errors=[RAW_MARKER * 1000],
        stage=RAW_MARKER,
        rounds=RAW_MARKER,
        usage=usage,
    )
    public = review_analysis.admit_analysis(dict(payload), requested=True, forbidden=())
    local = review_analysis.admit_analysis(
        payload, requested=True, forbidden=(), local_budget=budget
    )
    assert local and public and "diagnostics" not in public
    assert "stop_reason" not in local and "markdown" not in local
    assert local["diagnostics"] == {
        "native_stop": "unknown",
        "errors": ["unknown"],
        **({"budget_reached": reached} if reached is not None else {}),
    }
    assert RAW_MARKER not in json.dumps(local)
    assert render(public, "a" * 40, emoji=False) == render(local, "a" * 40, emoji=False)
    for language, phrase in (("en", "Usage reached"), ("ru", "Расход достиг")):
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
        for text in (
            review_analysis.describe(local),
            review_analysis.markdown_section(local, budget=budget),
        ):
            assert (phrase in text) == (reached is True)
            assert RAW_MARKER not in text


@pytest.mark.parametrize(
    ("stop", "errors", "expected"),
    [
        ("max_rounds", ["analysis timed out"], ["timeout"]),
        (
            "none",
            ["analysis failed", "could not write analysis result"],
            ["generic", "result_write"],
        ),
        ("preparation", [], []),
        ("none", [None], ["unknown"]),
        ("none", [RAW_MARKER] * 3, None),
        ("none", RAW_MARKER, None),
    ],
)
def test_local_execution_signals_are_bounded_and_do_not_override_stop(stop, errors, expected):
    payload = _combined(RAW_MARKER)
    payload["analysis_meta"].update(
        execution_status="failed",
        submission_accepted=False,
        submission_status="rejected",
        stop_reason=stop,
        errors=errors,
    )
    value = review_analysis.admit_analysis(payload, requested=True, forbidden=(), local_budget=1)
    assert value and "stop_reason" not in value
    facts = value["diagnostics"]
    assert facts["native_stop"] == stop and facts.get("errors") == expected
    assert RAW_MARKER not in json.dumps(value)
    text = review_analysis.describe(value)
    assert "Usage reached" not in text and "OCR rejected" in text
    if stop == "max_rounds":
        assert "round limit reached" in text and "Analysis timed out" in text


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        ("analysis provider returned HTTP 401", "provider_access"),
        ("analysis provider returned HTTP 403", "provider_access"),
        ("analysis provider returned HTTP 429", "provider_limit"),
        ("analysis provider returned HTTP 400", "provider_request"),
        ("analysis provider returned HTTP 599", "provider_server"),
        ("analysis provider returned HTTP 600", None),
        ("analysis provider returned HTTP 4\u0966\u0967", None),
        ("analysis provider returned HTTP 429\n" + RAW_MARKER, None),
        ("analysis input or artifact preparation failed", "preparation"),
        ("analysis preparation: could not read the Git comparison", "git_read"),
        ("behavior artifacts must be outside the analyzed repository", "artifact_location"),
        ("could not write analysis result", "result_write"),
        (
            "analysis instructions and tool definitions exceed the configured context limit",
            "context_limit",
        ),
    ],
)
def test_failed_analysis_separates_native_errors_and_submission(error, reason, monkeypatch):
    payload = _combined(RAW_MARKER)
    payload["analysis_meta"].update(
        execution_status="failed",
        submission_accepted=False,
        submission_status="not_submitted",
        stop_reason="none",
        errors=[error],
        declared_completion="unknown",
    )
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert payload == {"status": "complete"}
    assert admitted and admitted.get("stop_reason") == reason
    assert admitted["submission_status"] == "not_submitted"
    assert RAW_MARKER not in json.dumps(admitted)
    for language, submission in (
        ("en", "the model did not submit a report"),
        ("ru", "Модель не отправила отчёт"),
    ):
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
        description = review_analysis.describe(admitted)
        assert submission in description and RAW_MARKER not in description
        assert description in review_analysis.markdown_section(admitted, budget=0)
        note = render(admitted, "a" * 40, emoji=False)
        assert submission in note and RAW_MARKER not in note
        assert "HTTP" not in note and "429" not in note
        limit = "request limit" if language == "en" else "ограничении запросов"
        assert (limit in note) == (reason == "provider_limit")


@pytest.mark.parametrize("state", ["rejected", "accepted", RAW_MARKER, [RAW_MARKER], None])
def test_failure_keeps_loop_limit_with_generic_error_and_only_known_submission(state, monkeypatch):
    payload = _combined(RAW_MARKER)
    payload["analysis_meta"].update(
        execution_status="failed",
        submission_accepted=False,
        submission_status=state,
        stop_reason="max_rounds",
        errors=["analysis failed; inspect the local session for diagnostics"],
    )
    admitted = review_analysis.admit_analysis(payload, requested=True, forbidden=())
    assert admitted and admitted["stop_reason"] == "max_rounds"
    assert RAW_MARKER not in json.dumps(admitted)
    assert ("submission_status" in admitted) == (state == "rejected")
    assert ("OCR rejected the submitted report" in render(admitted, "a" * 40, emoji=True)) == (
        state == "rejected"
    )
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-current-job-token")
    proof = review_analysis.publication_digest(admitted, "revision")
    admitted["submission_status"] = "not_submitted"
    assert not review_analysis.publication_verified(admitted, proof, "revision")
