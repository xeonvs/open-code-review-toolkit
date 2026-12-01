"""Changed-head local review selection, bounded state and real OCR provenance."""

import json
import os
import re
import stat
import threading
from collections import Counter
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, local_incremental, local_incremental_imports, provider_config
from ocr_toolkit.config_writer import write_ocr_config
from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.artifacts import repository_artifacts
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.local_incremental_dependencies import dependency_path
from ocr_toolkit.local_incremental_imports import StaticImport, import_dependencies
from ocr_toolkit.local_incremental_state import (
    CachedFile,
    DependencyScope,
    IncrementalError,
    ReviewCache,
    cache_path_for,
    read_cache,
    write_cache,
)
from ocr_toolkit.ocr_result import encode_ocr_result, transform_ocr_result
from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
from ocr_toolkit.reporting.incremental import RESULT_KEY, IncrementalReport, ReusedFile
from ocr_toolkit.reporting.model import failed_report
from ocr_toolkit.result_contract import ReviewOutcome
from ocr_toolkit.review_range import ReviewRange
from tests.diagrams.support import references
from tests.test_ocr_compat import load_script

_RUN = "11111111-1111-1111-1111-111111111111"


def _fixture(tmp_path, environment):
    compat = load_script()
    paths = sorted(f"module_{index:02}.py" for index in range(17))
    baseline = "".join(f"def value_{index}():\n    return 1 + {index}\n" for index in range(20))
    changed = baseline.replace("return 1 +", "return 2 +")
    first, *others = paths
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=first,
        baseline=baseline,
        changed=changed,
        context_files=dict.fromkeys(others, baseline),
    )
    head = _edit(root, environment, dict.fromkeys(others, changed))
    return root, base, head, paths, changed


def _edit(root, environment, files):
    compat = load_script()
    for path, content in files.items():
        (root / path).write_text(content, encoding="utf-8")
    compat.execution._run(["git", "add", *files], cwd=root, env=environment)
    compat.execution._run(
        ["git", "commit", "-m", "adjust example values"], cwd=root, env=environment
    )
    return compat.execution._run(["git", "rev-parse", "HEAD"], cwd=root, env=environment).strip()


def _review_preview(paths):
    return json.dumps(
        {
            "files": [
                {
                    "path": path,
                    "status": "modified",
                    "insertions": 1,
                    "deletions": 1,
                    "will_review": selected,
                    **({} if selected else {"exclude_reason": "user_exclude"}),
                }
                for path, selected in paths.items()
            ],
            "total_files": len(paths),
            "total_insertions": len(paths),
            "total_deletions": len(paths),
            "excluded_count": list(paths.values()).count(False),
            "reviewable_count": sum(paths.values()),
        }
    ).encode()


def test_private_cache_rejects_injected_shape_and_link(tmp_path):
    path = tmp_path / "incremental.json"
    cache = ReviewCache(
        ReviewRange("a" * 40, "b" * 40),
        "c" * 64,
        "d" * 64,
        {"sample.py": CachedFile("100644", "e" * 40, "b" * 40, _RUN, ())},
        "f" * 64,
    )
    write_cache(path, cache)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert read_cache(path) == cache
    raw = json.loads(path.read_text())
    raw["files"]["sample.py"]["unknown"] = True
    path.write_text(json.dumps(raw))
    with pytest.raises(IncrementalError, match="unsupported shape"):
        read_cache(path)
    target = tmp_path / "target"
    path.rename(target)
    path.symlink_to(target)
    with pytest.raises(OSError):
        read_cache(path)
    write_cache(path, cache)
    assert not path.is_symlink()
    assert json.loads(target.read_text()) == raw


def test_checkout_slot_tracks_branch_detached_worktree_and_credential(tmp_path, monkeypatch):
    compat = load_script()
    operator_home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(operator_home)
    root, base, head, paths, _ = _fixture(tmp_path, environment)
    isolated_home = tmp_path / "isolated"
    isolated_home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(isolated_home))
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)

    def prepare(checkout, token="synthetic-first-token"):
        write_ocr_config({"llm": {"auth_token": token}})
        session = local_incremental.prepare(
            repository_artifacts(checkout),
            ReviewRange(base, head),
            operator_home=operator_home,
            args=["--from", base, "--to", head],
            native_version=RECOMMENDED_OCR_VERSION,
            bootstrap=f"- head: `{head}`\n",
            external_tools=False,
            diagram=False,
            dlp_enabled=True,
        )
        assert session is not None
        return session

    def save_sample(session):
        path = paths[0]
        item = GitRepositoryReader(session.root).object_at(head, path)
        assert item is not None
        session.current = {path: item}
        session.full = {path: local_incremental.PreviewFile("modified", 1, 1, True, "")}
        session.native_run, session.native_rules = _RUN, "d" * 64
        session._stage((), ())
        session.save()

    first = prepare(root)
    changed_credential = prepare(root, "synthetic-other-token")
    assert changed_credential.cache_path == first.cache_path
    assert changed_credential.digest != first.digest
    assert not first.cache_path.is_relative_to(root)
    assert "synthetic-" not in first.digest and "synthetic-" not in changed_credential.digest
    assert first.checkout_scope == "refs/heads/main"
    save_sample(first)
    compat.execution._run(["git", "switch", "-c", "other"], cwd=root, env=environment)
    other = prepare(root)
    assert other.cache_path == first.cache_path and other.digest != first.digest
    assert other.prior is not None and other.prior.inputs_digest == first.digest
    save_sample(other)
    compat.execution._run(["git", "switch", "main"], cwd=root, env=environment)
    back = prepare(root)
    assert back.digest == first.digest
    assert back.prior is not None and back.prior.inputs_digest == other.digest

    linked = tmp_path / "linked"
    compat.execution._run(
        ["git", "worktree", "add", "--detach", str(linked), head], cwd=root, env=environment
    )
    detached = prepare(linked)
    assert detached.checkout_scope == "detached"
    assert detached.cache_path != first.cache_path
    assert detached.prior is None
    save_sample(detached)
    assert read_cache(detached.cache_path) is not None
    detached.cache_path.unlink()
    assert prepare(linked).prior is None
    with pytest.raises(IncrementalError, match="outside Git"):
        cache_path_for(root, linked)


def _prepare_session(root, base, head, operator_home):
    write_ocr_config({"llm": {"auth_token": "synthetic-first-token"}})
    return local_incremental.prepare(
        repository_artifacts(root),
        ReviewRange(base, head),
        operator_home=operator_home,
        args=["--from", base, "--to", head],
        native_version=RECOMMENDED_OCR_VERSION,
        bootstrap=f"- head: `{head}`\n",
        external_tools=False,
        diagram=False,
        dlp_enabled=True,
    )


def _incremental_fixture(tmp_path, monkeypatch):
    compat = load_script()
    operator_home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(operator_home)
    root, base, head, _paths, _ = _fixture(tmp_path, environment)
    isolated_home = tmp_path / "isolated"
    isolated_home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(isolated_home))
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    return root, base, head, operator_home


def test_editor_selection_variables_do_not_disqualify_incremental_review(tmp_path, monkeypatch):
    root, base, head, operator_home = _incremental_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("GIT_EDITOR", "true")
    monkeypatch.setenv("GIT_SEQUENCE_EDITOR", "true")
    session = _prepare_session(root, base, head, operator_home)
    assert session is not None
    assert "GIT_EDITOR" not in session.child_environment
    assert "GIT_SEQUENCE_EDITOR" not in session.child_environment


def test_unsupported_git_setting_is_named_in_fallback_message(tmp_path, monkeypatch, capsys):
    root, base, head, operator_home = _incremental_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", "/nonexistent")
    assert _prepare_session(root, base, head, operator_home) is None
    assert "GIT_CEILING_DIRECTORIES" in capsys.readouterr().err


def test_unknown_git_setting_name_and_value_stay_out_of_fallback_message(
    tmp_path, monkeypatch, capsys
):
    root, base, head, operator_home = _incremental_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("GIT_X\nINJECTED_NAME", "secret-value")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", "/nonexistent")
    assert _prepare_session(root, base, head, operator_home) is None
    err = capsys.readouterr().err
    assert "GIT_CEILING_DIRECTORIES" in err
    assert "INJECTED_NAME" not in err
    assert "secret-value" not in err
    assert "/nonexistent" not in err
    assert len(err.strip().splitlines()) == 1


@pytest.mark.parametrize("narrowed", (False, True))
def test_native_handoff_at_limit_keeps_local_marker_when_narrowed(tmp_path, monkeypatch, narrowed):
    result = tmp_path / "result.json"
    native = {"status": "success", "comments": [], "groups": ["value " * 200]}
    raw = encode_ocr_result(native)
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", str(len(raw)))
    result.write_bytes(raw)
    files = (ReusedFile("module.py", "b" * 40, _RUN, ()),) if narrowed else ()
    report = IncrementalReport(files, 0, "Full review" if not narrowed else "")
    finalized = transform_ocr_result(
        result, lambda value: local_incremental._bounded_incremental_result(value, report)
    )
    assert stat.S_IMODE(result.stat().st_mode) == 0o600
    assert result.stat().st_size <= len(raw)
    assert json.loads(result.read_text()) == finalized
    if narrowed:
        assert finalized[RESULT_KEY]["details_in_report"] is True
        assert finalized[RESULT_KEY]["reused_count"] == 1
    else:
        assert finalized == native


def test_compact_native_handoff_cannot_claim_success_without_fresh_findings(tmp_path, monkeypatch):
    path = tmp_path / "result.json"
    native = {
        "status": "complete",
        "manifest": {"run_id": _RUN},
        "comments": [{"content": "synthetic " * 120}],
    }
    raw = encode_ocr_result(native)
    path.write_bytes(raw)
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", str(len(raw)))
    incremental = IncrementalReport((ReusedFile("module.py", "b" * 40, _RUN, ()),), 0)
    result = transform_ocr_result(
        path, lambda value: local_incremental._bounded_incremental_result(value, incremental)
    )
    assert set(result) == {RESULT_KEY}
    assert result[RESULT_KEY]["native_findings_omitted"] == 1
    assert result[RESULT_KEY]["status"] == "incomplete"
    assert json.loads(path.read_text()) == result


def test_unknown_dependency_scope_is_saved_and_forces_full_recheck(tmp_path, capsys):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, previous, paths, previous_text = _fixture(tmp_path, environment)
    path = paths[0]
    full = {path: local_incremental.PreviewFile("modified", 1, 1, True, "")}
    reader = GitRepositoryReader(root)
    entry = reader.object_at(previous, path)
    assert entry is not None
    session = local_incremental.IncrementalSession(
        root,
        tmp_path / "incremental.json",
        ReviewRange(base, previous),
        [],
        "c" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        full=full,
        current={path: entry},
        native_run=_RUN,
        native_rules="d" * 64,
    )
    session._stage((), ())
    session.save()
    cache = read_cache(session.cache_path)
    assert cache is not None and cache.files[path].scope is None
    assert "Verified group dependencies for 0 of 1 files" in capsys.readouterr().err
    head = _edit(root, environment, {path: previous_text.replace("return 2 +", "return 3 +")})
    followup = local_incremental.IncrementalSession(
        root,
        session.cache_path,
        ReviewRange(base, head),
        [],
        session.digest,
        (),
        (),
        session.matcher,
        cache,
    )
    preview = {
        "files": [
            {
                "path": path,
                "status": "modified",
                "will_review": True,
                "insertions": 1,
                "deletions": 1,
            }
        ],
        "total_files": 1,
        "total_insertions": 1,
        "total_deletions": 1,
        "reviewable_count": 1,
        "excluded_count": 0,
    }
    assert followup.select(json.dumps(preview).encode()) is None
    assert "saved with unverified group dependencies" in followup.reason


def test_dependency_closure_and_current_finding_admission(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, prior, paths, original = _fixture(tmp_path, environment)
    provider, dependent, transitive, *unrelated = paths
    dependency = f"from {Path(provider).stem} import named_export\n"
    dependent_text = dependency + original
    transitive_text = f"from {Path(dependent).stem} import another_export\n" + original
    prior = _edit(root, environment, {dependent: dependent_text, transitive: transitive_text})
    updated = _edit(root, environment, {provider: original.replace("return 2 +", "return 3 +")})
    reader = GitRepositoryReader(root)
    assert local_incremental._independent_paths(
        reader, prior, updated, set(paths), {provider}
    ) == set(unrelated)

    path = unrelated[0]
    entry = reader.object_at(updated, path)
    assert entry is not None
    finding = {
        "path": path,
        "start_line": 2,
        "end_line": 2,
        "content": "Review the return value.",
        "existing_code": "    return 2 + 0",
    }
    files = {
        path: CachedFile(
            entry.mode,
            entry.object_sha,
            prior,
            _RUN,
            (
                finding,
                {**finding, "content": "opaque-marker-only-for-this-test"},
                {**finding, "start_line": 999, "end_line": 999},
                {**finding, "existing_code": "other_name = 3"},
            ),
        )
    }
    result, dropped = local_incremental._revalidate(
        root, updated, files, ForbiddenMatcher.compile(("opaque-marker-only-for-this-test",))
    )
    assert result[0].findings == (finding,)
    assert dropped == 3


def test_a_removed_reference_keeps_the_old_callee_fresh(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, _, paths, _ = _fixture(tmp_path, environment)
    caller, old, new, *unrelated = paths
    old_caller = "def run_probe():\n    return health_check()\n"
    previous = _edit(
        root,
        environment,
        {
            caller: old_caller,
            old: "def health_check():\n    return 1\n",
            new: "def readiness_probe():\n    return 2\n",
        },
    )
    head = _edit(root, environment, {caller: old_caller.replace("health_check", "readiness_probe")})
    assert local_incremental._independent_paths(
        GitRepositoryReader(root), previous, head, set(paths), {caller}
    ) == set(unrelated)


def test_reexport_through_unchanged_modules_and_unresolved_local_import_are_fresh(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    implementation = "src/project/implementation.py"
    caller = "consumer.py"
    unresolved = "opaque.py"
    unrelated = "plain.py"
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=implementation,
        baseline="def implementation():\n    return 1\n",
        changed="def implementation():\n    return 2\n",
        context_files={
            "src/project/__init__.py": "from .facade import renamed\n",
            "src/project/facade.py": "from .implementation import implementation as renamed\n",
            caller: "from project import renamed\ndef check():\n    return renamed() + 1\n",
            unresolved: "from project.missing import item\ndef other():\n    return item + 1\n",
            unrelated: "def untouched():\n    return 1\n",
        },
    )
    members = {implementation, caller, unresolved, unrelated}
    before = {
        path: (root / path).read_text().replace(" + 1", " + 2").replace("return 1", "return 2")
        for path in members - {implementation}
    }
    prior = _edit(root, environment, before)
    head = _edit(root, environment, {implementation: "def implementation():\n    return 3\n"})
    reader = GitRepositoryReader(root)
    assert set(reader.changed_paths(base, head)) == members
    assert local_incremental._independent_paths(reader, prior, head, members, {implementation}) == {
        unrelated
    }


@pytest.mark.parametrize(
    "statement",
    (
        "from importlib import import_module",
        "from importlib import import_module as resolve",
        "from builtins import __import__ as load",
        "from builtins import len, exec as evaluate",
        "from importlib import util as sources",
        "from importlib.util import spec_from_file_location as spec",
        "from importlib.machinery import SourceFileLoader as loader",
        "from importlib.metadata import entry_points as available",
        "from importlib.resources.readers import FileReader as reader",
        "from pkgutil import resolve_name as lookup",
        "from pydoc import locate",
        "from pydoc import locate as lookup",
        "from pydoc import *",
        "import pydoc as docs\nlookup = docs.locate",
        "from runpy import run_module as run",
        "from zipimport import zipimporter as archive",
        "from importlib import *",
        "import importlib.util as sources",
    ),
)
def test_loader_import_is_dynamic_before_alias_binding(statement):
    module = local_incremental._python_module(statement)
    assert module.dynamic_imports
    assert module.static_imports


@pytest.mark.parametrize("binding", ("__builtins__", "another_module.__builtins__"))
def test_builtin_namespace_can_provide_a_dynamic_loader(binding):
    assert local_incremental._python_module(f"builtins_namespace = {binding}").dynamic_imports


@pytest.mark.parametrize(
    "statement",
    (
        "from pathlib import Path as LocalPath",
        "from builtins import len as measure",
        "from importlib.metadata import PackageNotFoundError, version as read_version",
        "from .importlib import import_module as local_import",
        "from .pydoc import locate as lookup",
    ),
)
def test_static_imports_with_aliases_keep_their_ordinary_classification(statement):
    module = local_incremental._python_module(statement)
    assert not module.dynamic_imports
    assert module.static_imports


def test_import_planner_keeps_loader_module_and_its_importers_fresh(tmp_path, monkeypatch):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, _, paths, original = _fixture(tmp_path, environment)
    loader, caller, changed, *unrelated = paths
    prior = _edit(
        root,
        environment,
        {
            loader: "from importlib import import_module as resolve\n" + original,
            caller: f"from {Path(loader).stem} import resolve as lookup\n" + original,
        },
    )
    head = _edit(root, environment, {changed: original.replace("return 2 +", "return 3 +")})
    preview = _review_preview(dict.fromkeys(paths, True))
    cache = ReviewCache(
        ReviewRange(base, prior),
        "c" * 64,
        "d" * 64,
        {
            entry.path: CachedFile(
                entry.mode, entry.object_sha, prior, _RUN, (), DependencyScope((entry.path,), ())
            )
            for entry in GitRepositoryReader(root).list_objects(prior)
            if entry.path in paths
        },
        local_incremental._preview_digest(local_incremental._preview(preview)),
    )
    session = local_incremental.IncrementalSession(
        root,
        tmp_path / "incremental.json",
        ReviewRange(base, head),
        [],
        cache.inputs_digest,
        (),
        (),
        ForbiddenMatcher.compile(()),
        cache,
    )
    assert session.select(preview) == ["--exclude", ",".join(unrelated)]
    assert set(session.proposed or ()) == set(unrelated)

    monkeypatch.setattr(local_incremental_imports, "_MAX_IMPORT_RESOLUTION_STEPS", len(paths))
    limited = replace(session, proposed=None)
    assert limited.select(preview) is None
    assert limited.proposed is None
    assert "dependency inputs could not be qualified" in limited.reason


def test_import_resolution_work_is_charged_before_visiting_ambiguous_candidates(monkeypatch):
    candidates = (
        "src/pkg/helpers.py",
        "compat/pkg/helpers.py",
        "examples/pkg/helpers.py",
    )
    paths = ("caller.py", *candidates)
    selected = {"caller.py": ((StaticImport("pkg.helpers"),), False)}
    visited = []

    def load_imports(path):
        visited.append(path)
        return (), False

    dependencies = import_dependencies(paths, selected, load_imports)
    assert set(visited) == set(candidates)
    assert dependencies.dependants({candidates[0]}) == {candidates[0], "caller.py"}

    visited.clear()
    monkeypatch.setattr(local_incremental_imports, "_MAX_IMPORT_RESOLUTION_STEPS", 10)
    with pytest.raises(IncrementalError, match="work limit"):
        import_dependencies(paths, selected, load_imports)
    assert visited == []


def test_import_resolution_charges_member_queries_with_no_candidates(monkeypatch):
    paths = ("caller.py",)
    selected = {
        "caller.py": ((StaticImport("pkg.optional.helpers", 0, ("first", "second")),), False)
    }

    def load_imports(path):
        pytest.fail(f"unexpected dependency: {path}")

    assert import_dependencies(paths, selected, load_imports).unknown == {"caller.py"}
    monkeypatch.setattr(local_incremental_imports, "_MAX_IMPORT_RESOLUTION_STEPS", 10)
    with pytest.raises(IncrementalError, match="work limit"):
        import_dependencies(paths, selected, load_imports)


@pytest.mark.parametrize("character_limit", (170, 300))
def test_import_resolution_charges_qualified_keys_and_package_prefixes(
    monkeypatch, character_limit
):
    helper = "examples/example_namespace/pkg/nested/helper.py"
    initializer = "examples/example_namespace/pkg/__init__.py"
    paths = ("caller.py", helper, initializer)
    selected = {"caller.py": ((StaticImport("pkg.nested.helper"),), False)}
    visited = []

    def load_imports(path):
        visited.append(path)
        return (), False

    assert not import_dependencies(paths, selected, load_imports).unknown
    assert set(visited) == {helper, initializer}
    visited.clear()

    # Both caps fit the immutable path inventory and lookup of the short module name.
    # The lower one stops at the full key and the higher one stops at the prefix scan.
    monkeypatch.setattr(local_incremental_imports, "_MAX_IMPORT_LOOKUP_CHARS", character_limit)
    with pytest.raises(IncrementalError, match="work limit"):
        import_dependencies(paths, selected, load_imports)
    assert visited == []


def test_dropped_finding_requires_fresh_review_for_its_entire_group(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, head, paths, _ = _fixture(tmp_path, environment)
    group = tuple(paths[:2])
    scope = DependencyScope(group, ())
    reader = GitRepositoryReader(root)
    current = {path: reader.object_at(head, path) for path in group}
    record = {"path": group[0], "start_line": 9999, "end_line": 9999, "content": "Old finding."}
    assert all(entry is not None for entry in current.values())
    carried = {
        path: CachedFile(
            entry.mode, entry.object_sha, head, _RUN, (record,) if path == group[0] else (), scope
        )
        for path, entry in current.items()
    }
    session = local_incremental.IncrementalSession(
        root,
        tmp_path / "incremental.json",
        ReviewRange(base, head),
        [],
        "c" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        full={path: local_incremental.PreviewFile("modified", 1, 1, True, "") for path in group},
        current=current,
        carried=carried,
        native_rules="d" * 64,
        complete=True,
    )
    report = replace(
        failed_report("result-validation"),
        outcome=ReviewOutcome("complete", "clean", False),
        publication={"state": "passed"},
    )
    result, _ = session.admit({"status": "complete", "comments": []}, report, forbidden=())
    assert result[RESULT_KEY]["dropped_findings"] == 1
    session.save()
    cache = read_cache(session.cache_path)
    assert cache is not None and {
        path for path, item in cache.files.items() if item.scope is None
    } == set(group)


def test_static_dependency_qualification_follows_content_under_arbitrary_names(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    content = "def compute_value():\n    return 1\n"
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="script",
        baseline=content,
        changed=content.replace("return 1", "return 2"),
        context_files={"specimen.data": "def other_value():\n    return 7\n"},
    )
    current = _edit(root, environment, {"script": content.replace("return 1", "return 3")})
    reader = GitRepositoryReader(root)
    assert local_incremental._independent_paths(
        reader, prior, current, {"script", "specimen.data"}, {"script"}
    ) == {"specimen.data"}
    shared = _edit(root, environment, {"script": "shared_value = 5\n" + content})
    with pytest.raises(IncrementalError, match="shared declarations"):
        local_incremental._independent_paths(
            reader, prior, shared, {"script", "specimen.data"}, {"script"}
        )


@pytest.mark.parametrize("rule", ("manual.TXT", "guidance/intro.markdown", ".md"))
def test_native_file_rule_references_fail_incremental_qualification(tmp_path, rule):
    path = tmp_path / "rule.json"
    path.write_text(json.dumps({"rules": [{"path": "**/*.py", "rule": rule}]}))
    with pytest.raises(IncrementalError, match="inline rules"):
        local_incremental._rule_layer(path)


def test_narrowed_preview_requires_exact_selection(tmp_path):
    cache = CachedFile("100644", "d" * 40, "b" * 40, _RUN, ())
    session = local_incremental.IncrementalSession(
        tmp_path,
        tmp_path / "unused.json",
        ReviewRange("a" * 40, "c" * 40),
        [],
        "d" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        full=local_incremental._preview(_review_preview({"new.py": True, "same.py": True})),
        proposed={"same.py": cache},
    )
    assert not session.confirm(_review_preview({"new.py": False, "same.py": False}))
    assert session.carried is None
    assert session.confirm(_review_preview({"new.py": True, "same.py": False}))
    assert session.carried == {"same.py": cache}
    assert session.fresh == {"new.py"}
    with pytest.raises(IncrementalError, match="narrowed"):
        session.verify_native({"manifest": {}})


@pytest.mark.parametrize(
    "analysis_input, source_reads", (("flag", False), ("env", False), ("flag", True))
)
def test_native_incremental_reviews_two_files_reuses_fifteen_and_invalidates_rules(
    tmp_path,
    monkeypatch,
    qualified_native_ocr,
    capsys,
    analysis_input,
    source_reads,
):
    _native_incremental_case(
        tmp_path, monkeypatch, qualified_native_ocr, capsys, analysis_input, source_reads
    )


def test_native_diagram_and_analysis_seed_independent_file_groups(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_incremental_case(
        tmp_path, monkeypatch, qualified_native_ocr, capsys, "flag", False, diagram=True
    )


def test_native_incomplete_carried_finding_returns_partial_after_delivery(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_incremental_case(
        tmp_path, monkeypatch, qualified_native_ocr, capsys, "flag", False, drop=True
    )


def _native_incremental_case(
    tmp_path,
    monkeypatch,
    qualified_native_ocr,
    capsys,
    analysis_input,
    source_reads,
    *,
    diagram=False,
    drop=False,
):
    qualifying_candidate = bool(os.environ.get("OCR_QUALIFY_CANDIDATE"))
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ocr").symlink_to(binary)
    environment["PATH"] = f"{bin_dir}{os.pathsep}{environment['PATH']}"
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_", "CI_")):
            monkeypatch.delenv(name)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "")
    monkeypatch.setenv("GIT_NO_LAZY_FETCH", "1")

    root, base, first, paths, previous_text = _fixture(tmp_path, environment)
    monkeypatch.chdir(root)
    seen: Counter[str] = Counter()
    lock = threading.Lock()
    direct_affected, direct_unchanged, broad = paths[2:5]
    direct_targets = {direct_affected: paths[0], direct_unchanged: paths[5]}
    confirmed_reads: set[str] = set()
    confirmed_negative_search: set[str] = set()
    diagram_on = False
    diagram_owner = paths[0]
    confirmed_diagram: set[str] = set()

    def tool_script(request):
        messages = request["messages"]
        names = [
            call["function"]["name"]
            for message in messages
            for call in message.get("tool_calls") or ()
        ]
        path = compat.peer._StubHandler._review_path(messages)
        assert path in paths
        if not names:
            reviewed = set()
            for message in messages:
                content = message.get("content")
                if isinstance(content, str):
                    for block in re.findall(r"<review_files>(.*?)</review_files>", content, re.S):
                        reviewed.update(re.findall(r'<file path="([^"\r\n]+)">', block))
            assert path in reviewed and reviewed <= set(paths)
            with lock:
                seen.update(reviewed)
            name, arguments = "ocr_toolkit_evidence", {"action": "summary"}
        elif diagram_on and path == diagram_owner and len(names) == 1:
            assert any(tool["function"]["name"] == DIAGRAM_TOOL_NAME for tool in request["tools"])
            name, arguments = "file_read_diff", {"path_array": paths[1:]}
        elif diagram_on and path == diagram_owner and len(names) == 2:
            assert any(
                f"==== FILE: {paths[-1]} ====" in (message.get("content") or "")
                for message in messages
            )
            name, arguments = (
                DIAGRAM_TOOL_NAME,
                {
                    "state": "generated",
                    "base_sha": base,
                    "head_sha": first,
                    "diagram": {
                        "kind": "flowchart",
                        "nodes": [
                            {
                                "id": "start",
                                "kind": "step",
                                "label": "Start change",
                                "references": references(paths[0], 2, 2),
                            },
                            {
                                "id": "finish",
                                "kind": "step",
                                "label": "Finish change",
                                "references": references(paths[-1], 2, 2),
                            },
                        ],
                        "edges": [
                            {
                                "source": "start",
                                "target": "finish",
                                "condition": "Next step",
                                "references": references(paths[-1], 2, 2),
                            }
                        ],
                    },
                },
            )
        elif source_reads and len(names) == 1 and path in direct_targets:
            name, arguments = (
                "file_read",
                {
                    "file_path": direct_targets[path],
                    "side": "new",
                    "start_line": 2,
                    "end_line": 2,
                },
            )
        elif source_reads and len(names) == 1 and path == broad:
            name, arguments = "code_search", {"search_text": "missing_synthetic_symbol"}
        elif "code_comment" not in names:
            rendered = [
                message.get("content", "") for message in messages if message.get("role") == "tool"
            ]
            if DIAGRAM_TOOL_NAME in names and any(
                '"received"' in response for response in rendered
            ):
                with lock:
                    confirmed_diagram.add(path)
            if "file_read" in names and any(
                f"File: {direct_targets[path]} (Total lines:" in response for response in rendered
            ):
                with lock:
                    confirmed_reads.add(path)
            if "code_search" in names and any(
                "No matches found" in response for response in rendered
            ):
                with lock:
                    confirmed_negative_search.add(path)
            name, arguments = (
                "code_comment",
                {
                    "comments": [
                        {
                            "path": path,
                            "existing_code": "    return 2 + 0"
                            if path not in changed_now
                            else "    return 3 + 0",
                            "thinking": "Synthetic private reasoning.",
                            "content": "Review the return value.",
                            "category": "maintainability",
                            "severity": "low",
                        }
                    ]
                },
            )
        else:
            name, arguments = "task_done", {}
        return {"name": name, "arguments": json.dumps(arguments)}, f"incremental-{len(names)}"

    changed_now = set()
    with compat.peer._stub_gateway(tool_script=tool_script) as url:
        original_url_parser = provider_config._parse_https_url
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda candidate, option: (
                urlsplit(candidate) if candidate == url else original_url_parser(candidate, option)
            ),
        )
        for key, value in {
            "OCR_LLM_URL": url,
            "OCR_LLM_MODEL": "synthetic-model",
            "OCR_LLM_TOKEN": "synthetic-token",
            "OCR_LLM_PROTOCOL": "openai",
            "OCR_REVIEW_EFFORT": "low",
            "OCR_TELEMETRY_ENABLED": "false",
        }.items():
            monkeypatch.setenv(key, value)

        def run(label, head, *, incremental=True, analysis=False, expected_exit=0):
            result, diagnostic, report = (
                tmp_path / f"{label}.{part}" for part in ("json", "stderr", "md")
            )
            seen.clear()
            switches = ["--incremental"] if incremental else []
            if analysis:
                switches += ["--analysis-max-tokens-budget", "2"]
                if analysis_input == "flag":
                    switches.append("--analysis")
            with monkeypatch.context() as invocation:
                if diagram_on:
                    invocation.setenv("OCR_REVIEW_DIAGRAM_MODE", "local")
                if analysis and analysis_input == "env":
                    invocation.setenv("OCR_ANALYSIS", "true")
                code = cli.main(
                    [
                        "review",
                        "--local",
                        *switches,
                        "--result",
                        str(result),
                        "--stderr",
                        str(diagnostic),
                        "--report",
                        str(report),
                        "--",
                        "--from",
                        base,
                        "--to",
                        head,
                        "--concurrency",
                        "2",
                        "--no-filter",
                    ]
                )
            captured = capsys.readouterr()
            assert code == expected_exit, (
                captured.err,
                diagnostic.read_text() if diagnostic.exists() else "",
                captured.out,
            )
            assert report.stat().st_mode & 0o077 == 0
            payload = json.loads(result.read_text())
            if incremental:
                assert "toolkit_incremental" in payload, captured.err
            return payload, report.read_text()

        diagram_on = diagram
        baseline, baseline_report = run("baseline", first, analysis=True)
        diagram_on = False
        assert seen == Counter(dict.fromkeys(paths, 1))
        assert baseline["toolkit_incremental"]["reused_count"] == 0
        assert (
            "A change diagram requires a full review."
            if diagram
            else "Behavior/Impact Analysis requires a full review."
        ) in baseline_report
        assert "toolkit_analysis" in baseline
        baseline_path = cache_path_for(Path(environment["HOME"]), root)
        cache = read_cache(baseline_path)
        assert cache is not None and cache.review_range.head == first
        assert not (root / ".review-context" / "incremental.json").exists()
        if diagram:
            assert confirmed_diagram == {diagram_owner}
            assert baseline["tool_calls"]["by_tool"][DIAGRAM_TOOL_NAME] == 1
            assert "```mermaid" in baseline_report
            assert cache.files[diagram_owner].scope is None
            assert all(cache.files[path].scope is not None for path in paths[1:])
        if source_reads:
            assert confirmed_reads == set(direct_targets)
            assert confirmed_negative_search == {broad}
            assert baseline["tool_calls"]["by_tool"]["code_search"] == 1
            assert cache.files[broad].scope is None
            assert "missing_synthetic_symbol" not in baseline_path.read_text()
            for source, target in direct_targets.items():
                scope = cache.files[source].scope
                assert scope is not None and scope.head_paths == (dependency_path(target),)
        old_run = baseline["manifest"]["run_id"]
        changed_now.update(paths[1:3] if diagram else paths[:2])
        corrupted_path = paths[-1]
        if drop:
            corrupted_file = cache.files[corrupted_path]
            cache.files[corrupted_path] = replace(
                corrupted_file, findings=({**corrupted_file.findings[0], "end_line": 9_999},)
            )
            write_cache(baseline_path, cache)
        edits = dict.fromkeys(changed_now, previous_text.replace("return 2 +", "return 3 +"))
        if source_reads:
            edits[paths[0]] = edits[paths[0]].replace(
                "return 3 + 19", "return 3 + 19  # missing_synthetic_symbol"
            )
        second = _edit(root, environment, edits)
        alternate = tmp_path / "different.git"
        compat.execution._run(
            ["git", "init", "--bare", str(alternate)], cwd=tmp_path, env=environment
        )
        # The normal comparison and native preview/subprocess must all use
        # the toolkit-owned Git view, even when the caller points Git elsewhere.
        with monkeypatch.context() as override:
            override.setenv("GIT_DIR", str(alternate))
            narrowed, markdown = run("narrowed", second, expected_exit=1 if drop else 0)
        expected_fresh = changed_now | ({direct_affected, broad} if source_reads else set())
        if diagram:
            expected_fresh.add(diagram_owner)
        if (
            qualifying_candidate
            and narrowed["status"] == "complete"
            and narrowed["toolkit_incremental"]["reused_count"] == 0
            and seen == Counter(dict.fromkeys(paths, 1))
        ):
            pytest.xfail(compat.settings.UNSUPPORTED_LOCAL_HANDOFF + "local_review_incremental")
        assert seen == Counter(dict.fromkeys(expected_fresh, 1)), narrowed["toolkit_incremental"]
        assert narrowed["manifest"]["input"]["resolved_head"] == second
        assert narrowed["manifest"]["coverage"]["reused"] == []
        assert {
            item["path"] for item in narrowed["manifest"]["coverage"]["completed"]
        } == expected_fresh
        carry = narrowed["toolkit_incremental"]
        assert "toolkit_analysis" not in narrowed
        if drop:
            assert carry["status"] == "incomplete" and carry["dropped_findings"] == 1
            assert carry["unconfirmed"][0]["path"] == corrupted_path
            assert "Review incomplete" in markdown and "requires fresh review" in markdown
            updated_cache = read_cache(baseline_path)
            assert updated_cache is not None and updated_cache.files[corrupted_path].scope is None
            return
        assert carry["reused_count"] == len(paths) - len(expected_fresh)
        assert carry["dropped_findings"] == 0
        assert {item["path"] for item in carry["reused"]} == set(paths) - expected_fresh
        assert all(
            item["source_head"] == first
            and item["source_run"] == old_run
            and len(item["findings"]) == 1
            for item in carry["reused"]
        )
        assert f"Toolkit coverage: reused {len(paths) - len(expected_fresh)}." in markdown
        assert f"Reused from `{first}`" in markdown
        assert (
            f"Native Coverage: selected {len(expected_fresh)}; completed {len(expected_fresh)}; reused 0"
            in markdown
        )
        if diagram:
            assert "```mermaid" not in markdown
            return

        # The project layer comes from the working directory and need not change the Git diff.
        rule = root / ".opencodereview" / "rule.json"
        rule.parent.mkdir(exist_ok=True)
        rule.write_text('{"rules":[{"path":"**/*.py","rule":"Review scalar assignments."}]}')
        changed_now.add(paths[2])
        third = _edit(
            root, environment, {paths[2]: previous_text.replace("return 2 +", "return 3 +")}
        )
        result, _ = run("invalidated", third)
        assert seen == Counter(dict.fromkeys(paths, 1))
        assert result["toolkit_incremental"]["reused_count"] == 0
        assert "rules" in result["toolkit_incremental"]["full_reason"]
        result, _ = run("ordinary", third, incremental=False)
        assert seen == Counter(dict.fromkeys(paths, 1))
        assert "toolkit_incremental" not in result
