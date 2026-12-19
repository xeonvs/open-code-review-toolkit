"""Real Git controls for the native Analysis repository."""

import pytest

from ocr_toolkit.evidence.analysis_view import prepare_analysis_view
from ocr_toolkit.evidence.gitlink_projection import make_gitlink_projection
from ocr_toolkit.evidence.gitlinks import plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from tests.test_gitlinks import _fixture, _git, _include_runner_config, _ordinary_exclusion_fixture


def _projection(repo, home, kind):
    repo.mkdir()
    home.mkdir(mode=0o700)
    if kind == "gitlink":
        base, head = _fixture(repo, "updated")
    else:
        base, head = _ordinary_exclusion_fixture(repo)
        if kind == "runner":
            _include_runner_config(repo)
    reader = GitRepositoryReader(repo, local_only=True)
    return make_gitlink_projection(
        reader, plan_review_input(reader, base, head), ordinary_config_home=home
    )


@pytest.mark.parametrize("kind", ["ordinary", "runner", "gitlink"])
def test_detached_view_binds_head_without_checkout(tmp_path, kind):
    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, kind)
    view = prepare_analysis_view(repo, home, projection)
    view.verify()
    assert _git(view.root, "rev-parse", "HEAD") == projection.plan.head_sha
    assert _git(view.root, "config", "--local", "diff.ignoreSubmodules") == "all"
    assert _git(view.root, "config", "--local", "core.attributesFile") == "/dev/null"
    assert not (view.root / projection.ordinary_diff[0].path).exists()
    assert "GIT_CONFIG_COUNT" not in view.environment
    assert view.environment["GIT_ALLOW_PROTOCOL"] == ""
    assert view.environment["GIT_NO_LAZY_FETCH"] == "1"


@pytest.mark.parametrize(
    "target, reason",
    [
        (".git/index", "index changed"),
        (".git/config", "metadata changed"),
        (".git/refs/replace", "Unexpected"),
        (".git/objects/info/alternates", "metadata changed"),
        (".git/info/grafts", "Unexpected"),
        (".gitignore", "metadata changed"),
    ],
)
def test_review_rejects_private_view_drift(tmp_path, target, reason):
    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, "ordinary")
    view = prepare_analysis_view(repo, home, projection)
    path = view.root / target
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("changed")
    with pytest.raises(RepositoryEvidenceError, match=reason):
        view.verify()


def test_detached_rules_and_attributes_are_pinned(tmp_path):
    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, "ordinary")
    rules = repo / ".opencodereview/rule.json"
    rules.parent.mkdir()
    rules.write_text('{"rules":[{"path":"*.py","rule":"Check retries.","merge_system_rule":true}]}')
    view = prepare_analysis_view(repo, home, projection)
    assert (view.root / ".opencodereview/rule.json").read_bytes() == rules.read_bytes()
    rules.unlink()
    with pytest.raises(RepositoryEvidenceError, match="source inputs changed"):
        view.verify()


@pytest.mark.parametrize("unsafe", ["attributes", "alt", "system", "index", "budget", "count"])
def test_unsupported_analysis_inputs_rejected_before_review(tmp_path, monkeypatch, unsafe):
    from ocr_toolkit.evidence import analysis_view

    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, "ordinary")
    if unsafe == "attributes":
        (repo / ".gitattributes").symlink_to(repo / "selected.py")
        reason = "unsafe"
    elif unsafe == "alt":
        (repo / ".git/objects/info/alternates").write_text("/outside\n")
        reason = "local objects"
    elif unsafe == "system":
        attr = tmp_path / "host.attributes"
        attr.write_text("*.py binary\n")
        original = analysis_view._git_output

        def system_path(root, args, env):
            if args == ["var", "GIT_ATTR_SYSTEM"]:
                return bytes(attr) + b"\n"
            return original(root, args, env)

        monkeypatch.setattr(analysis_view, "_git_output", system_path)
        reason = "System Git attributes"
    elif unsafe == "index":
        monkeypatch.setattr(analysis_view, "_MAX_INDEX_BYTES", 1)
        original = analysis_view._git_output

        def bounded(root, args, env):
            assert args[0] != "read-tree"
            return original(root, args, env)

        monkeypatch.setattr(analysis_view, "_git_output", bounded)
        reason = "unsafe or too large"
    elif unsafe == "budget":
        monkeypatch.setattr(analysis_view, "_MAX_INPUT_BYTES", 1)
        reason = "byte bound"
    else:
        monkeypatch.setattr(analysis_view, "_MAX_INPUTS", 1)
        reason = "count exceeds"
    with pytest.raises(RepositoryEvidenceError, match=reason):
        prepare_analysis_view(repo, home, projection)


def test_replacement_refs_remain_outside_private_object_view(tmp_path):
    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, "ordinary")
    base, head = projection.plan.base_sha, projection.plan.head_sha
    _git(repo, "replace", head, base)
    view = prepare_analysis_view(repo, home, projection)
    assert _git(repo, "show", "HEAD:selected.py") == "value = 1"
    assert _git(view.root, "show", "HEAD:selected.py") == "value = 2"
    assert _git(repo, "replace", "-l") == head
    (view.root / ".git/index").unlink()
    with pytest.raises(RepositoryEvidenceError, match="index is missing"):
        view.verify()


def test_private_view_rejects_an_ambiguous_alternates_path(tmp_path):
    repo, home = tmp_path / "source\nsecond", tmp_path / "private"
    projection = _projection(repo, home, "ordinary")
    with pytest.raises(RepositoryEvidenceError, match="object directory"):
        prepare_analysis_view(repo, home, projection)


def test_attributes_cannot_change_patch_after_original_qualification(tmp_path):
    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, "ordinary")
    (repo / ".gitattributes").write_text("*.py binary\n")
    with pytest.raises(RepositoryEvidenceError, match="patch differs"):
        prepare_analysis_view(repo, home, projection)


def test_submodule_ignores_are_scoped_to_qualified_names(tmp_path):
    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, "gitlink")
    (repo / ".gitmodules").write_text('[submodule "nested/schema"]\n\tpath = schema\n')
    _git(repo, "add", ".gitmodules")
    _git(repo, "commit", "-qm", "register module")
    reader = GitRepositoryReader(repo, local_only=True)
    plan = plan_review_input(reader, projection.plan.base_sha, _git(repo, "rev-parse", "HEAD"))
    view = prepare_analysis_view(repo, home, make_gitlink_projection(reader, plan))
    assert _git(view.root, "config", "--local", "submodule.nested/schema.ignore") == "all"


def test_unknown_system_attribute_location_is_not_assumed_empty(tmp_path, monkeypatch):
    from ocr_toolkit.evidence import analysis_view

    monkeypatch.setattr(analysis_view, "_git_output", lambda *_: b"relative/attributes\n")
    with pytest.raises(RepositoryEvidenceError, match="Unknown Git system"):
        analysis_view._check_system_attributes(tmp_path, {})


@pytest.mark.parametrize("stage", ["preview", "execution"])
@pytest.mark.parametrize("linked", [True, False])
def test_runner_rejects_preview_or_execution_drift(tmp_path, monkeypatch, stage, linked):
    """Use a real private Git view with a controlled native boundary."""
    from ocr_toolkit import review_analysis, review_runner
    from ocr_toolkit.evidence.artifacts import repository_artifacts

    repo, home = tmp_path / "source", tmp_path / "private"
    if linked:
        repo, _common, admin, reader, plan = _linked(tmp_path)
        home.mkdir()
        projection = make_gitlink_projection(reader, plan)
    else:
        projection = _projection(repo, home, "ordinary")
    monkeypatch.chdir(repo)
    plan = projection.plan
    result = tmp_path / "result.json"
    runs = []

    def preview(args, **kwargs):
        changed = stage == "preview" and "--repo" in args
        return review_runner.BackgroundQualification(
            preview_stdout=b"changed" if changed else b"original"
        )

    def execute(result_path, stderr_path, args, **kwargs):
        runs.append(args)
        result_path.write_text("unadmitted")
        if linked:
            (admin / "config.worktree").write_text("[core]\nignoreCase = false\n")
        else:
            (kwargs["native_root"] / ".git/index").unlink()
        return 0

    monkeypatch.setattr(review_runner, "_qualify_review_background", preview)
    monkeypatch.setattr(review_runner, "run_review", execute)
    state = review_runner.ReviewRunState(local=True, analysis=review_analysis.AnalysisOptions(True))
    identity = review_runner.ReviewIdentity(
        plan.head_sha, plan.base_sha, None, "off", None, plan.base_sha, "local"
    )
    with pytest.raises(
        review_runner.ReviewRunnerError,
        match="preview differs" if stage == "preview" else "changed during execution",
    ):
        review_runner._run_background_qualified_review(
            result,
            tmp_path / "stderr",
            ["--from", plan.base_sha, "--to", plan.head_sha],
            ocr_binary="ocr",
            session_home=home,
            artifacts=repository_artifacts(repo),
            refs=review_runner.ReviewRefs(plan.base_sha, plan.head_sha),
            identity=identity,
            projection=projection,
            state=state,
        )
    assert not result.exists()
    assert len(runs) == (0 if stage == "preview" else 1)


def test_detached_view_rejects_reversed_ancestry_and_git_admin_paths(tmp_path):
    from dataclasses import replace

    repo = tmp_path / "source"
    projection = _projection(repo, tmp_path / "home", "ordinary")
    plan = projection.plan
    reversed_plan = replace(plan, base_sha=plan.head_sha, head_sha=plan.base_sha)
    unsafe = replace(plan.ordinary[0], path="src/.GiT/config")
    for name, modified, reason in [
        ("reversed", reversed_plan, "endpoints differ"),
        ("admin", replace(plan, ordinary=(unsafe,)), "Unsafe Analysis metadata"),
    ]:
        home = tmp_path / name
        home.mkdir(mode=0o700)
        with pytest.raises(RepositoryEvidenceError, match=reason):
            prepare_analysis_view(repo, home, replace(projection, plan=modified))


def test_detached_ci_view_ignores_live_default_rule(tmp_path):
    repo, home = tmp_path / "source", tmp_path / "private"
    projection = _projection(repo, home, "ordinary")
    rules = repo / ".opencodereview/rule.json"
    rules.parent.mkdir()
    rules.write_text('{"rules":[]}')
    _git(repo, "add", ".opencodereview/rule.json")
    _git(repo, "commit", "-qm", "protected policy")
    policy = _git(repo, "rev-parse", "HEAD").strip()
    rules.write_text('{"exclude":["*.py"]}')
    view = prepare_analysis_view(repo, home, projection, policy_sha=policy)
    assert (view.root / ".opencodereview/rule.json").read_text() == '{"rules":[]}'
    view.verify()


def _linked(tmp_path):
    from pathlib import Path

    source, linked = tmp_path / "source", tmp_path / "linked"
    source.mkdir()
    base, head = _ordinary_exclusion_fixture(source)
    _git(source, "worktree", "add", "--detach", str(linked), head)
    admin = Path(_git(linked, "rev-parse", "--absolute-git-dir"))
    reader = GitRepositoryReader(linked, local_only=True)
    return linked, source / ".git", admin, reader, plan_review_input(reader, base, head)


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("relative", [True, False])
def test_linked_inputs_match_git_and_pin_common_store(tmp_path, enabled, relative):
    import os

    linked, common, admin, reader, plan = _linked(tmp_path)
    if relative:
        (linked / ".git").write_text(f"gitdir: {os.path.relpath(admin, linked)}\n")
        (admin / "gitdir").write_text(os.path.relpath(linked / ".git", admin) + "\n")
    else:
        (admin / "commondir").write_text(str(common) + "\n")
    _git(linked, "config", "extensions.worktreeConfig", str(enabled).lower())
    _git(linked, "config", "core.ignoreCase", "true")
    (admin / "config.worktree").write_text("[core]\nignoreCase = false\n")
    (common / "info/attributes").write_text("*.other binary\n")
    before = (admin / "index").read_bytes()
    projection = make_gitlink_projection(reader, plan)
    view = prepare_analysis_view(linked, tmp_path, projection)
    view.verify()
    assert (
        _git(view.root, "config", "--bool", "core.ignoreCase")
        == _git(linked, "config", "--bool", "core.ignoreCase")
        == str(not enabled).lower()
    )
    assert (view.root / ".git/info/attributes").read_text() == "*.other binary\n"
    assert (view.root / ".git/objects/info/alternates").read_text() == str(
        common / "objects"
    ) + "\n"
    assert before == (admin / "index").read_bytes()


@pytest.mark.parametrize(
    "file",
    [
        "config",
        "info/exclude",
        "info/attributes",
        "shallow",
        "objects/info/alternates",
        "objects/info/http-alternates",
        "config.worktree",
        "commondir",
        "gitdir",
        ".git",
    ],
)
def test_linked_view_rejects_source_drift(tmp_path, file):
    linked, common, admin, reader, plan = _linked(tmp_path)
    projection = make_gitlink_projection(reader, plan)
    view = prepare_analysis_view(linked, tmp_path, projection)
    parent = admin if file in {"config.worktree", "commondir", "gitdir"} else common
    target = linked / file if file == ".git" else parent / file
    target.write_text("changed\n")
    with pytest.raises(RepositoryEvidenceError):
        view.verify()


@pytest.mark.parametrize(
    "mode", ["conditional", "include", "symlink", "parent", "backlink", "oversize", "bare", "route"]
)
def test_linked_view_refuses_ambiguous_routing(tmp_path, mode):
    linked, common, admin, reader, plan = _linked(tmp_path)
    if mode == "conditional":
        (admin / "config.worktree").write_text('[includeIf "onbranch:main"]\npath = private\n')
    elif mode == "include":
        _git(linked, "config", "include.path", "other")
    elif mode == "symlink":
        (admin / "commondir").unlink()
        (admin / "commondir").symlink_to(admin / "gitdir")
    elif mode == "parent":
        (tmp_path / "alias").symlink_to(common)
        (linked / ".git").write_text(f"gitdir: {tmp_path / 'alias/worktrees' / admin.name}\n")
    elif mode == "backlink":
        (admin / "gitdir").write_text(str(common) + "\n")
    elif mode == "oversize":
        (admin / "gitdir").write_bytes(b"x" * 4097)
    else:
        (admin / "config.worktree").write_text(
            "[core]\n" + ("bare = true" if mode == "bare" else "worktree = ..")
        )
    with pytest.raises(RepositoryEvidenceError):
        projection = make_gitlink_projection(reader, plan, ordinary_config_home=tmp_path)
        prepare_analysis_view(linked, tmp_path, projection)


def test_linked_inputs_must_match_projection_before_preparing_view(tmp_path):
    linked, _, admin, reader, plan = _linked(tmp_path)
    projection = make_gitlink_projection(reader, plan)
    (admin / "config.worktree").write_text("[core]\nignoreCase = false\n")
    with pytest.raises(RepositoryEvidenceError, match="since projection"):
        prepare_analysis_view(linked, tmp_path, projection)
