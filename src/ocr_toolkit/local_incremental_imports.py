"""Resolve static local Python imports against immutable repository paths."""

from __future__ import annotations

import sys
from collections import defaultdict, deque
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True, slots=True)
class StaticImport:
    module: str
    level: int = 0
    members: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ImportDependencies:
    importers: Mapping[str, set[str]]
    unknown: frozenset[str]

    def dependants(self, paths: Collection[str]) -> set[str]:
        pending = deque(paths)
        visited = set(paths)
        while pending:
            for importer in self.importers.get(pending.popleft(), ()):
                if importer not in visited:
                    visited.add(importer)
                    pending.append(importer)
        return visited


class _ModulePaths:
    """Index plausible module locations across source roots, including packages."""

    def __init__(self, paths: Collection[str]) -> None:
        self.names: dict[str, set[tuple[str, ...]]] = defaultdict(set)
        self.paths = paths
        for path in paths:
            item = PurePosixPath(path)
            if item.name == "__init__.py" and item.parent.parts:
                self.names[item.parent.name].add(item.parent.parts)
            elif item.suffix == ".py" and item.stem.isidentifier():
                self.names[item.stem].add((*item.parent.parts, item.stem))

    def _at(self, parts: tuple[str, ...]) -> set[str]:
        if not parts:
            return set()
        prefix = "/".join(parts)
        return {
            candidate
            for candidate in (prefix + ".py", prefix + "/__init__.py")
            if candidate in self.paths
        }

    def _with_initializers(self, parts: tuple[str, ...], package_depth: int) -> set[str]:
        targets = self._at(parts)
        for end in range(package_depth, len(parts)):
            initializer = "/".join(parts[:end]) + "/__init__.py"
            if initializer in self.paths:
                targets.add(initializer)
        return targets

    def resolve(self, source: str, request: StaticImport) -> tuple[set[str], bool]:
        module = tuple(request.module.split(".")) if request.module else ()
        if request.level:
            parents = PurePosixPath(source).parent.parts
            if request.level > len(parents):
                return set(), False
            root = parents[: len(parents) - request.level + 1]
            qualifier = (*root, *module)
            targets = self._with_initializers(qualifier, len(root))
            children = set().union(
                *(self._at((*qualifier, name)) for name in request.members if name != "*")
            )
            return targets | children, bool(targets or children)
        if not module:
            return set(), False
        locations = {
            parts for parts in self.names.get(module[-1], ()) if parts[-len(module) :] == module
        }
        targets = set()
        for parts in locations:
            targets.update(self._with_initializers(parts, len(parts) - len(module) + 1))
            for name in request.members:
                if name != "*":
                    targets.update(self._at((*parts, name)))
        # A namespace package can provide only a named submodule.
        for name in request.members:
            stem = (*module, name)
            if name != "*":
                for parts in self.names.get(name, ()):
                    if parts[-len(stem) :] == stem:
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

    lookup = _ModulePaths(paths)
    pending = deque(sorted(selected))
    known = set(selected)
    reverse: dict[str, set[str]] = defaultdict(set)
    unknown = set()
    while pending:
        path = pending.popleft()
        try:
            imports, dynamic = selected[path] if path in selected else load_imports(path)
        except (ValueError, SyntaxError, OSError, RecursionError):
            unknown.add(path)
            continue
        if dynamic:
            unknown.add(path)
        for request in imports:
            targets, resolved = lookup.resolve(path, request)
            if not resolved:
                unknown.add(path)
            for target in sorted(targets):
                if target != path:
                    reverse[target].add(path)
                    if target not in known:
                        known.add(target)
                        pending.append(target)
    return ImportDependencies(reverse, frozenset(unknown))
