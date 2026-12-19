"""A disposable, detached Git repository for native range Analysis."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from ocr_toolkit.evidence.gitlink_projection import (
    GitlinkProjection,
    GitProjectionConfigError,
    GitProjectionLimitError,
    _direct_git_input,
    _direct_ignore_case,
    _git_layout,
    _git_output,
    _input_digest_frame,
    _input_snapshot,
    _linked_ignore_case,
    _read_input,
    _validate_direct_git_store,
    immutable_raw_diff,
    patch_fingerprints,
)
from ocr_toolkit.evidence.repository import GitRepositoryReader, normalize_repo_path

_MAX_INPUTS = 4096
_MAX_INPUT_BYTES = 8_000_000
_MAX_INDEX_BYTES = 16_000_000
_RULE = Path(".opencodereview/rule.json")


def _paths(projection: GitlinkProjection) -> tuple[Path, ...]:
    paths = {
        _RULE,
        Path(".gitmodules"),
        Path(".git/shallow"),
        Path(".git/info/attributes"),
        Path(".git/info/exclude"),
    }
    for entry in projection.plan.ordinary:
        path = Path(normalize_repo_path(entry.path))
        if any(part.casefold() == ".git" for part in path.parts):
            raise GitProjectionConfigError("Unsafe Analysis metadata path")
        for parent in path.parents:
            if parent / ".gitignore" in paths:
                break
            paths.update((parent / ".gitignore", parent / ".gitattributes"))
            if len(paths) > _MAX_INPUTS:
                raise GitProjectionLimitError("Analysis metadata count exceeds its bound")
    return tuple(sorted(paths))


def _capture(
    root: Path, paths: tuple[Path, ...]
) -> tuple[bytes, dict[Path, bytes], Path, bytes, bytes | None]:
    """Read only the selection inputs, with a second identity check after execution."""
    files = {}
    total = 0
    digest = hashlib.sha256()
    with _git_layout(root) as layout:
        digest.update(layout.identity)
        objects = _validate_direct_git_store(layout.common)
        digest.update(f"{objects.st_dev}:{objects.st_ino}".encode("ascii"))
        config = layout.read(Path(".git/config"))
        digest.update(_input_digest_frame(Path("config"), config))
        worktree = layout.read(Path(".git/config.worktree"))
        digest.update(_input_digest_frame(Path("config.worktree"), worktree))
        linked = layout.admin != layout.common
        if linked and not config:
            raise GitProjectionConfigError("Missing linked Git config")
        for path in paths:
            raw = layout.read(path)
            digest.update(_input_digest_frame(path, raw))
            if raw is not None:
                total += len(raw)
                if total > _MAX_INPUT_BYTES:
                    raise GitProjectionLimitError("Analysis metadata exceeds its byte bound")
                files[path] = raw
    return (
        digest.digest(),
        files,
        layout.objects,
        config or b"",
        (worktree or b"") if linked else None,
    )


def _check_system_attributes(root: Path, env: dict[str, str]) -> None:
    # Native ForAnalysis rejects GIT_ATTR_NOSYSTEM. Never substitute host policy.
    name = _git_output(root, ["var", "GIT_ATTR_SYSTEM"], env).removesuffix(b"\n")
    if not name.startswith(b"/") or b"\n" in name:
        raise GitProjectionConfigError("Unknown Git system attributes location")
    try:
        os.lstat(name)
    except FileNotFoundError:
        return
    raise GitProjectionConfigError("System Git attributes prevent isolated Analysis")


def _private_digest(root: Path, files: dict[Path, bytes]) -> bytes:
    """Reject extra files, including injected refs, grafts and config fragments."""
    allowed = {*files, Path(".git/index"), Path(".git/refs")}
    allowed.update(parent for path in tuple(allowed) for parent in path.parents)
    with _direct_git_input(root) as (directory, git):
        for path, expected in files.items():
            if _read_input(directory, path) != expected:
                raise GitProjectionConfigError("Analysis metadata changed")
        index = _read_input(git, Path("index"), limit=_MAX_INDEX_BYTES)
        if index is None:
            raise GitProjectionConfigError("Analysis index is missing")
        pending = [Path(".")]
        while pending:
            parent = pending.pop()
            with os.scandir(root / parent) as entries:
                for entry in entries:
                    relative = parent / entry.name
                    if relative not in allowed or entry.is_symlink():
                        raise GitProjectionConfigError("Unexpected Analysis repository entry")
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(relative)
        return hashlib.sha256(index).digest()


@dataclass(frozen=True, slots=True, repr=False)
class AnalysisView:
    root: Path
    environment: dict[str, str]
    source: Path
    paths: tuple[Path, ...]
    files: dict[Path, bytes]
    source_digest: bytes
    index_digest: bytes

    def verify(self) -> None:
        if _capture(self.source, self.paths)[0] != self.source_digest:
            raise GitProjectionConfigError("Analysis source inputs changed")
        if _private_digest(self.root, self.files) != self.index_digest:
            raise GitProjectionConfigError("Analysis index changed")
        _check_system_attributes(self.root, self.environment)


def analysis_environment(projection: GitlinkProjection) -> dict[str, str]:
    """Keep process overrides out of Analysis in a detached, policy-bound Git view."""
    env = {k: v for k, v in projection.environment if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_SYSTEM=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_OPTIONAL_LOCKS="0",
        GIT_PAGER="cat",
        GIT_TERMINAL_PROMPT="0",
    )
    return env


def prepare_analysis_view(
    source: Path, home: Path, projection: GitlinkProjection, *, policy_sha: str | None = None
) -> AnalysisView:
    """Keep the original object store read-only and build only private metadata."""
    root = home.resolve(strict=True) / "analysis-repository"
    root.mkdir(mode=0o700)
    plan = projection.plan
    paths = _paths(projection)
    reader = GitRepositoryReader(source, local_only=True)
    if policy_sha is not None:
        paths = tuple(path for path in paths if path != _RULE)
    digest, files, object_path, config, worktree = _capture(source, paths)
    if worktree is not None and (
        _input_snapshot(source, plan, allow_ordinary_include=False).digest
        != projection.input_digest
    ):
        raise GitProjectionConfigError("Linked Git inputs changed since projection")
    if policy_sha is not None:
        # Even with an explicit --rule, never let an implicit project rule
        # from the live checkout into the detached GitLab view.
        rule = reader.read_blob(policy_sha, _RULE.as_posix())
        if rule is not None:
            if len(rule) + sum(map(len, files.values())) > _MAX_INPUT_BYTES:
                raise GitProjectionLimitError("Analysis metadata exceeds its byte bound")
            files[_RULE] = rule
    objects = os.fsencode(object_path)
    if not objects.startswith(b"/") or b"\n" in objects or b"\r" in objects:
        raise GitProjectionConfigError("Unsupported Analysis object directory")
    env = analysis_environment(projection)
    ignore_case = (
        _direct_ignore_case(config, home, env)
        if worktree is None
        else _linked_ignore_case(config, worktree, home, env)
    )
    local = (
        b"[core]\n\trepositoryformatversion = 0\n\tbare = false\n"
        b"\thooksPath = /dev/null\n\tattributesFile = /dev/null\n"
        b"\tuseReplaceRefs = false\n\tignoreCase = "
        + ignore_case
        + b"\n[diff]\n\tignoreSubmodules = all\n"
    )
    # The projection has already validated names and authored the only allowed overrides.
    for name in plan.config_names:
        local += f'[submodule "{name}"]\n\tignore = all\n'.encode("ascii")
    files[Path(".git/config")] = local
    files[Path(".git/objects/info/alternates")] = objects + b"\n"
    files[Path(".git/HEAD")] = (plan.head_sha + "\n").encode("ascii")
    for path, raw in files.items():
        target = root / path
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
    (root / ".git/refs").mkdir(mode=0o700)
    _check_system_attributes(root, env)
    # Bound full-tree input before read-tree, including paths outside the diff.
    # Allow for index records, alignment and the cache-tree extension. The
    # actual serialized byte count is checked independently on readback.
    inventory = reader.list_objects(plan.head_sha, local_only=True)
    if 64 + sum(128 + 2 * len(os.fsencode(entry.path)) for entry in inventory) > _MAX_INDEX_BYTES:
        raise GitProjectionLimitError("Analysis index input is unsafe or too large")
    _git_output(root, ["read-tree", "--", plan.head_sha], env)
    index_digest = _private_digest(root, files)
    if (
        _git_output(root, ["merge-base", plan.base_sha, "HEAD"], env)
        != (plan.base_sha + "\n").encode()
    ):
        raise GitProjectionConfigError("Analysis endpoints differ")
    entries = immutable_raw_diff(root, plan.base_sha, plan.head_sha, env, reveal_gitlinks=False)
    if entries != projection.ordinary_diff or patch_fingerprints(
        root, plan.base_sha, plan.head_sha, env, entries
    ) != (projection.fingerprints, projection.line_counts, projection.binary_paths):
        raise GitProjectionConfigError("Analysis patch differs from review")
    return AnalysisView(root, env, source, paths, files, digest, index_digest)
