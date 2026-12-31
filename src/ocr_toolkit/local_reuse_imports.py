"""Resolve static local Python imports against immutable repository paths."""

from __future__ import annotations

import sys
from collections import defaultdict, deque
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from ocr_toolkit.evidence.budgets import MAX_TREE_ENTRIES
from ocr_toolkit.evidence.repository import RepositoryReadBudget, RepositoryReadTimeout
from ocr_toolkit.evidence.text_contracts import MAX_TOTAL_SOURCE_BYTES
from ocr_toolkit.local_reuse_state import DependencyReason, DependencyRefusal

_DYNAMIC_BUILTINS = frozenset({"*", "__import__", "eval", "exec"})
_LOADER_NAMESPACES = frozenset({"imp", "importlib", "pkgutil", "pydoc", "runpy", "zipimport"})
_METADATA_ONLY = frozenset({"PackageNotFoundError", "version"})
# Bound expanded lookups, graph edges, and cumulative text processed to build lookup keys.
_MAX_IMPORT_RESOLUTION_STEPS = 4 * MAX_TREE_ENTRIES
_MAX_IMPORT_LOOKUP_CHARS = MAX_TOTAL_SOURCE_BYTES


def imports_dynamic_loader(module: str, members: tuple[str, ...] = ()) -> bool:
    """Classify loader imports by their declared source names before alias binding."""

    if module == "importlib.metadata":
        return not members or not _METADATA_ONLY.issuperset(members)
    if module == "builtins":
        return not members or not _DYNAMIC_BUILTINS.isdisjoint(members)
    return module in _LOADER_NAMESPACES or module.startswith("importlib.")


@dataclass(frozen=True, slots=True)
class StaticImport:
    module: str
    level: int = 0
    members: tuple[str, ...] = ()


@dataclass(slots=True)
class _ImportWork:
    remaining: int
    remaining_chars: int

    def charge(self, steps: int, *, chars: int = 0) -> None:
        if steps > self.remaining or chars > self.remaining_chars:
            raise DependencyRefusal(
                DependencyReason.BUDGET, "local import resolution exceeded its work limit"
            )
        self.remaining -= steps
        self.remaining_chars -= chars


@dataclass(frozen=True, slots=True)
class ImportDependencies:
    importers: Mapping[str, set[str]]
    unknown: frozenset[str]
    limited: Mapping[DependencyReason, set[str]]
    _work: _ImportWork

    def dependants(self, paths: Collection[str]) -> set[str]:
        self._work.charge(len(paths))
        pending = deque(paths)
        visited = set(paths)
        while pending:
            importers = self.importers.get(pending.popleft(), ())
            self._work.charge(1 + len(importers))
            for importer in importers:
                if importer not in visited:
                    visited.add(importer)
                    pending.append(importer)
        return visited


class _ModulePaths:
    """Index plausible module locations across source roots, including packages."""

    def __init__(self, paths: Collection[str], work: _ImportWork) -> None:
        work.charge(len(paths))
        work.charge(0, chars=sum(map(len, paths)))
        self.work = work
        self.names: dict[str, set[tuple[str, ...]]] = defaultdict(set)
        self.paths = frozenset(paths)
        for path in paths:
            item = PurePosixPath(path)
            if item.name == "__init__.py" and item.parent.parts:
                self.names[item.parent.name].add(item.parent.parts)
            elif item.suffix == ".py" and item.stem.isidentifier():
                self.names[item.stem].add((*item.parent.parts, item.stem))

    def _at(self, parts: tuple[str, ...], member: str = "") -> set[str]:
        depth = len(parts) + bool(member)
        self.work.charge(1 + depth)
        if not depth:
            return set()
        size = sum(map(len, parts)) + len(member) + depth - 1
        self.work.charge(0, chars=2 * size + len(".py/__init__.py"))
        prefix = "/".join(parts)
        if member:
            prefix = f"{prefix}/{member}" if prefix else member
        return {
            candidate
            for candidate in (prefix + ".py", prefix + "/__init__.py")
            if candidate in self.paths
        }

    def _with_initializers(self, parts: tuple[str, ...], package_depth: int) -> set[str]:
        targets = self._at(parts)
        count = len(parts) - package_depth
        if count:
            self.work.charge(
                len(parts) * count,
                chars=(sum(map(len, parts)) + len(parts) + len("/__init__.py")) * count,
            )
        for end in range(package_depth, len(parts)):
            initializer = "/".join(parts[:end]) + "/__init__.py"
            if initializer in self.paths:
                targets.add(initializer)
        return targets

    def _locations(self, module: tuple[str, ...]) -> Iterator[tuple[str, ...]]:
        self.work.charge(0, chars=len(module[-1]))
        candidates = self.names.get(module[-1], ())
        if candidates:
            self.work.charge(len(candidates) * len(module))
            self.work.charge(0, chars=len(candidates) * sum(map(len, module)))
            for parts in candidates:
                if parts[-len(module) :] == module:
                    yield parts

    def resolve(self, source: str, request: StaticImport) -> tuple[set[str], bool]:
        self.work.charge(0, chars=len(request.module))
        module = tuple(request.module.split(".")) if request.module else ()
        self.work.charge(1 + len(module) + len(request.members))
        if request.level:
            self.work.charge(0, chars=len(source))
            parents = PurePosixPath(source).parent.parts
            if request.level > len(parents):
                return set(), False
            self.work.charge(len(parents) + len(module))
            root = parents[: len(parents) - request.level + 1]
            qualifier = (*root, *module)
            targets = self._with_initializers(qualifier, len(root))
            for name in request.members:
                if name != "*":
                    targets.update(self._at(qualifier, name))
            return targets, bool(targets)
        if not module:
            return set(), False
        targets = set()
        for parts in self._locations(module):
            targets.update(self._with_initializers(parts, len(parts) - len(module) + 1))
            self.work.charge(len(request.members))
            for name in request.members:
                if name != "*":
                    targets.update(self._at(parts, name))
        # A namespace package can provide only a named submodule.
        for name in request.members:
            if name != "*":
                self.work.charge(len(module) + 1)
                stem = (*module, name)
                for parts in self._locations(stem):
                    targets.update(self._with_initializers(parts, len(parts) - len(stem) + 1))
        if targets:
            return targets, True
        # Standard-library imports with no plausible repository shadow do not
        # require opening source outside the immutable checkout.
        return set(), module[0] in sys.stdlib_module_names and module[0] not in self.names


def import_dependencies(
    paths: Collection[str],
    selected: Mapping[str, tuple[tuple[StaticImport, ...], bool]],
    load_imports: Callable[[str], tuple[tuple[StaticImport, ...], bool]],
) -> ImportDependencies:
    """Follow reachable imports and return reverse edges plus unresolved inputs."""

    work = _ImportWork(_MAX_IMPORT_RESOLUTION_STEPS, _MAX_IMPORT_LOOKUP_CHARS)
    lookup = _ModulePaths(paths, work)
    pending = deque(sorted(selected))
    known = set(selected)
    reverse: dict[str, set[str]] = defaultdict(set)
    unknown = set()
    limited: dict[DependencyReason, set[str]] = defaultdict(set)
    while pending:
        work.charge(1)
        path = pending.popleft()
        try:
            imports, dynamic = selected[path] if path in selected else load_imports(path)
        except (ValueError, SyntaxError, OSError, RecursionError) as exc:
            if isinstance(exc, DependencyRefusal):
                limited[exc.reason].add(path)
            elif isinstance(exc, RepositoryReadTimeout):
                limited[DependencyReason.BUDGET].add(path)
            elif isinstance(exc, RepositoryReadBudget):
                limited[DependencyReason.FILE_TOO_LARGE].add(path)
            unknown.add(path)
            continue
        if dynamic:
            unknown.add(path)
        for request in imports:
            targets, resolved = lookup.resolve(path, request)
            if not resolved:
                unknown.add(path)
            work.charge(len(targets))
            for target in sorted(targets):
                if target != path:
                    reverse[target].add(path)
                    if target not in known:
                        known.add(target)
                        pending.append(target)
    return ImportDependencies(reverse, frozenset(unknown), limited, work)
