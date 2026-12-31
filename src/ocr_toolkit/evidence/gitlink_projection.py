"""Private, independently checked Git input for qualified native gitlink reviews."""

from __future__ import annotations

import hashlib
import json
import os
import re
import selectors
import stat
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from pathlib import Path

from ocr_toolkit.common.filesystem import open_private_parent_directory, same_file_identity
from ocr_toolkit.common.git import read_only_git_prefix
from ocr_toolkit.evidence.gitlinks import GitlinkInputPlan, plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.native_capabilities import (
    qualified_local_review_assets,
    supports_native_capability,
)
from ocr_toolkit.ocr_result import (
    TOOLKIT_GITLINK_SELECTION_KEY,
    TOOLKIT_REVIEW_SELECTION_KEY,
    OcrResultMalformed,
    decode_ocr_json,
)
from ocr_toolkit.result_contract import (
    EXCLUSION_REASONS,
    MAX_COVERAGE_RECORDS,
    OcrResultContractError,
    parse_result_outcome,
)
from ocr_toolkit.review_range import ReviewRange, admit_native_range

_SAFE_CONFIG_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,127}\Z")
_RAW_HEADER = re.compile(
    rb":(?P<old_mode>[0-7]{6}) (?P<new_mode>[0-7]{6}) "
    rb"(?P<old_oid>[0-9a-f]{40}) (?P<new_oid>[0-9a-f]{40}) "
    rb"(?P<status>[AMDRT])(?P<score>[0-9]{0,3})\Z"
)
_ZERO_OID = "0" * 40
_GIT_INPUT_LIMIT = 512_000
_DIFF_OUTPUT_LIMIT = 8_000_000
_PATCH_OUTPUT_LIMIT = 256_000_000
_PATCH_LINE_LIMIT = 16_000_000
_GIT_TIMEOUT_SECONDS = 30
_DIFF_ENTRY_LIMIT = 20_000
_GITLINK_SELECTION_SCHEMA = "ocr.gitlink-selection/v1"
_REVIEW_SELECTION_SCHEMA = "ocr.review-selection/v1"
_OMISSION_SELECTION_SCHEMA = "ocr.review-selection/v2"
_FILTERED_OMISSION_SELECTION_SCHEMA = "ocr.review-selection/v3"
_LOCAL_INPUTS = (".gitignore", ".gitmodules", ".gitattributes")
_GIT_METADATA_INPUTS = ("config", "config.worktree", "info/attributes", "info/exclude")
_GIT_CONFIG_INCLUDE = re.compile(rb"(?im)^\s*\[\s*include(if)?(?:\s|\])")
_GIT_VIEW_NAME = "ordinary-git-view"
_GIT_VIEW_COPIED = ("info/attributes", "info/exclude", "shallow")
_GIT_VIEW_INPUTS = ("config", "HEAD", "index", *_GIT_VIEW_COPIED)


class GitProjectionConfigError(RepositoryEvidenceError):
    """A fixed diagnostic about local Git config isolation."""


class GitProjectionLimitError(RepositoryEvidenceError):
    """Fixed diagnostic safe for the job log and private diagnostics."""


@dataclass(frozen=True, slots=True)
class RawDiffEntry:
    """One complete raw diff record, preserving both tree endpoints."""

    old_path: str | None
    new_path: str | None
    old_mode: str
    new_mode: str
    old_oid: str
    new_oid: str
    status: str

    @property
    def path(self) -> str:
        return self.new_path or self.old_path or ""

    @property
    def preview_status(self) -> str:
        return {
            "A": "added",
            "M": "modified",
            "D": "deleted",
            "R": "renamed",
        }[self.status]

    @property
    def is_gitlink(self) -> bool:
        return "160000" in (self.old_mode, self.new_mode)


@dataclass(frozen=True, slots=True)
class GitlinkProjection:
    """Frozen review identity, complete ordinary diff and consulted Git inputs."""

    plan: GitlinkInputPlan
    original_diff: tuple[RawDiffEntry, ...]
    ordinary_diff: tuple[RawDiffEntry, ...]
    gitlink_diff: tuple[RawDiffEntry, ...]
    fingerprints: tuple[tuple[str, str], ...]
    line_counts: tuple[tuple[str, int, int], ...]
    environment: tuple[tuple[str, str], ...]
    input_digest: str
    git_view_digest: str | None = None
    binary_paths: frozenset[str] = frozenset()

    def child_environment(self) -> dict[str, str]:
        return dict(self.environment)


@dataclass(frozen=True, slots=True)
class PreviewExclusion:
    """One preview-excluded immutable diff entry and its closed native reason."""

    entry: RawDiffEntry
    reason: str


@dataclass(frozen=True, slots=True)
class ReviewSelection:
    """Exact disjoint selected/excluded partition of the immutable ordinary diff."""

    selected: tuple[RawDiffEntry, ...]
    excluded: tuple[PreviewExclusion, ...]
    omission_asset: tuple[int, str] | None = None


@dataclass(frozen=True, slots=True)
class GitignoreOmissions:
    """Keep only closed executable version and immutable omitted item identities."""

    version: str
    item_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _GitInputSnapshot:
    digest: str
    view_config: bytes | None = dataclass_field(repr=False)
    view_files: tuple[tuple[str, bytes], ...] = dataclass_field(repr=False)


def _read_input(
    root: int,
    path: Path,
    *,
    limit: int = _GIT_INPUT_LIMIT,
    matches: Callable[[os.stat_result], bool] | None = None,
) -> bytes | None:
    parent = root
    try:
        for component in path.parts[:-1]:
            try:
                child = os.open(
                    component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
                )
            except FileNotFoundError:
                return None
            except NotADirectoryError:
                mode = os.stat(component, dir_fd=parent, follow_symlinks=False).st_mode
                if stat.S_ISREG(mode):
                    return None
                raise
            if parent != root:
                os.close(parent)
            parent = child
        try:
            metadata = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > limit:
            raise RepositoryEvidenceError("OCR local Git input is unsafe or too large")
        descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            opened = os.fstat(descriptor)
            if (
                not stat.S_ISREG(opened.st_mode)
                or not same_file_identity(opened, metadata)
                or opened.st_size > limit
                or (matches is not None and not matches(opened))
            ):
                raise RepositoryEvidenceError("OCR local Git input changed or is unsafe")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                payload = stream.read(limit + 1)
            after = os.fstat(descriptor)
            named = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            if (
                len(payload) != opened.st_size
                or (matches is not None and not matches(after))
                or not same_file_identity(after, named)
                or (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            ):
                raise RepositoryEvidenceError("OCR local Git input changed or is too large")
            return payload
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise RepositoryEvidenceError("OCR local Git input is unavailable or unsafe") from exc
    finally:
        if parent != root:
            os.close(parent)


@contextmanager
def _direct_git_input(root: Path) -> Iterator[tuple[int, int]]:
    with ExitStack() as stack:
        try:
            root_fd, git_name = open_private_parent_directory(root / ".git", create=False)
            stack.callback(os.close, root_fd)
            git_fd = os.open(git_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
            stack.callback(os.close, git_fd)
        except (OSError, ValueError) as exc:
            raise GitProjectionConfigError(
                "OCR Git projection requires a direct Git directory"
            ) from exc
        yield root_fd, git_fd


def _input_digest_frame(path: Path, payload: bytes | None) -> bytes:
    data = b"M" if payload is None else b"P" + hashlib.sha256(payload).digest()
    return str(path).encode("utf-8") + b"\0" + data


def _validate_direct_git_store(git_fd: int) -> os.stat_result:
    try:
        with ExitStack() as stack:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            objects = os.open("objects", flags, dir_fd=git_fd)
            stack.callback(os.close, objects)
            try:
                info = os.open("info", flags, dir_fd=objects)
            except FileNotFoundError:
                return os.fstat(objects)
            stack.callback(os.close, info)
            for name in ("alternates", "http-alternates"):
                try:
                    os.stat(name, dir_fd=info, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise GitProjectionConfigError("OCR Git config isolation requires local objects")
            return os.fstat(objects)
    except OSError as exc:
        raise GitProjectionConfigError("OCR Git config isolation requires local objects") from exc


@dataclass(frozen=True, slots=True)
class _GitLayout:
    root: int
    admin: int
    common: int
    objects: Path
    identity: bytes

    def read(self, path: Path) -> bytes | None:
        if not path.is_relative_to(".git"):
            return _read_input(self.root, path)
        directory = self.admin if path == Path(".git/config.worktree") else self.common
        return _read_input(directory, path.relative_to(".git"))


@contextmanager
def _git_layout(root: Path) -> Iterator[_GitLayout]:
    """Pin Git's reciprocal routing files without accepting a separate gitdir."""
    if (root / ".git").is_dir():
        with _direct_git_input(root) as (checkout, git):
            if _read_input(git, Path("commondir")) is not None:
                raise GitProjectionConfigError("Unexpected separate Git common directory")
            yield _GitLayout(checkout, git, git, root / ".git/objects", b"")
        return
    with ExitStack() as stack:
        digest = hashlib.sha256()
        directories: list[tuple[Path, int]] = []
        pointers: list[tuple[int, Path, bytes]] = []

        def directory(path: Path) -> int:
            fd, _ = open_private_parent_directory(path / "entry", create=False)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if info.st_uid != os.geteuid():
                raise GitProjectionConfigError("Unexpected Git directory owner")
            directories.append((path, fd))
            digest.update(f"{info.st_dev}:{info.st_ino}\0".encode())
            return fd

        def pointer(fd: int, parent: Path, name: str, prefix: bytes = b"") -> Path:
            path = Path(name)
            raw = _read_input(
                fd, path, limit=4096, matches=lambda item: item.st_uid == os.geteuid()
            )
            if not raw or not raw.startswith(prefix):
                raise GitProjectionConfigError("Missing linked Git pointer")
            value = raw[len(prefix) :].removesuffix(b"\n")
            if not value or any(c in value for c in (b"\r", b"\n", b"\0")):
                raise GitProjectionConfigError("Ambiguous linked Git pointer")
            pointers.append((fd, path, raw))
            digest.update(_input_digest_frame(path, raw))
            return parent / os.fsdecode(value)

        try:
            checkout, _ = open_private_parent_directory(root / ".git", create=False)
            stack.callback(os.close, checkout)
            if os.fstat(checkout).st_uid != os.geteuid():
                raise GitProjectionConfigError("Unexpected Git checkout owner")
            directories.append((root, checkout))
            admin_path = pointer(checkout, root, ".git", b"gitdir: ")
            admin = directory(admin_path)
            routed = pointer(admin, admin_path, "commondir")
            common = directory(routed)
            common_path = Path(os.path.abspath(routed))
            backlink = pointer(admin, admin_path, "gitdir")
            # Walk the original components, including any preceding '..',
            # before using a normalized pathname for the single alternate.
            if (
                common_path.name != ".git"
                or Path(os.path.abspath(admin_path)).parent != common_path / "worktrees"
                or backlink.name != ".git"
                or not same_file_identity(os.fstat(directory(backlink.parent)), os.fstat(checkout))
                or not same_file_identity(os.fstat(directory(common_path)), os.fstat(common))
                or _read_input(common, Path("commondir")) is not None
            ):
                raise GitProjectionConfigError("Inconsistent linked Git directories")
            objects = _validate_direct_git_store(common)
            digest.update(f"{objects.st_dev}:{objects.st_ino}\0".encode())
            yield _GitLayout(checkout, admin, common, common_path / "objects", digest.digest())
            if not same_file_identity(_validate_direct_git_store(common), objects):
                raise GitProjectionConfigError("Linked Git object directory changed")
            for path, fd in directories:
                reopened, _ = open_private_parent_directory(path / "entry", create=False)
                stack.callback(os.close, reopened)
                if not same_file_identity(os.fstat(fd), os.fstat(reopened)):
                    raise GitProjectionConfigError("Linked Git directory changed")
            for fd, name, expected in pointers:
                if (
                    _read_input(
                        fd, name, limit=4096, matches=lambda item: item.st_uid == os.geteuid()
                    )
                    != expected
                ):
                    raise GitProjectionConfigError("Linked Git pointer changed")
        except (GitProjectionConfigError, GitProjectionLimitError):
            raise
        except (RepositoryEvidenceError, ValueError, OSError) as exc:
            raise GitProjectionConfigError("Git layout is unsafe or unavailable") from exc


def _input_snapshot(
    root: Path, plan: GitlinkInputPlan, *, allow_ordinary_include: bool
) -> _GitInputSnapshot:
    paths = {Path(path) for path in _LOCAL_INPUTS}
    git_dir = Path(".git")
    paths.update(git_dir / path for path in _GIT_METADATA_INPUTS)
    configs = {git_dir / "config", git_dir / "config.worktree"}
    for change in plan.ordinary:
        for directory in Path(change.path).parents:
            if directory == Path("."):
                break
            paths.update((directory / ".gitignore", directory / ".gitattributes"))
    digest = hashlib.sha256()
    view_config = None
    metadata = {}
    with _git_layout(root) as layout:
        git_fd = layout.common
        digest.update(layout.identity)
        if layout.admin != layout.common:
            allow_ordinary_include = False
            paths.add(git_dir / "shallow")
        for path in sorted(paths):
            payload = layout.read(path)
            if payload is not None and path in configs:
                includes = _GIT_CONFIG_INCLUDE.finditer(payload.removeprefix(b"\xef\xbb\xbf"))
                for include in includes:
                    if not allow_ordinary_include or path.name != "config" or include[1]:
                        raise GitProjectionConfigError(
                            "OCR local Git config includes are unsupported for this review"
                        )
                    view_config = payload
            if path.is_relative_to(git_dir):
                metadata[path.relative_to(git_dir).as_posix()] = payload
            digest.update(_input_digest_frame(path, payload))
        if view_config is not None:
            if (
                metadata["config.worktree"] is not None
                or _read_input(git_fd, Path("commondir")) is not None
            ):
                raise GitProjectionConfigError(
                    "OCR Git config isolation does not support separate common or worktree config"
                )
            objects = _validate_direct_git_store(git_fd)
            digest.update(f"objects\0{objects.st_dev}:{objects.st_ino}\0".encode("ascii"))
            metadata["shallow"] = _read_input(git_fd, Path("shallow"))
            digest.update(_input_digest_frame(git_dir / "shallow", metadata["shallow"]))
    view_files = tuple(
        (name, payload) for name in _GIT_VIEW_COPIED if (payload := metadata.get(name)) is not None
    )
    return _GitInputSnapshot(digest.hexdigest(), view_config, view_files)


def _private_git_view_digest(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for name in _GIT_VIEW_INPUTS:
                item = Path(name)
                limit = 2 * _DIFF_OUTPUT_LIMIT if name == "index" else _GIT_INPUT_LIMIT
                digest.update(_input_digest_frame(item, _read_input(descriptor, item, limit=limit)))
        finally:
            os.close(descriptor)
    except (OSError, ValueError) as exc:
        raise GitProjectionConfigError("OCR isolated Git config could not be verified") from exc
    return digest.hexdigest()


def _config_boolean(
    config: bytes,
    home: Path,
    environment: dict[str, str],
    key: str,
    *,
    default: bytes = b"false",
    timeout: float = _GIT_TIMEOUT_SECONDS,
) -> bytes:
    # Ask Git to decode only one boolean in the pinned direct config. The
    # external configuration is never opened, copied or passed to OCR.
    completed = subprocess.run(
        [
            *read_only_git_prefix(),
            "config",
            "--no-includes",
            "--file",
            "-",
            "--type=bool",
            "--get",
            key,
        ],
        input=config,
        capture_output=True,
        cwd=home,
        env=environment,
        timeout=timeout,
        check=False,
    )
    if completed.returncode == 1 and not completed.stdout and not completed.stderr:
        return default
    if (
        completed.returncode == 0
        and not completed.stderr
        and completed.stdout in (b"true\n", b"false\n")
    ):
        return completed.stdout.rstrip(b"\n")
    raise GitProjectionConfigError("OCR could not read the direct Git config safely")


def _direct_ignore_case(
    config: bytes, home: Path, environment: dict[str, str], *, timeout: float = _GIT_TIMEOUT_SECONDS
) -> bytes:
    return _config_boolean(config, home, environment, "core.ignoreCase", timeout=timeout)


def _linked_ignore_case(config: bytes, worktree: bytes, home: Path, env: dict[str, str]) -> bytes:
    """Only import one effective boolean. Never follow config indirection."""
    for data in (config, worktree):
        if not data:
            continue
        keys = subprocess.run(
            [
                *read_only_git_prefix(),
                "config",
                "--no-includes",
                "--file",
                "-",
                "-z",
                "--name-only",
                "--list",
            ],
            input=data,
            capture_output=True,
            cwd=home,
            env=env,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
        if (
            keys.returncode
            or keys.stderr
            or any(
                key.startswith((b"include.", b"includeif."))
                or key
                in {
                    b"core.worktree",
                    b"extensions.objectformat",
                    b"extensions.refstorage",
                }
                for key in keys.stdout.lower().split(b"\0")
            )
            or _config_boolean(data, home, env, "core.bare") == b"true"
        ):
            raise GitProjectionConfigError("Unsupported linked Git config")
    default = _direct_ignore_case(config, home, env)
    if worktree and _config_boolean(config, home, env, "extensions.worktreeConfig") == b"true":
        return _config_boolean(worktree, home, env, "core.ignoreCase", default=default)
    return default


def _prepare_private_git_view(
    root: Path,
    home: Path,
    head: str,
    environment: dict[str, str],
    snapshot: _GitInputSnapshot,
) -> Path:
    view = home / _GIT_VIEW_NAME
    assert snapshot.view_config is not None
    try:
        ignore_case = _direct_ignore_case(snapshot.view_config, home, environment)
        view.mkdir(mode=0o700)
        for name in ("info", "objects", "refs"):
            (view / name).mkdir(mode=0o700)
        for name, payload in snapshot.view_files:
            (view / name).write_bytes(payload)
        (view / "config").write_bytes(
            b"[core]\n\trepositoryformatversion = 0\n\tbare = false\n"
            b"\thooksPath = /dev/null\n\tignoreCase = " + ignore_case + b"\n"
        )
        (view / "HEAD").write_text(f"{head}\n", encoding="ascii")
        environment.update(
            GIT_DIR=str(view),
            GIT_WORK_TREE=str(root),
            GIT_OBJECT_DIRECTORY=str(root / ".git" / "objects"),
            GIT_ALLOW_PROTOCOL="",
            GIT_NO_LAZY_FETCH="1",
        )
        # Preserve attribute lookup for files absent in the checkout using only
        # the reviewed tree. No checkout or filter execution is requested.
        _git_output(root, ["read-tree", "--", head], environment)
    except GitProjectionConfigError:
        raise
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise GitProjectionConfigError("OCR could not isolate local Git configuration") from exc
    return view


def _projection_environment(plan: GitlinkInputPlan) -> dict[str, str]:
    # The same inherited environment is frozen once for preview and production.
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key != "OCR_RAW_LOGGING"
    }
    environment.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_PAGER": "cat",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ATTR_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_NO_LAZY_FETCH": "1",
            "LC_ALL": "C",
        }
    )
    overrides = [
        ("diff.ignoreSubmodules", "all"),
        # OCR uses a temporary HOME, while posting uses the operator's HOME.
        # Keep user/XDG attributes out of both Git projections.
        ("core.attributesFile", os.devnull),
    ]
    for name in plan.config_names:
        if _SAFE_CONFIG_NAME.fullmatch(name) is None or ".." in name or name.endswith("/"):
            raise RepositoryEvidenceError(".gitmodules name is unsafe for OCR Git config")
        overrides.append((f"submodule.{name}.ignore", "all"))
    environment["GIT_CONFIG_COUNT"] = str(len(overrides))
    for index, (key, value) in enumerate(overrides):
        environment[f"GIT_CONFIG_KEY_{index}"] = key
        environment[f"GIT_CONFIG_VALUE_{index}"] = value
    return environment


def _git_output(root: Path, args: list[str], environment: dict[str, str]) -> bytes:
    output = bytearray()
    _read_git_output(root, args, environment, output.extend, _DIFF_OUTPUT_LIMIT)
    return bytes(output)


def _read_git_output(
    root: Path,
    args: list[str],
    environment: dict[str, str],
    consume: Callable[[bytes], None],
    output_limit: int,
    *,
    acquisition_deadline: float | None = None,
) -> None:
    process: subprocess.Popen[bytes] | None = None
    try:
        process = subprocess.Popen(
            [*read_only_git_prefix(root), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
        )
        assert process.stdout is not None and process.stderr is not None
        received = 0
        deadline = time.monotonic() + _GIT_TIMEOUT_SECONDS
        if acquisition_deadline is not None:
            deadline = min(deadline, acquisition_deadline)
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, "stdout")
            selector.register(process.stderr, selectors.EVENT_READ, "stderr")
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(process.args, _GIT_TIMEOUT_SECONDS)
                ready = selector.select(remaining)
                if not ready:
                    raise subprocess.TimeoutExpired(process.args, _GIT_TIMEOUT_SECONDS)
                for key, _ in ready:
                    limit = output_limit + 1 - received
                    chunk = os.read(key.fileobj.fileno(), min(65_536, max(1, limit)))
                    if not chunk:
                        selector.unregister(key.fileobj)
                    elif key.data == "stderr":
                        raise RepositoryEvidenceError(
                            "OCR Git diff inventory failed or produced diagnostics"
                        )
                    else:
                        received += len(chunk)
                        if received > output_limit:
                            raise GitProjectionLimitError(
                                f"OCR Git diff inventory exceeded its output limit ({output_limit} bytes)"
                            )
                        consume(chunk)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(process.args, _GIT_TIMEOUT_SECONDS)
        if process.wait(timeout=remaining) != 0:
            raise RepositoryEvidenceError("OCR Git diff inventory failed or produced diagnostics")
    except subprocess.TimeoutExpired as exc:
        raise GitProjectionLimitError(
            f"OCR Git diff inventory could not complete within {_GIT_TIMEOUT_SECONDS} seconds"
        ) from exc
    except OSError as exc:
        raise RepositoryEvidenceError("OCR Git diff inventory could not complete") from exc
    finally:
        if process is not None:
            if process.poll() is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                process.wait()
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()


def immutable_raw_diff(
    root: Path, base_sha: str, head_sha: str, environment: dict[str, str], *, reveal_gitlinks: bool
) -> tuple[RawDiffEntry, ...]:
    """Read both endpoints of a bounded rename-aware raw Git diff."""
    args = [
        "diff",
        "--raw",
        "-z",
        "--no-abbrev",
        "--no-ext-diff",
        "--no-textconv",
        "--find-renames",
    ]
    if reveal_gitlinks:
        args.append("--ignore-submodules=none")
    args.extend(["--end-of-options", base_sha, head_sha, "--"])
    raw = _git_output(root, args, environment)
    if not raw:
        return ()
    fields = raw.split(b"\0")
    if fields[-1] != b"":
        raise RepositoryEvidenceError("OCR Git raw diff is truncated")
    fields.pop()
    entries: list[RawDiffEntry] = []
    index = 0
    while index < len(fields):
        if len(entries) >= _DIFF_ENTRY_LIMIT:
            raise GitProjectionLimitError("OCR Git raw diff exceeds its entry bound")
        match = _RAW_HEADER.fullmatch(fields[index])
        if match is None:
            raise RepositoryEvidenceError("OCR Git raw diff contains an unsupported record")
        status = match.group("status").decode("ascii")
        index += 1
        path_count = 2 if status == "R" else 1
        if index + path_count > len(fields):
            raise RepositoryEvidenceError("OCR Git raw diff is truncated")
        try:
            paths = [field.decode("utf-8") for field in fields[index : index + path_count]]
        except UnicodeDecodeError as exc:
            raise RepositoryEvidenceError("OCR Git raw diff has non-UTF-8 paths") from exc
        index += path_count
        from ocr_toolkit.evidence.repository import normalize_repo_path

        if any(normalize_repo_path(path) != path for path in paths):
            raise RepositoryEvidenceError("OCR Git raw diff path is unsafe")
        entries.append(
            RawDiffEntry(
                None if status == "A" else paths[0],
                None if status == "D" else paths[-1],
                match.group("old_mode").decode("ascii"),
                match.group("new_mode").decode("ascii"),
                match.group("old_oid").decode("ascii"),
                match.group("new_oid").decode("ascii"),
                status,
            )
        )
    return tuple(entries)


def _check_tree_identity(plan: GitlinkInputPlan, entries: tuple[RawDiffEntry, ...]) -> None:
    expected_before = {
        change.path: change.before for change in plan.ordinary if change.before is not None
    }
    expected_after = {
        change.path: change.after for change in plan.ordinary if change.after is not None
    }
    expected_before.update(
        {change.path: change.before_entry for change in plan.changes if change.before_entry}
    )
    expected_after.update(
        {change.path: change.after_entry for change in plan.changes if change.after_entry}
    )
    covered_before: set[str] = set()
    covered_after: set[str] = set()
    for entry in entries:
        for path, expected, mode, oid, covered in (
            (entry.old_path, expected_before, entry.old_mode, entry.old_oid, covered_before),
            (entry.new_path, expected_after, entry.new_mode, entry.new_oid, covered_after),
        ):
            if path is None:
                if mode != "000000" or oid != _ZERO_OID:
                    raise RepositoryEvidenceError("OCR Git raw diff has an invalid absent endpoint")
                continue
            object_entry = expected.get(path)
            if (
                object_entry is None
                or path in covered
                or object_entry.mode != mode
                or object_entry.object_sha != oid
            ):
                raise RepositoryEvidenceError("OCR Git raw diff disagrees with immutable trees")
            covered.add(path)
    if covered_before != set(expected_before) or covered_after != set(expected_after):
        raise RepositoryEvidenceError("OCR Git raw diff omitted an immutable tree change")


def manifest_item_id(entry: RawDiffEntry) -> str:
    old_path = entry.old_path or entry.new_path or ""
    identity = "\0".join(("review", "range", old_path, entry.new_path or ""))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def gitlink_selection_proof(
    projection: GitlinkProjection, selected: tuple[RawDiffEntry, ...]
) -> dict[str, object]:
    """Carry only closed, path-free selected identities across DLP projection."""

    fingerprints = dict(projection.fingerprints)
    item_ids = sorted(manifest_item_id(entry) for entry in selected)
    if len(item_ids) != len(set(item_ids)) or any(
        item_id not in fingerprints for item_id in item_ids
    ):
        raise RepositoryEvidenceError("OCR gitlink selected identities are ambiguous")
    return {
        "schema_version": _GITLINK_SELECTION_SCHEMA,
        "selected_item_ids": item_ids,
        "source_artifact_sha256": selected_artifact_digest(
            {key: fingerprints[key] for key in item_ids}
        ),
    }


def selected_artifact_digest(fingerprints: dict[str, str]) -> str:
    """Hash the ordered native item IDs and qualified patch fingerprints."""
    source_hash = hashlib.sha256()
    for item_id, fingerprint in sorted(fingerprints.items()):
        for field in (item_id, fingerprint):
            raw = field.encode("utf-8")
            source_hash.update(len(raw).to_bytes(8, "big"))
            source_hash.update(raw)
    return source_hash.hexdigest()


def review_selection_digest(projection: GitlinkProjection, selection: ReviewSelection) -> str:
    """Digest immutable item identities, fingerprints and every selection decision."""

    selected = [manifest_item_id(entry) for entry in selection.selected]
    excluded = [manifest_item_id(exclusion.entry) for exclusion in selection.excluded]
    if (
        len(selected) != len(set(selected))
        or len(excluded) != len(set(excluded))
        or set(selected).intersection(excluded)
    ):
        raise RepositoryEvidenceError("OCR review selection is not disjoint")
    decisions = dict.fromkeys(selected, "selected")
    decisions.update(
        {
            item_id: exclusion.reason
            for item_id, exclusion in zip(excluded, selection.excluded, strict=True)
        }
    )
    fingerprints = dict(projection.fingerprints)
    if set(decisions) != set(fingerprints):
        raise RepositoryEvidenceError("OCR review selection digest lacks a full partition")
    digest = hashlib.sha256()
    for item_id in sorted(decisions):
        for field in (item_id, fingerprints[item_id], decisions[item_id]):
            raw = field.encode("utf-8")
            digest.update(len(raw).to_bytes(8, "big"))
            digest.update(raw)
    return digest.hexdigest()


def review_selection_proof(
    projection: GitlinkProjection,
    selection: ReviewSelection,
    *,
    filtered_omissions: GitignoreOmissions | None = None,
) -> dict[str, object]:
    """Carry the preview's path-free full partition and any qualified omission identity."""

    digest = review_selection_digest(projection, selection)
    proof: dict[str, object] = {
        "schema_version": _REVIEW_SELECTION_SCHEMA,
        "selected_item_ids": sorted(manifest_item_id(entry) for entry in selection.selected),
        "excluded": sorted(
            (
                {
                    "item_id": manifest_item_id(exclusion.entry),
                    "exclude_reason": exclusion.reason,
                }
                for exclusion in selection.excluded
            ),
            key=lambda record: record["item_id"],
        ),
        "selection_sha256": digest,
    }
    if selection.omission_asset is not None:
        size, sha256 = selection.omission_asset
        proof["schema_version"] = _OMISSION_SELECTION_SCHEMA
        proof["omission_executable"] = {"size": size, "sha256": sha256}
    if filtered_omissions is not None:
        if selection.omission_asset is None:
            raise RepositoryEvidenceError("OCR filtered omission has no executable")
        proof["schema_version"] = _FILTERED_OMISSION_SELECTION_SCHEMA
        proof["omissions"] = {
            "version": filtered_omissions.version,
            "item_ids": list(filtered_omissions.item_ids),
        }
    return proof


def selection_from_review_proof(
    projection: GitlinkProjection, result: dict[str, object]
) -> ReviewSelection:
    """Rebuild a full ordinary selection when native result records are insufficient."""

    proof = result.get(TOOLKIT_REVIEW_SELECTION_KEY)
    metadata = result.get("_ocr_toolkit")
    publication = metadata.get("publication") if isinstance(metadata, dict) else None
    state = publication.get("state") if isinstance(publication, dict) else None
    filtered = state == "publication-filtered"
    omission_asset = None
    expected_fields = {"schema_version", "selected_item_ids", "excluded", "selection_sha256"}
    schema = proof.get("schema_version") if isinstance(proof, dict) else None
    if isinstance(proof, dict) and schema in (
        _OMISSION_SELECTION_SCHEMA,
        _FILTERED_OMISSION_SELECTION_SCHEMA,
    ):
        expected_fields.add("omission_executable")
        executable = proof.get("omission_executable")
        if (
            not isinstance(executable, dict)
            or executable.keys() != {"size", "sha256"}
            or type(size := executable["size"]) is not int
            or size <= 0
            or not isinstance(digest := executable["sha256"], str)
            or re.fullmatch(r"[a-f0-9]{64}", digest) is None
        ):
            raise RepositoryEvidenceError("OCR review omission executable is invalid")
        omission_asset = (size, digest)
    if schema == _FILTERED_OMISSION_SELECTION_SCHEMA:
        expected_fields.add("omissions")
    if (
        state not in ("publication-filtered", "passed", "private-sanitized", "disabled")
        or (filtered and result.get("status") not in ("completed_with_errors", "budget_exceeded"))
        or (filtered and result.get("manifest") is not None)
        or not isinstance(proof, dict)
        or set(proof) != expected_fields
        or schema
        not in (
            _REVIEW_SELECTION_SCHEMA,
            _FILTERED_OMISSION_SELECTION_SCHEMA if filtered else _OMISSION_SELECTION_SCHEMA,
        )
        or not isinstance(proof.get("selected_item_ids"), list)
        or not isinstance(proof.get("excluded"), list)
    ):
        raise RepositoryEvidenceError("OCR review selection proof is invalid")
    expected = {manifest_item_id(entry): entry for entry in projection.ordinary_diff}
    selected_ids = proof["selected_item_ids"]
    excluded_records = proof["excluded"]
    if len(selected_ids) + len(excluded_records) != len(expected):
        raise RepositoryEvidenceError("OCR filtered selection is not a full partition")
    if any(
        not isinstance(item_id, str) or item_id not in expected for item_id in selected_ids
    ) or selected_ids != sorted(set(selected_ids)):
        raise RepositoryEvidenceError("OCR filtered selected identities are invalid")
    excluded: list[PreviewExclusion] = []
    excluded_ids: set[str] = set()
    for record in excluded_records:
        if (
            not isinstance(record, dict)
            or set(record) != {"item_id", "exclude_reason"}
            or not isinstance(record.get("item_id"), str)
            or record["item_id"] not in expected
            or record["item_id"] in excluded_ids
            or not isinstance(record.get("exclude_reason"), str)
            or record.get("exclude_reason") not in EXCLUSION_REASONS
        ):
            raise RepositoryEvidenceError("OCR filtered excluded identities are invalid")
        excluded_ids.add(record["item_id"])
        excluded.append(PreviewExclusion(expected[record["item_id"]], record["exclude_reason"]))
    if set(selected_ids).intersection(excluded_ids) or set(selected_ids) | excluded_ids != set(
        expected
    ):
        raise RepositoryEvidenceError("OCR filtered selection is not a full partition")
    selection = ReviewSelection(
        tuple(expected[item_id] for item_id in selected_ids), tuple(excluded), omission_asset
    )
    omissions = None
    if schema == _FILTERED_OMISSION_SELECTION_SCHEMA:
        raw = proof["omissions"]
        allowed = {manifest_item_id(item.entry) for item in excluded if item.reason == "gitignore"}
        if (
            not isinstance(raw, dict)
            or raw.keys() != {"version", "item_ids"}
            or not isinstance(version := raw["version"], str)
            or omission_asset
            not in qualified_local_review_assets(version, "gitignore_preview_exclusions")
            or not isinstance(omitted_ids := raw["item_ids"], list)
            or not 1 <= len(omitted_ids) <= len(allowed)
            or any(not isinstance(item, str) or item not in allowed for item in omitted_ids)
            or omitted_ids != sorted(set(omitted_ids))
        ):
            raise RepositoryEvidenceError("OCR filtered omission proof is invalid")
        omissions = GitignoreOmissions(version, tuple(omitted_ids))
    if proof != review_selection_proof(projection, selection, filtered_omissions=omissions):
        raise RepositoryEvidenceError("OCR filtered selection proof differs from Git")
    if filtered:
        original = publication.get("original") if isinstance(publication, dict) else None
        if not isinstance(original, dict) or any(
            type(original.get(field)) is not int or original[field] != count
            for field, count in (
                ("selected", len(selection.selected)),
                (
                    "excluded",
                    len(selection.excluded) - (len(omissions.item_ids) if omissions else 0),
                ),
            )
        ):
            raise RepositoryEvidenceError("OCR filtered original coverage is invalid")
    comments = result.get("comments")
    selected_paths = {entry.path for entry in selection.selected}
    if not isinstance(comments, list) or any(
        not isinstance(comment, dict)
        or not isinstance(comment.get("path"), str)
        or comment["path"] not in selected_paths
        for comment in comments
    ):
        raise RepositoryEvidenceError("OCR filtered finding is outside selected files")
    _check_exclusion_partition(projection, selection)
    return selection


def selected_gitlink_proof_entries(
    projection: GitlinkProjection,
    result: dict[str, object],
    *,
    require_excluded_count: bool,
) -> tuple[RawDiffEntry, ...]:
    """Rebuild DLP-filtered selection from the producer's path-free witness."""

    proof = result.get(TOOLKIT_GITLINK_SELECTION_KEY)
    metadata = result.get("_ocr_toolkit")
    publication = metadata.get("publication") if isinstance(metadata, dict) else None
    original = publication.get("original") if isinstance(publication, dict) else None
    if (
        result.get("status") != "completed_with_errors"
        or result.get("manifest") is not None
        or not isinstance(publication, dict)
        or publication.get("state") != "publication-filtered"
        or not isinstance(original, dict)
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered selection proof is invalid")
    if require_excluded_count and type(original.get("excluded")) is not int:
        raise RepositoryEvidenceError("OCR gitlink filtered original exclusion count is invalid")
    if TOOLKIT_REVIEW_SELECTION_KEY in result:
        witness = result[TOOLKIT_REVIEW_SELECTION_KEY]
        if (
            TOOLKIT_GITLINK_SELECTION_KEY in result
            or not isinstance(witness, dict)
            or witness.get("schema_version") != _FILTERED_OMISSION_SELECTION_SCHEMA
        ):
            raise RepositoryEvidenceError("OCR gitlink filtered selection proof is unexpected")
        selected = selection_from_review_proof(projection, result).selected
    else:
        selected = _selected_gitlink_subset(projection, proof)
        if "excluded" in original and (
            type(original["excluded"]) is not int
            or original["excluded"] != len(projection.ordinary_diff) - len(selected)
        ):
            raise RepositoryEvidenceError("OCR gitlink filtered omissions lack a preview proof")
    if original.get("outcome") != "clean" or any(
        type(original.get(key)) is not int or original[key] != expected_count
        for key, expected_count in (
            ("selected", len(selected)),
            ("completed", len(selected)),
            ("reused", 0),
            ("failed", 0),
            ("waived", 0),
        )
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered original coverage is invalid")
    comments = result.get("comments")
    selected_paths = {entry.path for entry in selected}
    if not isinstance(comments, list) or any(
        not isinstance(comment, dict)
        or not isinstance(comment.get("path"), str)
        or comment["path"] not in selected_paths
        for comment in comments
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered finding is outside selected files")
    return selected


def _selected_gitlink_subset(
    projection: GitlinkProjection, proof: object
) -> tuple[RawDiffEntry, ...]:
    """Validate the legacy selected-subset proof for filtered Gitlink coverage."""

    if (
        not isinstance(proof, dict)
        or set(proof) != {"schema_version", "selected_item_ids", "source_artifact_sha256"}
        or proof.get("schema_version") != _GITLINK_SELECTION_SCHEMA
        or not isinstance(item_ids := proof.get("selected_item_ids"), list)
        or not 1 <= len(item_ids) <= _DIFF_ENTRY_LIMIT
        or any(not isinstance(item_id, str) for item_id in item_ids)
        or item_ids != sorted(set(item_ids))
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered selection identities are invalid")
    expected = {manifest_item_id(entry): entry for entry in projection.ordinary_diff}
    if len(expected) != len(projection.ordinary_diff) or any(
        item_id not in expected for item_id in item_ids
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered selection differs from Git")
    selected = tuple(expected[item_id] for item_id in item_ids)
    if proof != gitlink_selection_proof(projection, selected):
        raise RepositoryEvidenceError("OCR gitlink filtered selection fingerprint differs from Git")
    return selected


def _patch_header_path(prefix: str, path: str) -> str:
    # Repository paths exclude backslashes and controls. With core.quotePath
    # disabled, a double quote is the remaining character Git C-quotes.
    value = prefix + path
    return json.dumps(value, ensure_ascii=False) if '"' in path else value


def patch_fingerprints(
    root: Path,
    base_sha: str,
    head_sha: str,
    environment: dict[str, str],
    entries: tuple[RawDiffEntry, ...],
) -> tuple[tuple[tuple[str, str], ...], tuple[tuple[str, int, int], ...], frozenset[str]]:
    """Reproduce the qualified OCR 1.13.3 raw patch fingerprint from Git."""

    fingerprints: list[tuple[str, str]] = []
    line_counts: list[tuple[str, int, int]] = []
    binary_paths: set[str] = set()
    pending = bytearray()
    entry_index = -1
    digest = hashlib.sha256()
    final_digest = digest.copy()
    in_hunk = False
    insertions = deletions = 0

    def finish_section() -> None:
        entry = entries[entry_index]
        fingerprints.append((manifest_item_id(entry), final_digest.hexdigest()))
        line_counts.append((entry.path, insertions, deletions))

    def line_received(raw: bytes) -> None:
        nonlocal entry_index, digest, final_digest, in_hunk, insertions, deletions
        line = raw.removesuffix(b"\r")
        if line.startswith(b"diff --git "):
            if entry_index >= 0:
                finish_section()
            entry_index += 1
            if entry_index >= len(entries):
                raise RepositoryEvidenceError("OCR projected patch disagrees with raw diff")
            entry = entries[entry_index]
            old = entry.old_path or entry.new_path or ""
            new = entry.new_path or entry.old_path or ""
            header = f"diff --git {_patch_header_path('a/', old)} {_patch_header_path('b/', new)}"
            if line != header.encode():
                raise RepositoryEvidenceError("OCR projected patch path is ambiguous")
            digest = hashlib.sha256("\0".join(("range", old, new, "")).encode())
            in_hunk = False
            insertions = deletions = 0
        elif entry_index < 0:
            if line:
                raise RepositoryEvidenceError("OCR projected patch has unexpected prelude")
            return
        if line.startswith(b"@@"):
            in_hunk = True
        if not in_hunk and line.startswith(b"Binary files ") and line.endswith(b" differ"):
            binary_paths.add(entries[entry_index].path)
        if not in_hunk and line.startswith(b"index "):
            return
        if in_hunk:
            insertions += line.startswith(b"+")
            deletions += line.startswith(b"-")
        # OCR trims trailing CR/LF from each section before hashing. Retain the
        # hash at its last significant byte without retaining preceding lines.
        content = line.rstrip(b"\r")
        if content:
            digest.update(content)
            final_digest = digest.copy()
        digest.update(line[len(content) :])
        digest.update(b"\n")

    def consume(chunk: bytes) -> None:
        pieces = chunk.split(b"\n")
        for index, piece in enumerate(pieces):
            if len(pending) + len(piece) > _PATCH_LINE_LIMIT:
                raise GitProjectionLimitError(
                    f"OCR Git patch line exceeds {_PATCH_LINE_LIMIT} bytes"
                )
            pending.extend(piece)
            if index < len(pieces) - 1:
                line_received(bytes(pending))
                pending.clear()

    _read_git_output(
        root,
        [
            "-c",
            "core.quotepath=false",
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--find-renames",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--no-color",
            "-U3",
            "--end-of-options",
            base_sha,
            head_sha,
            "--",
        ],
        environment,
        consume,
        _PATCH_OUTPUT_LIMIT,
    )
    if pending:
        line_received(bytes(pending))
    if entry_index + 1 != len(entries):
        raise RepositoryEvidenceError("OCR projected patch disagrees with raw diff")
    if entry_index >= 0:
        finish_section()
    if len({item_id for item_id, _ in fingerprints}) != len(fingerprints):
        raise RepositoryEvidenceError("OCR projected patch has duplicate identities")
    return tuple(fingerprints), tuple(line_counts), frozenset(binary_paths)


def make_gitlink_projection(
    reader: GitRepositoryReader,
    plan: GitlinkInputPlan,
    *,
    ordinary_config_home: Path | None = None,
) -> GitlinkProjection:
    """Qualify the original range and freeze exact OCR Git inputs."""

    environment = _projection_environment(plan)
    root = reader.root
    allow_ordinary_include = ordinary_config_home is not None and not plan.changes
    initial_inputs = _input_snapshot(root, plan, allow_ordinary_include=allow_ordinary_include)
    view_digest = None
    if initial_inputs.view_config is not None:
        assert ordinary_config_home is not None
        view = _prepare_private_git_view(
            root, ordinary_config_home, plan.head_sha, environment, initial_inputs
        )
        view_digest = _private_git_view_digest(view)
    merge_base = (
        _git_output(root, ["merge-base", plan.base_sha, plan.head_sha], environment)
        .decode("ascii")
        .strip()
    )
    if merge_base != plan.base_sha:
        raise RepositoryEvidenceError("OCR range merge-base differs from the planned base")
    unfiltered = immutable_raw_diff(
        root, plan.base_sha, plan.head_sha, environment, reveal_gitlinks=True
    )
    _check_tree_identity(plan, unfiltered)
    projected = immutable_raw_diff(
        root, plan.base_sha, plan.head_sha, environment, reveal_gitlinks=False
    )
    ordinary = tuple(entry for entry in unfiltered if not entry.is_gitlink)
    if projected != ordinary:
        raise RepositoryEvidenceError("OCR Git config did not isolate the ordinary diff")
    if not plan.changes and len(ordinary) > MAX_COVERAGE_RECORDS:
        raise GitProjectionLimitError(
            f"OCR ordinary diff exceeds the review coverage record limit ({MAX_COVERAGE_RECORDS})"
        )
    if any(
        entry.status == "T"
        or entry.old_mode not in {"000000", "100644", "100755"}
        or entry.new_mode not in {"000000", "100644", "100755"}
        for entry in ordinary
    ):
        raise RepositoryEvidenceError("OCR non-regular ordinary change is unsupported")
    fingerprints, line_counts, binary_paths = patch_fingerprints(
        root, plan.base_sha, plan.head_sha, environment, projected
    )
    if (
        initial_inputs.digest
        != _input_snapshot(root, plan, allow_ordinary_include=allow_ordinary_include).digest
    ):
        raise RepositoryEvidenceError("OCR local Git inputs changed during qualification")
    return GitlinkProjection(
        plan,
        unfiltered,
        ordinary,
        tuple(entry for entry in unfiltered if entry.is_gitlink),
        fingerprints,
        line_counts,
        tuple(sorted(environment.items())),
        initial_inputs.digest,
        view_digest,
        binary_paths,
    )


def verify_gitlink_projection(reader: GitRepositoryReader, projection: GitlinkProjection) -> None:
    """Recheck every original endpoint, consulted input and projected record."""

    current = plan_review_input(reader, projection.plan.base_sha, projection.plan.head_sha)
    isolate = projection.git_view_digest is not None
    if (
        current != projection.plan
        or _input_snapshot(reader.root, projection.plan, allow_ordinary_include=isolate).digest
        != projection.input_digest
    ):
        raise RepositoryEvidenceError("OCR gitlink review inputs drifted")
    environment = projection.child_environment()
    if (
        isolate
        and _private_git_view_digest(Path(environment["GIT_DIR"])) != projection.git_view_digest
    ):
        raise GitProjectionConfigError("OCR isolated Git config changed during review")
    if (
        immutable_raw_diff(
            reader.root,
            projection.plan.base_sha,
            projection.plan.head_sha,
            environment,
            reveal_gitlinks=True,
        )
        != projection.original_diff
    ):
        raise RepositoryEvidenceError("OCR original Git diff changed")
    if (
        immutable_raw_diff(
            reader.root,
            projection.plan.base_sha,
            projection.plan.head_sha,
            environment,
            reveal_gitlinks=False,
        )
        != projection.ordinary_diff
    ):
        raise RepositoryEvidenceError("OCR projected Git diff changed")
    if patch_fingerprints(
        reader.root,
        projection.plan.base_sha,
        projection.plan.head_sha,
        environment,
        projection.ordinary_diff,
    ) != (
        projection.fingerprints,
        projection.line_counts,
        projection.binary_paths,
    ):
        raise RepositoryEvidenceError("OCR projected Git patch changed")


def qualify_review_preview(projection: GitlinkProjection, raw: bytes) -> ReviewSelection:
    """Accept an exact reason-closed preview partition of the independently proven diff."""

    try:
        payload = decode_ocr_json(raw)
    except OcrResultMalformed as exc:
        raise RepositoryEvidenceError("OCR gitlink preview is not valid JSON") from exc
    if not isinstance(payload, dict) or set(payload) != {
        "files",
        "total_insertions",
        "total_deletions",
        "total_files",
        "reviewable_count",
        "excluded_count",
    }:
        raise RepositoryEvidenceError("OCR gitlink preview has an unsupported schema")
    files = payload["files"]
    if not isinstance(files, list) or len(files) != len(projection.ordinary_diff):
        raise RepositoryEvidenceError("OCR gitlink preview omitted or added diff records")
    expected = {entry.path: entry for entry in projection.ordinary_diff}
    counts = {
        path: (insertions, deletions) for path, insertions, deletions in projection.line_counts
    }
    if len(expected) != len(projection.ordinary_diff):
        raise RepositoryEvidenceError("OCR gitlink projection has a duplicate path")
    selected: list[RawDiffEntry] = []
    excluded: list[PreviewExclusion] = []
    seen: set[str] = set()
    insertions = 0
    deletions = 0
    for item in files:
        if (
            not isinstance(item, dict)
            or not {
                "path",
                "status",
                "insertions",
                "deletions",
                "will_review",
            }
            <= set(item)
            or set(item)
            - {
                "path",
                "status",
                "insertions",
                "deletions",
                "will_review",
                "exclude_reason",
            }
        ):
            raise RepositoryEvidenceError("OCR gitlink preview file has an unsupported schema")
        path = item["path"]
        if not isinstance(path, str) or path in seen or path not in expected:
            raise RepositoryEvidenceError("OCR gitlink preview has an unknown or duplicate path")
        seen.add(path)
        entry = expected[path]
        binary = path in projection.binary_paths
        if item["status"] != ("binary" if binary else entry.preview_status):
            raise RepositoryEvidenceError("OCR gitlink preview disagrees with Git status")
        for field in ("insertions", "deletions"):
            value = item[field]
            if type(value) is not int or not 0 <= value <= 1_000_000_000:
                raise RepositoryEvidenceError("OCR gitlink preview has invalid line counts")
        if (item["insertions"], item["deletions"]) != counts[path]:
            raise RepositoryEvidenceError("OCR gitlink preview line counts disagree with Git")
        insertions += item["insertions"]
        deletions += item["deletions"]
        will_review = item["will_review"]
        reason = item.get("exclude_reason", "")
        if type(will_review) is not bool or not isinstance(reason, str):
            raise RepositoryEvidenceError("OCR gitlink preview has invalid selection")
        if binary and (will_review or counts[path] != (0, 0) or reason not in BINARY_REASONS):
            raise RepositoryEvidenceError("OCR binary preview has invalid exclusion")
        if not binary and reason == "binary":
            raise RepositoryEvidenceError("OCR binary exclusion lacks Git proof")
        if will_review:
            if reason:
                raise RepositoryEvidenceError(
                    "OCR gitlink preview selection conflicts with exclusion"
                )
            selected.append(entry)
        elif reason not in EXCLUSION_REASONS:
            raise RepositoryEvidenceError("OCR gitlink preview has an unknown exclusion")
        else:
            excluded.append(PreviewExclusion(entry, reason))
    if seen != set(expected):
        raise RepositoryEvidenceError("OCR gitlink preview omitted an ordinary path")
    for field, value in (
        ("total_insertions", insertions),
        ("total_deletions", deletions),
        ("total_files", len(files)),
        ("reviewable_count", len(selected)),
        ("excluded_count", len(files) - len(selected)),
    ):
        if type(payload[field]) is not int or payload[field] != value:
            raise RepositoryEvidenceError("OCR gitlink preview totals are inconsistent")
    selection = ReviewSelection(tuple(selected), tuple(excluded))
    _check_header_only(projection, selection)
    return selection


def qualify_gitlink_preview(projection: GitlinkProjection, raw: bytes) -> tuple[RawDiffEntry, ...]:
    """Compatibility wrapper returning the selected part of a qualified preview."""

    return qualify_review_preview(projection, raw).selected


def _selected_record_matches(
    record: dict[str, object], entry: RawDiffEntry, fingerprints: dict[str, str]
) -> bool:
    item_id = manifest_item_id(entry)
    return bool(
        record.get("item_id") == item_id
        and record.get("path") == entry.path
        and record.get("old_path", "") == (entry.old_path if entry.status == "R" else "")
        and record.get("fingerprint") == fingerprints.get(item_id)
    )


def _native_manifest_version(manifest: dict[str, object]) -> str | None:
    execution = manifest.get("execution")
    version = execution.get("ocr_version") if isinstance(execution, dict) else None
    return version[1:] if isinstance(version, str) and version.startswith("v") else None


BINARY_REASONS = frozenset({"binary", "gitignore", "provider_directory"})


def header_only_paths(
    entries: tuple[RawDiffEntry, ...],
    counts: tuple[tuple[str, int, int], ...],
    binary: frozenset[str],
) -> set[str]:
    """Return possible context-only paths without changing OCR's selection."""
    empty = {path for path, added, removed in counts if not added and not removed}
    return {entry.path for entry in entries if entry.status != "D" and entry.path in empty} - binary


def _check_header_only(projection: GitlinkProjection, selection: ReviewSelection) -> None:
    paths = {item.entry.path for item in selection.excluded if item.reason == "unchanged"}
    if paths and not paths <= header_only_paths(
        projection.ordinary_diff, projection.line_counts, projection.binary_paths
    ):
        raise RepositoryEvidenceError("OCR unchanged exclusion lacks Git proof")


def _check_exclusion_partition(projection: GitlinkProjection, selection: ReviewSelection) -> None:
    """Recheck header-only and binary exclusions against the immutable patch."""
    _check_header_only(projection, selection)
    if any(entry.path in projection.binary_paths for entry in selection.selected):
        raise RepositoryEvidenceError("OCR selected a binary patch")
    for item in selection.excluded:
        if item.entry.path in projection.binary_paths:
            if item.reason not in BINARY_REASONS:
                raise RepositoryEvidenceError("OCR binary exclusion reason is invalid")
        elif item.reason == "binary":
            raise RepositoryEvidenceError("OCR binary exclusion lacks Git proof")


def selection_from_manifest(
    projection: GitlinkProjection,
    result: dict[str, object],
) -> ReviewSelection:
    """Recover an exact full-diff selection partition from native manifest records."""

    manifest = result.get("manifest")
    coverage = manifest.get("coverage") if isinstance(manifest, dict) else None
    selected_records = coverage.get("selected") if isinstance(coverage, dict) else None
    excluded_records = coverage.get("excluded") if isinstance(coverage, dict) else None
    if not isinstance(selected_records, list) or not isinstance(excluded_records, list):
        raise RepositoryEvidenceError("OCR review manifest selection is unavailable")
    expected = {manifest_item_id(entry): entry for entry in projection.ordinary_diff}
    if len(expected) != len(projection.ordinary_diff):
        raise RepositoryEvidenceError("OCR review identities are ambiguous")
    selected: list[RawDiffEntry] = []
    excluded: list[PreviewExclusion] = []
    seen: set[str] = set()
    for record in selected_records:
        item_id = record.get("item_id") if isinstance(record, dict) else None
        if not isinstance(item_id, str) or item_id not in expected or item_id in seen:
            raise RepositoryEvidenceError("OCR review manifest selected item is invalid")
        seen.add(item_id)
        selected.append(expected[item_id])
    for record in excluded_records:
        item_id = record.get("item_id") if isinstance(record, dict) else None
        reason = record.get("exclude_reason") if isinstance(record, dict) else None
        if (
            not isinstance(item_id, str)
            or item_id not in expected
            or item_id in seen
            or not isinstance(reason, str)
            or reason not in EXCLUSION_REASONS
        ):
            raise RepositoryEvidenceError("OCR review manifest excluded item is invalid")
        seen.add(item_id)
        excluded.append(PreviewExclusion(expected[item_id], reason))
    if expected.keys() != seen:
        raise RepositoryEvidenceError("OCR review manifest omitted an immutable diff item")
    selection = ReviewSelection(tuple(selected), tuple(excluded))
    _check_exclusion_partition(projection, selection)
    return selection


def qualify_review_manifest(
    projection: GitlinkProjection,
    selection: ReviewSelection,
    result: dict[str, object],
    *,
    require_fresh_complete: bool = False,
) -> bool:
    """Check native coverage and return whether omitted Git ignores need the preview proof."""

    return (
        review_manifest_omissions(
            projection, selection, result, require_fresh_complete=require_fresh_complete
        )
        is not None
    )


def review_manifest_omissions(
    projection: GitlinkProjection,
    selection: ReviewSelection,
    result: dict[str, object],
    *,
    require_fresh_complete: bool = False,
) -> GitignoreOmissions | None:
    """Validate native coverage and retain exactly the omitted Git-ignore identities."""

    _check_exclusion_partition(projection, selection)
    manifest = result.get("manifest")
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "ocr.run-manifest/v1":
        raise RepositoryEvidenceError("OCR review result lacks the qualified manifest")
    try:
        parse_result_outcome(result)
    except OcrResultContractError as exc:
        raise RepositoryEvidenceError("OCR review manifest has an invalid contract") from exc
    try:
        admit_native_range(result, ReviewRange(projection.plan.base_sha, projection.plan.head_sha))
    except OcrResultContractError as exc:
        raise RepositoryEvidenceError(
            "OCR review manifest has a different review identity"
        ) from exc
    native_input = manifest.get("input")
    native_version = _native_manifest_version(manifest)
    if not isinstance(native_input, dict) or not supports_native_capability(
        native_version, "gitlink_projection"
    ):
        raise RepositoryEvidenceError("OCR review manifest has an unsupported binary version")
    coverage = manifest.get("coverage")
    if not isinstance(coverage, dict):
        raise RepositoryEvidenceError("OCR review manifest coverage is invalid")
    expected_selected = {manifest_item_id(entry): entry for entry in selection.selected}
    expected_excluded = {
        manifest_item_id(exclusion.entry): exclusion for exclusion in selection.excluded
    }
    if (
        len(expected_selected) != len(selection.selected)
        or len(expected_excluded) != len(selection.excluded)
        or set(expected_selected).intersection(expected_excluded)
        or set(expected_selected) | set(expected_excluded)
        != {manifest_item_id(entry) for entry in projection.ordinary_diff}
    ):
        raise RepositoryEvidenceError("OCR review selection is not a full disjoint partition")
    fingerprints = dict(projection.fingerprints)
    # Header-only patches stay in OCR's range input, but never in selected work.
    inputs = expected_selected.keys() | {
        key for key, item in expected_excluded.items() if item.reason == "unchanged"
    }
    if not inputs <= fingerprints.keys() or native_input.get(
        "source_artifact_sha256"
    ) != selected_artifact_digest({key: fingerprints[key] for key in inputs}):
        raise RepositoryEvidenceError("OCR review source artifact differs from the Git patch")
    selected_records = coverage.get("selected")
    if not isinstance(selected_records, list) or len(selected_records) != len(expected_selected):
        raise RepositoryEvidenceError("OCR review manifest omitted selected work")
    seen: set[str] = set()
    for record in selected_records:
        item_id = record.get("item_id") if isinstance(record, dict) else None
        if (
            not isinstance(record, dict)
            or not isinstance(item_id, str)
            or item_id not in expected_selected
            or item_id in seen
            or not _selected_record_matches(record, expected_selected[item_id], fingerprints)
        ):
            raise RepositoryEvidenceError("OCR review selected item disagrees with Git")
        seen.add(item_id)
    excluded_records = coverage.get("excluded")
    if not isinstance(excluded_records, list) or len(excluded_records) > len(expected_excluded):
        raise RepositoryEvidenceError("OCR review manifest omitted excluded work")
    seen.clear()
    for record in excluded_records:
        item_id = record.get("item_id") if isinstance(record, dict) else None
        exclusion = expected_excluded.get(item_id) if isinstance(item_id, str) else None
        if (
            not isinstance(record, dict)
            or not isinstance(item_id, str)
            or exclusion is None
            or item_id in seen
            or record.get("path") != exclusion.entry.path
            or (
                "old_path" in record
                and (
                    exclusion.entry.status != "R" or record["old_path"] != exclusion.entry.old_path
                )
            )
            or record.get("exclude_reason") != exclusion.reason
        ):
            raise RepositoryEvidenceError("OCR review excluded item disagrees with preview")
        seen.add(item_id)
    missing_exclusions = expected_excluded.keys() - seen
    if missing_exclusions and (
        selection.omission_asset
        not in qualified_local_review_assets(native_version, "gitignore_preview_exclusions")
        or any(expected_excluded[item_id].reason != "gitignore" for item_id in missing_exclusions)
    ):
        raise RepositoryEvidenceError("OCR review manifest omitted excluded work")
    comments = result.get("comments")
    selected_paths = {entry.path for entry in selection.selected}
    if not isinstance(comments, list) or any(
        not isinstance(comment, dict)
        or not isinstance(comment.get("path"), str)
        or comment["path"] not in selected_paths
        for comment in comments
    ):
        raise RepositoryEvidenceError("OCR review result has a finding outside selected files")
    completed = coverage.get("completed")
    if not isinstance(completed, list) or any(
        not isinstance(record, dict)
        or not isinstance(record.get("item_id"), str)
        or record["item_id"] not in expected_selected
        or not _selected_record_matches(record, expected_selected[record["item_id"]], fingerprints)
        for record in completed
    ):
        raise RepositoryEvidenceError("OCR review completed item disagrees with Git")
    if require_fresh_complete:
        if len(completed) != len(expected_selected):
            raise RepositoryEvidenceError("OCR gitlink completed coverage does not match preview")
        if any(coverage.get(key) != [] for key in ("reused", "failed", "waived")):
            raise RepositoryEvidenceError("OCR gitlink manifest contains unreviewed work")
        if (
            result.get("status") != "complete"
            or manifest.get("terminal_state") != "complete"
            or manifest.get("run_failure") is not None
            or manifest.get("parent_run_id")
        ):
            raise RepositoryEvidenceError("OCR gitlink result is not a fresh complete review")
    if missing_exclusions:
        assert native_version is not None
        return GitignoreOmissions(native_version, tuple(sorted(missing_exclusions)))
    return None


def qualify_gitlink_manifest(
    projection: GitlinkProjection,
    selected: tuple[RawDiffEntry, ...],
    result: dict[str, object],
) -> None:
    """Bind qualified gitlink coverage while preserving the historical call surface."""

    selection = receipted_manifest_selection(projection, result, require_fresh_complete=True)
    if len(selection.selected) != len(selected) or set(selection.selected) != set(selected):
        raise RepositoryEvidenceError("OCR gitlink manifest selected work changed")


def receipted_manifest_selection(
    projection: GitlinkProjection,
    result: dict[str, object],
    *,
    require_fresh_complete: bool = False,
) -> ReviewSelection:
    """Bind all ordinary items to native records or a retained preview witness."""

    has_proof = TOOLKIT_REVIEW_SELECTION_KEY in result
    selection = (
        selection_from_review_proof(projection, result)
        if has_proof
        else selection_from_manifest(projection, result)
    )
    if (
        qualify_review_manifest(
            projection, selection, result, require_fresh_complete=require_fresh_complete
        )
        != has_proof
    ):
        raise RepositoryEvidenceError("OCR review selection proof is unexpected")
    return selection
