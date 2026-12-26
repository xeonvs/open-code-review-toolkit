"""Opt-in changed-head reuse with native selection and current finding admission."""

from __future__ import annotations

import ast
import hashlib
import hmac
import posixpath
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from subprocess import TimeoutExpired
from time import monotonic
from typing import Any
from urllib.parse import unquote, urlsplit

from ocr_toolkit import __version__
from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.common.git import isolated_git_environment
from ocr_toolkit.config_writer import OCRConfigError, ocr_config_path, read_ocr_config
from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue, check_text
from ocr_toolkit.context.dlp.markup import RepresentationLimit, interpret_markdown
from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.artifacts import EvidenceArtifacts
from ocr_toolkit.evidence.gitlink_projection import selected_artifact_digest
from ocr_toolkit.evidence.model import CoverageRecord, EvidenceRecord
from ocr_toolkit.evidence.opaque_code import code_source_request, prove_opaque_code
from ocr_toolkit.evidence.project import equivalent_file_review_bootstrap
from ocr_toolkit.evidence.repository import (
    CheckoutScopeError,
    GitRepositoryReader,
    RepositoryObject,
    normalize_repo_path,
)
from ocr_toolkit.evidence.source_reader import SourceReadSession
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.evidence.text_contracts import MAX_TOTAL_SOURCE_BYTES, SOURCE_SECONDS
from ocr_toolkit.local_incremental_dependencies import (
    NativeDependencies,
    dependency_path,
    unqualified_groups,
)
from ocr_toolkit.local_incremental_imports import (
    StaticImport,
    import_dependencies,
    imports_dynamic_loader,
)
from ocr_toolkit.local_incremental_replay import ReplayVerifier
from ocr_toolkit.local_incremental_runtime import history_runtime
from ocr_toolkit.local_incremental_state import (
    RUN_ID,
    SHA_256,
    CachedFile,
    DependencyScope,
    IncrementalError,
    ReviewCache,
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
from ocr_toolkit.local_reuse import ExclusionError, LocalReuse, exclusion_patterns
from ocr_toolkit.mcp_config import BUILTIN_EVIDENCE_SERVER
from ocr_toolkit.native_capabilities import (
    qualified_local_review_assets,
    supports_incremental_selection,
)
from ocr_toolkit.ocr_result import encode_ocr_result, max_result_bytes
from ocr_toolkit.posting.suggestions import bounded_source_range
from ocr_toolkit.provider_failure import provider_failure_projection
from ocr_toolkit.reporting.dlp import admission_dlp_state
from ocr_toolkit.reporting.incremental import (
    RESULT_KEY,
    BaselineGroups,
    CheckpointReport,
    IncrementalReport,
    ReusedFile,
)
from ocr_toolkit.reporting.model import ReviewReport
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

_MAX_DEPENDENCY_BYTES = 64_000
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


class PreviewLimit(IncrementalError):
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
        raise IncrementalError("incremental preview has unsupported shape")
    files = parsed["files"]
    if not isinstance(files, list):
        raise IncrementalError("incremental preview file count is unsupported")
    if len(files) > MAX_PREVIEW_ROWS:
        raise PreviewLimit("rows", len(files), MAX_PREVIEW_ROWS)
    result: dict[str, PreviewFile] = {}
    for file in files:
        if not isinstance(file, dict):
            raise IncrementalError("incremental preview file has unsupported shape")
        path, status = file.get("path"), file.get("status")
        if isinstance(path, str) and len(path) > MAX_PREVIEW_PATH_CHARS:
            raise PreviewLimit("path", len(path), MAX_PREVIEW_PATH_CHARS)
        selected, reason = file.get("will_review"), file.get("exclude_reason", "")
        ins, delete = file.get("insertions"), file.get("deletions")
        if (
            not isinstance(path, str)
            or not path
            or normalize_repo_path(path) != path
            or (not extended_paths and not literal_path(path))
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
            or not file.keys()
            <= {"path", "status", "will_review", "exclude_reason", "insertions", "deletions"}
        ):
            raise IncrementalError("incremental preview file is invalid")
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
            raise IncrementalError("incremental preview totals disagree")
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
            raise IncrementalError("incremental inputs have ambiguous native options")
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
        raise IncrementalError("incremental rules have unsupported shape")
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or not entry.keys() <= {"path", "rule", "merge_system_rule"}
            or not isinstance(rule := entry.get("rule"), str)
        ):
            raise IncrementalError("incremental rule entry is unsupported")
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
            raise IncrementalError("incremental reuse requires inline rules")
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


def bounded_incremental_result(
    native: dict[str, object], incremental: IncrementalReport
) -> dict[str, object]:
    """Append local incremental metadata within the native result limit."""

    limit = max_result_bytes()
    full = {**native, RESULT_KEY: incremental.payload()}
    if len(encode_ocr_result(full)) <= limit:
        return full
    compact = incremental.compact_payload()
    report_only: dict[str, object] = {RESULT_KEY: compact}
    candidate = {**native, **report_only}
    if len(encode_ocr_result(candidate)) <= limit:
        return candidate
    if (
        not (incremental.files or incremental.incomplete or incremental.skipped_files)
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
            report_only[RESULT_KEY] = incremental.compact_payload(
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
    records: tuple[EvidenceRecord | CoverageRecord, ...] = (*store.records, *store.coverage)
    for record in records:
        if record.kind == "repository.file" or (
            record.kind == "review.ci_context" and record.provenance in bound_invocations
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


def _read_text(reader: GitRepositoryReader, ref: str, path: str) -> str:
    raw = reader.read_blob(ref, path)
    if raw is None or b"\0" in raw:
        raise IncrementalError("dependency input is not bounded source text")
    return raw.decode("utf-8")


@dataclass(frozen=True, slots=True)
class _PythonModule:
    shared_shape: str
    imports: tuple[str, ...]
    declared: frozenset[str]
    referenced: frozenset[str]
    has_function: bool
    static_imports: tuple[StaticImport, ...]
    dynamic_imports: bool


def _python_module(text: str) -> _PythonModule:
    """Describe Python module bindings without evaluating source or imports."""

    return _describe_module(ast.parse(text))


def _candidate_module(path: str, text: str) -> _PythonModule | None:
    line = text.partition("\n")[0]
    if PurePosixPath(path).suffix.lower() in _PYTHON_SUFFIXES or (
        line.startswith("#!") and _PYTHON_SHEBANG.search(line)
    ):
        return _python_module(text)
    try:
        tree = ast.parse(text)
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
    return _PythonModule(
        ast.dump(tree),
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


def _markdown_references(path: str, text: str, selected: set[str]) -> tuple[set[str], bool]:
    """Resolve local CommonMark links and references without accessing their targets."""

    try:
        markup = interpret_markdown(text)
    except (ValueError, RepresentationLimit, RecursionError):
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
            if target.endswith("/") or not literal_path(resolved) or resolved not in selected:
                uncertain = True
            else:
                references.update((resolved.casefold(), posixpath.basename(resolved).casefold()))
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
            raise IncrementalError("a changed JSON file has a new data interface")
    return names


def _independent_paths(
    reader: GitRepositoryReader,
    old_head: str,
    head: str,
    selected: set[str],
    changed: set[str],
    *,
    current_tree: Mapping[str, RepositoryObject] | None = None,
) -> set[str]:
    """Keep direct path/identifier dependants and their transitive neighbours fresh."""

    if current_tree is None:
        current_tree = {entry.path: entry for entry in reader.list_objects(head)}
    modules = {}
    references = {}
    changed_texts = {}
    data_paths = set()
    uncertain = set()
    for path in sorted(selected):
        text = _read_text(reader, head, path)
        if path in changed:
            changed_texts[path] = text
        module = _candidate_module(path, text)
        if module is not None:
            modules[path] = module
        references[path] = _text_references(text, module)
        if module is None and _data_source(current_tree[path], text):
            data_paths.add(path)
            if PurePosixPath(path).suffix.lower() in _MARKDOWN_SUFFIXES:
                links, unresolved = _markdown_references(path, text, selected)
                references[path] |= links
                if unresolved:
                    uncertain.add(path)
    bindings = {
        path: {name.casefold() for name in _binding_tokens(path)}
        | (set(modules[path].declared) if path in modules else set())
        for path in selected
    }
    previous_references = {}
    json_changed = False
    for path in sorted(changed):
        previous_text = _read_text(reader, old_head, path)
        previous = _candidate_module(path, previous_text)
        current = modules.get(path)
        previous_references[path] = _text_references(previous_text, previous)
        if previous is None and current is None:
            if path not in data_paths or not _data_source(current_tree[path], previous_text):
                raise IncrementalError("a changed file has unsupported shared source semantics")
            if path in uncertain:
                raise IncrementalError("a changed Markdown file has ambiguous dependencies")
            if PurePosixPath(path).suffix.lower() in _MARKDOWN_SUFFIXES:
                links, unresolved = _markdown_references(path, previous_text, selected)
                if unresolved:
                    raise IncrementalError("a changed Markdown file has ambiguous dependencies")
                previous_references[path] |= links
            bindings[path].update(_data_edit_bindings(path, previous_text, changed_texts[path]))
            json_changed |= PurePosixPath(path).suffix.lower() == ".json"
            continue
        if (
            previous is None
            or current is None
            or not current.has_function
            or (previous.shared_shape, previous.imports)
            != (
                current.shared_shape,
                current.imports,
            )
        ):
            raise IncrementalError("a changed module has new shared declarations")
    dependency_inputs = {
        path: (module.static_imports, module.dynamic_imports) for path, module in modules.items()
    }
    if any(imports or dynamic for imports, dynamic in dependency_inputs.values()):
        remaining = MAX_TOTAL_SOURCE_BYTES
        deadline = monotonic() + SOURCE_SECONDS

        def load_imports(path: str) -> tuple[tuple[StaticImport, ...], bool]:
            nonlocal remaining
            if remaining <= 0 or monotonic() >= deadline:
                raise IncrementalError("local import dependency budget exhausted")
            text = _read_text(reader, head, path)
            remaining -= len(text.encode())
            if remaining < 0:
                raise IncrementalError("local import dependency budget exhausted")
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
    changes.update(uncertain)
    active = set(changes)
    while active:
        identifiers = set().union(*(bindings[path] for path in active))
        referenced = set().union(
            *(references[path] | previous_references.get(path, frozenset()) for path in active)
        )
        active = {
            path
            for path in selected - changes
            if references[path] & identifiers or bindings[path] & referenced
        }
        if dependencies is not None:
            active = (dependencies.dependants(active) & selected) - changes
        changes.update(active)
    return selected - changes - unconfirmed


def _manifest_paths(
    coverage: dict[str, Any], key: str, reuse: LocalReuse | None = None
) -> dict[str, tuple[str, str]]:
    records = coverage.get(key)
    if not isinstance(records, list) or len(records) > MAX_FILES:
        raise IncrementalError("incremental native coverage has unsupported shape")
    result = {}
    for item in records:
        if (
            not isinstance(item, dict)
            or not isinstance(path := item.get("path"), str)
            or (path not in reuse.keys if reuse is not None else not literal_path(path))
            or path in result
        ):
            raise IncrementalError("incremental native coverage has an invalid path")
        item_id, fingerprint = item.get("item_id"), item.get("fingerprint")
        if (
            not isinstance(item_id, str)
            or not SHA_256.fullmatch(item_id)
            or not isinstance(fingerprint, str)
            or not SHA_256.fullmatch(fingerprint)
            or (item.get("old_path") or path)
            != (reuse.old_paths.get(path, path) if reuse else path)
        ):
            raise IncrementalError("incremental native coverage has an invalid item identity")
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
class IncrementalSession:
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
    fresh: set[str] | None = None
    native_run: str = ""
    native_rules: str = ""
    rule_inputs_stable: bool = False
    complete: bool = False
    observed_dependencies: NativeDependencies | None = None
    native_trace_observation: TraceObservation | None = None
    diagram_observed: bool = False
    file_summary: dict[str, object] | None = None
    file_review_inputs_equivalent: bool = True
    fresh_scopes: dict[str, DependencyScope] = field(default_factory=dict)
    fresh_groups: BaselineGroups | None = None
    pending: ReviewCache | None = None
    pending_checkpoint: ReviewCache | None = None
    store: EvidenceStore | None = field(default=None, repr=False)

    reuse: LocalReuse | None = None
    assignment: Workload | None = None
    proposed_skips: set[str] = field(default_factory=set)
    skipped: set[str] = field(default_factory=set)
    resumed: set[str] = field(default_factory=set)
    history_files: frozenset[str] | None = field(default=None, repr=False)
    filtered_files: set[str] = field(default_factory=set, repr=False)
    filtered_history_constraint: str = "loss_unattributed"
    strict_selection: bool = True
    allows_gitignore_omission: bool = False

    def select(self, preview_stdout: bytes) -> list[str] | None:
        """Combine proven whole groups with explicitly unreviewed matching files."""
        if self.reuse is None:
            return self._select_proven(preview_stdout)
        self._preview_changed = False
        proven_args = self._select_proven(preview_stdout)
        self.strict_selection = self.full is not None
        try:
            self.full = _preview(preview_stdout, extended_paths=True)
        except PreviewLimit as exc:
            raise ReuseRefused(exc.code, exc.actual, exc.limit) from exc
        except (ValueError, RecursionError) as exc:
            raise ReuseRefused("preview") from exc
        if not any(row.selected for row in self.full.values()):
            raise ReuseRefused("empty")
        if any(not _path_admitted(path, self.matcher) for path in self.full):
            raise ReuseRefused("paths")
        try:
            self.reuse.inspect(self.root, self.review_range, self.child_environment, self.full)
            self.reuse.preview = _preview_digest(self.full)
        except (ValueError, OSError, TimeoutExpired, RecursionError) as exc:
            raise ReuseRefused("comparison") from exc
        if not self.allow_reuse:
            return None
        matches = self.reuse.matching
        needs_proof = {
            path for path in matches if self.reuse.keys[path] in self.reuse.requires_proof
        }
        proven = self.proposed if proven_args is not None and self.proposed else {}
        self.proposed = {
            path: file
            for path, file in proven.items()
            if file.scope is not None
            and all(
                member in proven
                and (member not in needs_proof or proven[member].findings)
                and matches.get(member) == (proven[member].source_head, proven[member].source_run)
                for member in file.scope.members
            )
        }
        # A completion alone cannot reproduce a finding. Keep the full
        # matching set intact for exact native continuation checks.
        self.proposed_skips = set(matches) - self.proposed.keys() - needs_proof
        exclusions = self.proposed_skips | self.proposed.keys()
        if not exclusions:
            if self.reuse.settings_changed:
                self.reason_code = "reuse_settings"
            elif self._preview_changed or not self.reuse.known:
                self.reason_code = "reuse_no_prior"
            return None
        if (
            self._preview_changed
            and self.prior is not None
            and self.reuse.counts_only(self.prior.preview_digest)
        ):
            self.reason_code = "reuse_line_counts"
        try:
            args, previous = _option(self.args, "--exclude")
        except IncrementalError:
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
            self.reuse.begin(retained, resuming=bool(self.resumed))
        except (OSError, ValueError) as exc:
            raise ReuseRefused("storage") from exc
        self.assignment = work
        print(work.render(report_labels()), file=sys.stderr, flush=True)

    def _select_proven(self, preview_stdout: bytes) -> list[str] | None:
        """Qualify immutable selected paths, then propose literal native exclusions."""

        try:
            self.full = _preview(preview_stdout)
            reader = GitRepositoryReader(
                self.root,
                max_file_bytes=_MAX_DEPENDENCY_BYTES,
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
            if (
                prior_range.base != self.review_range.base
                or self.prior.inputs_digest != self.digest
                or self.prior.files.keys() != selected
            ):
                self.reason_code = "reuse_inputs"
                return None
            if not any(file.scope is not None for file in self.prior.files.values()):
                self.reason_code = "reuse_unverified"
                return None
            if self.prior.preview_digest != _preview_digest(self.full):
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
                candidates = self._replay_candidates(reader, self.prior, selected, set())
                if candidates and (self.reuse is not None or candidates < selected):
                    return self._exclude(self.prior, candidates)
                self.reason_code = "reuse_partial"
                return None
            if not reader.is_ancestor(prior_range.head, self.review_range.head):
                self.reason_code = "reuse_ancestry"
                return None
            previous = {item.path: item for item in reader.list_objects(prior_range.head)}
            changes = _changed_paths(previous, self.current)
            if (
                not changes
                or not changes <= selected
                or any(
                    path not in previous
                    or not _regular(previous[path])
                    or previous[path].mode != self.current[path].mode
                    for path in changes
                )
            ):
                self.reason_code = "reuse_outside_change"
                return None
            if not _verify_origins(reader, self.prior, previous):
                self.reason_code = "reuse_identities"
                return None
            candidates = _independent_paths(
                reader,
                prior_range.head,
                self.review_range.head,
                selected,
                changes,
                current_tree=self.current,
            )
            if not candidates:
                self.reason_code = "reuse_dependent"
                return None
            candidates = self._replay_candidates(reader, self.prior, candidates, changes)
            if not candidates:
                self.reason_code = "reuse_groups_changed"
                return None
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
            and self.carried is None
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
                raise IncrementalError("rule inputs changed during native review")
            manifest = payload.get("manifest")
            if (
                not isinstance(manifest, dict)
                or admit_native_range(payload, self.review_range) is None
            ):
                raise IncrementalError("incremental preview lacks a matching native manifest")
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
                raise IncrementalError("incremental review lacks fresh qualified native work")
            selected = _manifest_paths(coverage, "selected", self.reuse)
            completed = _manifest_paths(coverage, "completed", self.reuse)
            resumed = _manifest_paths(coverage, "reused", self.reuse)
            expected = (
                self.fresh
                if self.fresh is not None
                else {path for path, item in self.full.items() if item.selected}
            )
            if self.carried is not None:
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
                    dict.fromkeys(set(self.carried) | self.skipped, "user_exclude")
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
                            raise IncrementalError("native exclusion identity disagrees with Git")
                if excluded != expected_excluded:
                    raise IncrementalError("native exclusions disagree with confirmed selection")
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
                raise IncrementalError(
                    "incremental native result disagrees with qualified selection"
                )
            if self.reuse is not None:
                native_input = manifest.get("input")
                if (
                    any(
                        self.reuse.manifest_items.get(path) != item
                        for path, item in selected.items()
                    )
                    or not isinstance(native_input, dict)
                    or native_input.get("source_artifact_sha256")
                    != selected_artifact_digest(dict(selected.values()))
                ):
                    raise IncrementalError(
                        "native file identities differ from the immutable selection"
                    )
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
                diagram_owner = (
                    min(
                        (
                            path
                            for path, item in self.full.items()
                            if item.status not in {"deleted", "binary"}
                        ),
                        default=None,
                    )
                    if self.diagram_observed
                    else None
                )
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
            return self.complete
        except (ValueError, RecursionError) as exc:
            if self.carried is not None or self.resumed:
                raise IncrementalError("OCR did not prove the narrowed incremental review") from exc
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

    def admit(
        self,
        projected: dict[str, object],
        report: ReviewReport,
        *,
        forbidden: tuple[str | ForbiddenValue, ...],
    ) -> tuple[dict[str, object], ReviewReport]:
        """Read current immutable anchors and reapply DLP to every carry finding."""

        carried = self.carried or {}
        matcher = ForbiddenMatcher.compile(forbidden)
        if any(not _path_admitted(path, matcher) for path in self.skipped | self.resumed):
            raise IncrementalError("a local reuse path failed current DLP admission")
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
        incremental = IncrementalReport(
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
        original = publication.get("original") if publication is not None else None
        filtered_partial = (
            admitted == "publication-filtered"
            and isinstance(original, dict)
            and original.get("operational_partial") is True
        )
        assessment = self.fresh_groups if not filtered_partial else None
        self.history_files = None
        if self.reuse is not None and self.rule_inputs_stable and self.native_run:
            if admitted in {"passed", "private-sanitized"}:
                self.history_files = frozenset(self.reuse.completed)
            elif admitted == "publication-filtered" and self.filtered_files:
                self.history_files = frozenset(self.reuse.completed & self.filtered_files) or None
        if (
            self.strict_selection
            and not self.skipped
            and self.current is not None
            and self.full is not None
            and admitted in {"passed", "private-sanitized"}
        ):
            if self.complete and report.outcome.status == "complete":
                self._stage(report.comments, files, unconfirmed=unconfirmed)
            elif report.outcome.operational_partial and self.fresh_scopes:
                self._stage(report.comments, (), partial=True)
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
                qualified = sum(item.scope is not None for item in self.pending.files.values())
                incremental = replace(
                    incremental,
                    baseline_qualified_files=qualified,
                    baseline_groups=self.pending.baseline_groups,
                    baseline_members=_verified_group_members(self.pending.files)
                    if not confirmed
                    else (),
                )
        if report.outcome.operational_partial or filtered_partial:
            incremental = replace(
                incremental,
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
            elif self.history_files is None:
                history = "unverified"
            elif eligible:
                history = "eligible"
            else:
                history = "empty"
            verified = report.outcome.manifest_present and bool(self.native_run)
            incremental = replace(
                incremental,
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
                full_reason="" if self.skipped or self.resumed else incremental.full_reason,
            )
        result = bounded_incremental_result(projected, incremental)
        return result, replace(report, comments=combined, incremental=incremental)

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

    def save(self, *, checkpoint_digest: str = "") -> None:
        """Persist coverage only after successful delivery of the local report."""

        if self.pending is None and self.pending_checkpoint is None and self.reuse is None:
            return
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
                raise IncrementalError("incremental checkout moved before state capture")
            if self.reuse is not None and self.history_files is not None:
                self.reuse.persist(
                    {
                        path: (self.review_range.head, self.native_run)
                        for path in self.history_files
                    },
                    checkpoint_digest=checkpoint_digest,
                )
                history_written = True
                print(
                    report_labels()["history_written"].format(path=ascii(str(self.reuse.path))),
                    file=sys.stderr,
                )
            if self.pending is None and self.pending_checkpoint is None:
                return
            if self.pending is None:
                assert self.pending_checkpoint is not None
                if read_cache(self.cache_path) != self.prior:
                    raise IncrementalError("incremental baseline changed before checkpoint capture")
                write_checkpoint(
                    checkpoint_path, self.pending_checkpoint, self.signing_key, self.prior
                )
            else:
                write_cache(self.cache_path, self.pending, retire_checkpoint=True)
        except (ValueError, OSError, TimeoutExpired, RecursionError):
            print(
                report_labels()[
                    "history_baseline_failed" if history_written else "history_write_failed"
                ],
                file=sys.stderr,
            )
        else:
            if self.pending is None:
                assert self.pending_checkpoint is not None
                print(
                    "OCR incremental checkpoint saved. "
                    f"Groups saved: {len(_verified_group_members(self.pending_checkpoint.files))}. "
                    f"Files saved: {len(self.pending_checkpoint.files)}.",
                    file=sys.stderr,
                )
                print(
                    f"Private incremental checkpoint path {str(checkpoint_path)!a}", file=sys.stderr
                )
                return
            qualified = sum(item.scope is not None for item in self.pending.files.values())
            print(
                f"OCR incremental baseline saved. Verified group dependencies for {qualified} of "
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
            raise IncrementalError("a carried path failed current DLP admission")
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
) -> IncrementalSession | None:
    """Capture the locally reproducible review inputs before native preview."""

    if external_tools or not dlp_enabled or not supports_incremental_selection(native_version):
        if track_files:
            raise ReuseRefused(
                "federation" if external_tools else "dlp" if not dlp_enabled else "executable"
            )
        print(
            "OCR incremental review unavailable for these inputs; running a full review",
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
        # disqualify incremental review.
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
            raise IncrementalError("incremental Git environment is unsupported")
        reason = "private baseline directory or identity key"
        refusal = "storage"
        cache_path = cache_path_for(operator_home, root)
        signing_key = identity_key(cache_path, read_only=read_only)
        reason = "native configuration and rules"
        refusal = "settings"
        raw_config = read_ocr_config()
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
                raise IncrementalError("incremental reuse requires immutable custom rules")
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
            raise IncrementalError("incremental background lacks its immutable head marker")
        shared_summary = dict(file_summary) if file_summary is not None else None
        if shared_summary is not None and shared_summary.get("head") == review_range.head:
            shared_summary["head"] = "<review head>"
        file_args, _ = _option(normalized_args, "--from")
        # Absolute paths to toolkit-staged Rules are specific to one invocation.
        file_args, _ = _option(file_args, "--rule")
        settings = {
            "rules": rules,
            "version": native_version,
            "asset": native_asset,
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
            tracker = LocalReuse.load(cache_path, signing_key, scope)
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
        session = IncrementalSession(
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
            checkpoint=checkpoint,
            signing_key=signing_key,
            allow_reuse=allow_reuse and not diagram,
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
            f"OCR incremental review: {exc} Running a full review without saving a baseline. "
            "Repeating this setup will run the full review again.",
            file=sys.stderr,
        )
        return None
    except (ValueError, OSError, OCRConfigError, TimeoutExpired, RecursionError) as exc:
        if track_files:
            raise ReuseRefused(refusal) from exc
        print(
            f"OCR incremental review could not qualify {reason}. Running a full review.",
            file=sys.stderr,
        )
        return None
