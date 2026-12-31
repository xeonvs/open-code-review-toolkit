"""Measure selective review of a new file against the same enriched full review."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from time import perf_counter

import pytest

from ocr_toolkit import local_reuse_session
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.local_reuse_dependencies import dependency_path
from ocr_toolkit.local_reuse_replay import ReplayVerifier
from ocr_toolkit.review_range import ReviewRange
from tests.test_gitlab_history_inputs import _observed_review
from tests.test_gitlab_history_traces import (
    _PYTHON,
    _SHELL,
    _main_group,
    _mixed_repository,
    _prepare_native,
    _prompt_blocks,
)
from tests.test_local_reuse_session import _edit

_POSITIONAL = "amount = next(rows)[0]"
_CONSUMER = f"""import csv
import sys
rows = csv.reader(sys.stdin)
header = next(rows)
{_POSITIONAL}
print(amount)
"""
_PRODUCER = """#!/bin/sh
printf '%s\\n' 'id,amount' '3,5' | "$1" -I """


@dataclass
class _AdditionPeer:
    """Script search from the old consumer and optional discovery from the new caller."""

    discover: bool
    position: str
    mode: str = "enriched"
    grouping: str = "singletons"
    groups: set[tuple[str, ...]] = field(default_factory=set)
    search: str | None = None

    def reply(self, request):
        messages = request["messages"]
        members = _main_group(messages)
        responses = {
            row["tool_call_id"]: row["content"] for row in messages if "tool_call_id" in row
        }

        def call(name, **args):
            return {"name": name, "arguments": json.dumps(args)}, name

        if not responses:
            assert members not in self.groups
            self.groups.add(members)
            return call(TOOL_NAME, action="summary")

        (patch,) = _prompt_blocks(messages, "review_files")
        others = _prompt_blocks(messages, "other_changed_files")
        prior = [json.loads(row)[0] for row in _prompt_blocks(messages, "prior_work")]
        if _PYTHON in members:
            if "code_search" not in responses:
                return call("code_search", search_text=_PYTHON)
            self.search = responses["code_search"]
            if any(_SHELL in row for row in others) and "file_read" not in responses:
                return call("file_read", file_path=_SHELL)
            if (
                "id,amount" in patch + responses.get("file_read", "")
                and "code_comment" not in responses
            ):
                assert self.position in patch
                return call(
                    "code_comment",
                    comments=[
                        {
                            "path": _PYTHON,
                            "existing_code": self.position,
                            "content": "The caller puts the identifier before the amount.",
                            "category": "correctness",
                            "severity": "medium",
                        }
                    ],
                )
        elif self.discover and _SHELL in members and " -I " in patch:
            pattern = patch.split(" -I ", 1)[1].splitlines()[0].strip()
            targets = [name for name in prior if fnmatchcase(name, pattern)]
            if targets:
                (target,) = targets
                if "file_read" not in responses:
                    return call("file_read", file_path=target)
                assert self.position in responses["file_read"]
        return call("task_done")


def _impact_hits(reader, head, tree, added, groups):
    """Compare content and filename words separately, expanding hits to whole groups."""
    paths = added.union(*groups)
    words = {
        name: local_reuse_session._text_references(text, None)
        for name, text in local_reuse_session._dependency_sources(reader, head, paths, tree)
    }
    incoming = frozenset().union(*(words[name] for name in added))

    def matching_groups(tokens):
        return {
            member
            for group in groups
            if any(not incoming.isdisjoint(tokens[name]) for name in group)
            for member in group
        }

    leaves = {
        path: local_reuse_session._text_references(path.rsplit("/", 1)[-1], None)
        for path in paths - added
    }
    return matching_groups(words), matching_groups(leaves)


@pytest.mark.parametrize(
    "case", ["unrelated", "homonym", "literal", "wildcard", "indirect", "renamed", "runtime"]
)
def test_added_path_with_enriched_history(tmp_path, monkeypatch, qualified_native_ocr, case):
    """Witness positive invalidations and a false negative without granting any reuse."""
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, refs, _ = _mixed_repository(tmp_path, env, compat.execution)
    monkeypatch.chdir(root)
    variable = "second_column" if case in {"renamed", "runtime"} else "amount"
    consumer = _CONSUMER.replace("amount", variable)
    refs = ReviewRange(refs.base, _edit(root, env, {_PYTHON: consumer}))

    def run(job, omitted=None, *, discover=True):
        peer = _AdditionPeer(discover, _POSITIONAL.replace("amount", variable))
        items, scopes, comments, requests = _observed_review(
            tmp_path, monkeypatch, compat, refs, peer, job, omitted
        )
        assert peer.groups == scopes.keys()
        return items, scopes, peer.search, comments, requests

    original, groups, miss, findings, _ = run(10)
    assert not findings and miss.splitlines()[0] == "No matches found"
    assert len(groups) == len(original) == 3
    (search,) = groups[(_PYTHON,)].replays
    assert search.tool == "code_search"
    script = {
        "unrelated": "#!/bin/sh\nprintf '%s\\n' 'ready'\n",
        "homonym": "#!/bin/sh\nprintf '%s\\n' 'amount'\n",
        "literal": _PRODUCER + _PYTHON + "\n",
        "wildcard": _PRODUCER + "src/rec*.py\n",
        "indirect": _PRODUCER + 'src/r""ec*.py\n',
        "renamed": _PRODUCER + 'src/r""ec*.py\n',
        "runtime": _PRODUCER + '"$2"\n',
    }[case]
    child = _edit(root, env, {_SHELL: script})
    reader = GitRepositoryReader(
        root, local_only=True, max_file_bytes=local_reuse_session._MAX_SYNTAX_BYTES
    )
    assert reader.read_blob(child, _SHELL) == script.encode()
    assert reader.read_blob(child, _PYTHON) == consumer.encode()
    # Execute only the two fixed test programs, never code from a reviewed repository.
    command = ["/bin/sh", _SHELL, sys.executable]
    if case == "runtime":
        command.append(_PYTHON)
    output = compat.execution._run(command, cwd=root, env=env)
    unrelated = {"unrelated": "ready", "homonym": "amount"}
    assert output.strip() == unrelated.get(case, "3")
    if case == "runtime":
        # Identical Git inputs can also invoke the interpreter without loading the consumer.
        version = compat.execution._run([*command[:-1], "-V"], cwd=root, env=env)
        assert version.startswith("Python ")
    assert ReplayVerifier(reader, refs, None, lambda _: True).verifies(search)
    old_tree = {entry.path: entry for entry in reader.list_objects(refs.head)}
    new_tree = {entry.path: entry for entry in reader.list_objects(child)}
    added = new_tree.keys() - old_tree.keys()
    assert added == local_reuse_session._changed_paths(old_tree, new_tree) == {_SHELL}
    refs = ReviewRange(refs.base, child)
    verifier = ReplayVerifier(reader, refs, None, lambda _: True)
    # All prior items are clean singletons here. Replay reads the entire current tree.
    held = {
        name: original[name]
        for members, scope in groups.items()
        if not scope.head_paths and all(verifier.verifies(item) for item in scope.replays)
        for name in members
    }
    assert held.keys() == original.keys() - ({_PYTHON} if case == "literal" else set())
    # Try literal or glob-shaped tokens as a reason to do MORE work. The shell
    # alone knows that a quoted fragment can disappear before glob expansion.
    hinted = {
        path
        for name in added
        for word in reader.read_blob(child, name).decode().split()
        for path in held
        if fnmatchcase(path, word)
    }
    assert hinted == ({_PYTHON} if case == "wildcard" else set())
    started = perf_counter()
    words, leaves = _impact_hits(reader, child, new_tree, added, groups)
    elapsed_ms = 1000 * (perf_counter() - started)
    assert words == (set() if case in {"unrelated", "renamed", "runtime"} else {_PYTHON})
    assert leaves == (set() if case in {*unrelated, "runtime"} else {_PYTHON})
    # A hit cannot split a shared original completion.
    assert _impact_hits(reader, child, new_tree, added, [tuple(original)]) == (
        original.keys() if words else set(),
        original.keys() if leaves else set(),
    )
    reopen_before_dispatch = words | leaves | hinted
    remaining = {key: value for key, value in held.items() if key not in reopen_before_dispatch}
    current, _, observed, reference, full = run(11)
    assert current.keys() - original.keys() == added
    assert all(current[name] == value for name, value in original.items())
    if case == "literal":
        assert _SHELL in observed and _PYTHON in observed
    else:
        assert observed == miss
    assert [row["path"] for row in reference] == ([] if case in unrelated else [_PYTHON])

    fresh, scopes, _, partial, requests = run(12, held)
    assert fresh.keys() == current.keys() - held.keys()
    reads = {key for scope in scopes.values() for key in scope.head_paths}
    reopen = {name for name in held if dependency_path(name) in reads}
    if case == "wildcard":
        assert reopen == {_PYTHON} and not partial
        # A silent new group gives no signal despite the same observable wrong output.
        skipped, silent, _, lost, _ = run(13, held, discover=False)
        assert skipped == fresh and not lost and reference
        assert not any(scope.head_paths or scope.replays for scope in silent.values())
        assert hinted == reopen
    else:
        assert not reopen
    if case in {"indirect", "renamed", "runtime"}:
        assert not partial and reference
        assert not any(scope.head_paths or scope.replays for scope in scopes.values())
    elif case != "wildcard":
        assert partial == reference
    assert len(requests) < len(full) and sum(requests) < sum(full)
    print(
        f"{case} full={len(full)} requests/{sum(full)} bytes "
        f"replay={len(requests)} requests/{sum(requests)} bytes matched={partial == reference}"
    )
    screened, traffic = partial, requests
    if remaining != held:
        expanded, _, _, screened, traffic = run(14, remaining)
        assert expanded.keys() == fresh.keys() | {_PYTHON}
    assert (screened == reference) == (case != "runtime")
    assert len(traffic) < len(full) and sum(traffic) < sum(full)
    if case == "wildcard":
        cumulative = requests + traffic
        assert len(traffic) < len(cumulative) < len(full) and sum(cumulative) < sum(full)
        print(f"wildcard after retry: {len(cumulative)} requests, {sum(cumulative)} bytes")
    print(
        f"{case} scan={elapsed_ms:.2f}ms "
        f"screened={len(traffic)} requests/{sum(traffic)} bytes matched={screened == reference}"
    )
