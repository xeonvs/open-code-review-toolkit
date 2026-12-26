"""Closed version and byte observations shared by review, posting and telemetry."""

from __future__ import annotations

import re
from typing import Any

from ocr_toolkit import __version__

_COMPONENT = r"(?:0|[1-9][0-9]{0,5})"
_RELEASE = rf"{_COMPONENT}(?:\.{_COMPONENT}){{2}}"
_DEV = r"(?:0|[1-9][0-9]{0,8})"
_PACKAGE = rf"{_COMPONENT}(?:\.{_COMPONENT}){{1,2}}(?:\.dev{_DEV})?"
_LIMIT = 2**53 - 1
BYTE_FIELDS = ("instructions_bytes", "context_bytes", "tool_reply_bytes")
_COUNT = r"unknown|[0-9]{1,16}"
_PREFIX = "- Review runtime v1:"
_RUNTIME_LINE = re.compile(
    rf"{_PREFIX} toolkit=({_PACKAGE}) ocr=({_RELEASE})"
    + "".join(rf" {field}=({_COUNT})" for field in BYTE_FIELDS)
)


def valid_runtime(value: Any) -> bool:
    """Validate public version slugs and bounded byte counts, including unknowns."""
    if not isinstance(value, dict) or set(value) != {"toolkit", "ocr", *BYTE_FIELDS}:
        return False
    toolkit, ocr = value["toolkit"], value["ocr"]
    return bool(
        isinstance(toolkit, str)
        and len(toolkit) <= 32
        and re.fullmatch(_PACKAGE, toolkit)
        and isinstance(ocr, str)
        and len(ocr) <= 20
        and re.fullmatch(_RELEASE, ocr)
        and all(
            value[field] is None or (type(value[field]) is int and 0 <= value[field] <= _LIMIT)
            for field in BYTE_FIELDS
        )
    )


def runtime_observation(
    native_version: str,
    *,
    instructions_bytes: int | None,
    context_bytes: int | None,
    tool_reply_bytes: int | None,
) -> dict[str, Any] | None:
    """Build the review-time observation from verified execution inputs."""
    observation = {
        "toolkit": __version__.partition("+")[0],
        "ocr": native_version,
        "instructions_bytes": instructions_bytes,
        "context_bytes": context_bytes,
        "tool_reply_bytes": tool_reply_bytes,
    }
    return observation if valid_runtime(observation) else None


def format_runtime(value: Any) -> str:
    """Render one technical-details line from a validated observation."""
    if not valid_runtime(value):
        return ""
    fields = " ".join(
        f"{field}={value[field] if value[field] is not None else 'unknown'}"
        for field in BYTE_FIELDS
    )
    return f"{_PREFIX} toolkit={value['toolkit']} ocr={value['ocr']} {fields}"


def parse_runtime(technical: str) -> dict[str, Any] | None:
    """Read one exact runtime line and reject duplicate or noncanonical entries."""
    lines = [line for line in technical.splitlines() if line.startswith(_PREFIX)]
    if len(lines) != 1 or (match := _RUNTIME_LINE.fullmatch(lines[0])) is None:
        return None
    toolkit, ocr, *sizes = match.groups()
    value = {"toolkit": toolkit, "ocr": ocr}
    value.update(
        {
            field: None if size == "unknown" else int(size)
            for field, size in zip(BYTE_FIELDS, sizes, strict=True)
        }
    )
    return value if valid_runtime(value) and format_runtime(value) == lines[0] else None


_INSTALLED_PACKAGE = re.compile(rf"(?:^| )open-code-review-toolkit-({_PACKAGE})(?= |$)")
_VALIDATED_BINARY = re.compile(rf"Open Code Review binary validated: ({_RELEASE})")


def trace_versions(line: str) -> tuple[set[str], str | None]:
    """Read only the historical installer and qualified-binary lines."""
    installed = (
        set(_INSTALLED_PACKAGE.findall(line))
        if line.startswith("Successfully installed ")
        else set()
    )
    validated = _VALIDATED_BINARY.fullmatch(line)
    return installed, validated[1] if validated else None
