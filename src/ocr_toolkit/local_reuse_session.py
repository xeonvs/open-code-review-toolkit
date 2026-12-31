"""Select work and admit group results for --reuse. FileReuseHistory owns file history."""

from __future__ import annotations

import ast
import hashlib
import hmac
import posixpath
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import batched
from pathlib import Path, PurePosixPath
from subprocess import TimeoutExpired
from time import monotonic
from typing import Any
from urllib.parse import unquote, urlsplit

from ocr_toolkit import __version__, addition_inputs
from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.common.git import isolated_git_environment
from ocr_toolkit.config_writer import OCRConfigError, ocr_config_path, read_ocr_config
from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue, check_text
from ocr_toolkit.context.dlp.markup import RepresentationLimit, interpret_markdown
from ocr_toolkit.diagrams.admission import admit_candidate
from ocr_toolkit.diagrams.contracts import (
    DIAGRAM_TOOL_NAME,
    DiagramResult,
    DiagramSubmission,
    parse_submission,
    submission_payload,
)
from ocr_toolkit.diagrams.sources import DiagramSourceReader
from ocr_toolkit.evidence.artifacts import EvidenceArtifacts
from ocr_toolkit.evidence.budgets import MAX_TREE_ENTRIES
from ocr_toolkit.evidence.gitlink_projection import selected_artifact_digest
from ocr_toolkit.evidence.model import CoverageRecord, EvidenceRecord
from ocr_toolkit.evidence.opaque_code import code_source_request, prove_opaque_code
from ocr_toolkit.evidence.project import equivalent_file_review_bootstrap
from ocr_toolkit.evidence.repository import (
    MAX_BATCH_BLOB_BYTES,
    MAX_BATCH_BLOB_ENTRIES,
    CheckoutScopeError,
    GitRepositoryReader,
    RepositoryObject,
    normalize_repo_path,
)
from ocr_toolkit.evidence.source_reader import SourceReadSession
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.evidence.text_contracts import (
    MAX_SOURCE_BYTES,
    MAX_TOTAL_SOURCE_BYTES,
    SOURCE_SECONDS,
)
from ocr_toolkit.federation.history import completed_calls, private_settings
from ocr_toolkit.local_reuse_dependencies import (
    NativeDependencies,
    dependency_path,
    unqualified_groups,
)
from ocr_toolkit.local_reuse_files import ExclusionError, FileReuseHistory, exclusion_patterns
from ocr_toolkit.local_reuse_imports import (
    StaticImport,
    import_dependencies,
    imports_dynamic_loader,
)
from ocr_toolkit.local_reuse_replay import ReplayVerifier
from ocr_toolkit.local_reuse_runtime import history_runtime
from ocr_toolkit.local_reuse_state import (
    RUN_ID,
    SHA_256,
    CachedFile,
    DependencyReason,
    DependencyRefusal,
    DependencyScope,
    ReuseError,
    ReviewCache,
    _baseline_digest,
    cache_path_for,
    canonical_json,
    checkpoint_path_for,
    closed_finding,
    identity_key,
    literal_path,
    read_cache,
    read_checkpoint,
    read_input,
    unique_json,
    write_cache,
    write_checkpoint,
)
from ocr_toolkit.mcp_config import BUILTIN_EVIDENCE_SERVER, FEDERATION_SERVER, MCPComposition
from ocr_toolkit.native_capabilities import (
    qualified_local_review_assets,
    supports_reuse_selection,
)
from ocr_toolkit.ocr_result import encode_ocr_result, max_result_bytes
from ocr_toolkit.posting.suggestions import bounded_source_range
from ocr_toolkit.provider_failure import provider_failure_projection
from ocr_toolkit.reporting.dlp import admission_dlp_state
from ocr_toolkit.reporting.model import ReviewReport
from ocr_toolkit.reporting.reuse import (
    RESULT_KEY,
    BaselineGroups,
    CheckpointReport,
    ReusedFile,
    ReuseReport,
)
from ocr_toolkit.reporting.reuse_decision import Reason, ReuseRefused, Workload, WorkReason
from ocr_toolkit.result_contract import EXCLUSION_REASONS, parse_result_outcome
from ocr_toolkit.review_limits import (
    EXCLUSION_ARGUMENT_BYTES,
    MAX_FILES,
    MAX_FINDING_TEXT,
    MAX_FINDINGS,
    MAX_PREVIEW_BYTES,
    MAX_PREVIEW_PATH_CHARS,
    MAX_PREVIEW_ROWS,
    MAX_REPLAY_ARGUMENT_BYTES,
)
from ocr_toolkit.review_range import ReviewRange, admit_native_range
from ocr_toolkit.review_trace import TraceObservation

_MAX_SYNTAX_BYTES = 64_000
_PATH_BUDGETS = TextBudgets(
    max_chars=MAX_PREVIEW_PATH_CHARS, max_bytes=MAX_PREVIEW_PATH_CHARS * 4, max_lines=1
)
_REPLAY_BUDGETS = TextBudgets(MAX_REPLAY_ARGUMENT_BYTES, MAX_REPLAY_ARGUMENT_BYTES, 1)
_FINDING_BUDGETS = TextBudgets(MAX_FINDING_TEXT, MAX_FINDING_TEXT * 4, 4000)
_REGULAR = {"100644", "100755"}
_IDENTIFIER = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
_PATH_REFERENCE = re.compile(r"[A-Za-z0-9._/-]+")
_DYNAMIC_BINDINGS = {"__builtins__", "__import__", "exec", "eval"}
_PYTHON_SUFFIXES = {".py", ".pyw", ".pyi"}
_PYTHON_SHEBANG = re.compile(r"\bpython(?:[0-9.]*)\b")
_MARKDOWN_SUFFIXES = {".markdown", ".md"}
_DATA_SUFFIXES = _MARKDOWN_SUFFIXES | {".json"}
_EXTERNAL_LINK_SCHEMES = {"http", "https", "mailto", "tel"}
_RULE_FILE_SUFFIXES = {"md", "txt", "markdown"}
_ISOLATED_GIT_SETTINGS = frozenset(
    {
        "GIT_CONFIG_GLOBAL",
        "GIT_CONFIG_NOSYSTEM",
        "GIT_CONFIG_SYSTEM",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_OPTIONAL_LOCKS",
        "GIT_PAGER",
        "GIT_TERMINAL_PROMPT",
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_AUTHOR_DATE",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
        "GIT_COMMITTER_DATE",
    }
)
_SAFE_GIT_RESTRICTIONS = {
    "GIT_ALLOW_PROTOCOL": "",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_ATTR_NOSYSTEM": "1",
}
_EDITOR_SELECTION_SETTINGS = frozenset({"GIT_EDITOR", "GIT_SEQUENCE_EDITOR"})
# Names that may be echoed in the fallback diagnostic. Any other inherited key is
# reported generically, because environment keys can hold arbitrary text.
_NAMEABLE_GIT_SETTINGS = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_ASKPASS",
        "GIT_CEILING_DIRECTORIES",
        "GIT_DIR",
        "GIT_DISCOVERY_ACROSS_FILESYSTEM",
        "GIT_EXTERNAL_DIFF",
        "GIT_INDEX_FILE",
        "GIT_NAMESPACE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PROXY_COMMAND",
        "GIT_SSH",
        "GIT_SSH_COMMAND",
        "GIT_WORK_TREE",
    }
)
_HTTP_ROUTING_SETTINGS = frozenset(
    {
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "no_proxy",
        "ssl_cert_file",
        "ssl_cert_dir",
    }
)


@dataclass(frozen=True, slots=True)
class PreviewFile:
    status: str
    insertions: int
    deletions: int
    selected: bool
    reason: str

    def as_input(self) -> PreviewFile:
        """A header-only patch stays in the input even when OCR stops assigning it."""
        return replace(self, selected=True, reason="") if self.reason == "unchanged" else self


class PreviewLimit(ReuseError):
    """A closed, path-free explanation for rejected preview input."""

    def __init__(self, code: Reason, actual: int, limit: int) -> None:
        self.code, self.actual, self.limit = code, actual, limit
        super().__init__(code)


def selected_preview_paths(raw: bytes) -> frozenset[str]:
    """Validate the dispatch preview and return only paths selected by OCR."""

    rows = _preview(raw, extended_paths=True)
    return frozenset(path for path, row in rows.items() if row.selected)


def fresh_workload(raw: bytes) -> Workload:
    """Count ordinary local selection without requiring a history-eligible path."""
    try:
        rows = _preview(raw, extended_paths=True)
    except PreviewLimit as exc:
        raise ReuseRefused(exc.code, exc.actual, exc.limit) from exc
    return Workload(
        total=len(rows),
        selected=sum(row.selected for row in rows.values()),
        carried=0,
        skipped=0,
        resumed=0,
        reason=None,
        exclusion_reasons=_exclusion_reasons(rows),
    )


def _exclusion_reasons(rows: dict[str, PreviewFile]) -> tuple[tuple[str, int], ...]:
    """Count only closed selection reasons and hide native text for unknown ones."""
    reasons = Counter(
        row.reason if row.reason in EXCLUSION_REASONS else "other"
        for row in rows.values()
        if not row.selected
    )
    return tuple(sorted(reasons.items()))


def _preview(raw: bytes, *, extended_paths: bool = False) -> dict[str, PreviewFile]:
    if len(raw) > MAX_PREVIEW_BYTES:
        raise PreviewLimit("bytes", len(raw), MAX_PREVIEW_BYTES)
    parsed = unique_json(raw)
    keys = {
        "files",
        "total_files",
        "reviewable_count",
        "excluded_count",
        "total_insertions",
        "total_deletions",
    }
    if not isinstance(parsed, dict) or keys != parsed.keys():
        raise ReuseError("reuse preview has unsupported shape")
    files = parsed["files"]
    if not isinstance(files, list):
        raise ReuseError("reuse preview file count is unsupported")
    if len(files) > MAX_PREVIEW_ROWS:
        raise PreviewLimit("rows", len(files), MAX_PREVIEW_ROWS)
    result: dict[str, PreviewFile] = {}
    for file in files:
        if not isinstance(file, dict):
            raise ReuseError("reuse preview file has unsupported shape")
        path, status = file.get("path"), file.get("status")
        if isinstance(path, str) and len(path) > MAX_PREVIEW_PATH_CHARS:
            raise PreviewLimit("path", len(path), MAX_PREVIEW_PATH_CHARS)
        selected, reason = file.get("will_review"), file.get("exclude_reason", "")
        ins, delete = file.get("insertions"), file.get("deletions")
        if (
            not isinstance(path, str)
            or not path
            or normalize_repo_path(path) != path
            or (selected and not extended_paths and not literal_path(path))
            or path in result
            or status not in ("added", "modified", "deleted", "renamed", "binary")
            or not isinstance(reason, str)
            or len(reason) > 64
            or type(selected) is not bool
            or selected == bool(reason)
            or type(ins) is not int
            or not 0 <= ins <= 1_000_000_000
            or type(delete) is not int
            or not 0 <= delete <= 1_000_000_000
            or (reason == "unchanged" and (ins or delete or status in ("binary", "deleted")))
            or not file.keys()
            <= {"path", "status", "will_review", "exclude_reason", "insertions", "deletions"}
        ):
            raise ReuseError("reuse preview file is invalid")
        result[path] = PreviewFile(status, ins, delete, selected, reason)
    count = sum(item.selected for item in result.values())
    for name, expected in (
        ("total_files", len(result)),
        ("reviewable_count", count),
        ("excluded_count", len(result) - count),
        ("total_insertions", sum(item.insertions for item in result.values())),
        ("total_deletions", sum(item.deletions for item in result.values())),
    ):
        if type(parsed[name]) is not int or parsed[name] != expected:
            raise ReuseError("reuse preview totals disagree")
    if count > MAX_FILES:
        raise PreviewLimit("selected", count, MAX_FILES)
    return result


def _option(args: Sequence[str], name: str) -> tuple[list[str], str | None]:
    retained = []
    value = None
    iterator = iter(args)
    for token in iterator:
        if token != name and not token.startswith(name + "="):
            retained.append(token)
            continue
        found = token.partition("=")[2] if token != name else next(iterator, None)
        if found is None or value is not None:
            raise ReuseError("reuse inputs have ambiguous native options")
        value = found
    return retained, value


def _rule_layer(path: Path) -> str | None:
    raw = read_input(path)
    if raw is None:
        return None
    data = unique_json(raw)
    if (
        not isinstance(data, dict)
        or not data.keys() <= {"rules", "include", "exclude"}
        or not isinstance(entries := data.get("rules", []), list)
    ):
        raise ReuseError("reuse rules have unsupported shape")
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or not entry.keys() <= {"path", "rule", "merge_system_rule"}
            or not isinstance(rule := entry.get("rule"), str)
        ):
            raise ReuseError("reuse rule entry is unsupported")
        # Native recognizes .md, .txt and .markdown in the final path
        # component, including a lone leading-dot basename such as .md.
        _, dot, suffix = PurePosixPath(rule).name.rpartition(".")
        if (
            rule.strip()
            and " " not in rule
            and "\n" not in rule
            and dot
            and suffix.lower() in _RULE_FILE_SUFFIXES
        ):
            raise ReuseError("reuse requires inline rules")
    return hashlib.sha256(raw).hexdigest()


def _digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _file_review_runtime(config: dict[str, Any], run_id: str) -> dict[str, Any] | None:
    servers = config.get("mcp_servers")
    if not isinstance(servers, dict) or set(servers) != {BUILTIN_EVIDENCE_SERVER}:
        return None
    builtin = servers[BUILTIN_EVIDENCE_SERVER]
    if not isinstance(builtin, dict):
        return None
    args, tools = builtin.get("args"), builtin.get("tools")
    if (
        not isinstance(args, list)
        or args[-2:] != ["--diagram-run-id", run_id]
        or args.count("--diagram-run-id") != 1
        or not isinstance(tools, list)
        or tools[-1:] != [DIAGRAM_TOOL_NAME]
        or tools.count(DIAGRAM_TOOL_NAME) != 1
    ):
        return None
    return {
        **config,
        "mcp_servers": {
            BUILTIN_EVIDENCE_SERVER: {**builtin, "args": args[:-2], "tools": tools[:-1]}
        },
    }


def bounded_reuse_result(native: dict[str, object], reuse_report: ReuseReport) -> dict[str, object]:
    """Append local reuse metadata within the native result limit."""

    limit = max_result_bytes()
    full = {**native, RESULT_KEY: reuse_report.payload()}
    if len(encode_ocr_result(full)) <= limit:
        return full
    compact = reuse_report.compact_payload()
    report_only: dict[str, object] = {RESULT_KEY: compact}
    candidate = {**native, **report_only}
    if len(encode_ocr_result(candidate)) <= limit:
        return candidate
    if (
        not (reuse_report.files or reuse_report.incomplete or reuse_report.skipped_files)
        and len(encode_ocr_result(native)) <= limit
    ):
        # A full native review can carry optional local metadata in Markdown.
        return native
    # A native success shape is valid only with all its admitted findings.
    identity_and_findings: dict[str, object] = {
        name: native[name]
        for name in ("manifest", "status", "comments", "summary")
        if name in native
    }
    retained = {**report_only, **identity_and_findings}
    if len(encode_ocr_result(retained)) <= limit:
        report_only = retained
        if "warnings" in native:
            with_warnings = {**report_only, "warnings": native["warnings"]}
            if len(encode_ocr_result(with_warnings)) <= limit:
                report_only = with_warnings
    else:
        report_only["status"] = "failed"
        if isinstance(comments := native.get("comments"), list) and comments:
            report_only[RESULT_KEY] = reuse_report.compact_payload(
                native_findings_omitted=len(comments)
            )
    if len(encode_ocr_result(report_only)) <= limit:
        return report_only
    return {RESULT_KEY: "incomplete", "status": "failed"}


def _preview_digest(preview: dict[str, PreviewFile]) -> str:
    return _digest(
        [
            (path, item.status, item.insertions, item.deletions, item.selected, item.reason)
            for path, item in preview.items()
        ]
    )


def _scoped_candidates(
    prior: ReviewCache, candidates: set[str], changes: set[str], verifier: ReplayVerifier
) -> set[str]:
    changed_paths = {dependency_path(path) for path in changes}
    return {
        path
        for path in sorted(candidates)
        if (scope := prior.files[path].scope) is not None
        and candidates.issuperset(scope.members)
        and changed_paths.isdisjoint(scope.head_paths)
        and all(verifier.verifies(replay) for replay in scope.replays)
    }


def _shared_evidence(
    store: EvidenceStore | None, *, bound_invocations: frozenset[str] = frozenset()
) -> str:
    """Hash shared facts except invocation IDs authenticated separately by the caller."""
    if store is None:
        return ""
    fingerprints = []

    added = addition_inputs.additions(store)
    records: tuple[EvidenceRecord | CoverageRecord, ...] = (*store.records, *store.coverage)
    for record in records:
        if (
            addition_inputs.projected(record, added)
            or record.kind == "repository.file"
            or (record.kind == "review.ci_context" and record.provenance in bound_invocations)
        ):
            continue
        data = record.to_dict()
        data.pop("id", None)
        data.pop("commit_sha", None)
        fingerprints.append(_digest(data))
    return _digest(sorted(fingerprints))


def _path_admitted(path: str, matcher: ForbiddenMatcher) -> bool:
    checked = check_text(
        path,
        budgets=_PATH_BUDGETS,
        publication=True,
        forbidden_matcher=matcher,
        enabled=True,
        sink=TextSink.LITERAL_CODE,
    )
    return checked.admitted and checked.text == path


def _replay_text_admitted(value: str, matcher: ForbiddenMatcher) -> bool:
    result = check_text(
        value, budgets=_REPLAY_BUDGETS, publication=True, forbidden_matcher=matcher, enabled=True
    )
    return result.admitted and result.text == value


def _changed_paths(
    previous: dict[str, RepositoryObject], current: dict[str, RepositoryObject]
) -> set[str]:
    return {
        path for path in previous.keys() | current.keys() if previous.get(path) != current.get(path)
    }


def _regular(entry: RepositoryObject) -> bool:
    return entry.mode in _REGULAR and entry.object_type == "blob"


def _binding_tokens(path: str) -> set[str]:
    name = PurePosixPath(path)
    return {path, name.stem, name.name, path.replace("/", "."), name.stem.replace("-", "_")}


def _dependency_text(raw: bytes | None) -> str:
    if raw is None or b"\0" in raw:
        raise ReuseError("dependency input is not bounded source text")
    return raw.decode("utf-8")


def _dependency_sources(
    reader: GitRepositoryReader,
    ref: str,
    paths: set[str],
    tree: Mapping[str, RepositoryObject] | None,
) -> Iterator[tuple[str, str]]:
    """Read the exact immutable inputs in path order, retaining the per-file byte limit."""
    if tree is None:
        for path in sorted(paths):
            yield path, _dependency_text(reader.read_blob(ref, path))
        return
    # Git checks the actual blob sizes before loading the batch.
    ordered = sorted(paths)
    blobs = reader.read_blobs(tuple(tree[p] for p in ordered))
    if blobs.keys() != paths:
        raise ReuseError("incomplete dependency batch")
    for path in ordered:
        yield path, _dependency_text(blobs[path])


@dataclass(frozen=True, slots=True)
class _PythonModule:
    shared_shape: str
    assignment_shape: str
    assignments: frozenset[str]
    imports: tuple[str, ...]
    declared: frozenset[str]
    referenced: frozenset[str]
    has_function: bool
    static_imports: tuple[StaticImport, ...]
    dynamic_imports: bool


def _parse_module(text: str) -> ast.Module:
    try:
        return ast.parse(text)
    except MemoryError as exc:
        raise DependencyRefusal(DependencyReason.BUDGET, "parser capacity exceeded") from exc


def _python_module(text: str) -> _PythonModule:
    if len(text.encode()) > _MAX_SYNTAX_BYTES:
        raise DependencyRefusal(DependencyReason.FILE_TOO_LARGE, "large import")
    return _describe_module(_parse_module(text))


def _candidate_module(path: str, text: str) -> _PythonModule | None:
    line = text.partition("\n")[0]
    if PurePosixPath(path).suffix.lower() in _PYTHON_SUFFIXES or (
        line.startswith("#!") and _PYTHON_SHEBANG.search(line)
    ):
        return _python_module(text)
    try:
        tree = _parse_module(text)
    except SyntaxError:
        return None
    if any(
        isinstance(
            node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Import, ast.ImportFrom)
        )
        for node in ast.walk(tree)
    ):
        return _describe_module(tree)
    return None


def _describe_module(tree: ast.Module) -> _PythonModule:
    imports, declared, referenced = [], set(), set()
    static_imports = []
    dynamic_imports = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            static_imports.extend(StaticImport(alias.name) for alias in node.names)
            dynamic_imports |= any(imports_dynamic_loader(alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            members = tuple(alias.name for alias in node.names)
            static_imports.append(StaticImport(module, node.level, members))
            dynamic_imports |= node.level == 0 and imports_dynamic_loader(module, members)
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)):
            imports.append(ast.dump(node))
            for match in _IDENTIFIER.finditer(ast.unparse(node)):
                referenced.add(match.group().casefold())
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            referenced.add(node.id.casefold())
            dynamic_imports |= node.id in _DYNAMIC_BINDINGS
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            referenced.add(node.attr.casefold())
            dynamic_imports |= node.attr in _DYNAMIC_BINDINGS or node.attr == "import_module"
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            referenced.update(
                match.group().casefold() for match in _IDENTIFIER.finditer(node.value)
            )
    has_function = False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            has_function = True
            declared.add(node.name.casefold())
            node.body = [ast.Pass()]
        elif isinstance(node, ast.ClassDef):
            declared.add(node.name.casefold())
    shared_shape = ast.dump(tree)
    # Keep every target, operator, call and signature. Only literal values
    # inside simple top-level assignments can vary in this comparison.
    assignments = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets):
            assignments.update(t.id.casefold() for t in node.targets if isinstance(t, ast.Name))
            for part in ast.walk(node.value):
                if isinstance(part, ast.Constant):
                    part.value = type(part.value).__name__
    return _PythonModule(
        shared_shape,
        ast.dump(tree) if assignments else shared_shape,
        frozenset(assignments),
        tuple(sorted(imports)),
        frozenset(declared),
        frozenset(referenced),
        has_function,
        tuple(static_imports),
        dynamic_imports,
    )


def _text_references(text: str, module: _PythonModule | None) -> frozenset[str]:
    """Keep filename references across formats and Python's scoped identifiers."""

    referenced = (
        set(module.referenced)
        if module is not None
        else {match.group().casefold() for match in _IDENTIFIER.finditer(text)}
    )
    for match in _PATH_REFERENCE.finditer(text):
        lexical = match.group()
        if len(lexical) <= 512 and any(marker in lexical for marker in "./-"):
            path = lexical.casefold().removeprefix("/")
            while path.startswith(("./", "../")):
                path = path.partition("/")[2]
            referenced.update((path, path.rstrip("."), path.rsplit("/", 1)[-1].rstrip(".")))
    return frozenset(referenced)


def _data_source(entry: RepositoryObject, text: str) -> bool:
    """Data-only qualification requires content and Git mode to agree."""

    return (
        entry.mode == "100644"
        and PurePosixPath(entry.path).suffix.lower() in _DATA_SUFFIXES
        and not text.removeprefix("\ufeff").startswith("#!")
    )


def _markdown_references(
    path: str, text: str, tree: Mapping[str, RepositoryObject], *, changed: bool
) -> tuple[set[str], bool]:
    """Resolve local CommonMark links and references without accessing their targets."""

    try:
        markup = interpret_markdown(text)
    except (RepresentationLimit, RecursionError) as exc:
        if changed:
            raise DependencyRefusal(
                DependencyReason.BUDGET, "a changed Markdown file has ambiguous dependencies"
            ) from exc
        return set(), True
    except ValueError:
        return set(), True
    uncertain = (
        "[[" in text or "{{" in text or any(item.lstrip().startswith("<") for item in markup.hidden)
    )
    references = set()
    for value in markup.links:
        try:
            destination = urlsplit(value)
            if destination.scheme in _EXTERNAL_LINK_SCHEMES or (
                destination.netloc and not destination.scheme
            ):
                continue
            if destination.scheme:
                uncertain = True
                continue
            target = unquote(destination.path, errors="strict")
            if not target:
                continue
            resolved = posixpath.normpath(
                target[1:]
                if target.startswith("/")
                else posixpath.join(posixpath.dirname(path), target)
            )
            if (
                target.endswith("/")
                or not literal_path(resolved)
                or resolved not in tree
                or not _regular(tree[resolved])
            ):
                uncertain = True
            else:
                references.add(resolved)
        except ValueError:
            uncertain = True
    return references, uncertain


def _json_interface(value: object, names: set[str]) -> object:
    if isinstance(value, dict):
        for key in value:
            names.update(_text_references(key, None))
        return {key: _json_interface(item, names) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_interface(item, names) for item in value]
    return type(value).__name__


def _data_edit_bindings(path: str, previous: str, current: str) -> set[str]:
    suffix = PurePosixPath(path).suffix.lower()
    names: set[str] = set()
    if suffix == ".json":
        prior_json, current_json = (unique_json(text.encode()) for text in (previous, current))
        for value in (prior_json, current_json):
            canonical_json(value)
        if _json_interface(prior_json, names) != _json_interface(current_json, names):
            raise DependencyRefusal(
                DependencyReason.SHARED_DECLARATIONS, "a changed JSON file has a new data interface"
            )
    return names


# Share the opaque scan's existing token budget. On overflow, retain raw links.
MAX_IMPACT_TOKENS = 120_000


class ImpactLinks(dict[str, set[str]]):
    """Path edges and the corresponding text for the opaque-token scan."""

    def __init__(self) -> None:
        super().__init__()
        self.prose: dict[str, bytes] = {}
        self.unresolved: set[str] = set()

    def filter_sentence(self, path: str, text: str, terms: Mapping[str, set[str]]) -> None:
        # Only a plain sentence with separated, exact filenames. Never infer
        # document type from the name of the source or a language dictionary.
        targets = self[path]
        names = {PurePosixPath(p).name: p for p in targets}
        if len(names) != len(targets) or not text.endswith((".", "!", "?")):
            return
        words = text[:-1].split()
        mentioned = set()
        other = set()
        separated = False
        for word in words:
            if word in names:
                if not separated or word in mentioned:
                    return
                mentioned.add(word)
                separated = False
            elif word.replace("_", "").isalnum():
                other.add(word.casefold())
                separated = True
            else:
                return
        if mentioned != names.keys():
            return
        # Keep each endpoint supported by another term in any revision.
        # Strip only unsupported names. Other tokens can still form a bridge.
        weak = {w for w, p in names.items() if terms.get(p) and terms[p].isdisjoint(other)}
        if weak:
            targets.difference_update(names[w] for w in weak)
            self.prose[path] = " ".join(w for w in words if w not in weak).encode()


def impact_batches(
    reader: GitRepositoryReader, tree: Mapping[str, RepositoryObject], paths: set[str]
) -> Iterator[dict[str, bytes]]:
    """Read a complete impact snapshot or delta under one shared byte budget."""
    if any(not _regular(tree[p]) for p in paths):
        raise DependencyRefusal(DependencyReason.UNVERIFIED, "non-regular impact input")
    remaining = MAX_BATCH_BLOB_BYTES
    for batch in batched(sorted(paths), MAX_BATCH_BLOB_ENTRIES):
        blobs = reader.read_blobs(tuple(tree[p] for p in batch), max_total_bytes=remaining)
        if blobs.keys() != set(batch):
            raise DependencyRefusal(DependencyReason.UNVERIFIED, "incomplete impact input")
        remaining -= sum(map(len, blobs.values()))
        yield blobs


def repository_links(
    reader: GitRepositoryReader,
    current_tree: Mapping[str, RepositoryObject],
    previous_tree: Mapping[str, RepositoryObject],
    changed: set[str],
    *,
    selection_rule: tuple[str, str] | None = None,
    drivers_only: frozenset[str] | None = None,
    versions: tuple[dict[str, RepositoryObject], ...] = (),
    selected: set[str] | None = None,
) -> ImpactLinks:
    """Collect directed mentions through unchanged files, including deleted mentions.

    Batch the bounded reads under a cumulative byte limit for each revision.
    The caller has already checked that only selected blobs changed. A name
    match can require more work. Its absence cannot qualify an edit by itself.
    """
    names: dict[str, set[str]] = defaultdict(set)
    for path in current_tree:
        for alias in _binding_tokens(path):
            names[alias.casefold()].add(path)
    links = ImpactLinks()
    scope = (
        selected
        if selected and drivers_only is None and current_tree.keys() == previous_tree.keys()
        else set()
    )
    remaining_terms = MAX_IMPACT_TOKENS
    terms: dict[str, set[str]] = defaultdict(set)
    sentences: dict[str, str] = {}
    labels: dict[str, str] = {}
    common: set[str] | None = None
    inventory = None
    remaining_edges = 4 * MAX_TREE_ENTRIES
    # Each older edge has its own verified paths. Count all historical
    # references against the same cumulative edge budget.
    for tree, paths in (
        (
            current_tree,
            set(current_tree if drivers_only is None else drivers_only | (selected or set())),
        ),
        (previous_tree, changed & previous_tree.keys()),
        *((delta, set(delta)) for delta in versions),
    ):
        for blobs in impact_batches(reader, tree, paths):
            for path, data in blobs.items():
                if reader.deadline is not None and monotonic() >= reader.deadline:
                    raise TimeoutError
                if (
                    selection_rule is not None
                    and path == selection_rule[0]
                    and path not in changed
                    and hashlib.sha256(data).hexdigest() == selection_rule[1]
                ):
                    layer = unique_json(data)
                    if (
                        isinstance(layer, dict)
                        and layer.keys() <= {"include", "exclude"}
                        and all(
                            isinstance(values, list) and all(isinstance(v, str) for v in values)
                            for values in layer.values()
                        )
                    ):
                        inventory = path
                outgoing = links.setdefault(path, set())
                text = _dependency_text(data)
                # Relative and encoded links can cross files of any format.
                if "[" in text and "]" in text:
                    # Older signed deltas contain only edits. Unchanged
                    # destinations still live in the full repository tree.
                    targets, uncertain = _markdown_references(
                        path, text, current_tree, changed=False
                    )
                    if uncertain:
                        links.unresolved.add(path)
                    remaining_edges -= len(targets)
                    if remaining_edges < 0:
                        raise DependencyRefusal(DependencyReason.BUDGET, "impact edge limit")
                    outgoing.update(targets)
                    if (
                        targets
                        and not uncertain
                        and scope
                        and path not in scope
                        and tree is current_tree
                        and tree[path] == previous_tree.get(path)
                    ):
                        labels[path] = text
                if drivers_only is not None and path not in drivers_only:
                    continue
                for name in _text_references(text, None):
                    targets = names.get(name, set())
                    remaining_edges -= len(targets)
                    if remaining_edges < 0:
                        raise DependencyRefusal(DependencyReason.BUDGET, "impact edge limit")
                    outgoing.update(targets)
                if path in scope:
                    words = set()
                    for token in re.finditer(r"\w+", text):
                        remaining_terms -= 1
                        if remaining_terms < 0:
                            scope = set()
                            sentences.clear()
                            break
                        words.add(token.group().casefold())
                    terms[path].update(words)
                    if common is None:
                        common = words
                    else:
                        common.intersection_update(words)
                    if common:
                        common.difference_update(_portable_names(text))
                elif (
                    len(outgoing) > 1
                    and outgoing <= scope
                    and tree is current_tree
                    and tree[path].mode == "100644"
                    and tree[path] == previous_tree.get(path)
                    and len(text.strip().splitlines()) == 1
                ):
                    sentences[path] = text.strip()
    if labels and scope and common:
        # A standalone link caption shared by every selected file cannot
        # distinguish a caller. Keep the resolved edge and all other text.
        for path, text in labels.items():
            filtered = re.sub(
                r"(?m)^\[(\w+)\](?=\([^()\s]+\)\r?$)",
                lambda m: "[]" if m[1].casefold() in common else m[0],
                text,
            )
            if filtered != text:
                links.prose[path] = filtered.encode()
    if sentences:
        referenced = {p for targets in links.values() for p in targets}
        for path in sentences.keys() - referenced:
            if reader.deadline is not None and monotonic() >= reader.deadline:
                raise TimeoutError
            links.filter_sentence(path, sentences[path], terms)
    # A reference from either revision can give this policy a second role.
    if inventory is not None and not any(
        inventory in targets for source, targets in links.items() if source != inventory
    ):
        links.pop(inventory, None)
    return links


def connected_paths(
    reader: GitRepositoryReader,
    current_tree: Mapping[str, RepositoryObject],
    previous_tree: Mapping[str, RepositoryObject],
    changed: set[str],
) -> set[str]:
    mentions = repository_links(reader, current_tree, previous_tree, changed)
    return linked_component(mentions, changed, reader.deadline)


def linked_component(
    mentions: Mapping[str, set[str]], changed: set[str], deadline: float | None
) -> set[str]:
    """Follow mentions in both directions without changing the caller's evidence."""
    return set().union(*linked_components(mentions, changed, deadline))


def linked_components(
    mentions: Mapping[str, set[str]], changed: set[str], deadline: float | None
) -> Iterator[set[str]]:
    """Visit each affected component once, preserving independent caller boundaries."""
    links: dict[str, set[str]] = defaultdict(set)
    for path, targets in mentions.items():
        links[path].update(targets)
        for target in targets:
            links[target].add(path)
    remaining = set(changed)
    while remaining:
        seed = remaining.pop()
        affected = {seed}
        pending = [seed]
        while pending:
            for neighbour in links[pending.pop()] - affected:
                affected.add(neighbour)
                pending.append(neighbour)
        remaining.difference_update(affected)
        if deadline is not None and monotonic() >= deadline:
            raise TimeoutError
        yield affected


# Treat calls and assignments as possible bindings in either direction.
# A name may be both a producer and a consumer. Do not equate every shared
# word (including common syntax and type names) with a declaration.
_PORTABLE_BINDING = re.compile(r"\b([^\W\d]\w*)(?=\(|[ \t]*:?=(?!=))")
# A space before a parenthesis also occurs before grouped expressions.
# Require a preceding declaration token for this ambiguous form. Ordinary
# references to the name still connect to a declaration in another file.
_SPACED_BINDING = re.compile(r"(?<=\w)[ \t]+([^\W\d]\w*)(?=[ \t]+\()")


def _portable_names(text: str) -> set[str]:
    return {
        match[1].casefold()
        for pattern in (_PORTABLE_BINDING, _SPACED_BINDING)
        for match in pattern.finditer(text)
    }


def addition_candidates(
    reader: GitRepositoryReader,
    base: str,
    tree: Mapping[str, RepositoryObject],
    candidates: set[str],
    mentions: Mapping[str, set[str]],
    *,
    selected: set[str],
) -> set[str]:
    """Prove associations against the full selection before retaining candidates.

    Removing a candidate must never turn a partial list into a complete
    association. Each selected endpoint needs its own stable non-path term.
    """
    original = {entry.path: entry for entry in reader.list_objects(base)}
    sources = {
        p: targets & selected
        for p, targets in mentions.items()
        if not targets.isdisjoint(candidates) and tree[p] == original.get(p)
    }
    paths = {p for members in sources.values() for p in members if p in original}
    if not paths:
        return set()
    before = reader.read_blobs(
        tuple(original[p] for p in sorted(paths)), max_total_bytes=MAX_BATCH_BLOB_BYTES
    )
    current = reader.read_blobs(
        tuple(tree[p] for p in sorted(paths)), max_total_bytes=MAX_BATCH_BLOB_BYTES
    )
    names = {}
    for path in paths:
        terms = _portable_names(_dependency_text(current[path]))
        if terms and terms == _portable_names(_dependency_text(before[path])):
            names[path] = terms
    if not names:
        return set()
    blobs = reader.read_blobs(
        tuple(tree[p] for p in sorted(sources)), max_total_bytes=MAX_BATCH_BLOB_BYTES
    )
    retained: set[str] = set()
    for source, members in sources.items():
        if reader.deadline is not None and monotonic() >= reader.deadline:
            raise TimeoutError
        if not members <= names.keys():
            continue
        refs = _source_references(_dependency_text(blobs[source]), None, True)
        path_terms = {word.casefold() for p in members for word in re.findall(r"\w+", p)}
        path_terms.update(token.casefold() for p in members for token in _binding_tokens(p))
        terms_by_path = {p: (names[p] & refs) - path_terms for p in members}
        owners = Counter(t for terms in terms_by_path.values() for t in terms)
        if all(any(owners[t] == 1 for t in terms) for terms in terms_by_path.values()):
            retained.update(members & candidates)
    return retained


def _source_references(text: str, module: _PythonModule | None, portable: bool) -> frozenset[str]:
    names = _text_references(text, module)
    if portable and not text.isascii():
        names = names.union(word.casefold() for word in re.findall(r"\b[^\W\d]\w*", text))
    return names


def _independent_paths(
    reader: GitRepositoryReader,
    old_head: str,
    head: str,
    selected: set[str],
    changed: set[str],
    *,
    current_tree: Mapping[str, RepositoryObject] | None = None,
    previous_tree: Mapping[str, RepositoryObject] | None = None,
    candidates: set[str] | None = None,
    portable_impact: Callable[[], set[str]] | None = None,
    renewed_impact: tuple[set[str], set[str]] | None = None,
    mentions: ImpactLinks | None = None,
) -> set[str]:
    """Keep direct path/identifier dependants and their transitive neighbours fresh."""

    if current_tree is None:
        current_tree = {entry.path: entry for entry in reader.list_objects(head)}
    modules = {}
    references = {}
    additions = changed - previous_tree.keys() if previous_tree is not None else set()
    before = dict(_dependency_sources(reader, old_head, changed - additions, previous_tree))
    large = {path for path, text in before.items() if len(text.encode()) > _MAX_SYNTAX_BYTES}
    changed_texts = {}
    declarations: dict[str, set[str]] = {}
    portable_changed = False
    data_paths = set()
    uncertain = set()
    outside = set()
    batch_tree = current_tree if previous_tree is not None else None
    for path, text in _dependency_sources(reader, head, selected, batch_tree):
        # Use the same representation on both sides of an edit, even when
        # only one side fits the syntax parser. Never truncate either side.
        if len(text.encode()) > _MAX_SYNTAX_BYTES:
            large.add(path)
        module = None if path in large else _candidate_module(path, text)
        if module is not None:
            modules[path] = module
        portable = path in large or portable_impact is not None
        if portable and module is None:
            declarations[path] = _portable_names(text)
        references[path] = _source_references(text, module, portable)
        if module is None and _data_source(current_tree[path], text):
            data_paths.add(path)
            if path in before:
                changed_texts[path] = text
            if PurePosixPath(path).suffix.lower() in _MARKDOWN_SUFFIXES:
                links, unresolved = _markdown_references(
                    path, text, current_tree, changed=path in changed
                )
                outside.update(links - selected)
                references[path] |= {target.casefold() for target in links}
                if unresolved:
                    uncertain.add(path)
    bindings = {
        path: {name.casefold() for name in _binding_tokens(path)}
        | (set(modules[path].declared) if path in modules else declarations.get(path, set()))
        for path in selected
    }
    previous_references = {}
    json_changed = False
    if additions:
        if portable_impact is None:
            return set()
        portable_changed = True
    for path, previous_text in before.items():
        if not previous_text and portable_impact is not None:
            # First content has no old bindings. Follow its new ones as for additions.
            portable_changed = True
            continue
        previous = None if path in large else _candidate_module(path, previous_text)
        current = modules.get(path)
        previous_references[path] = _source_references(
            previous_text, previous, portable_impact is not None
        )
        if previous is None and current is None:
            if path not in data_paths or not _data_source(current_tree[path], previous_text):
                if (
                    portable_impact is not None
                    and declarations.get(path)
                    and (terms := _portable_names(previous_text))
                ):
                    # Keep aliases and removed calls, including a rename with
                    # consumers still referring to the original spelling.
                    bindings[path].update(terms)
                    bindings[path].update(previous_references[path] ^ references[path])
                    portable_changed = True
                    continue
                raise DependencyRefusal(
                    DependencyReason.UNVERIFIED,
                    "a changed file has unsupported shared source semantics",
                )
            if path in uncertain:
                raise DependencyRefusal(
                    DependencyReason.AMBIGUOUS_LINKS,
                    "a changed Markdown file has ambiguous dependencies",
                )
            if PurePosixPath(path).suffix.lower() in _MARKDOWN_SUFFIXES:
                links, unresolved = _markdown_references(
                    path, previous_text, previous_tree or current_tree, changed=True
                )
                if unresolved:
                    raise DependencyRefusal(
                        DependencyReason.AMBIGUOUS_LINKS,
                        "a changed Markdown file has ambiguous dependencies",
                    )
                outside.update(links - selected)
                previous_references[path] |= {target.casefold() for target in links}
            bindings[path].update(_data_edit_bindings(path, previous_text, changed_texts[path]))
            json_changed |= PurePosixPath(path).suffix.lower() == ".json"
            continue
        if previous is None or current is None:
            raise DependencyRefusal(
                DependencyReason.UNVERIFIED, "a changed module has new shared declarations"
            )
        if (previous.shared_shape, previous.imports) != (current.shared_shape, current.imports):
            if (
                portable_impact is not None
                and current.assignments
                and previous.imports == current.imports
                and previous.assignment_shape == current.assignment_shape
                and not (current.dynamic_imports or previous.dynamic_imports)
            ):
                bindings[path].update(current.assignments)
                portable_changed = True
                continue
            raise DependencyRefusal(
                DependencyReason.SHARED_DECLARATIONS, "a changed module has new shared declarations"
            )
        if not current.has_function:
            raise DependencyRefusal(
                DependencyReason.UNVERIFIED, "a changed module has no function body"
            )
    if outside:
        if mentions is None:
            if previous_tree is None:
                previous_tree = {entry.path: entry for entry in reader.list_objects(old_head)}
            mentions = repository_links(reader, current_tree, previous_tree, changed)
        for component in linked_components(mentions, outside, reader.deadline):
            if component & mentions.unresolved and component & changed:
                raise DependencyRefusal(DependencyReason.AMBIGUOUS_LINKS, "unresolved link chain")
            if component & (changed | mentions.unresolved):
                uncertain.update(component & selected)
    dependency_inputs = {
        path: (module.static_imports, module.dynamic_imports) for path, module in modules.items()
    }
    if any(imports or dynamic for imports, dynamic in dependency_inputs.values()):
        remaining = MAX_TOTAL_SOURCE_BYTES
        deadline = monotonic() + SOURCE_SECONDS

        def load_imports(path: str) -> tuple[tuple[StaticImport, ...], bool]:
            nonlocal remaining
            if remaining <= 0 or monotonic() >= deadline:
                raise DependencyRefusal(
                    DependencyReason.BUDGET, "local import dependency budget exhausted"
                )
            text = _dependency_text(reader.read_blob(head, path))
            remaining -= len(text.encode())
            if remaining < 0:
                raise DependencyRefusal(
                    DependencyReason.BUDGET, "local import dependency budget exhausted"
                )
            module = _python_module(text)
            return module.static_imports, module.dynamic_imports

        dependencies = import_dependencies(
            current_tree.keys(),
            dependency_inputs,
            load_imports,
        )
        unconfirmed = dependencies.dependants(dependencies.unknown)
        changes = (dependencies.dependants(changed) & selected) | changed
    else:
        dependencies = None
        unconfirmed = set()
        changes = set(changed)
    if json_changed:
        # A selected program may load JSON implicitly without naming the file.
        changes.update(selected - data_paths)

    def closure(extra: set[str]) -> set[str]:
        # Both origin sets share immutable reads, bindings and import analysis.
        affected = changes | (extra & selected)
        if dependencies is not None and portable_changed:
            affected.update(dependencies.dependants(affected) & selected)
        affected.update(uncertain)
        active = affected.copy()
        while active:
            identifiers = set().union(*(bindings[path] for path in active))
            referenced = set().union(
                *(references[path] | previous_references.get(path, frozenset()) for path in active)
            )
            active = {
                path
                for path in selected - affected
                if references[path] & identifiers or bindings[path] & referenced
            }
            if dependencies is not None:
                active = (dependencies.dependants(active) & selected) - affected
            affected.update(active)
        return affected

    allowed = selected if candidates is None else selected & candidates
    if portable_changed:
        assert portable_impact is not None
        if renewed_impact is not None:
            renewed, recent = renewed_impact
            eligible = (allowed & renewed) - closure(recent)
            if allowed - renewed:
                eligible.update((allowed - renewed) - closure(portable_impact()))
        else:
            eligible = allowed - closure(portable_impact())
    else:
        eligible = allowed - closure(set())
    independent = eligible - unconfirmed
    # A failed import load keeps its readers fresh. Explain the budget only
    # if it blocked a candidate and no independent clean match survived.
    if candidates is not None and not independent and dependencies is not None:
        for reason, blocked in dependencies.limited.items():
            if eligible & dependencies.dependants(blocked):
                raise DependencyRefusal(reason, "local import dependency budget exhausted")
    return independent


def _manifest_paths(
    coverage: dict[str, Any], key: str, reuse: FileReuseHistory | None = None
) -> dict[str, tuple[str, str]]:
    records = coverage.get(key)
    if not isinstance(records, list) or len(records) > MAX_FILES:
        raise ReuseError("reuse native coverage has unsupported shape")
    result = {}
    for item in records:
        if (
            not isinstance(item, dict)
            or not isinstance(path := item.get("path"), str)
            or (path not in reuse.keys if reuse is not None else not literal_path(path))
            or path in result
        ):
            raise ReuseError("reuse native coverage has an invalid path")
        item_id, fingerprint = item.get("item_id"), item.get("fingerprint")
        if (
            not isinstance(item_id, str)
            or not SHA_256.fullmatch(item_id)
            or not isinstance(fingerprint, str)
            or not SHA_256.fullmatch(fingerprint)
            or (item.get("old_path") or path)
            != (reuse.old_paths.get(path, path) if reuse else path)
        ):
            raise ReuseError("reuse native coverage has an invalid item identity")
        result[path] = (item_id, fingerprint)
    return result


def _verify_origins(
    reader: GitRepositoryReader, prior: ReviewCache, previous: dict[str, RepositoryObject]
) -> bool:
    origins = {prior.review_range.head}
    for path, record in prior.files.items():
        entry = previous.get(path)
        if entry is None or (entry.mode, entry.object_sha) != (record.mode, record.blob):
            return False
        if record.source_head == prior.review_range.head:
            continue
        if record.source_head not in origins:
            if not reader.is_ancestor(record.source_head, prior.review_range.head):
                return False
            origins.add(record.source_head)
        origin = reader.object_at(record.source_head, path)
        if origin != entry:
            return False
    return True


def _verified_group_members(files: dict[str, CachedFile]) -> tuple[tuple[str, ...], ...]:
    """List each anchored group once within the existing file and path bounds."""

    paths = set(files)
    return tuple(
        sorted(
            file.scope.members
            for path, file in files.items()
            if file.scope is not None
            and file.scope.members
            and path == file.scope.members[0]
            and paths.issuperset(file.scope.members)
        )
    )


@dataclass(slots=True)
class ReuseSession:
    """Plan an exclusion-only fresh run and retain separate local carry provenance."""

    root: Path
    cache_path: Path
    review_range: ReviewRange
    args: list[str]
    digest: str
    rule_paths: tuple[Path, ...]
    rules: tuple[str | None, ...]
    matcher: ForbiddenMatcher
    prior: ReviewCache | None
    native_version: str = ""
    checkout_scope: str | None = None
    child_environment: dict[str, str] = field(default_factory=dict, repr=False)
    checkpoint: ReviewCache | None = None
    signing_key: bytes = field(default=b"", repr=False)
    allow_reuse: bool = True
    reason_code: WorkReason = "reuse_no_prior"
    diagram_detail: str = ""
    _preview_changed: bool = field(default=False, init=False)
    full: dict[str, PreviewFile] | None = None
    current: dict[str, RepositoryObject] | None = None
    proposed: dict[str, CachedFile] | None = None
    carried: dict[str, CachedFile] | None = None
    restored: set[str] = field(default_factory=set, init=False)
    fresh: set[str] | None = None
    native_run: str = ""
    native_rules: str = ""
    rule_inputs_stable: bool = False
    complete: bool = False
    observed_dependencies: NativeDependencies | None = None
    native_trace_observation: TraceObservation | None = None
    diagram_observed: bool = False
    diagram_trace_verified: bool = False
    diagram_snapshot: dict[str, object] | None = field(default=None, repr=False)
    replay_diagram: DiagramSubmission | None = field(default=None, repr=False)
    file_summary: dict[str, object] | None = None
    file_review_inputs_equivalent: bool = True
    fresh_scopes: dict[str, DependencyScope] = field(default_factory=dict)
    read_free: set[str] = field(default_factory=set)
    fresh_groups: BaselineGroups | None = None
    pending: ReviewCache | None = None
    pending_checkpoint: ReviewCache | None = None
    store: EvidenceStore | None = field(default=None, repr=False)

    reuse: FileReuseHistory | None = None
    assignment: Workload | None = None
    proposed_skips: set[str] = field(default_factory=set)
    skipped: set[str] = field(default_factory=set)
    resumed: set[str] = field(default_factory=set)
    history_files: frozenset[str] | None = field(default=None, repr=False)
    filtered_files: set[str] = field(default_factory=set, repr=False)
    filtered_history_constraint: str = "loss_unattributed"
    strict_selection: bool = True
    allows_gitignore_omission: bool = False
    federated: bool = False

    def _admit_diagram(
        self, candidate: DiagramSubmission, matcher: ForbiddenMatcher
    ) -> DiagramResult:
        return admit_candidate(
            "local",
            candidate,
            review_range=self.review_range,
            output_calls=0,
            read_source=DiagramSourceReader(self.root, self.review_range.head),
            forbidden_matcher=matcher,
            dlp_enabled=True,
        )

    def _saved_diagram(self, prior: ReviewCache) -> DiagramSubmission | None:
        """Only for a verified, identical range. Never extend cross-head eligibility."""
        if (
            not self.diagram_observed
            or not self.reuse
            or not (saved := self.reuse.diagram_snapshot)
        ):
            return None
        if saved.get("baseline") != _baseline_digest(prior):
            return None
        try:
            candidate = parse_submission(saved.get("submission"), expected_range=self.review_range)
            if self._admit_diagram(candidate, self.matcher).state == "generated":
                return candidate
        except (ValueError, TypeError, RecursionError):
            pass
        return None

    def select(self, preview_stdout: bytes) -> list[str] | None:
        """Combine proven whole groups with explicitly unreviewed matching files."""
        if self.reuse is None:
            return self._select_proven(preview_stdout)
        self._preview_changed = False
        self.replay_diagram = None
        try:
            self.full = _preview(preview_stdout, extended_paths=True)
        except PreviewLimit as exc:
            raise ReuseRefused(exc.code, exc.actual, exc.limit) from exc
        except (ValueError, RecursionError) as exc:
            raise ReuseRefused("preview") from exc
        if not any(row.selected or row.reason == "unchanged" for row in self.full.values()):
            raise ReuseRefused("empty")
        if any(not _path_admitted(path, self.matcher) for path in self.full):
            raise ReuseRefused("paths")
        try:
            self.reuse.inspect(self.root, self.review_range, self.child_environment, self.full)
            self.reuse.preview = _preview_digest(self.full)
        except (ValueError, OSError, TimeoutExpired, RecursionError) as exc:
            raise ReuseRefused("comparison") from exc
        if not self.reuse.keys:
            # Let OCR report a context-only range as skipped without touching history.
            return None
        # Compare authenticated count changes only after inspecting both
        # file identities. Restore the extended preview for file-only skips.
        extended = self.full
        self.full = None
        self.proposed_skips = set(self.reuse.matching)
        proven_args = self._select_proven(preview_stdout)
        self.strict_selection = self.full is not None
        self.full = extended
        if not self.allow_reuse:
            return None
        matches = self.reuse.matching
        needs_proof = {
            path for path in matches if self.reuse.keys[path] in self.reuse.requires_proof
        }
        proven = self.proposed if proven_args is not None and self.proposed else {}
        clean_only = self.federated or self.diagram_observed
        self.proposed = {
            path: file
            for path, file in proven.items()
            if file.scope is not None
            and all(
                member in proven
                and (member not in needs_proof or proven[member].findings)
                and (not clean_only or not proven[member].findings)
                and matches.get(member) == (proven[member].source_head, proven[member].source_run)
                for member in file.scope.members
            )
        }
        # A completion alone cannot reproduce a finding. Keep the full
        # matching set intact for exact native continuation checks.
        if self.replay_diagram is not None and self.prior is not None:
            self.proposed_skips.clear()
            self.proposed = dict(self.prior.files)
        elif clean_only:
            # Only whole groups with verified reads and replays reach proven.
            # External calls have no replay proof and disqualify their group.
            self.proposed_skips.clear()
            # With no usable snapshot, a requested diagram needs one fresh
            # task only when ordinary selection would otherwise skip them all.
            if (
                self.diagram_observed
                and self.proposed
                and self.proposed.keys() == self.reuse.keys.keys()
            ):
                owner = self.proposed[min(self.proposed)].scope
                assert owner is not None
                for member in owner.members:
                    del self.proposed[member]
        else:
            self.proposed_skips.difference_update(self.proposed, needs_proof)
        exclusions = self.proposed_skips | self.proposed.keys()
        if not exclusions:
            if self.reuse.settings_changed:
                self.reason_code = "reuse_settings"
            elif self._preview_changed or not self.reuse.known:
                self.reason_code = "reuse_no_prior"
            return None
        if (
            self.proposed_skips
            and self.prior is not None
            and self.reuse.counts_only(self.prior.preview_digest)
        ):
            self.reason_code = "reuse_line_counts"
        try:
            args, previous = _option(self.args, "--exclude")
        except ReuseError:
            self.reason_code = "reuse_arguments"
            return None
        try:
            patterns = exclusion_patterns(self.full, exclusions, previous)
        except ExclusionError as exc:
            self.reason_code = exc.code
            self.proposed_skips.clear()
            return None
        return [*args, "--exclude", patterns]

    @property
    def reason(self) -> str:
        if self.reason_code == "reuse_match":
            return ""
        labels = report_labels()
        reason = labels[self.reason_code]
        if self.reason_code == "reuse_diagram" and self.diagram_detail:
            reason += " " + labels[self.diagram_detail]
        return reason

    def workload(self) -> Workload:
        """Partition only confirmed selection identities, without touching saved state."""
        tracker = self.reuse
        if tracker is None or self.full is None:
            raise ReuseRefused("preview")
        selected = {path for path, row in self.full.items() if row.selected}
        carried = set(self.carried or {})
        retained = carried | self.skipped | self.resumed
        if (
            selected != tracker.keys.keys()
            or len(self.full) != len(tracker.counts)
            or len(retained) != len(carried) + len(self.skipped) + len(self.resumed)
            or not retained <= tracker.matching.keys()
            or not retained <= selected
            or (self.fresh is not None and self.fresh != selected - retained)
        ):
            raise ReuseRefused("comparison")
        return Workload(
            len(self.full),
            len(selected),
            len(carried),
            len(self.skipped),
            len(self.resumed),
            self.reason_code,
            exclusion_reasons=_exclusion_reasons(self.full),
        )

    def verify_assignment(self) -> Workload:
        """Recheck mutable authorities immediately before preview or dispatch."""
        try:
            if tuple(map(_rule_layer, self.rule_paths)) != self.rules or (
                self.checkout_scope is not None
                and GitRepositoryReader(self.root, local_only=True).checkout_scope(
                    self.review_range.head
                )
                != self.checkout_scope
            ):
                raise ReuseRefused("inputs")
        except (ValueError, OSError, TimeoutExpired, RecursionError) as exc:
            raise ReuseRefused("inputs") from exc
        return self.workload()

    def begin_review(self) -> None:
        """Invalidate assigned files before the native process can be interrupted."""
        if self.reuse is None:
            return
        work = self.verify_assignment()
        retained = set(self.carried or {}) | self.skipped | self.resumed
        try:
            if work.decision != "no_fresh_work":
                self.reuse.begin(retained, resuming=bool(self.resumed))
        except (OSError, ValueError) as exc:
            raise ReuseRefused("storage") from exc
        self.assignment = work
        print(work.render(report_labels()), file=sys.stderr, flush=True)

    def _file_addition_skips(self, reader: GitRepositoryReader, selected: set[str]) -> set[str]:
        """Check newer file history after selection growth, without carrying group results."""
        assert self.full is not None and self.current is not None and self.prior is not None
        history = self.reuse
        if (
            history is None
            or self.diagram_observed
            or self.federated
            or not history.file_head
            or history.file_head == self.prior.review_range.head
        ):
            return set()
        # A base change can expose files omitted from a narrower range
        # without adding anything to the repository. Keep exact matches only.
        if history.file_head == self.review_range.head:
            return set(history.matching)
        if history.file_inputs != self.digest or not reader.is_ancestor(
            history.file_head, self.review_range.head
        ):
            return set()
        previous = {entry.path: entry for entry in reader.list_objects(history.file_head)}
        added = self.current.keys() - previous.keys()
        changed = _changed_paths(previous, self.current)
        if (
            not changed
            or not changed <= selected
            or any(self.full[p].status != "added" for p in added)
            or any(not _regular(self.current[p]) for p in changed)
            or any(previous[p].mode != self.current[p].mode for p in changed - added)
            or not history.matches_selection(self.full, added)
            or selected - changed != history.matching.keys()
        ):
            return set()
        candidates = {p for p in history.matching if history.keys[p] in history.read_free}
        if not candidates:
            return set()
        # OCR-excluded binary blobs are identical on both sides. As for ordinary
        # file skips, do not treat them as text drivers or grant them coverage.
        binary = {p for p, row in self.full.items() if not row.selected and row.reason == "binary"}
        old = {p: entry for p, entry in previous.items() if p not in binary}
        new = {p: entry for p, entry in self.current.items() if p not in binary}
        links = repository_links(
            reader,
            self.current,
            previous,
            changed,
            selected=selected,
            drivers_only=frozenset(new) if binary else None,
        )
        from ocr_toolkit.gitlab_history_impact import affected_paths

        # As in plain GitLab selection, follow links from actual edits.
        # The identifier closure handles indirect impact separately.
        candidates -= linked_component(links, changed, reader.deadline)
        independent = _independent_paths(
            reader,
            history.file_head,
            self.review_range.head,
            selected,
            changed,
            previous_tree=old,
            current_tree=new,
            mentions=links,
            candidates=candidates,
            portable_impact=lambda: affected_paths(
                reader, new, old, changed, selected, prose=links.prose
            ),
        )
        if not added or not independent:
            return independent
        # A standalone declaration can leave an entire clean file selection
        # intact. Never infer this from a subset, a call or an opaque command.
        if (
            changed == added
            and independent == selected - added
            and all(
                re.fullmatch(r"(?:[^\W\d]\w*[ \t]+)*[^\W\d]\w*\s*:?=\s*\w+\s*;?", text.strip())
                for _, text in _dependency_sources(reader, self.review_range.head, added, new)
            )
        ):
            return independent
        return addition_candidates(
            reader, self.review_range.base, new, independent, links, selected=selected
        )

    def _select_proven(self, preview_stdout: bytes) -> list[str] | None:
        """Qualify immutable selected paths, then propose literal native exclusions."""

        try:
            self.full = _preview(preview_stdout)
            reader = GitRepositoryReader(
                self.root,
                max_file_bytes=MAX_SOURCE_BYTES,
                command_timeout=5,
                deadline=monotonic() + 24,
                local_only=True,
            )
            self.current = {item.path: item for item in reader.list_objects(self.review_range.head)}
            selected = {path for path, item in self.full.items() if item.selected}
            if not selected or any(
                self.full[path].status not in {"added", "modified"}
                or path not in self.current
                or not _regular(self.current[path])
                or not _path_admitted(path, self.matcher)
                for path in selected
            ):
                self.full = None
                self.reason_code = "reuse_paths"
                return None
            if not self.allow_reuse:
                return None
            checkpoint = self.checkpoint
            if (
                checkpoint is not None
                and checkpoint.review_range == self.review_range
                and checkpoint.inputs_digest == self.digest
                and checkpoint.preview_digest == _preview_digest(self.full)
                and checkpoint.files.keys() < selected
                and _verify_origins(reader, checkpoint, self.current)
            ):
                candidates = self._replay_candidates(
                    reader, checkpoint, set(checkpoint.files), set()
                )
                if candidates:
                    return self._exclude(checkpoint, candidates)
            if self.prior is None:
                return None
            prior_range = self.prior.review_range
            retired = self.prior.files.keys() - selected
            added = selected - self.prior.files.keys()
            restored = {p for p in added if self.reuse and _digest(p) in self.reuse.prior_counts}
            added -= restored
            selection_changed = bool(retired or restored or added)
            if (
                prior_range.base != self.review_range.base
                or self.prior.inputs_digest != self.digest
            ):
                self.reason_code = "reuse_inputs"
                return None
            previous = self.current
            changes: set[str] = set()
            if selection_changed:
                self.proposed_skips.clear()
                # The file snapshot can already include an addition missing
                # from the older group baseline. Check it before inferring
                # a transition from a header-only patch.
                if (added or restored) and self.reuse and self.reuse.file_head:
                    self.proposed_skips = self._file_addition_skips(reader, selected)
                    if self.proposed_skips:
                        self.reason_code = "reuse_match"
                        return None
                # Reconstruct the signed assignment without dropping header-only inputs.
                before = {
                    p: row.as_input() if p in retired else row for p, row in self.full.items()
                }
                for p in restored:
                    before[p] = replace(before[p], selected=False, reason="unchanged")
                if (
                    ((added or restored) and prior_range == self.review_range)
                    or not self.reuse
                    or not self.reuse.extends(self.prior.preview_digest, before, added)
                    or any(p not in before or not before[p].selected for p in retired)
                ):
                    self.reason_code = "reuse_preview"
                    return None
            if prior_range != self.review_range:
                previous = {item.path: item for item in reader.list_objects(prior_range.head)}
                changes = _changed_paths(previous, self.current)
                if added != self.current.keys() - previous.keys() or any(
                    self.full[p].status != "added" for p in added
                ):
                    self.reason_code = "reuse_outside_change"
                    return None
                if (
                    self.proposed_skips
                    and not (self.federated or self.diagram_observed)
                    and changes <= selected
                ):
                    # File matches may come from newer runs than the group baseline.
                    # Seed only fresh files. An unchanged driver can connect them
                    # to a different group even when line counts prevent replay.
                    seeds = selected - self.proposed_skips
                    drivers = (
                        self.current.keys()
                        - selected
                        - {path for path, row in self.full.items() if row.reason == "binary"}
                    )
                    if seeds:
                        matches, self.proposed_skips = self.proposed_skips, set()
                        links = repository_links(
                            reader,
                            self.current,
                            previous,
                            changes,
                            drivers_only=frozenset(drivers),
                            selected=selected,
                        )
                        affected = (
                            linked_component(links, seeds | links.unresolved, reader.deadline)
                            - seeds
                        )
                        for path in affected & selected:
                            scope = self.prior.files[path].scope
                            if scope is not None:
                                affected.update(scope.members)
                        self.proposed_skips = matches - affected
            if not any(file.scope is not None for file in self.prior.files.values()) and not (
                self.reuse and self.reuse.diagram_snapshot and self.diagram_observed
            ):
                self.reason_code = "reuse_unverified"
                return None
            if (
                not selection_changed
                and self.prior.preview_digest != _preview_digest(self.full)
                and not (self.reuse and self.reuse.counts_only(self.prior.preview_digest))
            ):
                self._preview_changed = True
                self.reason_code = "reuse_preview"
                return None
            if prior_range == self.review_range:
                baseline_groups = self.prior.baseline_groups
                if self.reuse is None and (
                    baseline_groups is None or "diagram" not in dict(baseline_groups.reasons)
                ):
                    self.reason_code = "reuse_same_head"
                    return None
                if not _verify_origins(reader, self.prior, self.current):
                    self.reason_code = "reuse_identities"
                    return None
                if not added and self.prior.preview_digest == _preview_digest(self.full):
                    self.replay_diagram = self._saved_diagram(self.prior)
                    if self.replay_diagram is not None:
                        return None
                candidates = self._replay_candidates(reader, self.prior, selected, retired)
                if candidates and (self.reuse is not None or candidates < selected):
                    return self._exclude(self.prior, candidates)
                self.reason_code = "reuse_partial"
                return None
            if not reader.is_ancestor(prior_range.head, self.review_range.head):
                self.reason_code = "reuse_ancestry"
                return None
            if (
                not changes
                or not restored <= changes
                or not changes <= selected
                or any(
                    path not in previous
                    or not _regular(previous[path])
                    or previous[path].mode != self.current[path].mode
                    for path in changes - added
                )
            ):
                self.reason_code = "reuse_outside_change"
                return None
            if not _verify_origins(reader, self.prior, previous):
                self.reason_code = "reuse_identities"
                return None

            mentions = (
                repository_links(reader, self.current, previous, changes, selected=selected)
                if self.federated or self.diagram_observed or added
                else None
            )
            impact: set[str] | None = None

            def portable_impact() -> set[str]:
                from ocr_toolkit.gitlab_history_impact import affected_paths

                assert self.current is not None
                nonlocal impact
                if impact is None:
                    impact = affected_paths(
                        reader,
                        self.current,
                        previous,
                        changes,
                        selected,
                        prose=mentions.prose if mentions else None,
                    )
                return impact

            candidates = _independent_paths(
                reader,
                prior_range.head,
                self.review_range.head,
                selected,
                changes,
                current_tree=self.current,
                previous_tree=previous,
                mentions=mentions,
                portable_impact=portable_impact,
            )
            if self.reuse and not self.federated:
                candidates.intersection_update(
                    self.reuse.matching if selection_changed else self.proposed_skips
                )
            if (self.diagram_observed or (mentions and mentions.prose)) and candidates:
                candidates -= portable_impact()
            if mentions is not None and candidates:
                candidates -= linked_component(mentions, changes, reader.deadline)
                if added and candidates:
                    candidates = addition_candidates(
                        reader,
                        self.review_range.base,
                        self.current,
                        candidates,
                        mentions,
                        selected=selected,
                    )
            if not candidates:
                self.reason_code = "reuse_dependent"
                return None
            candidates = self._replay_candidates(reader, self.prior, candidates, changes | retired)
            if added:
                candidates = {
                    path
                    for path in candidates
                    if (scope := self.prior.files[path].scope) is not None
                    and scope.members == (path,)
                    and not scope.head_paths
                    and not scope.replays
                    and not self.prior.files[path].findings
                }
            if not candidates:
                self.reason_code = "reuse_groups_changed"
                return None
            self.restored = restored
            return self._exclude(self.prior, candidates)
        except (ValueError, OSError, SyntaxError, TimeoutExpired, RecursionError):
            self.reason_code = "reuse_dependencies"
            return None

    def _replay_candidates(
        self,
        reader: GitRepositoryReader,
        prior: ReviewCache,
        candidates: set[str],
        changes: set[str],
    ) -> set[str]:
        assert self.current is not None
        verifier = ReplayVerifier(
            reader,
            self.review_range,
            self.store,
            lambda value: _replay_text_admitted(value, self.matcher),
            trees={self.review_range.head: tuple(self.current.values())},
        )
        return _scoped_candidates(prior, candidates, changes, verifier)

    def _exclude(self, prior: ReviewCache, candidates: set[str]) -> list[str] | None:
        args, excluded = _option(self.args, "--exclude")
        patterns = ",".join(([excluded] if excluded else []) + sorted(candidates))
        if len(patterns.encode()) > EXCLUSION_ARGUMENT_BYTES:
            self.reason_code = "reuse_exclusion_limit"
            return None
        self.proposed = {path: prior.files[path] for path in sorted(candidates)}
        return [*args, "--exclude", patterns]

    def confirm(self, preview_stdout: bytes) -> bool:
        """Require identical preview rows except the intended user exclusions."""

        assert self.full is not None and self.proposed is not None
        try:
            expected = {
                path: replace(item, selected=False, reason="user_exclude")
                if path in self.proposed or path in self.proposed_skips
                else item
                for path, item in self.full.items()
            }
            if (
                tuple(_preview(preview_stdout, extended_paths=self.reuse is not None).items())
                == tuple(expected.items())
                and tuple(map(_rule_layer, self.rule_paths)) == self.rules
            ):
                self.skipped = set(self.proposed_skips)
                self.carried = self.proposed
                self.fresh = {path for path, item in expected.items() if item.selected}
                if self.replay_diagram is not None and not self.fresh and self.reuse is not None:
                    self.reuse.matching.update(
                        {p: (f.source_head, f.source_run) for p, f in self.carried.items()}
                    )
                if not self.skipped:
                    self.reason_code = "reuse_match"
                return True
        except (ValueError, OSError, RecursionError):
            pass
        self.reason_code = "reuse_selection"
        return False

    def observe_rule_inputs(self) -> None:
        """Check current rule inputs after subprocess exit and before private cleanup."""

        try:
            self.rule_inputs_stable = tuple(map(_rule_layer, self.rule_paths)) == self.rules
        except (ValueError, OSError, RecursionError):
            self.rule_inputs_stable = False

    def observe_native_dependencies(
        self, session_home: Path, *, native_root: Path | None = None
    ) -> None:
        if (
            self.full is not None
            and (
                self.carried is None
                or (
                    self.reuse is not None
                    and (self.skipped or self.federated or self.diagram_observed)
                )
            )
            and self.file_review_inputs_equivalent
            and self.strict_selection
        ):
            self.observed_dependencies, self.native_trace_observation = NativeDependencies.inspect(
                session_home,
                native_root or self.root,
                self.review_range,
                diagram=self.diagram_observed,
            )

    def verify_native(
        self,
        payload: dict[str, object],
        *,
        evidence_actions: object = None,
    ) -> bool:
        """Bind fresh native work to the actual preview without writing native state."""

        if self.full is None:
            return False
        try:
            if not self.rule_inputs_stable:
                raise ReuseError("rule inputs changed during native review")
            manifest = payload.get("manifest")
            if (
                not isinstance(manifest, dict)
                or admit_native_range(payload, self.review_range) is None
            ):
                raise ReuseError("reuse preview lacks a matching native manifest")
            outcome = parse_result_outcome(payload)
            coverage, execution = manifest.get("coverage"), manifest.get("execution")
            run = manifest.get("run_id")
            if (
                not isinstance(coverage, dict)
                or not isinstance(execution, dict)
                or execution.get("ocr_version") != "v" + self.native_version
                or not isinstance(run, str)
                or not RUN_ID.fullmatch(run)
                or bool(manifest.get("parent_run_id")) != bool(self.resumed)
                or not isinstance(rules := execution.get("rule_config_sha256"), str)
                or not SHA_256.fullmatch(rules)
            ):
                raise ReuseError("review with reuse lacks fresh qualified native work")
            selected = _manifest_paths(coverage, "selected", self.reuse)
            completed = _manifest_paths(coverage, "completed", self.reuse)
            resumed = _manifest_paths(coverage, "reused", self.reuse)
            expected = (
                self.fresh
                if self.fresh is not None
                else {path for path, item in self.full.items() if item.selected}
            )
            context = {path for path, row in self.full.items() if row.reason == "unchanged"}
            if self.carried is not None or context:
                excluded = {item.path: item.reason for item in outcome.excluded_items}
                expected_excluded = {
                    path: row.reason
                    for path, row in self.full.items()
                    if not row.selected
                    and not (
                        self.allows_gitignore_omission
                        and row.reason == "gitignore"
                        and path not in excluded
                    )
                }
                expected_excluded.update(
                    dict.fromkeys(set(self.carried or {}) | self.skipped, "user_exclude")
                )
                if self.reuse is not None:
                    for record in coverage.get("excluded", []):
                        path = record["path"]
                        identity = self.reuse.manifest_items.get(path)
                        if (
                            not identity
                            or record["item_id"] != identity[0]
                            or (
                                "old_path" in record
                                and record["old_path"] != self.reuse.old_paths.get(path)
                            )
                        ):
                            raise ReuseError("native exclusion identity disagrees with Git")
                if excluded != expected_excluded:
                    raise ReuseError("native exclusions disagree with confirmed selection")
            comments = payload.get("comments")
            if (
                selected.keys() != expected
                or any(selected.get(path) != item for path, item in completed.items())
                or resumed.keys() != self.resumed
                or any(selected.get(path) != item for path, item in resumed.items())
                or not isinstance(comments, list)
                or any(
                    not isinstance(comment, dict)
                    or not isinstance(comment.get("path"), str)
                    or (comment["path"] not in completed and comment["path"] not in resumed)
                    for comment in comments
                )
            ):
                raise ReuseError("reuse native result disagrees with qualified selection")
            if self.reuse is not None:
                native_input = manifest.get("input")
                inputs = dict(selected.values())
                inputs.update(self.reuse.manifest_items[path] for path in context)
                if (
                    any(
                        self.reuse.manifest_items.get(path) != item
                        for path, item in selected.items()
                    )
                    or not isinstance(native_input, dict)
                    or native_input.get("source_artifact_sha256")
                    != selected_artifact_digest(inputs)
                ):
                    raise ReuseError("native file identities differ from the immutable selection")
                self.reuse.completed = set(completed)
                # Record presence before filtering. Only admitted completions
                # can reach disk, and resumed origins retain their prior flag.
                self.reuse.requires_proof.difference_update(
                    self.reuse.keys[path] for path in completed
                )
                self.reuse.requires_proof.update(self.reuse.keys[item["path"]] for item in comments)
            self.native_run, self.native_rules = run, rules
            # Resumed work has already passed the native continuation identity check.
            # Its carried findings and coverage stay in the native result.
            if resumed:
                return True
            self.complete = outcome.status == "complete" and completed == selected
            interrupted = (
                self.carried is None
                and outcome.operational_partial
                and not outcome.budget_exceeded
                and not outcome.waived_count
                and any(item.classification == "provider" for item in outcome.failed_items)
                and (provider := provider_failure_projection(payload)) is not None
                and provider.failed_requests > 0
            )
            completed_paths = None if self.complete else set(completed)
            if (self.complete or interrupted) and self.observed_dependencies is not None:
                failed = _manifest_paths(coverage, "failed", self.reuse) if interrupted else {}
                if any(
                    selected.get(path) != item for path, item in failed.items()
                ) or not self.observed_dependencies.verifies_terminal_items(completed, failed):
                    self.fresh_groups = unqualified_groups(
                        payload,
                        expected,
                        "native_trace_corrupt",
                        completed=completed_paths,
                    ).groups
                    return self.complete
            if self.complete or interrupted:
                diagram_owner = min(expected, default=None) if self.diagram_observed else None
                if self.observed_dependencies is None:
                    observation = self.native_trace_observation
                    reason = (
                        f"native_trace_{observation.status}"
                        if observation
                        else "native_trace_unavailable"
                    )
                    if self.carried is not None:
                        reason = "narrowed_context"
                        observation = None
                    elif not self.file_review_inputs_equivalent:
                        reason = "diagram"
                        observation = None
                    assessment = unqualified_groups(
                        payload,
                        expected,
                        reason,
                        trace_observation=observation,
                        completed=completed_paths,
                    )
                else:
                    assessment = self.observed_dependencies.scopes(
                        self.root,
                        payload,
                        expected,
                        evidence_actions,
                        path_admitted=lambda path: _path_admitted(path, self.matcher),
                        argument_admitted=lambda value: _replay_text_admitted(value, self.matcher),
                        diagram_owner=diagram_owner,
                        file_summary=self.file_summary,
                        store=self.store,
                        completed=completed_paths,
                    )
                self.fresh_scopes, self.fresh_groups = assessment.scopes, assessment.groups
                # A completed narrowed run can reproduce this exact report even
                # when its fresh groups cannot seed a different revision.
                self.diagram_trace_verified = (
                    self.diagram_observed
                    and self.observed_dependencies is not None
                    and (
                        not self.fresh_groups.reasons
                        or self.fresh_groups.reasons == (("diagram", 1),)
                    )
                    and self.fresh_groups.total - self.fresh_groups.qualified
                    == dict(self.fresh_groups.reasons).get("diagram", 0)
                )
                findings = {comment["path"] for comment in comments}
                self.read_free = {
                    path
                    for path, scope in self.fresh_scopes.items()
                    if not scope.head_paths
                    and not scope.replays
                    and findings.isdisjoint(scope.members)
                }
                if self.carried is not None:
                    self._restrict_renewal(findings)
            return self.complete
        except (ValueError, RecursionError) as exc:
            if self.carried is not None or self.resumed:
                raise ReuseError("OCR did not prove the narrowed review with reuse") from exc
            return False

    def qualify_filtered_files(self, payload: dict[str, object], indices: set[int]) -> None:
        """File-only credit for independent, trace-verified groups after finding loss."""
        self.filtered_files.clear()
        self.filtered_history_constraint = "proof_unavailable"
        comments = payload.get("comments")
        if (
            self.reuse is None
            or not self.rule_inputs_stable
            or not indices
            or not self.strict_selection
            or self.carried is not None
            or self.resumed
            or not isinstance(comments, list)
            or len(comments) > MAX_FINDINGS
            or not self.fresh_scopes
            or self.observed_dependencies is None
        ):
            return
        completed = self.reuse.completed
        scopes = self.fresh_scopes
        if (
            not completed.issuperset(scopes)
            or any(
                not isinstance(item, dict)
                or not isinstance(path := item.get("path"), str)
                or path not in scopes
                for item in comments
            )
            or not indices <= set(range(len(comments)))
        ):
            return
        blocked = {comments[index]["path"] for index in indices}
        # Trace groups form a partition. Drop entire groups, including readers
        # of blocked groups. General tool replays lack a closed file footprint.
        groups = {scope.members: scope for scope in scopes.values()}
        for members, scope in groups.items():
            if not members or any(scopes.get(member) != scope for member in members):
                return
            if scope.replays:
                blocked.update(members)
        if set(scopes) != {member for members in groups for member in members}:
            return
        blocked.update(completed - scopes.keys())
        while True:
            size = len(blocked)
            dependencies = {dependency_path(path) for path in blocked}
            for members, scope in groups.items():
                if not blocked.isdisjoint(members) or not dependencies.isdisjoint(scope.head_paths):
                    blocked.update(members)
            if len(blocked) == size:
                break
        self.filtered_files = completed - blocked
        self.filtered_history_constraint = "" if self.filtered_files else "no_independent_groups"

    def _restrict_renewal(self, findings: set[str]) -> None:
        """Keep clean singleton lineage, binding a reviewed edit to its new origin."""
        previous = self.prior.files if self.prior is not None else {}
        matching = self.reuse.matching if self.reuse is not None else {}
        rejected = set()
        for path, scope in self.fresh_scopes.items():
            prior = previous.get(path)
            if (
                path in self.restored
                and self.reuse is not None
                and path in self.reuse.completed
                and scope.members == (path,)
                and path in self.read_free
            ):
                continue
            entry = self.current.get(path) if self.current else None
            reviewed_edit = (
                prior is not None
                and entry is not None
                and entry.mode == prior.mode
                and entry.object_sha != prior.blob
                and self.reuse is not None
                and path in self.reuse.completed
                and path not in matching
            )
            if (
                scope.members != (path,)
                or scope.head_paths
                or scope.replays
                or path in findings
                or prior is None
                or prior.findings
                or prior.scope != scope
                or (
                    not reviewed_edit
                    and matching.get(path) != (prior.source_head, prior.source_run)
                )
            ):
                rejected.add(scope.members)
        self._withhold_groups(rejected, "narrowed_context")

    def _restrict_federated_scopes(self, comments: tuple[dict[str, Any], ...]) -> None:
        """Only clean groups with fully verified native observations can carry."""
        findings = {comment.get("path") for comment in comments}
        rejected = {scope.members for path, scope in self.fresh_scopes.items() if path in findings}
        self._withhold_groups(rejected, "federation_scope")

    def _withhold_groups(self, rejected: set[tuple[str, ...]], reason: str) -> None:
        """Remove every member's scope, counting each group just once."""
        if not rejected:
            return
        self.fresh_scopes = {
            path: scope
            for path, scope in self.fresh_scopes.items()
            if scope.members not in rejected
        }
        if self.fresh_groups is not None:
            reasons = Counter(dict(self.fresh_groups.reasons))
            reasons[reason] += len(rejected)
            self.fresh_groups = replace(
                self.fresh_groups,
                qualified=self.fresh_groups.qualified - len(rejected),
                reasons=tuple(sorted(reasons.items())),
            )

    def admit(
        self,
        projected: dict[str, object],
        report: ReviewReport,
        *,
        forbidden: tuple[str | ForbiddenValue, ...],
        source_session: SourceReadSession | None = None,
        federation: object = None,
    ) -> tuple[dict[str, object], ReviewReport]:
        """Read current immutable anchors and reapply DLP to every carry finding."""

        carried = self.carried or {}
        matcher = ForbiddenMatcher.compile(forbidden)
        if any(not _path_admitted(path, matcher) for path in self.skipped | self.resumed):
            raise ReuseError("a local reuse path failed current DLP admission")
        files, dropped = _revalidate(self.root, self.review_range.head, carried, matcher)
        unconfirmed: set[str] = set()
        for file in files:
            prior = carried[file.path]
            if len(file.findings) < len(prior.findings):
                unconfirmed.update(prior.scope.members if prior.scope is not None else (file.path,))
        confirmed = tuple(file for file in files if file.path not in unconfirmed)
        if self.reuse is not None:
            for path in unconfirmed:
                self.reuse.retained.pop(path, None)
            if unconfirmed:
                self.reuse.persist({})
        reuse_report = ReuseReport(
            confirmed,
            dropped,
            self.reason,
            unconfirmed_files=tuple(file for file in files if file.path in unconfirmed),
            reused_groups=_verified_group_members(
                {file.path: carried[file.path] for file in confirmed}
            ),
        )
        combined = (*report.comments, *(comment for item in files for comment in item.findings))
        publication = report.publication
        admitted = admission_dlp_state(publication)
        # A local publication override applies to this report only. Keep the
        # shared history safe for the next invocation with normal settings.
        unchecked = admitted == "disabled" and self.reuse is not None
        reusable = admitted == "passed" or unchecked
        comments = report.comments
        withheld: set[str] = set()
        if unchecked:
            withheld = {
                item["path"]
                for item in comments
                if source_session is None
                or _admit_finding(item, item["path"], matcher, source_session) != item
            }
            if withheld:
                self._withhold_groups(
                    {self.fresh_scopes[p].members for p in withheld if p in self.fresh_scopes},
                    "finding_admission",
                )
                comments = tuple(c for c in comments if c["path"] not in withheld)
        original = publication.get("original") if publication is not None else None
        filtered_partial = (
            admitted == "publication-filtered"
            and isinstance(original, dict)
            and original.get("operational_partial") is True
        )
        history_safe = not self.federated or (
            self.complete
            and report.outcome.status == "complete"
            and not report.warnings
            and reusable
            and completed_calls(federation)
        )
        no_work = (
            self.assignment is not None
            and self.assignment.decision == "no_fresh_work"
            and report.outcome.kind == "skipped"
            and reusable
            and (not self.federated or completed_calls(federation))
        )
        if no_work and self.replay_diagram is not None:
            report = replace(report, diagram=self._admit_diagram(self.replay_diagram, matcher))
            # The baseline lists only independently reusable groups. Counting
            # them here would understate the exact replay of all files.
            reuse_report = replace(reuse_report, reused_groups=None)
        # Exact replay needs no independence proof between groups. Check for
        # other vetoes before citations remove ordinary cross-head eligibility.
        exact = (
            self.complete
            and self.diagram_trace_verified
            and reusable
            and not withheld
            and not report.warnings
            and not dropped
            and (
                not self.federated
                or (
                    history_safe
                    and isinstance(federation, dict)
                    and not any(federation["ocr_attempts"].values())
                )
            )
            and not self.resumed
        )
        cited = report.diagram.referenced_paths if report.diagram is not None else set()
        if cited:
            self._withhold_groups(
                {self.fresh_scopes[path].members for path in cited if path in self.fresh_scopes},
                "diagram",
            )
        if self.federated:
            self._restrict_federated_scopes(report.comments)
        assessment = self.fresh_groups if not filtered_partial and history_safe else None
        self.history_files = None
        if (
            not no_work
            and history_safe
            and self.reuse is not None
            and self.rule_inputs_stable
            and self.native_run
        ):
            if reusable or admitted == "private-sanitized":
                self.history_files = frozenset(self.reuse.completed - withheld)
            elif admitted == "publication-filtered" and self.filtered_files:
                self.history_files = frozenset(self.reuse.completed & self.filtered_files) or None
            # A bare file match must not bypass a whole-group veto. Only
            # verified scopes establish membership outside the cited groups.
            if self.history_files is not None and (self.federated or cited):
                self.history_files &= self.fresh_scopes.keys()
        if (
            history_safe
            and self.strict_selection
            and not self.skipped
            and self.current is not None
            and self.full is not None
            and (reusable or admitted == "private-sanitized")
        ):
            if self.complete and report.outcome.status == "complete":
                self._stage(
                    comments if exact or not self.federated else (),
                    files,
                    unconfirmed=unconfirmed,
                )
            elif report.outcome.operational_partial and self.fresh_scopes:
                self._stage(comments, (), partial=True)
                if (
                    self.pending_checkpoint is None
                    and assessment is not None
                    and assessment.qualified
                ):
                    reasons = Counter(dict(assessment.reasons))
                    reasons["finding_admission"] += assessment.qualified
                    assessment = replace(
                        assessment, qualified=0, reasons=tuple(sorted(reasons.items()))
                    )
            if self.pending is not None:
                if (
                    exact
                    and report.diagram
                    and report.diagram.state == "generated"
                    and report.diagram.submission is not None
                    and (
                        not unchecked
                        or self._admit_diagram(report.diagram.submission, matcher).state
                        == "generated"
                    )
                ):
                    self.diagram_snapshot = {
                        "baseline": _baseline_digest(self.pending),
                        "submission": submission_payload(report.diagram.submission),
                    }
                qualified = sum(item.scope is not None for item in self.pending.files.values())
                reuse_report = replace(
                    reuse_report,
                    baseline_qualified_files=qualified,
                    baseline_groups=self.pending.baseline_groups,
                    baseline_members=_verified_group_members(self.pending.files)
                    if not confirmed
                    else (),
                )
        if report.outcome.operational_partial or filtered_partial:
            reuse_report = replace(
                reuse_report,
                checkpoint=CheckpointReport(
                    _verified_group_members(self.pending_checkpoint.files)
                    if self.pending_checkpoint is not None
                    else (),
                    report.outcome.completed_count,
                    report.outcome.failed_count + report.outcome.waived_count,
                    assessment,
                    narrowed=self.carried is not None,
                    filtered=filtered_partial,
                ),
            )
        if self.reuse is not None:
            skipped_files = tuple(
                (path, *self.reuse.matching[path]) for path in sorted(self.skipped)
            )
            # Eligibility precedes delivery. Only save() can confirm a write.
            eligible = len(self.history_files) if self.history_files is not None else 0
            if not self.rule_inputs_stable:
                history = "unstable"
            elif admitted == "publication-filtered" and publication is not None:
                history = (
                    "independent"
                    if eligible
                    else ("findings" if publication["omitted"]["comments"] else "publication")
                )
            elif no_work:
                # The verified origins remain in place. No new completion
                # or gateway observation is promoted to a new baseline.
                history = "empty"
            elif self.history_files is None:
                history = "unverified"
            elif eligible:
                history = "eligible"
            else:
                history = "empty"
            verified = report.outcome.manifest_present and bool(self.native_run)
            reuse_report = replace(
                reuse_report,
                assignment=self.assignment,
                history_reason=history,
                history_eligible=eligible,
                history_constraint=(
                    self.filtered_history_constraint if history == "findings" else ""
                ),
                skipped_files=skipped_files,
                resumed_files=tuple(
                    (path, *self.reuse.matching[path]) for path in sorted(self.resumed)
                ),
                reviewed_now=report.outcome.completed_count if verified else None,
                unfinished=report.outcome.failed_count + report.outcome.waived_count
                if verified
                else None,
                skip_reason=report_labels()["reuse_match"] if self.skipped else "",
                carry_reason=self.reason if self.skipped else "",
                full_reason="" if self.skipped or self.resumed else reuse_report.full_reason,
            )
        result = bounded_reuse_result(projected, reuse_report)
        return result, replace(report, comments=combined, reuse=reuse_report)

    def _stage(
        self,
        comments: tuple[dict[str, Any], ...],
        files: tuple[ReusedFile, ...],
        *,
        unconfirmed: frozenset[str] | set[str] = frozenset(),
        partial: bool = False,
    ) -> None:
        assert self.full is not None and self.current is not None
        if partial:
            comments = tuple(
                comment
                for comment in comments
                if isinstance(path := comment.get("path"), str) and path in self.fresh_scopes
            )
        if len(comments) > MAX_FINDINGS:
            return
        by_path: dict[str, list[dict[str, Any]]] = {}
        for comment in comments:
            path = comment.get("path")
            if not isinstance(path, str) or (closed := closed_finding(comment, path)) is None:
                return
            by_path.setdefault(path, []).append(closed)
        reuse = {file.path: file for file in files}
        previous = self.carried or {}
        snapshot = {}
        for path, item in self.full.items():
            if not item.selected or (partial and path not in self.fresh_scopes):
                continue
            entry = self.current[path]
            from_prior = reuse.get(path)
            snapshot[path] = CachedFile(
                entry.mode,
                entry.object_sha,
                from_prior.source_head if from_prior is not None else self.review_range.head,
                from_prior.source_run if from_prior is not None else self.native_run,
                from_prior.findings if from_prior is not None else tuple(by_path.get(path, ())),
                (None if path in unconfirmed else previous[path].scope)
                if path in previous
                else self.fresh_scopes.get(path),
            )
        diagnostics = None
        if not partial and self.fresh_groups is not None:
            carried_groups = _verified_group_members(previous)
            dropped = sum(not unconfirmed.isdisjoint(group) for group in carried_groups)
            reasons = Counter(dict(self.fresh_groups.reasons))
            if dropped:
                reasons["finding_admission"] += dropped
            diagnostics = BaselineGroups(
                self.fresh_groups.total + len(carried_groups),
                self.fresh_groups.qualified + len(carried_groups) - dropped,
                tuple(sorted(reasons.items())),
                self.fresh_groups.trace_observation,
            )
        pending = ReviewCache(
            self.review_range,
            self.digest,
            self.native_rules,
            snapshot,
            _preview_digest(self.full),
            diagnostics,
        )
        if partial:
            self.pending_checkpoint = pending
        else:
            self.pending = pending

    def save(self, *, checkpoint_digest: str = "") -> str:
        """Persist coverage only after successful delivery of the local report."""

        if self.pending is None and self.pending_checkpoint is None and self.reuse is None:
            return "not_saved"
        checkpoint_path = checkpoint_path_for(self.cache_path)
        history_written = False
        try:
            if (
                self.checkout_scope is not None
                and GitRepositoryReader(self.root, local_only=True).checkout_scope(
                    self.review_range.head
                )
                != self.checkout_scope
            ):
                raise ReuseError("reuse checkout moved before state capture")
            if self.reuse is not None and self.history_files is not None:
                self.reuse.persist(
                    {
                        path: (self.review_range.head, self.native_run)
                        for path in self.history_files
                    },
                    checkpoint_digest=checkpoint_digest,
                    diagram_snapshot=self.diagram_snapshot,
                    snapshot=(self.review_range.head, self.digest, self.read_free)
                    if self.complete
                    and not self.federated
                    and not self.diagram_observed
                    and not checkpoint_digest
                    and not self.resumed
                    else None,
                )
                history_written = True
                print(
                    report_labels()["history_written"].format(path=ascii(str(self.reuse.path))),
                    file=sys.stderr,
                )
            if self.pending is None and self.pending_checkpoint is None:
                return "files_saved" if history_written else "not_saved"
            if self.pending is None:
                assert self.pending_checkpoint is not None
                if read_cache(self.cache_path) != self.prior:
                    raise ReuseError("reuse baseline changed before checkpoint capture")
                write_checkpoint(
                    checkpoint_path, self.pending_checkpoint, self.signing_key, self.prior
                )
            else:
                write_cache(self.cache_path, self.pending, retire_checkpoint=True)
        except (ValueError, OSError, TimeoutExpired, RecursionError):
            outcome = "baseline_failed" if history_written else "write_failed"
            print(
                report_labels()["history_" + outcome],
                file=sys.stderr,
            )
            return outcome
        else:
            if self.pending is None:
                assert self.pending_checkpoint is not None
                print(
                    "OCR reuse checkpoint saved. "
                    f"Groups saved: {len(_verified_group_members(self.pending_checkpoint.files))}. "
                    f"Files saved: {len(self.pending_checkpoint.files)}.",
                    file=sys.stderr,
                )
                print(f"Private reuse checkpoint path {str(checkpoint_path)!a}", file=sys.stderr)
                return "files_checkpoint_saved" if history_written else "checkpoint_saved"
            qualified = sum(item.scope is not None for item in self.pending.files.values())
            print(
                f"OCR reuse baseline saved. Verified group dependencies for {qualified} of "
                f"{len(self.pending.files)} files. "
                + (
                    "Other files have no finding-carry proof."
                    if self.reuse
                    else "Others will be reviewed again."
                ),
                file=sys.stderr,
            )
            if self.pending.baseline_groups is not None:
                for line in self.pending.baseline_groups.lines():
                    print(line, file=sys.stderr)
            print(f"Private baseline path {str(self.cache_path)!a}", file=sys.stderr)
            return "saved" if history_written else "baseline_saved"


def _revalidate(
    root: Path,
    head: str,
    files: dict[str, CachedFile],
    matcher: ForbiddenMatcher,
) -> tuple[tuple[ReusedFile, ...], int]:
    if not files:
        return (), 0
    requests = {
        path: tuple(
            sorted({span for item in file.findings if (span := code_source_request(item, path))})
        )
        for path, file in files.items()
        if file.findings
    }
    session = SourceReadSession(root, head, requests, local_only=True)
    retained = []
    dropped = 0
    for path, file in files.items():
        if not _path_admitted(path, matcher):
            raise ReuseError("a carried path failed current DLP admission")
        findings = []
        if file.findings:
            metadata = session.read(path).metadata
            if metadata is not None and metadata.object_sha == file.blob:
                for item in file.findings:
                    if (span := bounded_source_range(item)) is None or span[
                        1
                    ] > metadata.line_count:
                        continue
                    finding = _admit_finding(item, path, matcher, session)
                    if finding is not None:
                        findings.append(finding)
        dropped += len(file.findings) - len(findings)
        retained.append(ReusedFile(path, file.source_head, file.source_run, tuple(findings)))
    return tuple(retained), dropped


def _admit_finding(
    item: dict[str, Any], path: str, matcher: ForbiddenMatcher, session: SourceReadSession
) -> dict[str, Any] | None:
    proof = prove_opaque_code(item, path, read_head_excerpt=session.read_excerpt)
    if item.get("existing_code") and not proof.existing_verified:
        return None
    if item.get("old_path") not in (None, "", path):
        return None
    finding = dict(item)
    for name, value in item.items():
        if not isinstance(value, str):
            continue
        code = name in {"existing_code", "suggestion_code"}
        existing = name == "existing_code"
        checked = check_text(
            value,
            budgets=_FINDING_BUDGETS,
            publication=True,
            forbidden_matcher=matcher,
            allow_horizontal_tabs=code,
            allow_opaque_code=code
            and (proof.existing_verified if existing else proof.suggestion_verified),
            code_context=(proof.existing_context if existing else proof.suggestion_context)
            if code
            else None,
            sink=TextSink.LITERAL_CODE if code else TextSink.PROSE,
            enabled=True,
        )
        if not checked.admitted:
            return None
        if name == "content":
            finding[name] = checked.text
    return finding


def _runtime_forbidden(config: dict[str, Any]) -> tuple[ForbiddenValue, ...]:
    """Keep the current API credential and operator header values out of the replay cache."""

    llm = config.get("llm")
    if not isinstance(llm, dict):
        return ()
    headers = llm.get("extra_headers")
    credentials = [llm.get("auth_token")]
    if isinstance(headers, dict):
        credentials.extend(headers.values())
        for value in headers.values():
            if isinstance(value, str):
                scheme, _, secret = value.partition(" ")
                if scheme.casefold() in {"basic", "bearer", "token"} and secret.strip():
                    credentials.append(secret.strip())
    return tuple(
        ForbiddenValue(value, "operator_secret")
        for value in credentials
        if isinstance(value, str) and value
    )


def prepare(
    artifacts: EvidenceArtifacts,
    review_range: ReviewRange,
    *,
    operator_home: Path,
    args: list[str],
    native_version: str | None,
    bootstrap: str,
    external_tools: bool,
    federation: MCPComposition | None = None,
    diagram: bool,
    dlp_enabled: bool,
    store: EvidenceStore | None = None,
    forbidden: tuple[str | ForbiddenValue, ...] = (),
    auth_scope: object = None,
    allow_reuse: bool = True,
    track_files: bool = False,
    read_only: bool = False,
    logical_args: list[str] | None = None,
    native_asset: tuple[int, str] | None = None,
    diagram_run_id: str | None = None,
    file_only_bootstrap: str | None = None,
    file_summary: dict[str, object] | None = None,
) -> ReuseSession | None:
    """Capture the locally reproducible review inputs before native preview."""

    if (
        external_tools != (federation is not None)
        or (external_tools and (not track_files or read_only))
        or (not dlp_enabled and not track_files)
        or (
            not (track_files and native_asset is not None)
            and not supports_reuse_selection(native_version)
        )
    ):
        if track_files:
            raise ReuseRefused("federation" if external_tools else "executable")
        print(
            "OCR review with reuse unavailable for these inputs; running a full review",
            file=sys.stderr,
        )
        return None
    reason = "active checkout identity"
    refusal: Reason = "checkout"
    try:
        root = artifacts.root
        checkout_scope = GitRepositoryReader(root, local_only=True).checkout_scope(
            review_range.head
        )
        child_environment = isolated_git_environment()
        reason = "inherited Git settings"
        refusal = "git"
        for editor_setting in _EDITOR_SELECTION_SETTINGS:
            child_environment.pop(editor_setting, None)
        # Editor-selection variables only choose an interactive editor, which
        # the read-only Git commands used here never invoke, so they must not
        # disqualify review with reuse.
        unsupported_settings = sorted(
            name
            for name, value in child_environment.items()
            if name.startswith("GIT_")
            and name not in _ISOLATED_GIT_SETTINGS
            and _SAFE_GIT_RESTRICTIONS.get(name) != value
        )
        if unsupported_settings:
            known = [name for name in unsupported_settings if name in _NAMEABLE_GIT_SETTINGS]
            detail = ", ".join(known)
            if len(known) != len(unsupported_settings):
                detail = f"{detail}, others" if detail else "unrecognized"
            reason = f"inherited Git settings ({detail})"
            raise ReuseError("reuse Git environment is unsupported")
        reason = "private baseline directory or identity key"
        refusal = "storage"
        cache_path = cache_path_for(operator_home, root)
        signing_key = identity_key(cache_path, read_only=read_only)
        reason = "native configuration and rules"
        refusal = "settings"
        raw_config = read_ocr_config()
        if federation is not None:
            if raw_config.get("mcp_servers") != federation.payload or set(federation.payload) != {
                BUILTIN_EVIDENCE_SERVER,
                FEDERATION_SERVER,
            }:
                raise ReuseRefused("federation")
            raw_config["mcp_servers"] = {
                BUILTIN_EVIDENCE_SERVER: federation.payload[BUILTIN_EVIDENCE_SERVER]
            }
        equivalent = True
        matching_bootstrap = True
        if diagram_run_id is not None:
            file_runtime = _file_review_runtime(raw_config, diagram_run_id)
            matching_bootstrap = (
                file_only_bootstrap is not None
                and equivalent_file_review_bootstrap(bootstrap, file_only_bootstrap)
            )
            equivalent = (
                file_runtime is not None and matching_bootstrap and file_summary is not None
            )
            if equivalent:
                assert file_runtime is not None and file_only_bootstrap is not None
                raw_config = file_runtime
                bootstrap = file_only_bootstrap
        home = Path.home()
        native_directory = home.resolve(strict=True) / ocr_config_path().parent.relative_to(home)
        rule_paths = [
            root / ".opencodereview" / "rule.json",
            native_directory / "rule.json",
        ]
        _, custom_rule = _option(args, "--rule")
        if custom_rule is not None:
            if custom_rule != str(artifacts.policy_rules):
                if track_files:
                    raise ReuseRefused("external_rule")
                raise ReuseError("reuse requires immutable custom rules")
            rule_paths.append(artifacts.policy_rules)
        rules = tuple(map(_rule_layer, rule_paths))
        normalized_args, _ = _option(
            logical_args if read_only and logical_args is not None else args, "--to"
        )
        normalized_args, _ = _option(normalized_args, "--background-file")
        normalized_bootstrap = bootstrap.replace(
            f"- head: `{review_range.head}`\n", "- head: <review head>\n", 1
        )
        if normalized_bootstrap == bootstrap:
            raise ReuseError("reuse background lacks its immutable head marker")
        shared_summary = dict(file_summary) if file_summary is not None else None
        if shared_summary is not None and shared_summary.get("head") == review_range.head:
            shared_summary["head"] = "<review head>"

        normalized_bootstrap, shared_summary = addition_inputs.comparison(
            store, normalized_bootstrap, shared_summary
        )
        file_args, _ = _option(normalized_args, "--from")
        # Absolute paths to toolkit-staged Rules are specific to one invocation.
        file_args, _ = _option(file_args, "--rule")
        settings = {
            **(
                {"federation_v1": private_settings(profile="local", composition=federation)}
                if federation is not None
                else {}
            ),
            "rules": rules,
            "toolkit": __version__,
            "runtime": history_runtime(raw_config),
            "auth_scope": auth_scope,
            "checkout_scope": checkout_scope,
            "routing": {
                name: value
                for name, value in child_environment.items()
                if name.lower() in _HTTP_ROUTING_SETTINGS
            },
        }
        digest = hmac.digest(
            signing_key,
            canonical_json(
                {
                    **settings,
                    "args": normalized_args,
                    "bootstrap": normalized_bootstrap,
                    "shared_evidence": _shared_evidence(store),
                    "evidence_summary": shared_summary,
                }
            ),
            "sha256",
        ).hex()
        tracker = None
        if track_files:
            scope = hmac.digest(
                signing_key, canonical_json({**settings, "args": file_args}), "sha256"
            ).hex()
            tracker = FileReuseHistory.load(cache_path, signing_key, scope)
        checkpoint = None
        try:
            prior = read_cache(cache_path)
        except (ValueError, OSError, RecursionError):
            prior = None
        else:
            try:
                checkpoint = read_checkpoint(checkpoint_path_for(cache_path), signing_key, prior)
            except (ValueError, OSError, RecursionError):
                pass
        session = ReuseSession(
            root,
            cache_path,
            review_range,
            args,
            digest,
            tuple(rule_paths),
            rules,
            ForbiddenMatcher.compile((*forbidden, *_runtime_forbidden(raw_config))),
            prior,
            native_version=native_version or "",
            allows_gitignore_omission=native_asset is not None
            and native_asset
            in qualified_local_review_assets(native_version, "gitignore_preview_exclusions"),
            checkout_scope=checkout_scope,
            child_environment=child_environment,
            checkpoint=None if external_tools or diagram else checkpoint,
            federated=external_tools,
            signing_key=signing_key,
            allow_reuse=allow_reuse
            and (not diagram or (track_files and diagram_run_id is not None and equivalent)),
            diagram_observed=diagram_run_id is not None,
            file_summary=file_summary,
            file_review_inputs_equivalent=equivalent,
            store=store,
            reuse=tracker,
        )
        if diagram:
            session.reason_code = "reuse_diagram"
            if not matching_bootstrap:
                session.diagram_detail = "reuse_background"
            elif not equivalent:
                session.diagram_detail = "reuse_guidance"
        elif not allow_reuse:
            session.reason_code = "reuse_analysis"
        return session
    except CheckoutScopeError as exc:
        if track_files:
            raise ReuseRefused("checkout") from exc
        print(
            f"OCR review with reuse: {exc} Running a full review without saving a baseline. "
            "Repeating this setup will run the full review again.",
            file=sys.stderr,
        )
        return None
    except (ValueError, OSError, OCRConfigError, TimeoutExpired, RecursionError) as exc:
        if track_files:
            raise ReuseRefused(refusal) from exc
        print(
            f"OCR review with reuse could not qualify {reason}. Running a full review.",
            file=sys.stderr,
        )
        return None
