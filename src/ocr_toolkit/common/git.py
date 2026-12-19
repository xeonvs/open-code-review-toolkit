"""Shared trust-boundary controls for read-only Git plumbing."""

from __future__ import annotations

import os
import re
from pathlib import Path

_PROCESS_OVERRIDE_KEYS = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_ATTR_SOURCE",
        "GIT_COMMON_DIR",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_PARAMETERS",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_REPLACE_REF_BASE",
        "GIT_WORK_TREE",
    }
)


_HTTPS_SCOPE = r"https://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._~%/-]*)?"
_TRANSPORT_KEY = re.compile(
    rf"credential\.{_HTTPS_SCOPE}\.(?:helper|useHttpPath)"
    rf"|http\.{_HTTPS_SCOPE}\.(?:proactiveAuth|followRedirects)",
    re.ASCII | re.IGNORECASE,
)


def local_analysis_environment(source: dict[str, str]) -> dict[str, str]:
    """Freeze a network-disabled child without a host's transport-only Git batch."""
    env = dict(source, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    count = env.get("GIT_CONFIG_COUNT", "")
    # Native OCR refuses indexed overrides even if none can affect local Git.
    # Never partially strip a batch or reinterpret malformed Git configuration.
    if "GIT_CONFIG_PARAMETERS" in env or not re.fullmatch(r"0|[1-9][0-9]?", count):
        return env
    indexed = {key for key in env if key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
    size = int(count)
    if len(indexed) != 2 * size or any(
        not _TRANSPORT_KEY.fullmatch(env.get(f"GIT_CONFIG_KEY_{index}", ""))
        or f"GIT_CONFIG_VALUE_{index}" not in env
        for index in range(size)
    ):
        return env
    del env["GIT_CONFIG_COUNT"]
    for key in indexed:
        del env[key]
    return env


def isolated_git_environment() -> dict[str, str]:
    """Return an environment isolated from caller-controlled Git state."""

    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in _PROCESS_OVERRIDE_KEYS
        and not key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
    }
    environment.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ATTR_NOSYSTEM": "1",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_PAGER": "cat",
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
    )
    return environment


def read_only_git_prefix(root: Path | None = None) -> list[str]:
    """Return Git arguments that bind a root and disable repository hooks."""

    prefix = ["git", "-c", "core.hooksPath=/dev/null"]
    if root is not None:
        prefix.extend(["-C", str(root)])
    return prefix
