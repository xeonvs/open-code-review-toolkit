"""Compare the same indirect finding across enriched GitLab review profiles."""

import json
import os
import re
import sys
from contextlib import nullcontext
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import pytest

from ocr_toolkit import gitlab_history, local_reuse_session, preflight
from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.diagrams.lifecycle import DiagramExecution
from ocr_toolkit.posting.markers import has_summary_run_marker, note_review_revision
from ocr_toolkit.review_range import ReviewRange
from tests.diagrams.support import references
from tests.federation.test_history_gitlab import _DOC_TEXT, _DOC_TOOL, _TOKEN
from tests.federation.test_https import registry, tls_peer
from tests.gitlab_history_jobs import SignedJobs, assert_origins
from tests.gitlab_history_peer import history_peer
from tests.test_gitlab_history_indirect import (
    _CONSUMER,
    _DRIVER,
    _DRIVER_SOURCE,
    _FINDING,
    _INDEPENDENT,
    _PATHS,
    _PRODUCER,
    _consumer,
    _IndirectPeer,
    _padding,
    _producer,
    _series,
)
from tests.test_gitlab_history_traces import (
    _RULES,
    _main_group,
    _prepare_native,
    _prompt_blocks,
    _protected_context_policy,
)
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git

_EARLY = "src/aaa.py"
_WEEKS = "src/week_supply.py"
_MEMBERS = "src/member_supply.py"
_PRICE = "src/rate_feed.py"
_INVOICE = "src/invoice_sheet.py"
_ESTIMATE = "src/estimate_sheet.py"
_CALENDAR = "src/calendar.py"
_CALLER = "src/check-results.sh"
_COLUMN = "second_column = next(rows)[0]"
_NOTE = "When this reader receives the new table it returns the identifier instead of the amount."
_STOCK = {"src/stock_feed.py", "src/warehouse.py"}
_ZERO = "A zero unit price causes division by zero in the invoice calculation."
_CHECK_ROUTES = """
import importlib, pathlib, sys
sys.path.insert(0, 'src')
for route in sorted(pathlib.Path('.').glob('*.route')):
    src, getter, dest, consumer = pathlib.Path(route).read_text().split()
    value = getattr(importlib.import_module(src), getter.replace("-", "_"))()
    try:
        print(getattr(importlib.import_module(dest), consumer)(value))
    except ZeroDivisionError:
        print('zero division')
"""


_SUPPLIES = {
    "fs": "module Weeks\nlet stay_duration () = {body}\n",
    "go": "package weeks\nfunc stay_duration() int {{ return {body} }}\n",
    "cpp": "int stay_duration() {{ return {body}; }}\n",
    "rs": "fn stay_duration() -> i32 {{ {body} }}\n",
}


_REWRITES = {
    "fs": 'module Weeks\nlet count_days (code: string) = code.Length\nlet stay_duration () = count_days "weeks"\n',
    "go": 'package weeks\nfunc count_days(code string) int { return len(code) }\nfunc stay_duration() int { return count_days("weeks") }\n',
    "cpp": 'int count_days(const char* code) { int n = 0; while (code[n]) { ++n; } return n; }\nint stay_duration() { return count_days("weeks"); }\n',
    "rs": 'fn count_days(code: &str) -> i32 { code.len() as i32 }\nfn stay_duration() -> i32 { count_days("weeks") }\n',
}


def _rotating_series(
    tmp_path,
    execution,
    env,
    rules,
    multiple,
    ambiguous,
    gap,
    mixed,
    weeks,
    rewrite,
    *,
    duplicate=False,
    independent_owner=False,
    extra_pushes=0,
    addition=False,
    empty_file=None,
):
    def pair_padding(label, value):
        if independent_owner and label == "panel":
            return (
                f"def panel_value(): return {value}\n# "
                + "panelpadding " * 5100
                + "\n# [more](../docs/bridge%2Dindex)\n"
            )
        if duplicate and label == "panel":
            return f"def panel_value():\n    return {value}\n"
        return f"def {label}_value(): return {value}\n" if mixed else _padding(label, value)

    driver = _DRIVER_SOURCE.replace(
        "\n\nexpected_weeks = 5\nregistered_members = 73",
        "\nimport week_supply, member_supply\nexpected_weeks = week_supply.stay_duration()"
        "\nregistered_members = member_supply.party_size()",
    )

    def supply(name, value, padding):
        return f"def {name}(): return {value}\n" + _padding(name, padding)

    def duration(value, padding):
        if weeks == _WEEKS:
            return supply("stay_duration", value, padding)
        body = str(value) if value != 5 else "(2 +\n    3)"
        suffix = weeks.split(".")[-1]
        source = (
            _REWRITES[suffix] if rewrite and value == 5 else _SUPPLIES[suffix].format(body=body)
        )
        return source + "".join(f"// duration_{i} {padding}\n" for i in range(160))

    if weeks != _WEEKS:
        # The adapter reads the literal or helper argument without compiling source.
        source = (
            f"open('{weeks}').read().split('stay_duration')[1].split('//')[0].replace('i32', '')"
        )
        expression = f"sum(map(int, re.findall(r'[0-9]+', {source})))"
        if rewrite:
            expression = (
                f"""len({source}.split('"')[1]) if 'count_days' in {source} else {expression}"""
            )
        driver = driver.replace(
            "import week_supply, member_supply", "import re, member_supply"
        ).replace("week_supply.stay_duration()", expression)

    def rate(value, padding, key="unit"):
        if not gap:
            return supply("unit_price", value, padding)
        text = f"def unit_price(): return {{'{key}': {value}}}['{key}']\n" + _padding(
            "unit_price", padding
        )
        if independent_owner:
            text += "# ratepadding\n" * 4700 + f"def rate_revision(): return {value}\n"
        return text

    def chains(value, padding):
        files = {
            _PRICE: rate(value, padding),
            _INVOICE: f"def count_units(price):\n    return {padding} // price\n"
            + pair_padding("invoice", padding),
            "src/stock_feed.py": supply("on_hand", padding, padding),
            **(
                {"src/detached.py": supply("unrelated_metric", padding, padding)}
                if addition
                else {}
            ),
            "src/warehouse.py": f"def available(items):\n    return items + {padding}\n"
            + _padding("warehouse", padding),
        }
        if independent_owner:
            files[_EARLY] = (
                supply("isolated_metric", padding, padding)
                + "# "
                + "isolatedpadding " * 4100
                + "\n"
            )
        if duplicate:
            files[_CALENDAR] = supply("calendar_week", padding, padding)
            if addition:
                files[_CALENDAR] = (
                    "header = input(); rows = iter([input().partition(chr(44))])\n"
                    "second_column = next(rows)[2]\nprint(second_column)\n"
                    + _padding("calendar_week", padding)
                )
        if ambiguous:
            files[_ESTIMATE] = (
                f"def estimate_units(price):\n    return 0 if price == 0 else {padding} // price\n"
                + _padding("estimate", padding)
            )
        return files

    extra = {}
    if multiple:
        extra = {
            "pricing.route": "rate_feed unit_price invoice_sheet count_units\n",
            "inventory.route": "stock_feed on_hand warehouse available\n",
            **({"metrics.route": "detached unrelated_metric\n"} if addition else {}),
            **chains(1, 101),
        }
        if ambiguous:
            extra["estimate.route"] = "rate_feed unit_price estimate_sheet estimate_units\n"
        if gap:
            # The invoice route normalizes a dashed getter at runtime. On
            # push 2 only, its path still matches but its distinct term does not.
            extra["pricing.route"] = "rate_feed unit-price invoice_sheet count_units\n"

    if independent_owner:
        extra["docs/bridge-index"] = (
            "routepadding " * 5100 + "\n[return](../src/invoice%5Fsheet.py)\n"
        )
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=_PRODUCER,
        baseline=_producer("(member, member)", 101),
        changed=_producer("(weeks, member)", 202),
        context_files={
            _DRIVER: driver.replace("print(", "output = (") if addition else driver,
            _CONSUMER: _consumer(1, 101),
            _INDEPENDENT: pair_padding("panel", 101),
            weeks: duration(1, 101),
            _MEMBERS: supply("party_size", 11, 101),
            **_protected_context_policy(),
            **rules,
            **extra,
        },
    )
    initial = {
        _CONSUMER: _consumer(0, 202),
        _INDEPENDENT: pair_padding("panel", 202),
        weeks: duration(3, 202),
        _MEMBERS: supply("party_size", 71, 202),
    }
    if multiple:
        initial.update(chains(10, 202))
    if addition:
        initial[_CALENDAR] = (
            "header = input(); rows = iter([input().partition(chr(44))])\n"
            + _COLUMN
            + "\nprint(second_column)\n"
            + _padding("calendar_week", 202)
        )
    if empty_file:
        initial[empty_file] = ""
    heads = [_edit(root, env, initial)]
    stats = _git(root, "diff", "--numstat", base, heads[0])
    for path, data, price in (
        (weeks, duration(5, 202), 20),
        (_MEMBERS, supply("party_size", 73, 202), 25),
        *((_MEMBERS, supply("party_size", 73, 203 + i), 26 + i) for i in range(extra_pushes)),
        (_PRODUCER, _producer("(member, weeks)", 202), 0),
    ):
        changes = {path: data}
        if empty_file and path == _PRODUCER:
            changes[empty_file] = "def batch_size():\n    return 17\n"
        if multiple:
            changes[_PRICE] = rate(price, 202, "amount" if path == weeks else "unit")
            if weeks != _WEEKS:
                changes[_PRICE] = changes[_PRICE].replace(
                    "    return 202\n", f"    value = {price}\n    return value\n", len(heads)
                )
        if rewrite:
            changes[_PRICE] = changes[_PRICE].replace(
                f"    value = {price}\n    return value",
                f"    def adjust(raw):\n        if raw < 0:\n            raise ValueError('negative')\n        return raw\n    return adjust({price})",
            )
        if addition and len(heads) == 3:
            changes[_CALLER] = """#!/bin/sh
printf '%s\\n' 'id,amount' '3,5' | "$1" -I "$2"
""" + "".join(f"# input_{i}\n" for i in range(160))
        head = _edit(root, env, changes)
        assert _git(root, "diff", "--name-only", heads[-1], head).splitlines() == sorted(changes)
        current = _git(root, "diff", "--numstat", base, head)
        assert (current == stats) == (weeks == _WEEKS)
        stats = current
        heads.append(head)
    if addition:
        reader = initial[_CALENDAR]
        for changes in (
            {_MEMBERS: supply("party_size", 74, 203)},
            {_CALENDAR: reader.replace("next(rows)[0]", "next(rows)[2]")},
            {_CALENDAR: reader, _MEMBERS: supply("party_size", 75, 204)},
            {_MEMBERS: supply("party_size", 76, 205)},
        ):
            heads.append(_edit(root, env, changes))
    return root, base, heads


def _flow(refs):
    return {
        "state": "generated",
        "base_sha": refs.base,
        "head_sha": refs.head,
        "diagram": {
            "kind": "flowchart",
            "nodes": [
                dict(
                    id="read", kind="step", label="Read booking", references=references(_CONSUMER)
                ),
                dict(
                    id="return",
                    kind="step",
                    label="Return first field",
                    references=references(_CONSUMER, 2, 2),
                ),
            ],
            "edges": [
                dict(
                    source="read",
                    target="return",
                    condition="",
                    references=references(_CONSUMER, 2, 2),
                )
            ],
        },
    }


@dataclass
class _ProfilePeer(_IndirectPeer):
    external: bool = False
    diagram: ReviewRange | None = None
    weeks: str = _WEEKS

    probing: bool = False
    diagram_inventory: set[str] | None = None
    price_diagram: bool = False
    submitted_by: str | None = None

    def pricing(self, path, messages, replies):
        (patch,) = _prompt_blocks(messages, "review_files")
        (function,) = re.findall(r"def (\w+)\(price\):", patch)
        ((line, guard),) = re.findall(
            r"(?m)^\+( +return (0 if price == 0 else )?\d+ // price)$", patch
        )
        if "routes" not in replies:
            return {
                "name": "code_search",
                "arguments": json.dumps({"search_text": function}),
            }, "routes"
        (route,) = [
            section.splitlines()[0]
            for section in replies["routes"].split("File: ")[1:]
            if section.splitlines()[0] != path and function in section
        ]
        if "route" not in replies:
            return {
                "name": "file_read",
                "arguments": json.dumps(dict(file_path=route, start_line=1, end_line=1)),
            }, "route"
        ((module, getter),) = re.findall(
            rf"(\w+) ([\w-]+) {Path(path).stem} {function}", replies["route"]
        )
        if "price" not in replies:
            return {
                "name": "file_read",
                "arguments": json.dumps(
                    dict(file_path=f"src/{module}.py", start_line=1, end_line=1)
                ),
            }, "price"
        (expression,) = re.findall(
            rf"def {getter.replace('-', '_')}\(\): return ([^\n]+)", replies["price"]
        )
        ((key, price),) = re.findall(r"^(?:\{'(\w+)': )?(\d+)", expression)
        if key:
            assert f"['{key}']" in expression
        if int(price) == 0 and not guard and "zero" not in replies:
            return {
                "name": "code_comment",
                "arguments": json.dumps(
                    {
                        "comments": [
                            dict(
                                path=path,
                                existing_code=line,
                                content=_ZERO,
                                category="correctness",
                                severity="medium",
                            )
                        ]
                    }
                ),
            }, "zero"
        return {"name": "task_done", "arguments": "{}"}, "done"

    def reply(self, request):
        messages = request["messages"]
        members = _main_group(messages)
        if len(members) == 2:
            assert set(members) == {_INVOICE, _INDEPENDENT}
            path = _INVOICE
        else:
            (path,) = members
        replies = {m["tool_call_id"]: m["content"] for m in messages if m["role"] == "tool"}
        tools = {t["function"]["name"] for t in request["tools"]}
        assert (_DOC_TOOL in tools) == self.external
        assert (DIAGRAM_TOOL_NAME in tools) == (self.diagram is not None)
        if "summary" in replies:
            if self.probing and path == _CALLER:
                if "list" not in replies:
                    return {
                        "name": "code_search",
                        "arguments": json.dumps({"search_text": "def on_hand"}),
                    }, "list"
                (name,) = [
                    part.splitlines()[0]
                    for part in replies["list"].split("File: ")[1:]
                    if "def on_hand(" in part
                ]
                if "target" not in replies:
                    return {
                        "name": "file_read",
                        "arguments": json.dumps(
                            {"file_path": name, "start_line": 1, "end_line": 3}
                        ),
                    }, "target"
                return {"name": "task_done", "arguments": "{}"}, "done"
            if (
                self.probing
                and path == _CALENDAR
                and any(
                    _CALLER in row
                    for tag in ("other_changed_files", "prior_work")
                    for row in _prompt_blocks(messages, tag)
                )
            ):
                if "caller" not in replies:
                    return {
                        "name": "file_read",
                        "arguments": json.dumps({"file_path": _CALLER}),
                    }, "caller"
                if "id,amount" in replies["caller"] and "column" not in replies:
                    if _COLUMN not in _prompt_blocks(messages, "review_files")[0]:
                        return {"name": "task_done", "arguments": "{}"}, "done"
                    return {
                        "name": "code_comment",
                        "arguments": json.dumps(
                            {
                                "comments": [
                                    dict(
                                        path=path,
                                        existing_code=_COLUMN,
                                        content=_NOTE,
                                        category="correctness",
                                        severity="medium",
                                    )
                                ]
                            }
                        ),
                    }, "column"
            assert json.loads(replies["summary"])["merge_request_context"]["records"] == int(
                self.mode in {"metadata", "enriched"}
            )
            if path in {_INVOICE, _ESTIMATE} and self.investigate:
                return self.pricing(path, messages, replies)
            if self.external and path == _PRODUCER:
                if "docs" not in replies:
                    return {"name": _DOC_TOOL, "arguments": json.dumps({"text": _DOC_TEXT})}, "docs"
                assert _DOC_TEXT in replies["docs"]
            owner = _CONSUMER
            if self.diagram_inventory:
                (others,) = _prompt_blocks(messages, "other_changed_files")
                visible = {p for p in self.diagram_inventory if p in others} | set(members)
                owner = min(visible)
                assert not _prompt_blocks(messages, "previous_diagram")
            if self.diagram and owner in members:
                if "diagram" not in replies:
                    submission = _flow(self.diagram)
                    if self.price_diagram:
                        if "tariff" not in replies:
                            return {
                                "name": "file_read",
                                "arguments": json.dumps(
                                    dict(file_path=_PRICE, start_line=1, end_line=1)
                                ),
                            }, "tariff"
                        ((key, value),) = re.findall(r"return [{]'(\w+)': (\d+)", replies["tariff"])
                        submission["diagram"]["edges"][0].update(
                            condition=f"{key} price {value}", references=references(_PRICE, 1, 1)
                        )
                    self.submitted_by = owner
                    return {
                        "name": DIAGRAM_TOOL_NAME,
                        "arguments": json.dumps(submission),
                    }, "diagram"
                assert json.loads(replies["diagram"]) == {"state": "received"}
            if "driver" in replies:
                if (
                    self.weeks != _WEEKS
                    and self.weeks in replies["driver"]
                    and "supply" not in replies
                ):
                    self.reads.append(self.weeks)
                    return {
                        "name": "file_read",
                        "arguments": json.dumps(
                            dict(file_path=self.weeks, start_line=1, end_line=3)
                        ),
                    }, "supply"
                for module, name in re.findall(r"= (\w+)\.(\w+)", replies["driver"]):
                    if module not in replies:
                        source = f"src/{module}.py"
                        self.reads.append(source)
                        return {
                            "name": "file_read",
                            "arguments": json.dumps(
                                dict(file_path=source, start_line=1, end_line=1)
                            ),
                        }, module
                    assert re.search(rf"def {name}\(\): return \d+", replies[module])
        return super().reply(request)


def upgrade_sequence(monkeypatch, native_candidate_inventory):
    sequence = os.environ.get("OCR_UPGRADE_BINARIES")
    if not sequence:
        pytest.skip("set OCR_UPGRADE_BINARIES to four platform binaries separated by os.pathsep")
    binaries = sequence.split(os.pathsep)
    assert len(binaries) == 4
    versions = []
    for binary in binaries:
        assert Path(binary).is_absolute()
        monkeypatch.setenv("OCR_FEDERATION_QUALIFY_BINARY", binary)
        _, version = native_candidate_inventory("OCR_FEDERATION_QUALIFY_BINARY")
        versions.append(version)
    assert len(set(versions)) >= 2
    monkeypatch.setenv("OCR_FEDERATION_QUALIFY_BINARY", binaries[0])
    return binaries, versions


@pytest.mark.parametrize("diagram", ["on", "spoiler"])
@pytest.mark.parametrize("listed", [False, True])
@pytest.mark.parametrize("reader", [False, True])
def test_enriched_upgrade_between_pushes(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    native_candidate_inventory,
    fresh_auto_approve,
    set_post_mode,
    diagram,
    listed,
    reader,
):
    """Run identical full and reuse jobs with one verified executable per push."""
    binaries, versions = upgrade_sequence(monkeypatch, native_candidate_inventory)
    _compare_profiles(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        set_post_mode,
        diagram,
        listed,
        True,
        reader,
        "rewrite",
        binaries=binaries,
        versions=versions,
    )


_SCENARIOS = ("fixed", "rotating", "multiple", "ambiguous", "gap", "mixed", "resized", "rewrite")
_TOGGLE = (False, True)
_DIAGRAMS = ("off", "on", "spoiler")
_PROFILES = tuple(product(_SCENARIOS, _TOGGLE, _TOGGLE, _TOGGLE, _DIAGRAMS))


def _regular_profiles():
    # Keep every MCP/Rules pair per scenario (also selects the four source fixtures).
    # Rotate reading and diagram mode independently across the scenarios.
    for index, scenario in enumerate(_SCENARIOS):
        for column, (external, listed) in enumerate(product(_TOGGLE, repeat=2)):
            reader = external ^ listed ^ bool(index % 2)
            diagram = _DIAGRAMS[(index + column) % len(_DIAGRAMS)]
            yield scenario, reader, external, listed, diagram


_REGULAR = frozenset(_regular_profiles())


def test_regular_profiles_cover_every_scenario_and_context():
    assert len(_REGULAR) == 32
    assert _REGULAR.issubset(_PROFILES)
    assert {row[1:] for row in _REGULAR} == set(product(_TOGGLE, _TOGGLE, _TOGGLE, _DIAGRAMS))
    for scenario in _SCENARIOS:
        rows = [row for row in _REGULAR if row[0] == scenario]
        assert {row[2:4] for row in rows} == set(product(_TOGGLE, repeat=2))
        for axis in (2, 3):
            assert {(row[1], row[axis]) for row in rows} == set(product(_TOGGLE, repeat=2))
        assert {row[4] for row in rows} == set(_DIAGRAMS)


@pytest.mark.parametrize(
    "scenario,reader,external,listed,diagram",
    [
        pytest.param(
            *row, marks=() if row in _REGULAR else pytest.mark.reuse_extended(listed=row[3])
        )
        for row in _PROFILES
    ],
)
def test_enriched_indirect_profiles(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    fresh_auto_approve,
    set_post_mode,
    diagram,
    listed,
    external,
    reader,
    scenario,
):
    _compare_profiles(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        set_post_mode,
        diagram,
        listed,
        external,
        reader,
        scenario,
    )


def _compare_profiles(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    set_post_mode,
    diagram,
    listed,
    external,
    reader,
    scenario,
    *,
    binaries=None,
    versions=None,
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    rotating = scenario != "fixed"
    pair = (_INVOICE, _INDEPENDENT) if scenario in ("mixed", "resized", "rewrite") else None
    weeks = _WEEKS
    if scenario in ("resized", "rewrite"):
        suffix = tuple(_SUPPLIES)[2 * int(external) + int(listed)]
        weeks = f"src/week_supply.{suffix}"
    gap = bool(pair) or scenario == "gap"
    ambiguous = gap or scenario == "ambiguous"
    multiple = ambiguous or scenario == "multiple"
    paths = _PATHS | {weeks, _MEMBERS} if rotating else _PATHS
    independent = set() if pair else {_INDEPENDENT}
    if multiple:
        paths |= _STOCK | {_PRICE, _INVOICE}
        independent |= _STOCK
    if ambiguous:
        paths.add(_ESTIMATE)
    rules = {_RULES: json.dumps({"include": sorted(paths)})} if listed else {}
    if rotating:
        root, base, heads = _rotating_series(
            tmp_path,
            compat.execution,
            env,
            rules,
            multiple,
            ambiguous,
            gap,
            bool(pair),
            weeks,
            scenario == "rewrite",
        )
    else:
        root, base, heads = _series(
            tmp_path, compat.execution, env, extra_context=rules, padding=(303, 404)
        )
    parent, _, _, child = heads
    reads = [_DRIVER, weeks, _MEMBERS, _PRODUCER] if rotating else [_DRIVER, _PRODUCER]

    def observe(runner, head):
        output = compat.execution._run([sys.executable, "-B", "-S", _DRIVER], cwd=runner, env=env)
        expected = (3, 5, 5, 73) if rotating else (5, 5, 5, 73)
        assert output == f"{expected[heads.index(head)]}\n"
        if multiple:
            actual = compat.execution._run(
                [sys.executable, "-B", "-S", "-c", _CHECK_ROUTES], cwd=runner, env=env
            )
            assert actual.splitlines() == (
                [("20", "10", "8", "0")[heads.index(head)]] if ambiguous else []
            ) + [
                "404",
                ("20", "10", "8", "zero division")[heads.index(head)],
            ]

    set_post_mode("direct")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    diagrams = diagram != "off"
    docs = tls_peer(tmp_path / "docs", "modern_only") if external else nullcontext((None, []))
    with docs as (url, calls):
        if external:
            config = json.loads(registry(url))
            config["servers"]["docctx"] = config["servers"].pop("synthetic")
            monkeypatch.setenv("OCR_MCP_SERVERS_JSON", json.dumps(config))
            monkeypatch.setenv("SYNTHETIC_TOKEN", _TOKEN)
        for reuse in (False, True):
            directory = tmp_path / ("partial" if reuse else "full")
            directory.mkdir()
            peer = _ProfilePeer(investigate=reader, external=external, weeks=weeks)
            with (
                history_peer(directory, monkeypatch, base, parent) as forge,
                compat.peer._stub_gateway(grouping_pair=pair, tool_script=peer.reply) as model,
            ):
                jobs = SignedJobs(
                    directory,
                    root,
                    monkeypatch,
                    compat,
                    forge,
                    model,
                    peer,
                    paths,
                    rules=listed,
                    diagram_mode=diagram,
                    pair=pair,
                )
                origin = None
                for job, head in enumerate(heads, 10):
                    if binaries:
                        link = tmp_path / "bin" / "ocr"
                        link.unlink()
                        link.symlink_to(binaries[job - 10])
                        assert preflight.validate_ocr_binary(announce=False) == versions[job - 10]
                    peer.groups.clear()
                    peer.reads.clear()
                    peer.investigate = reader or head == child
                    peer.diagram = ReviewRange(base, head) if diagrams else None
                    start = len(calls)
                    enabled = reuse and head != parent
                    skip = independent if enabled else set()
                    capsys.readouterr()
                    result, signed, roots, _, stages = jobs.run(
                        job, head, enabled=reuse, expected_groups=paths - skip, observe=observe
                    )
                    log = capsys.readouterr().err
                    if pair:
                        (shared,) = [g for g in signed["body"]["groups"] if len(g["members"]) == 2]
                        assert shared["job"] == job
                        assert shared["findings"] == int(head == child)
                    if enabled:
                        assert "reason=no_independent_files" not in log
                        assert sorted(g["job"] for g in signed["body"]["groups"]) == [10] * len(
                            skip
                        ) + [job] * len(peer.groups)
                    assert [row["method"] for row in calls[start:]] == (
                        ["server/discover", "tools/list", "tools/call"] if external else []
                    )
                    assert stages == {
                        **({"grouping": 1} if rotating else {}),
                        "main": 2 * len(peer.groups)
                        + external
                        + diagrams
                        + (1 + len(reads) + 3 * (multiple + ambiguous)) * peer.investigate
                        + (1 + multiple) * (head == child),
                    }
                    state = result["_ocr_toolkit"]["diagram"]
                    assert state["state"] == ("generated" if diagrams else "disabled")
                    if diagrams:
                        assert state["submission"] == _flow(peer.diagram)
                    (summary,) = [
                        note["body"]
                        for note in forge.notes.values()
                        if has_summary_run_marker(note["body"])
                        and note_review_revision(note["body"]) == (head, forge.version_id)
                    ]
                    assert ("Return first field" in summary) == diagrams
                    assert ("<details><summary>Change flow</summary>" in summary) == (
                        diagram == "spoiler"
                    )
                    if origin is not None:
                        assert_origins(origin, signed, skip)
                    else:
                        assert signed["body"]["parent"] is None
                    origin = signed
                    assert peer.reads == (reads if peer.investigate else [])
                    if head != child:
                        assert not roots and not result["comments"]
                        continue
                    expected_notes = {_CONSUMER: _FINDING}
                    if multiple:
                        expected_notes[_INVOICE] = _ZERO
                    for note in roots:
                        assert note["position"]["new_line"] == 2 and not note["resolved"]
                        assert expected_notes.pop(note["position"]["new_path"]) in note["body"]
                    assert not expected_notes


@pytest.mark.parametrize("selective", [False, True])
@pytest.mark.parametrize("signal", ["comment", "diagram"])
def test_mixed_group_late_target(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    fresh_auto_approve,
    set_post_mode,
    signal,
    selective,
):
    """Neither an omitted target nor a duplicate line can authorize a partial post."""
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    weeks = "src/week_supply.go"
    root, base, heads = _rotating_series(
        tmp_path, compat.execution, env, {}, True, True, True, True, weeks, True, duplicate=True
    )
    paths = _PATHS | {weeks, _MEMBERS, _PRICE, _INVOICE, _ESTIMATE, _CALENDAR} | _STOCK
    pair = (_INVOICE, _INDEPENDENT)
    target = "src/stock_feed.py"
    anchor = "    return 202"
    parent, head = heads[:2]
    for path in (target, _INDEPENDENT):
        assert anchor in _git(root, "show", f"{head}:{path}").splitlines()

    class LatePeer(_ProfilePeer):
        response = None

        def reply(self, request):
            messages = request["messages"]
            members = _main_group(messages)
            replies = {m["tool_call_id"]: m["content"] for m in messages if m["role"] == "tool"}
            if self.diagram.head == head and "summary" in replies:
                prior = {json.loads(row)[0] for row in _prompt_blocks(messages, "prior_work")}
                if signal == "comment" and (
                    members == (target,) or (set(members) == set(pair) and target in prior)
                ):
                    if "stock" not in replies:
                        return {
                            "name": "file_read",
                            "arguments": json.dumps(
                                dict(file_path=target, start_line=4, end_line=4)
                            ),
                        }, "stock"
                    assert anchor in replies["stock"]
                    if "foreign" not in replies:
                        return {
                            "name": "code_comment",
                            "arguments": json.dumps(
                                {
                                    "comments": [
                                        dict(
                                            path=target,
                                            existing_code=anchor,
                                            content="The stock count is stale.",
                                            category="correctness",
                                            severity="medium",
                                        )
                                    ]
                                }
                            ),
                        }, "foreign"
                    self.response = replies["foreign"]
                if signal == "diagram" and members == (_CONSUMER,):
                    if "diagram" not in replies:
                        flow = _flow(self.diagram)
                        flow["diagram"]["nodes"][0]["references"] = references(target, 3, 3)
                        return {"name": DIAGRAM_TOOL_NAME, "arguments": json.dumps(flow)}, "diagram"
                    self.response = replies["diagram"]
            return super().reply(request)

    set_post_mode("direct")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    peer = LatePeer(investigate=False, weeks=weeks, diagram=ReviewRange(base, parent))
    with (
        history_peer(tmp_path, monkeypatch, base, parent) as forge,
        compat.peer._stub_gateway(grouping_pair=pair, tool_script=peer.reply) as model,
    ):
        jobs = SignedJobs(
            tmp_path,
            root,
            monkeypatch,
            compat,
            forge,
            model,
            peer,
            paths,
            diagram_mode="on",
            pair=pair,
        )
        _, origin, _, _, _ = jobs.run(10, parent, enabled=True, expected_groups=paths)
        peer.groups.clear()
        peer.diagram = ReviewRange(base, head)
        before = len(forge.writes)
        capsys.readouterr()
        omitted = _STOCK | {_CALENDAR}
        # Synthetic transport only. Extract the actual rejected target on
        # the first runner. Never read a group label as a requested path.
        hints = set()
        native = gitlab_history.NativeDependencies._tool
        finish = DiagramExecution.finish

        def tag(path):
            return gitlab_history._mac("probe-late-target", [base, head, origin["mac"], path])

        def observe_tool(deps, record, group):
            native(deps, record, group)
            if record["tool_name"] == "code_comment" and not record["ok"]:
                for comment in json.loads(record["arguments"])["comments"]:
                    hints.add(tag(comment["path"]))

        def observe_diagram(execution, **kwargs):
            # The runner checks admitted references before sealing GitLab history.
            admitted = finish(execution, **kwargs)
            rejected = admitted.referenced_paths & omitted
            if signal == "diagram":
                assert rejected == {target}
            hints.update(tag(path) for path in rejected)
            return admitted

        with monkeypatch.context() as observation:
            observation.setattr(gitlab_history.NativeDependencies, "_tool", observe_tool)
            observation.setattr(DiagramExecution, "finish", observe_diagram)
            _, _, _, _, failed = jobs.run(
                11, head, enabled=True, expected_groups=paths - omitted, expect_rejection=True
            )
        assert len(forge.writes) == before and 11 not in forge.artifacts
        log = capsys.readouterr().err
        if signal == "comment":
            assert "outside this group's review files" in peer.response
            assert "(code_comment). Run a full review without reuse." in log
        else:
            assert json.loads(peer.response) == {"state": "received"}
            assert "The new diagram references a file omitted from this review." in log
            assert "Run a full review without --reuse." in log
        assert len(hints) == 1

        # A fresh job still has to earn every exclusion from its successful
        # parent. The transferred tag can only remove an exclusion.
        original = local_reuse_session._independent_paths

        def veto(reader, old_head, current_head, selected, changed, **kwargs):
            allowed = original(reader, old_head, current_head, selected, changed, **kwargs)
            seeds = {path for path in allowed if tag(path) in hints}
            assert seeds == {target}
            connected = local_reuse_session.connected_paths(
                reader, kwargs["current_tree"], kwargs["previous_tree"], seeds
            )
            assert connected & allowed == _STOCK
            return allowed - connected

        peer.groups.clear()
        keep = {_CALENDAR} if selective else set()
        result, signed, roots, _, retried = jobs.run(
            12,
            head,
            enabled=selective,
            expected_groups=paths - keep,
            guard=veto if selective else None,
        )
        assert_origins(origin, signed, keep)
        assert failed == {"grouping": 1, "main": 15 + 2 * (signal == "comment")}
        assert retried == {"grouping": 1, "main": 21 - 2 * len(keep) + 2 * (signal == "comment")}
        if signal == "comment":
            (note,) = roots
            assert note["position"]["new_path"] == target
            assert note["position"]["new_line"] == 4
            assert "The stock count is stale." in note["body"]
        else:
            assert not roots
            flow = result["_ocr_toolkit"]["diagram"]["submission"]
            assert flow["diagram"]["nodes"][0]["references"] == references(target, 3, 3)
