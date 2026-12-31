"""Exact qualified toolkit handoffs, independent of runtime version acceptance."""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Literal, TypedDict
from urllib.parse import urlsplit

NativeCapability = Literal[
    "analysis",
    "analysis_plan",
    "chatgpt_auth",
    "chatgpt_registration",
    "diagram_output",
    "file_read_misses",
    "gitlink_projection",
    "gitignore_preview_exclusions",
    "inference_query",
    "local_review_continuation",
    "local_review_incremental",
]


# Generated during promotion from checksum-verified consumer evidence.
class _LocalAsset(TypedDict):
    name: str
    size: int
    sha256: str
    capabilities: list[str]


class _BoundHandoffs(TypedDict):
    capabilities: list[str]
    local_review_assets: list[_LocalAsset]


_HandoffRecord = list[str] | _BoundHandoffs
_INVENTORY: dict[str, _HandoffRecord] = json.loads(
    files("ocr_toolkit").joinpath("_qualified_handoffs.json").read_bytes()
)
_QUALIFIED_HANDOFFS: dict[str, frozenset[str]] = {
    version: frozenset(record if isinstance(record, list) else record["capabilities"])
    for version, record in _INVENTORY.items()
}
_QUALIFIED_LOCAL_ASSETS: dict[str, dict[str, frozenset[tuple[int, str]]]] = {
    version: {
        name: frozenset(
            (asset["size"], asset["sha256"])
            for asset in record["local_review_assets"]
            if name in asset["capabilities"]
        )
        for name in (
            "chatgpt_registration",
            "file_read_misses",
            "gitignore_preview_exclusions",
            "local_review_continuation",
            "local_review_incremental",
        )
    }
    for version, record in _INVENTORY.items()
    if isinstance(record, dict)
}


def supports_native_capability(version: str | None, capability: NativeCapability) -> bool:
    """Fail closed for absent, noncanonical or unqualified versions/capabilities."""

    return isinstance(version, str) and capability in _QUALIFIED_HANDOFFS.get(version, ())


def supports_reuse_selection(version: str | None) -> bool:
    """Check the version's reuse eligibility after executable qualification."""

    return supports_native_capability(version, "local_review_incremental")


def verified_executables(version: str | None) -> frozenset[tuple[int, str]]:
    """Identify packaged executables independently of local session recovery."""
    record = _INVENTORY.get(version) if version else None
    if not isinstance(record, dict):
        return frozenset()
    return frozenset((item["size"], item["sha256"]) for item in record["local_review_assets"])


def qualified_local_review_assets(
    version: str | None, capability: NativeCapability
) -> frozenset[tuple[int, str]]:
    """Return exact size and digest pairs qualified for this local consumer."""

    if not isinstance(version, str):
        return frozenset()
    return _QUALIFIED_LOCAL_ASSETS.get(version, {}).get(capability, frozenset())


def require_native_inference_url(version: str, url: str) -> None:
    """Reject a valid URL when the exact native client cannot preserve its query."""

    if urlsplit(url).query and not supports_native_capability(version, "inference_query"):
        raise ValueError(
            "The qualified OCR client does not support OCR_LLM_URL query parameters; "
            "use a query-free endpoint or provider-supported headers"
        )
