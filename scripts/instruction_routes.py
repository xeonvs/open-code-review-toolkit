"""Resolve repository instructions for named paths and activities. Never execute guards."""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


def routes() -> list[dict[str, str]]:
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    return [
        dict(field.split("=", 1) for field in shlex.split(marker))
        for marker in re.findall(r"<!-- ew:route (.*?) -->", text)
    ]


def matches(route: dict[str, str], item: str) -> bool:
    """A test also reaches the routes that require that test."""
    name = item.removeprefix("./").partition("::")[0]
    if name in {"scripts/quality.sh check", "scripts/quality.sh coverage"}:
        name = "scripts/quality.sh"
    if name.startswith("tests/") and any(
        guard.partition(":")[2].partition("::")[0] == name for guard in route["guards"].split("|")
    ):
        return True
    for pattern in route["triggers"].split("|"):
        if pattern in ("**", name):
            return True
        if pattern.endswith("/**"):
            if name.startswith(pattern[:-2]):
                return True
        elif "/" in pattern and PurePosixPath("/" + name).match("/" + pattern):
            return True
    return False


def main(items: list[str]) -> int:
    if not items:
        print("Usage: python3 scripts/instruction_routes.py PATH_OR_ACTIVITY ...", file=sys.stderr)
        return 2
    selected = [route for route in routes() if any(matches(route, item) for item in items)]
    print("Routes", ", ".join(route["id"] for route in selected))
    for field in ("owners", "guards"):
        print(field.capitalize())
        entries = dict.fromkeys(entry for route in selected for entry in route[field].split("|"))
        for entry in entries:
            print("  " + entry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
