"""Conservative, local-only impact advice from immutable source declarations."""

from __future__ import annotations

import ast
import re
import time
import warnings
from dataclasses import dataclass
from pathlib import PurePosixPath
from subprocess import TimeoutExpired
from typing import Literal

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.evidence.gitlinks import GitlinkInputPlan
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryObject

_LIMIT = 64_000
_MAX_FILES = 128
_MAX_CHANGES = 24
_UNAVAILABLE = (ValueError, SyntaxError, SyntaxWarning, RecursionError, OSError, TimeoutExpired)


@dataclass(frozen=True, slots=True)
class Advice:
    """Closed descriptions carry no input text, paths or model authority."""

    decision: Literal["recommend", "ordinary", "uncertain"] = "uncertain"
    reasons: tuple[str, ...] = ()

    def explanation(self, labels: dict[str, str] | None = None) -> str:
        labels = labels or report_labels()
        if self.decision == "recommend":
            return " ".join(
                [labels["advice_recommend"], *(labels["advice_" + key] for key in self.reasons)]
            )
        return labels["advice_" + self.decision]


def _python(text: str) -> ast.Module:
    # Bound parser work before building the AST. Never load modules or evaluate expressions.
    if len(text) > _LIMIT or text.count("\n") > 2048:
        raise ValueError
    with warnings.catch_warnings():
        # A syntax warning can print the original line to the operator's log.
        warnings.simplefilter("error", SyntaxWarning)
        tree = ast.parse(text)
    if sum(1 for _ in ast.walk(tree)) > 4096:
        raise ValueError
    return tree


def _ci(text: str, *, gitlab: bool) -> dict[tuple[str, ...], str]:
    """Accept only flat and nested plain mappings with unambiguous scalar values."""
    result: dict[tuple[str, ...], str] = {}
    parents: list[str] = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(
            r"( {0,16})([a-zA-Z0-9_.-]{1,128}):(?: +([a-zA-Z0-9_.-]{1,128}))?", line
        )
        if not match:
            raise ValueError
        indent, key, value = match.groups()
        depth = len(indent) // 2
        if len(indent) % 2 or depth > len(parents):
            raise ValueError
        parents = parents[:depth]
        location = (*parents, key)
        if location in result:
            raise ValueError
        result[location] = value or ""
        if not value:
            parents.append(key)
    if gitlab:
        reserved = {
            "variables",
            "workflow",
            "default",
            "include",
            "stages",
            "types",
            "image",
            "services",
            "before_script",
            "after_script",
            "cache",
            "spec",
        }
        return {
            k: v
            for k, v in result.items()
            if len(k) == 2
            and k[0] not in reserved
            and not k[0].startswith(".")
            and k[-1] in {"when", "allow_failure"}
        }
    return {
        k: v
        for k, v in result.items()
        if k[:1] == ("permissions",) or (len(k) >= 3 and k[0] == "jobs" and k[2] == "permissions")
    }


_Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class _Bindings:
    functions: dict[str, _Function]
    values: dict[str, ast.Constant]
    exits: tuple[int, ...]


def _bindings(tree: ast.Module) -> _Bindings:
    functions: dict[str, _Function] = {}
    values: dict[str, ast.Constant] = {}
    exits = []
    seen = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = node.name
            functions[name] = node
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            name = node.targets[0].id
            if isinstance(node.value, ast.Constant):
                values[name] = node.value
        elif (
            isinstance(node, ast.Raise)
            and isinstance(node.exc, ast.Call)
            and isinstance(node.exc.func, ast.Name)
            and node.exc.func.id == "SystemExit"
            and len(node.exc.args) == 1
            and isinstance(node.exc.args[0], ast.Constant)
            and type(node.exc.args[0].value) is int
        ):
            exits.append(node.exc.args[0].value)
            continue
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound == "*" or bound in seen:
                    raise ValueError
                seen.add(bound)
            continue
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        else:
            # Unsupported assignments, conditionals and dynamic statements
            # can replace a binding. Never authorize a paid run from them.
            raise ValueError
        if any(isinstance(child, ast.NamedExpr) for child in ast.walk(node)):
            raise ValueError
        if name in seen:
            raise ValueError
        seen.add(name)
    return _Bindings(functions, values, tuple(exits))


def _signature(function: _Function) -> tuple[str, tuple[str, ...]]:
    parameters = function.args
    defaults = (*parameters.defaults, *parameters.kw_defaults)
    shape = ast.arguments(
        posonlyargs=parameters.posonlyargs,
        args=parameters.args,
        vararg=parameters.vararg,
        kwonlyargs=parameters.kwonlyargs,
        kwarg=parameters.kwarg,
        defaults=[],
        kw_defaults=[],
    )
    return ast.dump(shape), tuple(ast.dump(node) if node else "" for node in defaults)


def _consumer_reasons(
    module: str, changed: set[str], fields: set[str], tree: ast.Module
) -> set[str]:
    reasons = set()
    linked = any(
        isinstance(node, ast.ImportFrom)
        and node.level == 0
        and node.module == module
        and any(alias.name in changed for alias in node.names)
        for node in tree.body
    )
    if not linked:
        return reasons
    reasons.add("consumer")
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "read_field"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value in fields
        ):
            reasons.add("wire")
    return reasons


def _local_computation(before: ast.Module, after: ast.Module, name: str) -> bool:
    # A narrow negative proof. Only a constant-returning private function and
    # one direct, unchanged call are understood. Dynamic lookup stays unknown.
    for tree in (before, after):
        if len(tree.body) != 2:
            return False
        function, statement = tree.body
        if not (
            isinstance(function, ast.FunctionDef)
            and function.name == name
            and name.startswith("_")
            and not function.decorator_list
            and not function.args.args
            and not function.args.posonlyargs
            and not function.args.kwonlyargs
            and function.args.vararg is None
            and function.args.kwarg is None
            and function.returns is None
            and len(function.body) == 1
            and isinstance(function.body[0], ast.Return)
            and isinstance(function.body[0].value, ast.Constant)
            and isinstance(statement, ast.Assign)
            and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name)
            and isinstance(statement.value, ast.Call)
            and isinstance(statement.value.func, ast.Name)
            and statement.value.func.id == name
            and not statement.value.args
            and not statement.value.keywords
        ):
            return False
    return ast.dump(before.body[1]) == ast.dump(after.body[1])


def _python_change(
    path: str, before: ast.Module, after: ast.Module, callers: dict[str, ast.Module] | None
) -> tuple[set[str], bool]:
    old, new = _bindings(before), _bindings(after)
    reasons: set[str] = set()
    changed: set[str] = set()
    fields: set[str] = set()
    if old.exits and new.exits and old.exits != new.exits:
        reasons.add("exit")
    for key in old.values.keys() & new.values.keys():
        left, right = old.values[key], new.values[key]
        if ast.dump(left) == ast.dump(right):
            continue
        changed.add(key)
        if (
            key in {"field", "wire_field"}
            and isinstance(left.value, str)
            and isinstance(right.value, str)
        ):
            fields.add(left.value)
        if type(left.value) is bool and type(right.value) is bool:
            if key.lower() in {"approve", "auto_approve", "allow_approval"}:
                reasons.add("approval")
            if key.lower() in {"publish", "auto_publish", "publish_report"}:
                reasons.add("publication")
        if key.startswith("DEFAULT_"):
            reasons.add("default")
    for key in old.functions.keys() & new.functions.keys():
        left_function, right_function = old.functions[key], new.functions[key]
        if ast.dump(left_function) == ast.dump(right_function):
            continue
        changed.add(key)
        left_args, left_defaults = _signature(left_function)
        right_args, right_defaults = _signature(right_function)
        if not key.startswith("_"):
            if left_args != right_args:
                reasons.add("api")
            if left_defaults != right_defaults:
                reasons.add("default")
    if callers is not None and changed:
        module = path.removesuffix(".py").replace("/", ".")
        for peer, tree in callers.items():
            if peer != path:
                reasons.update(_consumer_reasons(module, changed, fields, tree))
        if len(callers) == 1 and len(changed) == 1:
            return reasons, _local_computation(before, after, next(iter(changed)))
    return reasons, False


def _read(
    reader: GitRepositoryReader, ref: str, entries: tuple[RepositoryObject, ...]
) -> dict[str, str]:
    if any(entry.mode not in {"100644", "100755"} for entry in entries):
        raise ValueError
    result = reader.read_text_candidates(ref, entries)
    if result.diagnostics or len(result.blobs) != len(entries):
        raise ValueError
    return {name: data.decode("utf-8") for name, data in result.blobs.items()}


def _callers(
    reader: GitRepositoryReader, ref: str, changed: dict[str, ast.Module]
) -> dict[str, ast.Module] | None:
    try:
        entries = reader.list_objects(ref, max_entries=_MAX_FILES, local_only=True)
        remaining = tuple(
            entry for entry in entries if entry.path.endswith(".py") and entry.path not in changed
        )
        # A positive import is useful even in a mixed tree. Absence of a
        # Python import cannot rule out other consumers in such a tree.
        if not remaining and len(entries) != len(changed):
            return None
        texts = _read(reader, ref, remaining) if remaining else {}
        return {**changed, **{name: _python(text) for name, text in texts.items()}}
    except _UNAVAILABLE:
        return None


def assess(reader: GitRepositoryReader, plan: GitlinkInputPlan) -> Advice:
    """Keep uncertainty cheap. Only verified changes can authorize an optional investigation."""
    if plan.changes or not 1 <= len(plan.ordinary) <= _MAX_CHANGES:
        return Advice()
    deadline = time.monotonic() + 5
    try:
        limited = GitRepositoryReader(
            reader.root, local_only=True, deadline=deadline, max_file_bytes=_LIMIT
        )
        old = _read(limited, plan.base_sha, tuple(c.before for c in plan.ordinary if c.before))
        new = _read(limited, plan.head_sha, tuple(c.after for c in plan.ordinary if c.after))
        if old.keys() != new.keys():
            return Advice()
        modules = {path: _python(text) for path, text in new.items() if path.endswith(".py")}
        callers = _callers(limited, plan.head_sha, modules) if modules else None
        reasons: set[str] = set()
        local = True
        for path, text in new.items():
            if path in modules:
                evidence, internal = _python_change(
                    path, _python(old[path]), modules[path], callers
                )
                reasons.update(evidence)
                local &= internal
            elif path == ".gitlab-ci.yml" or (
                PurePosixPath(path).parent == PurePosixPath(".github/workflows")
                and path.endswith((".yml", ".yaml"))
            ):
                local = False
                gitlab = path == ".gitlab-ci.yml"
                if _ci(old[path], gitlab=gitlab) != _ci(text, gitlab=gitlab):
                    reasons.add("ci")
            else:
                local = False
        if time.monotonic() > deadline:
            return Advice()
        if reasons:
            return Advice("recommend", tuple(sorted(reasons)))
        return Advice("ordinary") if local else Advice()
    except _UNAVAILABLE:
        return Advice()


RESULT_KEY = "toolkit_analysis_advice"


@dataclass(frozen=True, slots=True)
class Decision:
    """Bind the explanation and the actual spend decision to the same evidence."""

    advice: Advice
    mode: Literal["advice", "auto"]
    budget: int
    reuse: bool

    @property
    def run_analysis(self) -> bool:
        return (
            self.mode == "auto"
            and self.budget > 0
            and not self.reuse
            and self.advice.decision == "recommend"
        )

    def describe(self, labels: dict[str, str] | None = None) -> str:
        labels = labels or report_labels()
        parts = [self.advice.explanation(labels)]
        if self.reuse:
            parts.append(labels["advice_reuse"])
        if self.run_analysis:
            parts.append(labels["advice_start"].format(budget=self.budget))
        else:
            parts.append(labels["advice_only" if self.mode == "advice" else "advice_skipped"])
        return " ".join([*parts, labels["advice_cost"]])

    def payload(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "decision": self.advice.decision,
            "reasons": list(self.advice.reasons),
            "reuse_requested": self.reuse,
            "analysis_requested": self.run_analysis,
            "soft_token_budget": self.budget or None,
            "estimated_cost": None,
            "explanation": self.describe(),
        }
