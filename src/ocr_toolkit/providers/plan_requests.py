"""Version-bound Analysis input for OCR's three API request encodings."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Literal

from ocr_toolkit.analysis_plan import AnalysisPlan
from ocr_toolkit.native_capabilities import supports_native_capability
from ocr_toolkit.ocr_result import OcrResultMalformed, decode_ocr_json
from ocr_toolkit.provider_config import ProviderConfig

# Canonical SHA-256 of all six sorted tool declarations, not just tool names.
# A model message, rule, background or server alias cannot select this route.
_DECLARATIONS = {
    "openai": "1d96ee081c48c5c8dbc9e49f6b7d05e4d3d34c3bc3bf3772a29d74acd7bf869f",
    "openai-responses": "c08af8c3132c16c6448abe075f3820f861d2c220e6b1246bd93203be70f38852",
    "anthropic": "1df2277e4f05629eccf55bfc0f324b73d92896c4e0f7aaaa970c7366334f91b0",
}
_UNSUPPORTED = "Unqualified Analysis plan request"
_MAX_REQUEST = 16_000_000


def supports_plan(version: str | None) -> bool:
    """Require both the native Analysis contract and the toolkit's plan controls."""
    return supports_native_capability(version, "analysis") and supports_native_capability(
        version, "analysis_plan"
    )


def qualify_plan_transport(provider: ProviderConfig, *, version: str, auth_mode: str) -> None:
    """Reject bypasses and unsupported providers before starting native execution."""
    controls = provider.request_controls
    if (
        not supports_plan(version)
        or auth_mode != "api-key"
        or controls.protocol not in _DECLARATIONS
    ):
        raise ValueError("--plan requires a qualified OCR release and API authentication")
    body = controls.extra_body or {}
    if (
        body.keys()
        & {
            "model",
            "tools",
            "messages",
            "system",
            "instructions",
            "input",
            "tool_choice",
            "functions",
            "previous_response_id",
            "conversation",
        }
        or body.get("stream", False) is not False
    ):
        raise ValueError("--plan cannot override message, tool, model or streaming controls")


def _tool_name(tool: Any) -> str:
    if isinstance(tool, dict):
        function = tool.get("function", tool)
        if isinstance(function, dict) and isinstance(function.get("name"), str):
            return str(function["name"])
    raise ValueError(_UNSUPPORTED)


def _append_claims(request: dict[str, Any], protocol: str, claims: str) -> None:
    messages = request.get("input" if protocol == "openai-responses" else "messages")
    index = 1 if protocol == "openai" else 0
    if not isinstance(messages, list) or len(messages) <= index:
        raise ValueError(_UNSUPPORTED)
    message = messages[index]
    if not isinstance(message, dict) or message.get("role") != "user":
        raise ValueError(_UNSUPPORTED)
    content = message.get("content")
    if protocol == "anthropic":
        if (
            not isinstance(content, list)
            or not content
            or not isinstance(content[0], dict)
            or content[0].get("type") != "text"
        ):
            raise ValueError(_UNSUPPORTED)
        content.append({"type": "text", "text": claims})
    elif isinstance(content, str):
        message["content"] = content + "\n\n" + claims
    else:
        raise ValueError(_UNSUPPORTED)


@dataclass(frozen=True)
class AnalysisRoute:
    stage: Literal["analysis", "submission"]
    submission_digest: str


def _digest(tools: list[Any]) -> str:
    canonical = json.dumps(sorted(tools, key=_tool_name), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def project_request(
    raw: bytes,
    *,
    protocol: str,
    model: str,
    plan: AnalysisPlan,
    submission_digest: str | None = None,
) -> tuple[bytes, AnalysisRoute | None]:
    """Pass all primary bytes untouched. Modify only a qualified Analysis user message."""
    if len(raw) > _MAX_REQUEST or protocol not in _DECLARATIONS:
        raise ValueError(_UNSUPPORTED)
    try:
        request = decode_ocr_json(raw)
    except OcrResultMalformed:
        raise ValueError(_UNSUPPORTED) from None
    if not isinstance(request, dict) or request.get("model") != model:
        raise ValueError(_UNSUPPORTED)
    tools = request.get("tools", [])
    if not isinstance(tools, list) or len(tools) > 256:
        raise ValueError(_UNSUPPORTED)
    submit = [tool for tool in tools if _tool_name(tool) == "submit_analysis"]
    if not submit:
        return raw, None
    digest = _digest(tools)
    if digest == _DECLARATIONS[protocol]:
        route = AnalysisRoute("analysis", _digest(submit))
    elif len(tools) == 1 and digest == submission_digest:
        # OCR's final round restricts the already qualified task to submission.
        route = AnalysisRoute("submission", digest)
    else:
        raise ValueError(_UNSUPPORTED)
    _append_claims(request, protocol, plan.claims())
    updated = json.dumps(
        request, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()
    if len(updated) > _MAX_REQUEST:
        raise ValueError(_UNSUPPORTED)
    return updated, route
