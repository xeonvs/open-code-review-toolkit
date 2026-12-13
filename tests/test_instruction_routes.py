"""Resolve concrete repository references that the instruction schema treats as identifiers."""

import ast
import re
import shlex

from tests.support import PROJECT_ROOT


def test_agent_routes_reference_existing_paths_and_test_selectors():
    routes = re.findall(r"<!-- ew:route (.*?) -->", (PROJECT_ROOT / "AGENTS.md").read_text())
    assert routes
    for route in routes:
        metadata = dict(part.split("=", 1) for part in shlex.split(route))
        for owner in metadata["owners"].split("|"):
            if not owner.startswith("skill://"):
                assert (PROJECT_ROOT / owner).is_file(), (metadata["id"], owner)
        for trigger in metadata["triggers"].split("|"):
            if "/" in trigger or trigger.endswith((".md", ".py", ".toml", ".lock")):
                assert any(PROJECT_ROOT.glob(trigger)), (metadata["id"], trigger)
        for guard in metadata["guards"].split("|"):
            if not guard.startswith(("test:tests/", "test:scripts/", "release_gate:.github/")):
                continue
            command = guard.partition(":")[2]
            path, *selectors = shlex.split(command)[0].split("::")
            source = PROJECT_ROOT / path
            assert source.is_file(), (metadata["id"], guard)
            if source.suffix != ".py":
                continue
            tree = ast.parse(source.read_text())
            scope = tree.body
            if selectors:
                for selector in selectors:
                    nodes = [
                        node
                        for node in scope
                        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                        and node.name == selector.partition("[")[0]
                    ]
                    assert len(nodes) == 1, (metadata["id"], guard)
                    scope = nodes[0].body
            for root in scope:
                for call in ast.walk(root):
                    if (
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Name)
                        and call.func.id == "qualified_native_ocr"
                    ):
                        variable = ast.literal_eval(call.args[0])
                        assert variable in metadata["guards"], (metadata["id"], guard, variable)
