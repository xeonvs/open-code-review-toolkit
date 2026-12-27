"""Public local reuse across real immutable comparisons and file types."""

import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, provider_config
from tests.test_local_incremental import _edit, load_script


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

        def review(head, expected, *, start=base, check_reason=False):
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
        merged_review = review(merged, {"target.ts"})
        review(merged, set(), start=upstream)
        # Revising the base changes the TypeScript and shell before-images.
        narrow = review(merged, {"app.ts", "app.sh"}, start=first)
        assert [item["source_run"] for item in narrow["toolkit_incremental"]["skipped_files"]] == [
            merged_review["manifest"]["run_id"]
        ]
        # A narrower range omitted App.cs entirely. Its original review still applies.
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
    from ocr_toolkit.local_incremental_state import identity_key
    from ocr_toolkit.local_reuse import LocalReuse

    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    slot = directory / "first.json"
    key = identity_key(slot)
    state = LocalReuse.load(slot, key, "a" * 64)
    origin = ("b" * 40, "12345678-0000-0000-0000-123456789abc")
    state.keys = {"app.cs": "f" * 64}
    state.persist({"app.cs": origin}, checkpoint_digest="a" * 64)
    restored = LocalReuse.load(slot, key, state.scope)
    assert restored.known == {"f" * 64: origin}
    assert restored.checkpoint_digest == "a" * 64
    assert not LocalReuse.load(slot, key, "c" * 64).known
    second = directory / "second.json"
    copied = second.with_suffix(".reuse.json")
    copied.write_bytes(state.path.read_bytes())
    copied.chmod(0o600)
    assert not LocalReuse.load(second, key, state.scope).known
    document = json.loads(state.path.read_bytes())
    document["record"]["files"]["e" * 64] = list(origin)
    state.path.write_text(json.dumps(document))
    assert not LocalReuse.load(slot, key, state.scope).known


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
    ],
)
def test_authenticated_malformed_history_discards_even_valid_entries(tmp_path, change):
    from ocr_toolkit.local_incremental_state import identity_key, write_reuse_record
    from ocr_toolkit.local_reuse import LocalReuse

    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    slot = directory / "history.json"
    key = identity_key(slot)
    state = LocalReuse.load(slot, key, "d" * 64)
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
    cold = LocalReuse.load(slot, key, state.scope)
    assert not cold.known and not cold.checkpoint_digest and not cold.previous_shape


def test_interrupted_range_preserves_only_untouched_history(tmp_path):
    """Reassignment, exclusion and rename must retire old matches before any result."""

    from ocr_toolkit.local_incremental_state import identity_key, write_reuse_record
    from ocr_toolkit.local_reuse import LocalReuse, _digest

    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    state = LocalReuse.load(slot, key, "a" * 64)
    origin = ("b" * 40, "12345678-0000-0000-0000-123456789abc")
    state.keys = {name: _digest(name) for name in ("assigned", "excluded", "old", "outside")}
    state.requires_proof = {_digest("outside"), _digest("assigned")}
    state.persist(dict.fromkeys(state.keys, origin))
    legacy = json.loads(state.path.read_bytes())["record"]
    legacy.pop("paths")
    current = LocalReuse.load(slot, key, state.scope)
    current.keys = {"assigned": _digest("new version"), "renamed": _digest("renamed")}
    current.counts = {_digest("excluded"): _digest("counts")}
    current.old_paths = {"renamed": "old"}
    current.begin(set())
    remaining = LocalReuse.load(slot, key, state.scope)
    assert remaining.known == {_digest("outside"): origin}
    assert remaining.requires_proof == {_digest("outside")}
    assert not LocalReuse.load(slot, key, "c" * 64).known
    assert b"outside" not in state.path.read_bytes()

    # Old records still match directly but cannot establish which paths were untouched.
    write_reuse_record(state.path, key, legacy)
    restored = LocalReuse.load(slot, key, state.scope)
    assert restored.known == dict.fromkeys(state.keys.values(), origin)
    restored.keys = current.keys
    restored.begin(set())
    assert not LocalReuse.load(slot, key, state.scope).known


def test_current_range_reserves_capacity_before_old_history(tmp_path, monkeypatch):
    """A full prior slot cannot crowd out fresh completions or restore unfinished ones."""

    from ocr_toolkit import local_reuse
    from ocr_toolkit.local_incremental_state import identity_key

    monkeypatch.setattr(local_reuse, "MAX_FILES", 2)
    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    state = local_reuse.LocalReuse.load(slot, key, "a" * 64)
    origin = ("b" * 40, "12345678-0000-0000-0000-123456789abc")
    state.keys = {"one": "1" * 64, "two": "2" * 64}
    state.persist(dict.fromkeys(state.keys, origin))
    current = local_reuse.LocalReuse.load(slot, key, state.scope)
    current.keys = {"three": "3" * 64}
    current.begin(set())
    remaining = local_reuse.LocalReuse.load(slot, key, state.scope).known
    assert len(remaining) == 1 and remaining.keys() < set(state.keys.values())
    current.persist({"three": origin})
    assert local_reuse.LocalReuse.load(slot, key, state.scope).known == remaining | {
        "3" * 64: origin
    }


def test_reuse_requires_ancestry_and_the_entire_immutable_preview(tmp_path):
    from ocr_toolkit.local_incremental import PreviewFile
    from ocr_toolkit.local_incremental_state import IncrementalError, identity_key
    from ocr_toolkit.local_reuse import LocalReuse
    from ocr_toolkit.review_range import ReviewRange

    execution = load_script().execution
    environment = execution._isolated_probe_environment(tmp_path / "home")
    root, base, head = execution._synthetic_repo(tmp_path, environment)
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    slot = directory / "reuse.json"
    key = identity_key(slot)
    tracker = LocalReuse.load(slot, key, "a" * 64)
    with pytest.raises(IncrementalError, match="merge-base"):
        tracker.inspect(root, ReviewRange(head, base), environment, {})
    with pytest.raises(IncrementalError, match="preview differs"):
        tracker.inspect(root, ReviewRange(base, head), environment, {})
    assert not tracker.keys and not tracker.path.exists()
    preview = {"example.py": PreviewFile("modified", 1, 1, True, "")}
    tracker.inspect(root, ReviewRange(base, head), environment, preview)
    origin = (head, "12345678-0000-0000-0000-123456789abc")
    tracker.persist({"example.py": origin})
    retry = LocalReuse.load(slot, key, tracker.scope)
    retry.inspect(root, ReviewRange(base, head), environment, preview)
    assert retry.matching == {"example.py": origin} and not retry.counts_only(None)
    retry.begin(set())
    assert not LocalReuse.load(slot, key, tracker.scope).known


def test_excluded_rename_keeps_origin_without_claiming_reuse(tmp_path):
    from ocr_toolkit.local_incremental import PreviewFile
    from ocr_toolkit.local_reuse import LocalReuse
    from ocr_toolkit.review_range import ReviewRange

    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, _, first = execution._synthetic_repo(tmp_path, env)
    execution._run(["git", "mv", "example.py", "moved.py"], cwd=root, env=env)
    execution._run(["git", "commit", "-m", "rename"], cwd=root, env=env)
    head = execution._run(["git", "rev-parse", "HEAD"], cwd=root, env=env).strip()
    tracker = LocalReuse(tmp_path / "slot", b"key", "scope")
    tracker.inspect(
        root,
        ReviewRange(first, head),
        env,
        {"moved.py": PreviewFile("renamed", 0, 0, False, "excluded")},
    )
    assert tracker.old_paths == {"moved.py": "example.py"}
    assert not tracker.keys and not tracker.matching


def test_exclusion_patterns_are_literal_and_bounded_in_utf8():
    from ocr_toolkit.local_incremental_state import IncrementalError
    from ocr_toolkit.local_reuse import exclusion_patterns

    paths = {"src/[hot]*?.{js,ts}"}
    with pytest.raises(IncrementalError, match="uniquely"):
        exclusion_patterns(paths, paths, None)
    for paths in ({"src/A.ts", "src/a.ts"}, {"a,b.ts"}):
        with pytest.raises(IncrementalError, match="uniquely"):
            exclusion_patterns(paths, paths, None)
    paths = {"src/[hot]*?.{ts}"}
    assert exclusion_patterns(paths, paths, "vendor/**") == r"vendor/**,src/\[hot\]\*\?.\{ts\}"
    paths = {f"{i:03d}/" + "界" * 100 for i in range(110)}
    with pytest.raises(IncrementalError, match="limit"):
        exclusion_patterns(paths, paths, None)


def test_type_change_uses_only_local_git_and_declines_file_reuse(tmp_path, monkeypatch):
    from ocr_toolkit import local_reuse
    from ocr_toolkit.local_incremental import PreviewFile
    from ocr_toolkit.local_incremental_state import IncrementalError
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
    read_diff = local_reuse.immutable_raw_diff

    def offline_diff(root, base, head, env, **options):
        assert env["GIT_ALLOW_PROTOCOL"] == "" and env["GIT_NO_LAZY_FETCH"] == "1"
        return read_diff(root, base, head, env, **options)

    monkeypatch.setattr(local_reuse, "immutable_raw_diff", offline_diff)
    tracker = local_reuse.LocalReuse(tmp_path / "slot", b"key", "scope")
    with pytest.raises(IncrementalError, match="unsupported local review file identity"):
        tracker.inspect(
            root,
            ReviewRange(first, head),
            environment,
            {"app.ts": PreviewFile("modified", 1, 1, True, "")},
        )


def test_count_explanation_requires_matching_files_and_same_prior_preview(tmp_path):
    from ocr_toolkit.local_reuse import LocalReuse, _digest

    history = LocalReuse(tmp_path / "slot", b"k", "a" * 64)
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
