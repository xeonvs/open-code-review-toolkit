"""Public local reuse across real immutable comparisons and file types."""

import json
import os
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, local_reuse_session, provider_config, review_runner
from tests.analysis_peer import source_probe
from tests.test_local_reuse_session import _edit, load_script


@pytest.fixture
def native_reuse_environment(tmp_path, monkeypatch, qualified_native_ocr):
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    for key in tuple(os.environ):
        if key.startswith(("OCR_", "GIT_", "CI_")):
            monkeypatch.delenv(key)
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    bin_dir = Path(binary).parent
    if Path(binary).name != "ocr":
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "ocr").symlink_to(binary)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + environment["PATH"])
    return binary, compat, environment


def _configure_local_peer(monkeypatch, url):
    parse = provider_config._parse_https_url
    monkeypatch.setattr(
        provider_config,
        "_parse_https_url",
        lambda value, name: urlsplit(value) if value == url else parse(value, name),
    )
    for key, value in {
        "OCR_LLM_URL": url,
        "OCR_LLM_TOKEN": "synthetic-token",
        "OCR_LLM_MODEL": "synthetic-model",
        "OCR_LLM_PROTOCOL": "openai",
        "OCR_REVIEW_EFFORT": "low",
        "OCR_REVIEW_LANGUAGE": "English",
        "OCR_TELEMETRY_ENABLED": "false",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize(
    ("fault", "expected", "message"),
    [
        ("stable", "saved", "File history and group baseline saved"),
        ("replace", "auth_changed", "cannot distinguish a credential refresh"),
        ("missing", "auth_unverified", "Could not verify the OCR account binding"),
        ("baseline", "baseline_failed", "File history saved. Additional group state"),
        ("write", "write_failed", "could not retain private review state"),
    ],
)
def test_native_history_save_after_analysis(
    tmp_path, monkeypatch, native_reuse_environment, capsys, fault, expected, message
):
    """Distinguish eligibility from persistence even when Analysis text is withheld."""
    _, compat, env = native_reuse_environment
    root, base, head = compat.execution._synthetic_repo(tmp_path, env)
    monkeypatch.chdir(root)
    store = tmp_path / "synthetic-registration"
    store.mkdir(mode=0o700)
    account = store / "accounts.json"
    account.write_bytes(b"{}")
    account.chmod(0o600)
    bind = review_runner.ReviewRunState.bind_history
    monkeypatch.setattr(
        review_runner.ReviewRunState, "bind_history", lambda state, actual: bind(state, store)
    )

    def fail(*args, **kwargs):
        raise OSError("private test detail")

    def reply(request):
        if not any(m.get("tool_call_id") == "summary" for m in request["messages"]):
            return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"
        return {"name": "task_done", "arguments": "{}"}, "done"

    secret = "synthetic-model-access-token"
    probe = source_probe("example.py", [], f'The value changed.\n\npassword="{secret}"')

    def impact(request):
        call, identity = probe(request)
        if call["name"] == "submit_analysis":
            if fault == "replace":
                replacement = store / "replacement"
                replacement.write_bytes(account.read_bytes())
                replacement.chmod(0o600)
                replacement.replace(account)
            elif fault == "missing":
                account.unlink()
            elif fault == "baseline":
                monkeypatch.setattr(local_reuse_session, "write_cache", fail)
            elif fault == "write":
                from ocr_toolkit import local_reuse_files

                monkeypatch.setattr(local_reuse_files, "write_reuse_record", fail)
        return call, identity

    with compat.peer._stub_gateway(tool_script=reply, analysis_script=impact) as url:
        _configure_local_peer(monkeypatch, url)
        assert (
            cli.main(
                ["local", "range", base, head, "--analysis=on", "--reuse", "--", "--no-filter"]
            )
            == 0
        )
    output = capsys.readouterr()
    home = Path(env["HOME"])
    (result,) = home.rglob("review.json")
    report = result.with_suffix(".md").read_text()
    payload = json.loads(result.read_bytes())
    assert local_reuse_session.cache_path_for(home, root).exists() == (fault == "stable")
    assert payload["toolkit_analysis"]["report_filter"] == {"action": "withheld", "reason": "dlp"}
    assert payload["toolkit_incremental"]["file_history"]["eligible"] == 1
    assert payload["toolkit_incremental"]["history_save"] == expected
    assert message in report
    for private in (secret, "private test detail"):
        assert private not in report + result.read_text() + output.out + output.err


def test_native_rule_exclusion_preserves_local_history_across_pushes(
    tmp_path, monkeypatch, native_reuse_environment, capsys
):
    """Keep original file origins through partial reviews and requalify changed Rules."""

    _, compat, environment = native_reuse_environment

    a, b, c, d = "alpha.py", "bravo.md", "charlie.json", "delta.sh"
    excluded = "release-notes.md"
    original_a = "alpha = 2\n"
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=a,
        baseline="alpha = 1\n",
        changed=original_a,
        context_files={
            b: "# Bravo\n\nFirst draft.\n",
            c: '{"charlie":1}\n',
            d: "#!/bin/sh\necho delta-old\n",
            excluded: "# Release notes\n\nFirst draft.\n",
        },
    )
    head = _edit(
        root,
        environment,
        {
            b: "# Bravo\n\nNext draft.\n",
            c: '{"charlie":2}\n',
            d: "#!/bin/sh\necho delta-new\n",
            excluded: "# Release notes\n\nLOCAL-EXCLUDED-NOTES\n",
        },
    )
    rules = root / ".opencodereview" / "rule.json"
    rules.parent.mkdir()
    rules.write_text(json.dumps({"include": ["*.md"], "exclude": [excluded]}), encoding="utf-8")
    monkeypatch.chdir(root)
    task_requests = []
    document_sent = []

    def finish_singleton(request):
        document_sent.append("LOCAL-EXCLUDED-NOTES" in json.dumps(request))
        if any(message.get("tool_calls") for message in request["messages"]):
            return {"name": "task_done", "arguments": "{}"}, "done"
        blocks = [
            block
            for message in request["messages"]
            for block in re.findall(
                r"<review_files>(.*?)</review_files>", message.get("content") or "", re.S
            )
        ]
        task_requests.append(
            tuple(path for block in blocks for path in re.findall(r'<file path="([^"]+)">', block))
        )
        return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"

    with compat.peer._stub_gateway(tool_script=finish_singleton) as url:
        _configure_local_peer(monkeypatch, url)
        peer = compat.peer._StubHandler
        origins = {}

        def review(label, revision, fresh, *, excluded_by_rule=True, settings_changed=False):
            task_requests.clear()
            document_sent.clear()
            before = len(peer.request_stages)
            inventories_before = len(peer.grouping_inventories)
            result = tmp_path / f"{label}.json"
            report = tmp_path / f"{label}.md"
            stderr = tmp_path / f"{label}.stderr"
            status = cli.main(
                [
                    "local",
                    "range",
                    base,
                    revision,
                    "--reuse",
                    "--result",
                    str(result),
                    "--report",
                    str(report),
                    "--stderr",
                    str(stderr),
                    "--",
                    "--no-filter",
                ]
            )
            console = capsys.readouterr()
            assert status == 0, (console.err, stderr.read_text() if stderr.exists() else "")
            assert Counter(task_requests) == Counter({(path,): 1 for path in fresh})
            assert any(document_sent) == (excluded in fresh)
            stages = Counter(peer.request_stages[before:])
            grouped = len(fresh) > 1
            assert stages == Counter(grouping=int(grouped), main=2 * len(fresh))
            assert [
                {item.path for item in inventory}
                for inventory in peer.grouping_inventories[inventories_before:]
            ] == ([fresh] if grouped else [])
            payload = json.loads(result.read_text())
            assert Counter(tuple(group["files"]) for group in payload["groups"]) == Counter(
                {(path,): 1 for path in fresh}
            )
            coverage = payload["manifest"]["coverage"]
            assert {item["path"] for item in coverage["completed"]} == fresh
            reuse_payload = payload["toolkit_incremental"]
            carried = reuse_payload["reused"]
            skipped = reuse_payload.get("skipped_files", [])
            expected_origins = {
                path: origin for path, origin in origins.items() if path not in fresh
            }
            rule_exclusions = {excluded} if excluded_by_rule else set()
            # The native manifest describes the narrowed dispatch, including reused paths.
            assert {
                item["path"]: item["exclude_reason"] for item in coverage["excluded"]
            } == dict.fromkeys(rule_exclusions | expected_origins.keys(), "user_exclude")
            assignment = reuse_payload["assignment"]
            assert assignment["decision"] == ("narrowed" if expected_origins else "full")
            assert assignment["files"] == {
                "total": 5,
                "excluded": len(rule_exclusions),
                "selected": 5 - len(rule_exclusions),
                "fresh": len(fresh),
                "carried": len(carried),
                "skipped": len(skipped),
                "resumed": 0,
            }
            assert {
                file["path"]: (file["source_head"], file["source_run"])
                for file in carried + skipped
            } == expected_origins
            assert len(carried) + len(skipped) == len(expected_origins)
            assert all(not file["findings"] for file in carried)
            assert reuse_payload["reviewed_now"] == len(fresh)
            assert reuse_payload["carried_with_proof"] == len(carried)
            assert reuse_payload["not_reviewed_again"] == len(skipped)
            assert reuse_payload["unfinished"] == 0
            assert reuse_payload["reconciled"]
            assert not payload["comments"]
            report_lines = report.read_text().splitlines()
            for path, (source_head, source_run) in expected_origins.items():
                assert any(
                    all(f"`{value}`" in line for value in (path, source_head, source_run))
                    for line in report_lines
                )
            if settings_changed:
                assert assignment["reason"] == "reuse_settings"
            origins.update(dict.fromkeys(fresh, (revision, payload["manifest"]["run_id"])))

        review("baseline", head, {a, b, c, d})
        head = _edit(root, environment, {a: "alpha = 3\n"})
        review("edit-a", head, {a})
        head = _edit(root, environment, {b: "# Bravo\n\nLast draft.\n"})
        review("edit-b", head, {b})
        head = _edit(root, environment, {a: original_a})
        review("revert-a", head, {a})

        rules.write_text('{"include":["*.md"],"exclude":[]}', encoding="utf-8")
        review(
            "include-notes",
            head,
            {a, b, c, d, excluded},
            excluded_by_rule=False,
            settings_changed=True,
        )
        head = _edit(root, environment, {d: "#!/bin/sh\necho delta-final\n"})
        review("after-settings-change", head, {d}, excluded_by_rule=False)


def test_native_clean_file_reuse_follows_preview_across_languages(
    tmp_path, monkeypatch, native_reuse_environment, capsys
):
    """Reuse clean files selected by OCR, including one admitted by repository Rules."""

    binary, compat, environment = native_reuse_environment
    control, custom, rules = "Anchor.fs", "card.ocrfixture", "protected-rules.json"
    prefix = "module Anchor\n" + "// control\n" * 6500
    sources = {
        "Stage.cs": "class Stage { int level = 1; }\n",
        "Level.vb": "Module Level\n    Const DefaultLevel As Integer = 1\nEnd Module\n",
        "pulse.cpp": "int pulse() { return 1; }\n",
        "gauge.go": "package gauge\n\nfunc gauge() int { return 1 }\n",
        "weight.rs": "fn weight() -> u32 { 1 }\n" + "// stable\n" * 6500,
        custom: "card_value={{1}}\n",
    }
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=control,
        baseline=prefix + "let value = 1\n",
        changed=prefix + "let value = 2\n",
        context_files={**sources, rules: json.dumps({"include": ["**/*.ocrfixture"]})},
    )
    first = _edit(
        root, environment, {path: source.replace("1", "2") for path, source in sources.items()}
    )
    monkeypatch.chdir(root)

    def native_preview(head, *options):
        output = compat.execution._run(
            [
                binary,
                "review",
                "--from",
                base,
                "--to",
                head,
                "--preview",
                "--format",
                "json",
                *options,
            ],
            cwd=root,
            env=environment,
        )
        return {row["path"]: row for row in json.loads(output)["files"]}

    default_row = native_preview(first)[custom]
    assert (
        default_row["will_review"] is False and default_row["exclude_reason"] == "unsupported_ext"
    )

    tasks = []

    def clean_reply(request):
        messages = request["messages"]
        if any(message.get("tool_calls") for message in messages):
            return {"name": "task_done", "arguments": "{}"}, "done"
        tasks.append(compat.peer._StubHandler._review_path(messages))
        return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"

    with compat.peer._stub_gateway(tool_script=clean_reply) as url:
        _configure_local_peer(monkeypatch, url)

        def review(head, fresh):
            selected = {
                path
                for path, row in native_preview(head, "--rule", str(root / rules)).items()
                if row["will_review"]
            }
            assert selected == sources.keys() | {control}
            skip = selected - fresh
            native_args = ["--", "--rule", rules, "--no-filter"]
            command = ["local", "range", base, head, "--reuse"]
            before = compat.peer._StubHandler.request_count
            assert cli.main([*command, "--preview=json", *native_args]) == 0
            output = capsys.readouterr()
            estimate = json.loads(output.out)
            # OCR grouping determines how many clean files have whole-group proof.
            carried = estimate["files"]["carried"]
            if skip:
                assert 0 < carried <= len(skip)
            assert estimate["files"] == {
                "total": len(selected),
                "selected": len(selected),
                "fresh": len(fresh),
                "carried": carried,
                "skipped": len(skip) - carried,
                "excluded": 0,
                "resumed": 0,
            }
            assert compat.peer._StubHandler.request_count == before
            result = tmp_path / f"{head}.json"
            stderr = tmp_path / f"{head}.stderr"
            tasks.clear()
            code = cli.main(
                [*command, "--result", str(result), "--stderr", str(stderr), *native_args]
            )
            assert code == 0, capsys.readouterr().err
            capsys.readouterr()
            assert Counter(tasks) == Counter(fresh)
            payload = json.loads(result.read_text())
            coverage = payload["manifest"]["coverage"]
            assert {item["path"] for item in coverage["completed"]} == fresh
            assert {item["path"]: item["exclude_reason"] for item in coverage["excluded"]} == (
                dict.fromkeys(skip, "user_exclude")
            )
            reuse = payload["toolkit_incremental"]
            assert reuse["reconciled"]
            assert reuse["assignment"]["files"] == estimate["files"]
            assert len(reuse["reused"]) == estimate["files"]["carried"]
            assert len(reuse.get("skipped_files", [])) == estimate["files"]["skipped"]
            assert not payload["comments"]
            return payload

        original = review(first, sources.keys() | {control})
        # A changed line count still allows proven groups to carry.
        head = _edit(root, environment, {control: prefix + "let level = 3\nlet value = level\n"})
        followup = review(head, {control})
        reuse = followup["toolkit_incremental"]
        assert {
            (item["path"], item["source_head"], item["source_run"])
            for item in reuse["reused"] + reuse.get("skipped_files", [])
        } == {(path, first, original["manifest"]["run_id"]) for path in sources}


@pytest.mark.parametrize(
    ("language", "explanation"),
    [
        ("English", "An edited file changed its line counts"),
        ("Russian", "изменённом файле поменялось количество строк"),
    ],
)
@pytest.mark.parametrize("finding", ["none", "filtered", "visible"])
def test_native_mixed_files_preserve_last_actual_review(
    tmp_path,
    monkeypatch,
    qualified_native_ocr,
    language,
    explanation,
    finding,
    capsys,
    checkpoint_output,
):
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    for key in tuple(os.environ):
        if key.startswith(("OCR_", "GIT_", "CI_")):
            monkeypatch.delenv(key)
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    bin_dir = Path(binary).parent
    if Path(binary).name != "ocr":
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "ocr").symlink_to(binary)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + environment["PATH"])
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="App.cs",
        baseline="class App { int x = 1; }\n",
        changed="class App { int x = 2; }\n",
        context_files={"app.ts": "export const x = 1;\n", "app.sh": "#!/bin/sh\nset -eu\necho 1\n"},
    )
    first = _edit(
        root,
        environment,
        {
            "opaque": "binary-sentinel\0tail",
            "app.ts": "export const x = 2;\n",
            "app.sh": "#!/bin/sh\nset -eu\necho 2\n",
        },
    )
    monkeypatch.chdir(root)
    seen = set()
    withhold = finding == "filtered"
    visible = finding == "visible"

    def reply(request):
        assert "binary-sentinel" not in json.dumps(request)
        messages = request["messages"]
        if any(message.get("tool_calls") for message in messages):
            if (withhold or visible) and "code_comment" not in json.dumps(
                [m.get("tool_calls") for m in messages]
            ):
                return {
                    "name": "code_comment",
                    "arguments": json.dumps(
                        {
                            "comments": [
                                {
                                    "path": "app.ts",
                                    "existing_code": "export const x = 2;",
                                    "content": (
                                        "Contact synthetic@example.invalid."
                                        if withhold
                                        else "Check the exported value."
                                    ),
                                    "category": "bug",
                                    "severity": "low",
                                }
                            ]
                        }
                    ),
                }, "finding"
            return {"name": "task_done", "arguments": "{}"}, "done"
        for message in messages:
            for block in re.findall(
                r"<review_files>(.*?)</review_files>", message.get("content") or "", re.S
            ):
                seen.update(re.findall(r'<file path="([^"]+)">', block))
        return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"

    with compat.peer._stub_gateway(tool_script=reply) as url:
        parse = provider_config._parse_https_url
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda value, name: urlsplit(value) if value == url else parse(value, name),
        )
        for key, value in {
            "OCR_LLM_URL": url,
            "OCR_LLM_TOKEN": "synthetic-token",
            "OCR_LLM_MODEL": "synthetic-model",
            "OCR_LLM_PROTOCOL": "openai",
        }.items():
            monkeypatch.setenv(key, value)

        monkeypatch.setenv("OCR_MAX_TOKENS_BUDGET", "1000000")
        monkeypatch.setenv("OCR_MAX_TOOLS", "75")

        def review(head, expected, *, start=base, check_reason=False, preview_reason=None):
            seen.clear()
            checkpoint_output.clear()
            if language == "English" and not withhold:
                capsys.readouterr()
                requests = compat.peer._StubHandler.request_count
                state = tmp_path / "home" / ".ocr-toolkit-state"
                before = {p: p.read_bytes() for p in state.rglob("*") if p.is_file()}
                assert (
                    cli.main(
                        [
                            "local",
                            "range",
                            start,
                            head,
                            "--reuse",
                            "--preview=json",
                            "--",
                            "--no-filter",
                            "--max-tokens-budget=1000000",
                            "--max-tools",
                            "75",
                        ]
                    )
                    == 0
                )
                preview_output = capsys.readouterr()
                assert not preview_output.err
                estimate = json.loads(preview_output.out)
                assert estimate["files"]["fresh"] == len(expected), estimate
                if preview_reason is not None:
                    assert estimate["reason"] == preview_reason
                assert not seen and compat.peer._StubHandler.request_count == requests
                assert before == {p: p.read_bytes() for p in state.rglob("*") if p.is_file()}
                if not before:
                    assert not state.exists()
                for path in (str(root), str(tmp_path), "app.ts", "synthetic-token"):
                    assert path not in preview_output.out

            result, stderr, report = (
                tmp_path / name for name in ("review.json", "review.stderr", "review.md")
            )
            assert (
                cli.main(
                    [
                        "review",
                        "--local",
                        "--reuse",
                        "--result",
                        str(result),
                        "--stderr",
                        str(stderr),
                        "--report",
                        str(report),
                        "--",
                        "--from",
                        start,
                        "--to",
                        head,
                        "--no-filter",
                    ]
                )
                == 0
            )
            payload = json.loads(result.read_text())
            assert seen == expected
            if expected:
                count = len(expected)
                assert checkpoint_output[-1:] == [
                    f"OCR file checkpoints: selected={count} done={count} reused=0 failed=0"
                ]
            else:
                assert not checkpoint_output
            console = capsys.readouterr()
            if withhold:
                assert payload["toolkit_incremental"]["file_history"] == {
                    "reason": "findings",
                    "eligible": 0,
                }
                explanation_text = (
                    "withheld findings" if language == "English" else "скрыты находки"
                )
                for text in (console.out, report.read_text()):
                    assert explanation_text in text
                    assert "synthetic@example.invalid" not in text
                assert "synthetic@example.invalid" not in result.read_text()
                for artifact in (result, stderr, report):
                    artifact.unlink()
                return payload
            assert {
                item["path"] for item in payload["manifest"]["coverage"]["completed"]
            } == expected
            assert payload["toolkit_incremental"]["reviewed_now"] == len(expected)
            if check_reason:
                assert explanation in report.read_text()
            for artifact in (result, stderr, report):
                artifact.unlink()
            return payload

        original = review(first, {"app.ts", "app.sh", "App.cs"})
        if visible:
            assert {item["path"] for item in original["comments"]} == {"app.ts"}
            edited = _edit(root, environment, {"app.sh": "#!/bin/sh\nset -eu\necho 3\necho 4\n"})
            followup = review(edited, {"app.sh", "app.ts"})
            assert {item["path"] for item in followup["comments"]} == {"app.ts"}
            assert [item["path"] for item in followup["toolkit_incremental"]["skipped_files"]] == [
                "App.cs"
            ]
            visible = False
            assert not review(edited, {"app.ts"})["comments"]
            review(edited, set())
            return
        if language == "English" and not withhold:
            # Identical files cannot justify reuse under a different Review budget.
            requests = compat.peer._StubHandler.request_count
            assert (
                cli.main(
                    [
                        "local",
                        "range",
                        base,
                        first,
                        "--reuse",
                        "--preview=json",
                        "--",
                        "--no-filter",
                        "--max-tokens-budget=999999",
                    ]
                )
                == 0
            )
            changed_limit = json.loads(capsys.readouterr().out)
            assert changed_limit["decision"] == "full"
            assert changed_limit["reason"] == "reuse_settings"
            assert compat.peer._StubHandler.request_count == requests
        if withhold:
            withhold = False
            edited = _edit(root, environment, {"app.sh": "#!/bin/sh\nset -eu\necho 3\n"})
            retry = review(edited, {"app.ts", "app.sh", "App.cs"})
            assert explanation not in retry["toolkit_incremental"]["full_reason"]
            return
        second = _edit(root, environment, {"app.ts": "export const x = 3;\nexport const y = 4;\n"})
        changed = review(second, {"app.ts"}, check_reason=True)
        assert explanation in changed["toolkit_incremental"]["carry_reason"]
        skipped = changed["toolkit_incremental"]["skipped_files"]
        assert {file["path"] for file in skipped} == {"App.cs", "app.sh"}
        assert {file["source_run"] for file in skipped} == {original["manifest"]["run_id"]}
        third = _edit(root, environment, {"app.sh": "#!/bin/sh\nset -eu\necho 3\n"})
        again = review(third, {"app.sh"})
        assert {
            file["path"]: file["source_run"]
            for file in again["toolkit_incremental"]["skipped_files"]
        } == {"App.cs": original["manifest"]["run_id"], "app.ts": changed["manifest"]["run_id"]}
        review(third, set())
        git = compat.execution._run
        git(["git", "switch", "-c", "upstream", base], cwd=root, env=environment)
        upstream = _edit(root, environment, {"target.ts": "export const upstream = true;\n"})
        git(["git", "switch", "main"], cwd=root, env=environment)
        git(["git", "merge", "--no-edit", "upstream"], cwd=root, env=environment)
        merged = git(["git", "rev-parse", "HEAD"], cwd=root, env=environment).strip()
        with monkeypatch.context() as control:
            # Use a clean history slot to compare the same range with a full review.
            home = tmp_path / "cold"
            home.mkdir(mode=0o700)
            control.setenv("HOME", str(home))
            full = review(merged, {"App.cs", "app.ts", "app.sh", "target.ts"})
        merged_review = review(merged, {"target.ts"}, preview_reason="reuse_match")
        assert merged_review["comments"] == full["comments"]
        assert not merged_review["toolkit_incremental"]["reused"]
        assert {
            item["path"]: item["source_run"]
            for item in merged_review["toolkit_incremental"]["skipped_files"]
        } == {
            "App.cs": original["manifest"]["run_id"],
            "app.ts": changed["manifest"]["run_id"],
            "app.sh": again["manifest"]["run_id"],
        }
        repeated = review(merged, set())
        assert not repeated["comments"]
        review(merged, set(), start=upstream)
        # Revising the base changes the TypeScript and shell before-images.
        narrow = review(merged, {"app.ts", "app.sh"}, start=first)
        assert [item["source_run"] for item in narrow["toolkit_incremental"]["skipped_files"]] == [
            merged_review["manifest"]["run_id"]
        ]
        # A narrower range omitted App.cs. Its original completion still applies.
        widened = review(merged, {"app.ts", "app.sh"})
        origins = {
            item["path"]: item["source_run"]
            for item in widened["toolkit_incremental"]["skipped_files"]
        }
        assert origins["App.cs"] == original["manifest"]["run_id"]
        review(merged, {"app.ts", "app.sh"}, start=first)
        git(["git", "mv", "app.sh", "runner.sh"], cwd=root, env=environment)
        git(["git", "commit", "-m", "rename shell entry point"], cwd=root, env=environment)
        renamed = git(["git", "rev-parse", "HEAD"], cwd=root, env=environment).strip()
        review(renamed, {"runner.sh"}, start=first)
        # OCR 1.14.11 cannot represent this literal brace pattern. Its second
        # preview must reject the narrowing before the model sees the batch.
        brace_head = _edit(root, environment, {"pick{a}.ts": "export const pick = 1;\n"})
        review(brace_head, {"pick{a}.ts"}, start=first)
        all_paths = {"runner.sh", "app.ts", "target.ts", "pick{a}.ts"}
        repeated = review(brace_head, all_paths, start=first)
        assert not repeated["toolkit_incremental"].get("skipped_files")


def test_authenticated_history_rejects_modified_and_cross_slot_records(tmp_path):
    from ocr_toolkit.local_reuse_files import FileReuseHistory
    from ocr_toolkit.local_reuse_state import identity_key

    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    slot = directory / "first.json"
    key = identity_key(slot)
    state = FileReuseHistory.load(slot, key, "a" * 64)
    origin = ("b" * 40, "12345678-0000-0000-0000-123456789abc")
    state.keys = {"app.cs": "f" * 64}
    state.persist({"app.cs": origin}, checkpoint_digest="a" * 64)
    restored = FileReuseHistory.load(slot, key, state.scope)
    assert restored.known == {"f" * 64: origin}
    assert restored.checkpoint_digest == "a" * 64
    assert not FileReuseHistory.load(slot, key, "c" * 64).known
    second = directory / "second.json"
    copied = second.with_suffix(".reuse.json")
    copied.write_bytes(state.path.read_bytes())
    copied.chmod(0o600)
    assert not FileReuseHistory.load(second, key, state.scope).known
    document = json.loads(state.path.read_bytes())
    document["record"]["files"]["e" * 64] = list(origin)
    state.path.write_text(json.dumps(document))
    assert not FileReuseHistory.load(slot, key, state.scope).known


@pytest.mark.parametrize(
    "change",
    [
        {"counts": {"a" * 64: "invalid"}},
        {"schema": "ocr.local-reuse/v1"},
        {"files": {"a" * 64: ["b" * 40, "12345678-0000-0000-0000-123456789abc", 0]}},
        {"shape": "bad digest"},
        {"files": {"b" * 64: ["incomplete"]}},
        {"files": {"b" * 64: ["c" * 40, "invalid"]}},
        {"paths": {"d" * 64: "b" * 64}},
        {"paths": {"invalid": "a" * 64}},
        {"paths": []},
        {"file_snapshot": {"head": "b" * 40, "inputs": "c" * 64, "clean": ["f" * 64]}},
        {"file_snapshot": {"head": None}},
    ],
)
def test_authenticated_malformed_history_discards_even_valid_entries(tmp_path, change):
    from ocr_toolkit.local_reuse_files import FileReuseHistory
    from ocr_toolkit.local_reuse_state import identity_key, write_reuse_record

    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    slot = directory / "history.json"
    key = identity_key(slot)
    state = FileReuseHistory.load(slot, key, "d" * 64)
    state.keys = {"app.py": "a" * 64}
    state.persist(
        {"app.py": ("b" * 40, "12345678-0000-0000-0000-123456789abc")},
        checkpoint_digest="c" * 64,
    )
    record = json.loads(state.path.read_bytes())["record"]
    if "files" in change:
        record["files"].update(change["files"])
    else:
        record.update(change)
    write_reuse_record(state.path, key, record)
    cold = FileReuseHistory.load(slot, key, state.scope)
    assert not cold.known and not cold.checkpoint_digest and not cold.previous_shape


def test_interrupted_range_preserves_only_untouched_history(tmp_path):
    """Reassignment, exclusion and rename must retire old matches before any result."""

    from ocr_toolkit.local_reuse_files import FileReuseHistory, _digest
    from ocr_toolkit.local_reuse_state import identity_key, write_reuse_record

    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    state = FileReuseHistory.load(slot, key, "a" * 64)
    origin = ("b" * 40, "12345678-0000-0000-0000-123456789abc")
    state.keys = {name: _digest(name) for name in ("assigned", "excluded", "old", "outside")}
    state.requires_proof = {_digest("outside"), _digest("assigned")}
    state.persist(dict.fromkeys(state.keys, origin))
    legacy = json.loads(state.path.read_bytes())["record"]
    legacy.pop("paths")
    current = FileReuseHistory.load(slot, key, state.scope)
    current.keys = {"assigned": _digest("new version"), "renamed": _digest("renamed")}
    current.counts = {_digest("excluded"): _digest("counts")}
    current.old_paths = {"renamed": "old"}
    current.begin(set())
    remaining = FileReuseHistory.load(slot, key, state.scope)
    assert remaining.known == {_digest("outside"): origin}
    assert remaining.requires_proof == {_digest("outside")}
    assert not FileReuseHistory.load(slot, key, "c" * 64).known
    assert b"outside" not in state.path.read_bytes()

    # Old records still match directly but cannot establish which paths were untouched.
    write_reuse_record(state.path, key, legacy)
    restored = FileReuseHistory.load(slot, key, state.scope)
    assert restored.known == dict.fromkeys(state.keys.values(), origin)
    restored.keys = current.keys
    restored.begin(set())
    assert not FileReuseHistory.load(slot, key, state.scope).known


def test_current_range_reserves_capacity_before_old_history(tmp_path, monkeypatch):
    """A full prior slot cannot crowd out fresh completions or restore unfinished ones."""

    from ocr_toolkit import local_reuse_files
    from ocr_toolkit.local_reuse_state import identity_key

    monkeypatch.setattr(local_reuse_files, "MAX_FILES", 2)
    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    state = local_reuse_files.FileReuseHistory.load(slot, key, "a" * 64)
    origin = ("b" * 40, "12345678-0000-0000-0000-123456789abc")
    state.keys = {"one": "1" * 64, "two": "2" * 64}
    state.persist(dict.fromkeys(state.keys, origin))
    current = local_reuse_files.FileReuseHistory.load(slot, key, state.scope)
    current.keys = {"three": "3" * 64}
    current.begin(set())
    remaining = local_reuse_files.FileReuseHistory.load(slot, key, state.scope).known
    assert len(remaining) == 1 and remaining.keys() < set(state.keys.values())
    current.persist({"three": origin})
    assert local_reuse_files.FileReuseHistory.load(slot, key, state.scope).known == remaining | {
        "3" * 64: origin
    }


def test_reuse_requires_ancestry_and_the_entire_immutable_preview(tmp_path):
    from ocr_toolkit.local_reuse_files import FileReuseHistory
    from ocr_toolkit.local_reuse_session import PreviewFile
    from ocr_toolkit.local_reuse_state import ReuseError, identity_key
    from ocr_toolkit.review_range import ReviewRange

    execution = load_script().execution
    environment = execution._isolated_probe_environment(tmp_path / "home")
    root, base, head = execution._synthetic_repo(tmp_path, environment)
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    slot = directory / "reuse.json"
    key = identity_key(slot)
    tracker = FileReuseHistory.load(slot, key, "a" * 64)
    with pytest.raises(ReuseError, match="merge-base"):
        tracker.inspect(root, ReviewRange(head, base), environment, {})
    with pytest.raises(ReuseError, match="preview differs"):
        tracker.inspect(root, ReviewRange(base, head), environment, {})
    assert not tracker.keys and not tracker.path.exists()
    with pytest.raises(ReuseError, match="unchanged"):
        tracker.inspect(
            root,
            ReviewRange(base, head),
            environment,
            {"example.py": PreviewFile("modified", 0, 0, False, "unchanged")},
        )
    preview = {"example.py": PreviewFile("modified", 1, 1, True, "")}
    tracker.inspect(root, ReviewRange(base, head), environment, preview)
    origin = (head, "12345678-0000-0000-0000-123456789abc")
    tracker.persist({"example.py": origin})
    retry = FileReuseHistory.load(slot, key, tracker.scope)
    retry.inspect(root, ReviewRange(base, head), environment, preview)
    assert retry.matching == {"example.py": origin} and not retry.counts_only(None)
    retry.begin(set())
    assert not FileReuseHistory.load(slot, key, tracker.scope).known


def test_excluded_rename_keeps_origin_without_claiming_reuse(tmp_path):
    from ocr_toolkit.local_reuse_files import FileReuseHistory
    from ocr_toolkit.local_reuse_session import PreviewFile
    from ocr_toolkit.local_reuse_state import ReuseError
    from ocr_toolkit.review_range import ReviewRange

    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, _, first = execution._synthetic_repo(tmp_path, env)
    execution._run(["git", "mv", "example.py", "moved.py"], cwd=root, env=env)
    execution._run(["git", "commit", "-m", "rename"], cwd=root, env=env)
    head = execution._run(["git", "rev-parse", "HEAD"], cwd=root, env=env).strip()
    tracker = FileReuseHistory(tmp_path / "slot", b"key", "scope")
    with pytest.raises(ReuseError, match="unchanged"):
        tracker.inspect(
            root,
            ReviewRange(first, head),
            env,
            {"moved.py": PreviewFile("added", 0, 0, False, "unchanged")},
        )
    tracker.inspect(
        root,
        ReviewRange(first, head),
        env,
        {"moved.py": PreviewFile("renamed", 0, 0, False, "unchanged")},
    )
    assert tracker.old_paths == {"moved.py": "example.py"}
    assert not tracker.keys and not tracker.matching


def test_exclusion_patterns_are_literal_and_bounded_in_utf8():
    from ocr_toolkit.local_reuse_files import exclusion_patterns
    from ocr_toolkit.local_reuse_state import ReuseError

    paths = {"src/[hot]*?.{js,ts}"}
    with pytest.raises(ReuseError, match="uniquely"):
        exclusion_patterns(paths, paths, None)
    for paths in ({"src/A.ts", "src/a.ts"}, {"a,b.ts"}):
        assert exclusion_patterns(paths | {"other"}, {"other"}, None) == "other"
        with pytest.raises(ReuseError, match="uniquely"):
            exclusion_patterns(paths, paths, None)
    paths = {"src/[hot]*?.{ts}"}
    assert exclusion_patterns(paths, paths, "vendor/**") == r"vendor/**,src/\[hot\]\*\?.\{ts\}"
    paths = {f"{i:03d}/" + "界" * 100 for i in range(110)}
    with pytest.raises(ReuseError, match="limit"):
        exclusion_patterns(paths, paths, None)


def test_type_change_uses_only_local_git_and_declines_file_reuse(tmp_path, monkeypatch):
    from ocr_toolkit import local_reuse_files
    from ocr_toolkit.local_reuse_session import PreviewFile
    from ocr_toolkit.local_reuse_state import ReuseError
    from ocr_toolkit.review_range import ReviewRange

    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, first = compat.execution._synthetic_repo(tmp_path, environment, source_path="app.ts")
    source = root / "app.ts"
    source.unlink()
    source.symlink_to("target.ts")
    git = compat.execution._run
    git(["git", "commit", "-am", "change file type"], cwd=root, env=environment)
    head = git(["git", "rev-parse", "HEAD"], cwd=root, env=environment).strip()
    read_diff = local_reuse_files.immutable_raw_diff

    def offline_diff(root, base, head, env, **options):
        assert env["GIT_ALLOW_PROTOCOL"] == "" and env["GIT_NO_LAZY_FETCH"] == "1"
        return read_diff(root, base, head, env, **options)

    monkeypatch.setattr(local_reuse_files, "immutable_raw_diff", offline_diff)
    tracker = local_reuse_files.FileReuseHistory(tmp_path / "slot", b"key", "scope")
    with pytest.raises(ReuseError, match="unsupported local review file identity"):
        tracker.inspect(
            root,
            ReviewRange(first, head),
            environment,
            {"app.ts": PreviewFile("modified", 1, 1, True, "")},
        )


def test_count_explanation_requires_matching_files_and_same_prior_preview(tmp_path):
    from ocr_toolkit.local_reuse_files import FileReuseHistory, _digest

    history = FileReuseHistory(tmp_path / "slot", b"k", "a" * 64)
    history.shape = history.previous_shape = "b" * 64
    history.previous_preview = "c" * 64
    history.keys = {"changed.py": "a" * 64, "kept.py": "b" * 64}
    changed, kept = _digest("changed.py"), _digest("kept.py")
    history.counts = {changed: "a" * 64, kept: "b" * 64}
    history.prior_counts = {changed: "d" * 64, kept: "b" * 64}
    assert not history.counts_only(history.previous_preview)
    history.matching = {"kept.py": ("e" * 40, "12345678-0000-0000-0000-123456789abc")}
    assert not history.counts_only(None)
    assert not history.counts_only("f" * 64)
    assert history.counts_only(history.previous_preview)
    history.prior_counts[kept] = "d" * 64
    assert not history.counts_only(history.previous_preview)
    del history.prior_counts[kept]
    assert not history.counts_only(history.previous_preview)


def test_file_snapshot_retains_only_observed_clean_origins(tmp_path, monkeypatch):
    from ocr_toolkit import local_reuse_files
    from ocr_toolkit.local_reuse_state import identity_key

    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    inputs, head = "b" * 64, "c" * 40
    origin = (head, "12345678-0000-0000-0000-123456789abc")

    def load():
        tracker = local_reuse_files.FileReuseHistory.load(slot, key, inputs)
        tracker.keys = {p: local_reuse_files._digest(p) for p in ("clean", "read", "finding")}
        tracker.preview = "d" * 64
        tracker.matching = {
            p: tracker.known[k] for p, k in tracker.keys.items() if k in tracker.known
        }
        return tracker

    state = load()
    state.requires_proof.add(state.keys["finding"])
    fresh = dict.fromkeys(state.keys, origin)
    snapshot = (head, inputs, {"clean", "finding"})
    state.persist(fresh, snapshot=snapshot)
    replay = load()
    assert replay.read_free == {state.keys["clean"]}
    replay.begin(set(replay.keys))
    assert load().file_head == head
    replay.begin({"read"})
    interrupted = load()
    assert not interrupted.file_head and not interrupted.read_free
    assert interrupted.matching == {"read": origin}
    # A missing optional proof must not make an otherwise valid history too large.
    state.persist(fresh)
    monkeypatch.setattr(local_reuse_files, "MAX_STATE_BYTES", state.path.stat().st_size)
    state.persist(fresh, snapshot=snapshot)
    assert load().matching == fresh and not load().read_free


@pytest.mark.parametrize(
    "change", ["new", "followup", "outside", "binary", "counts", "federated", "diagram"]
)
def test_file_snapshot_rechecks_indirect_inputs(tmp_path, change):
    from ocr_toolkit.evidence.repository import GitRepositoryReader
    from ocr_toolkit.local_reuse_files import FileReuseHistory
    from ocr_toolkit.local_reuse_state import ReviewCache, identity_key
    from ocr_toolkit.review_range import ReviewRange

    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, base, first = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="reader",
        baseline="sink(1)",
        changed="sink(2)",
        context_files={
            "bridge": "reader sink",
            "other": "cost(1)",
            "route": "other cost",
            "opaque": "a\0b",
        },
    )
    parent = _edit(
        root,
        env,
        {
            "other": "cost(2)",
            "opaque": "new\0binary",
            **({"extra": "value(1)"} if change == "followup" else {}),
        },
    )
    edit = {"extra": "value(bridge)"}
    if change == "outside":
        edit["bridge"] = "changed"
    if change == "binary":
        edit["opaque"] = "c\0d"
    head = _edit(root, env, edit)
    preview = local_reuse_session.PreviewFile
    rows = {p: preview("modified", 1, 1, True, "") for p in ("other", "reader")}
    rows["opaque"] = preview("modified", 0, 0, False, "binary")
    if change == "followup":
        rows["extra"] = preview("added", 1, 0, True, "")
    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    inputs = "c" * 64
    tracker = FileReuseHistory.load(slot, key, inputs)
    tracker.inspect(root, ReviewRange(base, parent), env, rows)
    tracker.preview = local_reuse_session._preview_digest(rows)
    tracker.persist(
        dict.fromkeys(tracker.keys, (parent, "12345678-0000-0000-0000-123456789abc")),
        snapshot=(parent, inputs, set(rows)),
    )
    tracker = FileReuseHistory.load(slot, key, inputs)
    rows["extra"] = preview("added", 1, 0, True, "")
    if change == "counts":
        rows["other"] = preview("modified", 2, 1, True, "")
    if change in {"outside", "binary"}:
        rows["bridge" if change == "outside" else "opaque"] = preview(
            "modified", 1, 1, False, "binary"
        )
    tracker.inspect(root, ReviewRange(base, head), env, rows)
    reader = GitRepositoryReader(root, local_only=True, max_file_bytes=64000)
    session = local_reuse_session.ReuseSession(
        root,
        slot,
        ReviewRange(base, head),
        [],
        inputs,
        (),
        (),
        local_reuse_session.ForbiddenMatcher.compile(()),
        ReviewCache(ReviewRange(base, first), inputs, inputs, {}),
        reuse=tracker,
        current={item.path: item for item in reader.list_objects(head)},
        full=rows,
        federated=change == "federated",
        diagram_observed=change == "diagram",
    )
    assert session._file_addition_skips(reader, set(tracker.keys)) == (
        {"other"} if change in {"new", "followup"} else set()
    )
