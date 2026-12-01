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
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from ocr_toolkit.common.filesystem import open_private_parent_directory, same_file_identity
from ocr_toolkit.common.git import read_only_git_prefix
from ocr_toolkit.evidence.gitlinks import GitlinkInputPlan, plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.native_capabilities import (
    native_omits_gitignore_exclusions,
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
_GIT_TIMEOUT_SECONDS = 30
_DIFF_ENTRY_LIMIT = 20_000
_GITLINK_SELECTION_SCHEMA = "ocr.gitlink-selection/v1"
_REVIEW_SELECTION_SCHEMA = "ocr.review-selection/v1"
_LOCAL_INPUTS = (".gitignore", ".gitmodules", ".gitattributes")
_GIT_METADATA_INPUTS = ("config", "config.worktree", "info/attributes", "info/exclude")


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


def _read_input(root: int, path: Path) -> bytes | None:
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
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > _GIT_INPUT_LIMIT:
            raise RepositoryEvidenceError("OCR local Git input is unsafe or too large")
        descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            opened = os.fstat(descriptor)
            if (
                not stat.S_ISREG(opened.st_mode)
                or not same_file_identity(opened, metadata)
                or opened.st_size > _GIT_INPUT_LIMIT
            ):
                raise RepositoryEvidenceError("OCR local Git input changed or is unsafe")
            payload = os.read(descriptor, _GIT_INPUT_LIMIT + 1)
            if len(payload) > _GIT_INPUT_LIMIT or len(payload) != opened.st_size:
                raise RepositoryEvidenceError("OCR local Git input changed or is too large")
            return payload
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise RepositoryEvidenceError("OCR local Git input is unavailable or unsafe") from exc
    finally:
        if parent != root:
            os.close(parent)


def _input_digest(root: Path, plan: GitlinkInputPlan) -> str:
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
    with ExitStack() as stack:
        try:
            root_fd, git_name = open_private_parent_directory(root / git_dir, create=False)
            stack.callback(os.close, root_fd)
            git_fd = os.open(git_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
            stack.callback(os.close, git_fd)
        except (OSError, ValueError) as exc:
            # Linked worktrees have indirect configuration that is not pinned here.
            raise RepositoryEvidenceError(
                "OCR gitlink projection requires a direct Git directory"
            ) from exc
        for path in sorted(paths):
            payload = (
                _read_input(git_fd, path.relative_to(git_dir))
                if path.is_relative_to(git_dir)
                else _read_input(root_fd, path)
            )
            digest.update(str(path).encode("utf-8"))
            digest.update(b"\0")
            digest.update(b"M" if payload is None else b"P")
            if payload is not None:
                if path in configs and re.search(
                    rb"(?im)^\s*\[\s*include(?:if)?(?:\s|\])",
                    payload.removeprefix(b"\xef\xbb\xbf"),
                ):
                    raise RepositoryEvidenceError("OCR local Git config includes are unsupported")
                digest.update(hashlib.sha256(payload).digest())
    return digest.hexdigest()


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
    process: subprocess.Popen[bytes] | None = None
    try:
        process = subprocess.Popen(
            [*read_only_git_prefix(root), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
        )
        assert process.stdout is not None and process.stderr is not None
        output = bytearray()
        deadline = time.monotonic() + _GIT_TIMEOUT_SECONDS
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
                    limit = _DIFF_OUTPUT_LIMIT + 1 - len(output)
                    chunk = os.read(key.fileobj.fileno(), min(65_536, max(1, limit)))
                    if not chunk:
                        selector.unregister(key.fileobj)
                    elif key.data == "stderr":
                        raise RepositoryEvidenceError(
                            "OCR Git diff inventory failed or produced diagnostics"
                        )
                    else:
                        output.extend(chunk)
                        if len(output) > _DIFF_OUTPUT_LIMIT:
                            raise RepositoryEvidenceError(
                                "OCR Git diff inventory exceeded its output limit"
                            )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(process.args, _GIT_TIMEOUT_SECONDS)
        if process.wait(timeout=remaining) != 0:
            raise RepositoryEvidenceError("OCR Git diff inventory failed or produced diagnostics")
        return bytes(output)
    except (OSError, subprocess.TimeoutExpired) as exc:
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


def _raw_diff(
    root: Path, plan: GitlinkInputPlan, environment: dict[str, str], *, reveal_gitlinks: bool
) -> tuple[RawDiffEntry, ...]:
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
    args.extend(["--end-of-options", plan.base_sha, plan.head_sha, "--"])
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
            raise RepositoryEvidenceError("OCR Git raw diff exceeds its entry bound")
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


def _manifest_id(entry: RawDiffEntry) -> str:
    old_path = entry.old_path or entry.new_path or ""
    identity = "\0".join(("review", "range", old_path, entry.new_path or ""))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def gitlink_selection_proof(
    projection: GitlinkProjection, selected: tuple[RawDiffEntry, ...]
) -> dict[str, object]:
    """Carry only closed, path-free selected identities across DLP projection."""

    fingerprints = dict(projection.fingerprints)
    item_ids = sorted(_manifest_id(entry) for entry in selected)
    if len(item_ids) != len(set(item_ids)) or any(
        item_id not in fingerprints for item_id in item_ids
    ):
        raise RepositoryEvidenceError("OCR gitlink selected identities are ambiguous")
    source_hash = hashlib.sha256()
    for item_id in item_ids:
        for field in (item_id, fingerprints[item_id]):
            raw = field.encode("utf-8")
            source_hash.update(len(raw).to_bytes(8, "big"))
            source_hash.update(raw)
    return {
        "schema_version": _GITLINK_SELECTION_SCHEMA,
        "selected_item_ids": item_ids,
        "source_artifact_sha256": source_hash.hexdigest(),
    }


def review_selection_digest(projection: GitlinkProjection, selection: ReviewSelection) -> str:
    """Digest immutable item identities, fingerprints and every selection decision."""

    selected = [_manifest_id(entry) for entry in selection.selected]
    excluded = [_manifest_id(exclusion.entry) for exclusion in selection.excluded]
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
    projection: GitlinkProjection, selection: ReviewSelection
) -> dict[str, object]:
    """Carry a path-free full partition across a publication-filtered result."""

    digest = review_selection_digest(projection, selection)
    return {
        "schema_version": _REVIEW_SELECTION_SCHEMA,
        "selected_item_ids": sorted(_manifest_id(entry) for entry in selection.selected),
        "excluded": sorted(
            (
                {
                    "item_id": _manifest_id(exclusion.entry),
                    "exclude_reason": exclusion.reason,
                }
                for exclusion in selection.excluded
            ),
            key=lambda record: record["item_id"],
        ),
        "selection_sha256": digest,
    }


def selection_from_review_proof(
    projection: GitlinkProjection, result: dict[str, object]
) -> ReviewSelection:
    """Rebuild a full ordinary selection when native result records are insufficient."""

    proof = result.get(TOOLKIT_REVIEW_SELECTION_KEY)
    metadata = result.get("_ocr_toolkit")
    publication = metadata.get("publication") if isinstance(metadata, dict) else None
    state = publication.get("state") if isinstance(publication, dict) else None
    filtered = state == "publication-filtered"
    if (
        state not in ("publication-filtered", "passed", "private-sanitized", "disabled")
        or (filtered and result.get("status") not in ("completed_with_errors", "budget_exceeded"))
        or (filtered and result.get("manifest") is not None)
        or not isinstance(proof, dict)
        or set(proof) != {"schema_version", "selected_item_ids", "excluded", "selection_sha256"}
        or proof.get("schema_version") != _REVIEW_SELECTION_SCHEMA
        or not isinstance(proof.get("selected_item_ids"), list)
        or not isinstance(proof.get("excluded"), list)
    ):
        raise RepositoryEvidenceError("OCR review selection proof is invalid")
    expected = {_manifest_id(entry): entry for entry in projection.ordinary_diff}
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
        tuple(expected[item_id] for item_id in selected_ids), tuple(excluded)
    )
    if proof != review_selection_proof(projection, selection):
        raise RepositoryEvidenceError("OCR filtered selection proof differs from Git")
    if filtered:
        original = publication.get("original") if isinstance(publication, dict) else None
        if not isinstance(original, dict) or any(
            type(original.get(field)) is not int or original[field] != count
            for field, count in (
                ("selected", len(selection.selected)),
                ("excluded", len(selection.excluded)),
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
    return selection


def selected_gitlink_proof_entries(
    projection: GitlinkProjection, result: dict[str, object]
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
        or not isinstance(proof, dict)
        or set(proof) != {"schema_version", "selected_item_ids", "source_artifact_sha256"}
        or proof.get("schema_version") != _GITLINK_SELECTION_SCHEMA
        or not isinstance(proof.get("selected_item_ids"), list)
        or not isinstance(original, dict)
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered selection proof is invalid")
    item_ids = proof["selected_item_ids"]
    if (
        not item_ids
        or len(item_ids) > _DIFF_ENTRY_LIMIT
        or any(not isinstance(item_id, str) for item_id in item_ids)
        or item_ids != sorted(set(item_ids))
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered selection identities are invalid")
    expected = {_manifest_id(entry): entry for entry in projection.ordinary_diff}
    if len(expected) != len(projection.ordinary_diff) or any(
        item_id not in expected for item_id in item_ids
    ):
        raise RepositoryEvidenceError("OCR gitlink filtered selection differs from Git")
    selected = tuple(expected[item_id] for item_id in item_ids)
    if proof != gitlink_selection_proof(projection, selected):
        raise RepositoryEvidenceError("OCR gitlink filtered selection fingerprint differs from Git")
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


def _patch_header_path(prefix: str, path: str) -> str:
    # Repository paths exclude backslashes and controls. With core.quotePath
    # disabled, a double quote is the remaining character Git C-quotes.
    value = prefix + path
    return json.dumps(value, ensure_ascii=False) if '"' in path else value


def _patch_fingerprints(
    root: Path,
    plan: GitlinkInputPlan,
    environment: dict[str, str],
    entries: tuple[RawDiffEntry, ...],
) -> tuple[tuple[tuple[str, str], ...], tuple[tuple[str, int, int], ...]]:
    """Reproduce the qualified OCR 1.13.3 raw patch fingerprint from Git."""

    patch = _git_output(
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
            plan.base_sha,
            plan.head_sha,
            "--",
        ],
        environment,
    )
    # Paths have already been validated from NUL-delimited Git records. Keep
    # hunk bytes intact for native fingerprint matching and excluded inventory.
    sections: list[list[bytes]] = []
    for raw_line in patch.split(b"\n"):
        line = raw_line.removesuffix(b"\r")
        if line.startswith(b"diff --git "):
            sections.append([])
        if sections:
            sections[-1].append(line)
        elif line:
            raise RepositoryEvidenceError("OCR projected patch has unexpected prelude")
    if len(sections) != len(entries):
        raise RepositoryEvidenceError("OCR projected patch disagrees with raw diff")
    fingerprints: list[tuple[str, str]] = []
    line_counts: list[tuple[str, int, int]] = []
    for entry, lines in zip(entries, sections, strict=True):
        old_path = entry.old_path or entry.new_path or ""
        new_path = entry.new_path or entry.old_path or ""
        old_header = _patch_header_path("a/", old_path)
        new_header = _patch_header_path("b/", new_path)
        if lines[0] != f"diff --git {old_header} {new_header}".encode():
            raise RepositoryEvidenceError("OCR projected patch path is ambiguous")
        in_hunk = False
        insertions = 0
        deletions = 0
        filtered: list[bytes] = []
        for line in lines:
            if line.startswith(b"@@"):
                in_hunk = True
            if not in_hunk and line.startswith(b"index "):
                continue
            if in_hunk and line.startswith(b"+"):
                insertions += 1
            elif in_hunk and line.startswith(b"-"):
                deletions += 1
            filtered.append(line)
        diff_text = b"\n".join(filtered).rstrip(b"\r\n")
        fingerprint_prefix = "\0".join(("range", old_path, new_path, "")).encode()
        fingerprints.append(
            (_manifest_id(entry), hashlib.sha256(fingerprint_prefix + diff_text).hexdigest())
        )
        line_counts.append((entry.path, insertions, deletions))
    if len({item_id for item_id, _ in fingerprints}) != len(fingerprints):
        raise RepositoryEvidenceError("OCR projected patch has duplicate identities")
    return tuple(fingerprints), tuple(line_counts)


def make_gitlink_projection(
    reader: GitRepositoryReader, plan: GitlinkInputPlan
) -> GitlinkProjection:
    """Qualify the original range and freeze exact OCR Git inputs."""

    environment = _projection_environment(plan)
    root = reader.root
    input_digest = _input_digest(root, plan)
    merge_base = (
        _git_output(root, ["merge-base", plan.base_sha, plan.head_sha], environment)
        .decode("ascii")
        .strip()
    )
    if merge_base != plan.base_sha:
        raise RepositoryEvidenceError("OCR range merge-base differs from the planned base")
    unfiltered = _raw_diff(root, plan, environment, reveal_gitlinks=True)
    _check_tree_identity(plan, unfiltered)
    projected = _raw_diff(root, plan, environment, reveal_gitlinks=False)
    ordinary = tuple(entry for entry in unfiltered if not entry.is_gitlink)
    if projected != ordinary:
        raise RepositoryEvidenceError("OCR Git config did not isolate the ordinary diff")
    if not plan.changes and len(ordinary) > MAX_COVERAGE_RECORDS:
        raise RepositoryEvidenceError("OCR ordinary diff exceeds the review coverage record limit")
    if any(
        entry.status == "T"
        or entry.old_mode not in {"000000", "100644", "100755"}
        or entry.new_mode not in {"000000", "100644", "100755"}
        for entry in ordinary
    ):
        raise RepositoryEvidenceError("OCR non-regular ordinary change is unsupported")
    fingerprints, line_counts = _patch_fingerprints(root, plan, environment, projected)
    if input_digest != _input_digest(root, plan):
        raise RepositoryEvidenceError("OCR local Git inputs changed during qualification")
    return GitlinkProjection(
        plan,
        unfiltered,
        ordinary,
        tuple(entry for entry in unfiltered if entry.is_gitlink),
        fingerprints,
        line_counts,
        tuple(sorted(environment.items())),
        input_digest,
    )


def verify_gitlink_projection(reader: GitRepositoryReader, projection: GitlinkProjection) -> None:
    """Recheck every original endpoint, consulted input and projected record."""

    current = plan_review_input(reader, projection.plan.base_sha, projection.plan.head_sha)
    if (
        current != projection.plan
        or _input_digest(reader.root, projection.plan) != projection.input_digest
    ):
        raise RepositoryEvidenceError("OCR gitlink review inputs drifted")
    environment = projection.child_environment()
    if (
        _raw_diff(reader.root, projection.plan, environment, reveal_gitlinks=True)
        != projection.original_diff
    ):
        raise RepositoryEvidenceError("OCR original Git diff changed")
    if (
        _raw_diff(reader.root, projection.plan, environment, reveal_gitlinks=False)
        != projection.ordinary_diff
    ):
        raise RepositoryEvidenceError("OCR projected Git diff changed")
    if _patch_fingerprints(reader.root, projection.plan, environment, projection.ordinary_diff) != (
        projection.fingerprints,
        projection.line_counts,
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
        if item["status"] != entry.preview_status:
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
    return ReviewSelection(tuple(selected), tuple(excluded))


def qualify_gitlink_preview(projection: GitlinkProjection, raw: bytes) -> tuple[RawDiffEntry, ...]:
    """Compatibility wrapper returning the selected part of a qualified preview."""

    return qualify_review_preview(projection, raw).selected


def _selected_record_matches(
    record: dict[str, object], entry: RawDiffEntry, fingerprints: dict[str, str]
) -> bool:
    item_id = _manifest_id(entry)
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


def selection_from_manifest(
    projection: GitlinkProjection,
    result: dict[str, object],
    *,
    allow_partial_gitlink_readback: bool = False,
) -> ReviewSelection:
    """Recover an exact full-diff selection partition from native manifest records."""

    manifest = result.get("manifest")
    coverage = manifest.get("coverage") if isinstance(manifest, dict) else None
    selected_records = coverage.get("selected") if isinstance(coverage, dict) else None
    excluded_records = coverage.get("excluded") if isinstance(coverage, dict) else None
    if not isinstance(selected_records, list) or not isinstance(excluded_records, list):
        raise RepositoryEvidenceError("OCR review manifest selection is unavailable")
    expected = {_manifest_id(entry): entry for entry in projection.ordinary_diff}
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
    missing = expected.keys() - seen
    if missing:
        # A gitlink receipt proves only the selected ordinary subset and always
        # remains partial. Ordinary receipts need the actual preview witness.
        if not (
            allow_partial_gitlink_readback
            and projection.gitlink_diff
            and isinstance(manifest, dict)
            and native_omits_gitignore_exclusions(_native_manifest_version(manifest))
        ):
            raise RepositoryEvidenceError("OCR review manifest omitted an immutable diff item")
        excluded.extend(
            PreviewExclusion(expected[item_id], "gitignore") for item_id in sorted(missing)
        )
    return ReviewSelection(tuple(selected), tuple(excluded))


def qualify_review_manifest(
    projection: GitlinkProjection,
    selection: ReviewSelection,
    result: dict[str, object],
    *,
    require_fresh_complete: bool = False,
) -> bool:
    """Check native coverage and return whether omitted Git ignores need the preview proof."""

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
    expected_selected = {_manifest_id(entry): entry for entry in selection.selected}
    expected_excluded = {
        _manifest_id(exclusion.entry): exclusion for exclusion in selection.excluded
    }
    if (
        len(expected_selected) != len(selection.selected)
        or len(expected_excluded) != len(selection.excluded)
        or set(expected_selected).intersection(expected_excluded)
        or set(expected_selected) | set(expected_excluded)
        != {_manifest_id(entry) for entry in projection.ordinary_diff}
    ):
        raise RepositoryEvidenceError("OCR review selection is not a full disjoint partition")
    fingerprints = dict(projection.fingerprints)
    proof = gitlink_selection_proof(projection, selection.selected)
    if native_input.get("source_artifact_sha256") != proof["source_artifact_sha256"]:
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
        not native_omits_gitignore_exclusions(native_version)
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
    return bool(missing_exclusions)


def qualify_gitlink_manifest(
    projection: GitlinkProjection,
    selected: tuple[RawDiffEntry, ...],
    result: dict[str, object],
) -> None:
    """Bind qualified gitlink coverage while preserving the historical call surface."""

    selection = selection_from_manifest(projection, result, allow_partial_gitlink_readback=True)
    if len(selection.selected) != len(selected) or set(selection.selected) != set(selected):
        raise RepositoryEvidenceError("OCR gitlink manifest selected work changed")
    qualify_review_manifest(projection, selection, result, require_fresh_complete=True)


def selected_gitlink_manifest_entries(
    projection: GitlinkProjection, result: dict[str, object]
) -> tuple[RawDiffEntry, ...]:
    """Recover the native selected subset for independent posting readback."""

    manifest = result.get("manifest")
    coverage = manifest.get("coverage") if isinstance(manifest, dict) else None
    records = coverage.get("selected") if isinstance(coverage, dict) else None
    if not isinstance(records, list):
        raise RepositoryEvidenceError("OCR gitlink manifest selected items are unavailable")
    expected = {_manifest_id(entry): entry for entry in projection.ordinary_diff}
    if len(expected) != len(projection.ordinary_diff):
        raise RepositoryEvidenceError("OCR gitlink ordinary identities are ambiguous")
    selected: list[RawDiffEntry] = []
    seen: set[str] = set()
    for record in records:
        item_id = record.get("item_id") if isinstance(record, dict) else None
        if not isinstance(item_id, str) or item_id not in expected or item_id in seen:
            raise RepositoryEvidenceError("OCR gitlink manifest selected item is invalid")
        seen.add(item_id)
        selected.append(expected[item_id])
    return tuple(selected)
