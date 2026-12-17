"""Real SDK stdio/Unix-relay gateway lifecycle, accounting, and isolation checks."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from ocr_toolkit import review_runner
from ocr_toolkit.context.dlp import ForbiddenValue
from ocr_toolkit.federation import FederationError, Registry, parse_registry, start_gateway

PEER = Path(__file__).with_name("sdk_peer.py")


def tool_policy(name: str) -> dict[str, Any]:
    """Return an explicit operator-owned interface for one synthetic peer tool."""
    properties: dict[str, Any] = {}
    required: list[str] = []
    if name == "echo":
        properties = {
            "text": {"type": "string"},
            "delay": {"type": "number", "minimum": 0, "maximum": 1},
        }
        required = ["text"]
    elif name == "response_probe":
        properties = {"kind": {"type": "string"}}
        required = ["kind"]
    return {
        "description": f"Use the operator-authorized {name} test interface.",
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


def registry_value() -> dict[str, Any]:
    """Return one selected synthetic tool over an explicit absolute argv."""
    return {
        "version": 3,
        "servers": {
            "synthetic": {
                "transport": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": ["-I", str(PEER)],
                },
                "tools": {"echo": tool_policy("echo")},
            }
        },
    }


def relay_client(gateway: Any) -> Client:
    """Use the official SDK as the external OCR-side protocol collaborator."""
    return Client(
        StdioServerParameters(
            command=gateway.ocr_server["command"], args=gateway.ocr_server["args"]
        ),
        cache=None,
    )


def test_actual_sdk_relay_cache_dlp_and_closed_receipt() -> None:
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())),
        environment={},
        forbidden=("controlled protected phrase",),
        run_id="a" * 32,
    )
    endpoint = Path(gateway.ocr_server["args"][-1])
    assert gateway._gateway is not None
    assert gateway._gateway.budget.requests == 2  # Upstream discovery and tools/list.
    assert endpoint.stat().st_mode & 0o777 == 0o600
    assert endpoint.parent.stat().st_mode & 0o777 == 0o700
    definition = gateway._gateway.tools["synthetic__echo"].definition
    protected_metadata = {item.value for item in gateway.forbidden_publication}
    assert definition.description and definition.description in protected_metadata
    assert set(definition.input_schema["properties"]) <= protected_metadata

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            assert client.protocol_version == "2026-07-28"
            listing = await client.list_tools()
            assert [tool.name for tool in listing.tools] == ["synthetic__echo"]
            assert listing.tools[0].description == tool_policy("echo")["description"]
            assert listing.tools[0].input_schema == tool_policy("echo")["input_schema"]
            for _ in range(2):
                response = await client.call_tool("synthetic__echo", {"text": "controlled result"})
                assert response.content[0].text == "controlled result"
            denied = await client.call_tool(
                "synthetic__echo", {"text": "controlled protected phrase"}
            )
            assert denied.is_error
            assert denied.content[0].text == "federation_unavailable"

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__echo"]
    assert receipt["schema"] == "ocr.federation/v2"
    assert counts["attempted"] == 3
    assert counts["completed"] == 2
    assert counts["denied"] == counts["dlp_rejected"] == counts["cache_hits"] == 1
    assert counts["dlp_gates"]["arguments"]["forbidden"] == 1
    assert sum(counts["dlp_gates"]["result"].values()) == 0
    assert ForbiddenValue("controlled result", "external_context") in gateway.forbidden_publication
    assert "controlled protected phrase" not in json.dumps(receipt)
    assert not endpoint.parent.exists()
    assert gateway.close() == receipt


def test_actual_sdk_single_flight_counts_each_waiter() -> None:
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            results = await asyncio.gather(
                *(
                    client.call_tool(
                        "synthetic__echo", {"text": "shared controlled result", "delay": 0.1}
                    )
                    for _ in range(3)
                )
            )
            assert all(result.content[0].text == "shared controlled result" for result in results)

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__echo"]
    assert counts["attempted"] == counts["completed"] == 3
    assert counts["single_flight"] == 2


@pytest.mark.parametrize("dlp_enabled", [True, False])
def test_cross_server_result_egress_is_denied_without_blocking_source_reuse(
    dlp_enabled: bool,
) -> None:
    value = registry_value()
    value["servers"]["other"] = {
        "transport": dict(value["servers"]["synthetic"]["transport"]),
        "tools": {"echo": tool_policy("echo")},
    }
    gateway = start_gateway(
        parse_registry(json.dumps(value)),
        environment={},
        run_id="a" * 32,
        dlp_enabled=dlp_enabled,
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            learned = "controlled upstream result material"
            shared = await asyncio.gather(
                *(
                    client.call_tool("synthetic__echo", {"text": learned, "delay": 0.1})
                    for _ in range(2)
                )
            )
            assert all(result.content[0].text == learned for result in shared)
            assert not (
                await client.call_tool("synthetic__echo", {"text": learned, "delay": 0.1})
            ).is_error

            assert not (
                await client.call_tool("other__echo", {"text": "independent controlled input"})
            ).is_error
            assert (await client.call_tool("other__echo", {"text": learned})).is_error

            assert not (await client.call_tool("synthetic__echo", {"text": "id"})).is_error
            assert not (await client.call_tool("other__echo", {"text": "candidate"})).is_error
            assert (await client.call_tool("other__echo", {"text": "id"})).is_error

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    source = receipt["tools"]["synthetic__echo"]
    destination = receipt["tools"]["other__echo"]
    assert source["attempted"] == source["completed"] == 4
    assert source["cache_hits"] == 1
    assert source["single_flight"] == 1
    assert destination["attempted"] == 4
    assert destination["completed"] == destination["denied"] == 2
    assert destination["dlp_rejected"] == 2
    assert destination["dlp_gates"]["arguments"]["forbidden"] == 2


def test_missing_tool_fails_before_gateway_is_returned() -> None:
    value = registry_value()
    value["servers"]["synthetic"]["tools"] = {"missing": tool_policy("missing")}
    with pytest.raises(FederationError, match="inventory_invalid"):
        start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)


def test_dlp_disabled_relay_preserves_exact_result_provenance_and_admits_unrelated_inputs() -> None:
    value = registry_value()
    value["servers"]["other"] = {
        "transport": dict(value["servers"]["synthetic"]["transport"]),
        "tools": {"echo": tool_policy("echo")},
    }
    gateway = start_gateway(
        parse_registry(json.dumps(value)), environment={}, run_id="a" * 32, dlp_enabled=False
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            for learned in ("controlled\u0001text", "***", ""):
                result = await client.call_tool("synthetic__echo", {"text": learned})
                assert not result.is_error and result.content[0].text == learned
                assert (await client.call_tool("other__echo", {"text": learned})).is_error

            raw_excerpt = "sample evidence fragment"
            raw = f"Synthetic prefix.\u0001{raw_excerpt} with a suffix."
            returned = await client.call_tool("synthetic__echo", {"text": raw})
            assert not returned.is_error and returned.content[0].text == raw
            copied = await client.call_tool("other__echo", {"text": raw_excerpt})
            assert copied.is_error

            long_text = "x" * (16 * 1024)
            assert not (await client.call_tool("synthetic__echo", {"text": long_text})).is_error
            independent = "y" * (4 * 1024)
            returned = await client.call_tool("other__echo", {"text": independent})
            assert not returned.is_error and returned.content[0].text == independent
            excerpt = f"prose with an excerpt **{long_text[:24].upper()}**"
            assert (await client.call_tool("other__echo", {"text": excerpt})).is_error

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    destination = receipt["tools"]["other__echo"]
    assert destination["completed"] == 1
    assert destination["dlp_gates"]["arguments"]["forbidden"] == 5
    assert destination["dlp_gates"]["arguments"]["limit"] == 0


def test_queued_call_rechecks_result_provenance_before_peer_dispatch() -> None:
    value = registry_value()
    value["servers"]["other"] = {
        "transport": dict(value["servers"]["synthetic"]["transport"]),
        "tools": {"echo": tool_policy("echo")},
    }
    gateway = start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)
    assert gateway._gateway is not None and gateway._loop is not None
    runtime = gateway._gateway
    loop = gateway._loop
    queued = threading.Event()

    class PausedFirstAcquire(asyncio.Semaphore):
        def __init__(self) -> None:
            super().__init__(4)
            self.resume = asyncio.Event()

        async def acquire(self) -> bool:
            if not queued.is_set():
                queued.set()
                await self.resume.wait()
            return await super().acquire()

    limiter = PausedFirstAcquire()
    loop.call_soon_threadsafe(setattr, runtime, "semaphore", limiter)

    async def exercise() -> None:
        material = "Controlled queued result text"
        async with relay_client(gateway) as client:
            pending = asyncio.create_task(client.call_tool("other__echo", {"text": material}))
            try:
                assert await asyncio.to_thread(queued.wait, 5)
                learned = await client.call_tool("synthetic__echo", {"text": material})
                assert not learned.is_error and learned.content[0].text == material
                wire_requests = runtime.budget.requests
            finally:
                loop.call_soon_threadsafe(limiter.resume.set)
            assert (await pending).is_error
            assert runtime.budget.requests == wire_requests

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    destination = receipt["tools"]["other__echo"]
    assert destination["attempted"] == destination["denied"] == 1
    assert destination["dlp_gates"]["arguments"]["forbidden"] == 1


@pytest.mark.parametrize("key", ["revision", "version", "comments", "status"])
def test_unused_input_schema_preserves_unrelated_review(key: str) -> None:
    value = registry_value()
    schema = value["servers"]["synthetic"]["tools"]["echo"]["input_schema"]
    schema["properties"] = {key: {"type": "string"}}
    schema["required"] = [key]
    gateway = start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)
    assert gateway.close()["tools"]["synthetic__echo"]["attempted"] == 0

    payload = {
        "status": "success",
        "comments": [{"content": f"The {key} value is wrong."}],
        "warnings": [],
    }
    projected, receipt, filtered = review_runner._publication_projection(
        payload, forbidden=gateway.forbidden_publication, allowed_tools=frozenset()
    )
    assert projected == payload
    assert not filtered and receipt == {"schema": "ocr.publication/v2", "state": "passed"}


def test_delivered_text_protects_a_word_previously_seen_only_in_the_schema() -> None:
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32
    )
    payload = {"status": "success", "comments": [{"content": "The text is truncated."}]}

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            for value in ("unrelated result", "text", "text"):
                response = await client.call_tool("synthetic__echo", {"text": value})
                assert response.content[0].text == value
                projected, receipt, filtered = review_runner._publication_projection(
                    payload, forbidden=gateway.forbidden_publication, allowed_tools=frozenset()
                )
                if value == "text":
                    assert filtered and projected["comments"] == []
                    assert receipt["source_attribution"]["counts"]["external_context"] == 1
                else:
                    assert not filtered and projected == payload

    try:
        asyncio.run(exercise())
    finally:
        counts = gateway.close()["tools"]["synthetic__echo"]
    assert counts["completed"] == 3 and counts["cache_hits"] == 1


def test_publication_dlp_protects_short_schema_keys_as_tokens() -> None:
    value = registry_value()
    schema = value["servers"]["synthetic"]["tools"]["echo"]["input_schema"]
    schema["properties"] = {"id": {"type": "string"}}
    schema["required"] = ["id"]
    gateway = start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)
    assert gateway.close()["tools"]["synthetic__echo"]["attempted"] == 0

    safe = {"path": "src/sample.py", "line": 1, "content": "Handle valid input here."}
    copied = {"path": "src/sample.py", "line": 2, "content": "Preserve the `id` value here."}
    projected, publication, filtered = review_runner._publication_projection(
        {"status": "success", "comments": [safe, copied]},
        forbidden=gateway.forbidden_publication,
        allowed_tools=frozenset(),
    )
    assert filtered and projected["comments"] == [safe]
    attribution = publication["source_attribution"]
    assert isinstance(attribution, dict) and attribution["counts"]["external_context"] >= 1


@pytest.mark.parametrize("field", ["description", "input_schema"])
def test_registry_requires_operator_owned_interface_fields(field: str) -> None:
    """Reject policies that would delegate any model-interface field to the upstream."""
    value = registry_value()
    del value["servers"]["synthetic"]["tools"]["echo"][field]
    with pytest.raises(FederationError, match="registry_invalid"):
        parse_registry(json.dumps(value))


@pytest.mark.parametrize("invalid_field", ["input_schema", "description"])
def test_operator_interfaces_are_checked_before_any_peer_opens(
    monkeypatch: pytest.MonkeyPatch, invalid_field: str
) -> None:
    from ocr_toolkit.federation import gateway as module

    opened: list[str] = []

    def observe_transport(spec: Any, *_args: Any) -> None:
        opened.append(spec.name)

    monkeypatch.setattr(module, "stdio_transport", observe_transport)
    value = registry_value()
    tools = {"echo": tool_policy("echo")}
    if invalid_field == "input_schema":
        tools["echo"]["input_schema"]["additionalProperties"] = True
        reason = "schema_invalid"
    else:
        tools["echo"]["description"] = "Contact person@example.test"
        reason = "dlp_rejected"
    value["servers"]["zinvalid"] = {
        "transport": dict(value["servers"]["synthetic"]["transport"]),
        "tools": tools,
    }
    with pytest.raises(FederationError, match=reason):
        start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)
    assert not opened


def test_schema_rejection_preserves_closed_stage_through_gateway_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ocr_toolkit.federation.gateway import Gateway

    async def reject_schema(self: Gateway, _stack: Any) -> None:
        raise FederationError("dlp_rejected", boundary="schema", detector="pii")

    monkeypatch.setattr(Gateway, "prepare", reject_schema)
    with pytest.raises(FederationError, match="dlp_rejected") as captured:
        start_gateway(parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32)
    assert (captured.value.boundary, captured.value.detector) == ("schema", "pii")


def test_stdio_child_receives_only_explicit_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SYNTHETIC_UNSELECTED", "synthetic-parent-value")
    value = registry_value()
    value["servers"]["synthetic"]["transport"]["env_from"] = {"SELECTED_VALUE": "SYNTHETIC_SOURCE"}
    value["servers"]["synthetic"]["tools"] = {"environment_probe": tool_policy("environment_probe")}
    gateway = start_gateway(
        parse_registry(json.dumps(value)),
        environment={
            "SYNTHETIC_SOURCE": "synthetic-selected-value",
            "SYNTHETIC_UNSELECTED": "synthetic-parent-value",
        },
        run_id="a" * 32,
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            result = await client.call_tool("synthetic__environment_probe", {})
            assert result.content[0].text == "isolated"

    try:
        asyncio.run(exercise())
    finally:
        assert gateway.close()["tools"]["synthetic__environment_probe"]["completed"] == 1


def test_upstream_response_admission_is_atomic_and_rejections_are_not_cached() -> None:
    value = registry_value()
    value["servers"]["synthetic"]["tools"] = {"response_probe": tool_policy("response_probe")}
    gateway = start_gateway(
        parse_registry(json.dumps(value)),
        environment={},
        forbidden=("controlled protected response",),
        run_id="a" * 32,
    )

    discovery_material = gateway.forbidden_publication

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            for kind in ("items", "image", "oversized", "protected", "protected"):
                result = await client.call_tool("synthetic__response_probe", {"kind": kind})
                assert result.is_error
                assert result.content[0].text == "federation_unavailable"

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__response_probe"]
    assert counts["attempted"] == 5
    assert counts["completed"] == counts["cache_hits"] == 0
    assert counts["dlp_rejected"] == 2
    assert counts["oversized"] == 1
    assert counts["dlp_gates"]["result"]["forbidden"] == 2
    assert sum(counts["dlp_gates"]["arguments"].values()) == 0
    assert gateway.forbidden_publication == discovery_material


def test_result_rejection_and_structured_provenance_are_independent() -> None:
    value = registry_value()
    value["servers"]["synthetic"]["tools"] = {"response_probe": tool_policy("response_probe")}
    gateway = start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            for kind in ("contact", "clean", "structured"):
                response = await client.call_tool("synthetic__response_probe", {"kind": kind})
                assert response.is_error is (kind == "contact")
                if kind == "structured":
                    assert response.structured_content == {
                        "controlled structured key": "controlled structured value"
                    }

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__response_probe"]
    assert counts["attempted"] == 3
    assert counts["completed"] == 2
    assert counts["denied"] == counts["dlp_rejected"] == 1
    assert counts["dlp_gates"]["result"]["pii"] == 1
    assert "person@example.test" not in json.dumps(receipt)
    assert {
        "controlled structured key",
        "controlled structured value",
    } <= {item.value for item in gateway.forbidden_publication}


def test_cached_return_still_consumes_delivery_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    import ocr_toolkit.federation.gateway as module

    monkeypatch.setattr(module, "DELIVERY_BYTES", 1024)
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            first = await client.call_tool("synthetic__echo", {"text": "x" * 300})
            assert not first.is_error
            second = await client.call_tool("synthetic__echo", {"text": "x" * 300})
            assert second.is_error

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__echo"]
    assert counts["attempted"] == 2
    assert counts["completed"] == counts["denied"] == counts["cache_hits"] == 1


def test_empty_registry_and_secret_resolution_are_closed() -> None:
    gateway = start_gateway(
        parse_registry('{"version":3,"servers":{}}'), environment={}, run_id="a" * 32
    )
    assert gateway.aliases == ()
    assert gateway.close()["tools"] == {}
    value = registry_value()
    value["servers"]["synthetic"]["transport"]["env_from"] = {"SYNTHETIC_VALUE": "SYNTHETIC_SECRET"}
    with pytest.raises(FederationError, match="secret_missing"):
        start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)


@pytest.mark.parametrize("run_id", ["", "synthetic_run", "A" * 32, "g" * 32, "a" * 31, "a" * 33])
def test_gateway_rejects_unbound_run_identity(run_id: str) -> None:
    with pytest.raises(FederationError, match="registry_invalid"):
        start_gateway(parse_registry('{"version":3,"servers":{}}'), environment={}, run_id=run_id)


def test_gateway_rejects_a_manually_constructed_legacy_registry() -> None:
    with pytest.raises(FederationError, match="registry_invalid"):
        start_gateway(Registry((), version=2), environment={}, run_id="a" * 32)


def test_call_overflow_bounds_counters_and_blocks_finalization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ocr_toolkit.federation.gateway as module

    monkeypatch.setattr(module, "MAX_CALLS", 2)
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            for _ in range(2):
                assert not (
                    await client.call_tool("synthetic__echo", {"text": "controlled"})
                ).is_error
            assert (await client.call_tool("synthetic__echo", {"text": "controlled"})).is_error

    try:
        asyncio.run(exercise())
    finally:
        with pytest.raises(FederationError, match="cleanup_failed"):
            gateway.close()
    assert gateway._gateway is not None
    assert gateway._gateway.counts["synthetic__echo"]["attempted"] == 2


def test_disabled_dlp_passes_protected_content_but_preserves_schema_and_origin_gates() -> None:
    protected = "controlled protected phrase"
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())),
        environment={},
        forbidden=(protected,),
        run_id="a" * 32,
        dlp_enabled=False,
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            admitted = await client.call_tool("synthetic__echo", {"text": protected})
            assert admitted.content[0].text == protected
            assert (
                await client.call_tool(
                    "synthetic__echo", {"text": "https://foreign.invalid/record"}
                )
            ).is_error
            assert (await client.call_tool("synthetic__echo", {"text": "x" * 32768})).is_error

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__echo"]
    assert counts["completed"] == 1
    assert counts["denied"] == 2
    assert counts["dlp_rejected"] == 0


@pytest.mark.parametrize("change", ["old", "extra", "alias", "relative", "https_local_only"])
def test_registry_rejects_unknown_or_ambiguous_authority(change: str) -> None:
    value = registry_value()
    profile = "local"
    if change == "old":
        value["version"] = 2
    elif change == "extra":
        value["overrides"] = {}
    elif change == "alias":
        value["servers"]["synthetic"]["tools"] = {"bad__name": {}}
    elif change == "relative":
        value["servers"]["synthetic"]["transport"]["command"] = "python"
    else:
        profile = "gitlab_mr"
    with pytest.raises(FederationError, match="registry_invalid"):
        parse_registry(json.dumps(value), profile=profile)


def test_cancelling_one_waiter_preserves_other_waiter() -> None:
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            first = asyncio.create_task(
                client.call_tool(
                    "synthetic__echo", {"text": "shared controlled result", "delay": 0.3}
                )
            )
            other = asyncio.create_task(
                client.call_tool(
                    "synthetic__echo", {"text": "shared controlled result", "delay": 0.3}
                )
            )
            await asyncio.sleep(0.1)
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            result = await other
            assert result.content[0].text == "shared controlled result"

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__echo"]
    assert counts["attempted"] == 2
    assert counts["completed"] == counts["failed"] == counts["single_flight"] == 1


def test_actual_call_deadline_is_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    import ocr_toolkit.federation.gateway as module

    monkeypatch.setattr(module, "CALL_SECONDS", 0.15)
    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32
    )

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            result = await client.call_tool(
                "synthetic__echo", {"text": "controlled result", "delay": 0.8}
            )
            assert result.is_error

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    counts = receipt["tools"]["synthetic__echo"]
    assert counts["attempted"] == counts["timed_out"] == 1


def test_optional_real_sdk_v1_v2_mixed_run() -> None:
    executable = os.environ.get("OCR_FEDERATION_V1_PYTHON")
    if not executable:
        pytest.skip("SDK v1 qualification uses its own explicit environment")
    value = registry_value()
    value["servers"]["legacy"] = {
        "transport": {
            "type": "stdio",
            "command": executable,
            "args": ["-I", str(PEER.with_name("sdk_v1_peer.py"))],
        },
        "tools": {"echo": tool_policy("echo")},
    }
    gateway = start_gateway(parse_registry(json.dumps(value)), environment={}, run_id="a" * 32)
    assert gateway._gateway is not None
    assert gateway._gateway.tools["legacy__echo"].client.protocol_version == "2025-11-25"
    assert gateway._gateway.tools["synthetic__echo"].client.protocol_version == "2026-07-28"

    async def exercise() -> None:
        async with relay_client(gateway) as client:
            for alias in gateway.aliases:
                text = f"Independent input for {alias}"
                result = await client.call_tool(alias, {"text": text})
                assert result.content[0].text == text

    try:
        asyncio.run(exercise())
    finally:
        receipt = gateway.close()
    assert all(counts["completed"] == 1 for counts in receipt["tools"].values())


def test_cache_first_delivery_registers_result_after_the_only_waiter_cancels():
    from mcp import types

    gateway = start_gateway(
        parse_registry(json.dumps(registry_value())), environment={}, run_id="a" * 32
    )
    tool = "synthetic__echo"
    args = {"text": "text", "delay": 0.1}
    payload = {"status": "success", "comments": [{"content": "The text is truncated."}]}

    async def prime_without_delivery():
        server = gateway._gateway
        request = types.CallToolRequestParams(name=tool, arguments=args)
        waiter = asyncio.create_task(server.call_tool(None, request))
        await asyncio.sleep(0)
        (dispatch,) = server.dispatches.values()
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        await dispatch
        assert server.cache and server.counts[tool]["completed"] == 0

    async def receive():
        async with relay_client(gateway) as client:
            response = await client.call_tool(tool, args)
            assert response.content[0].text == "text"

    try:
        asyncio.run_coroutine_threadsafe(prime_without_delivery(), gateway._loop).result(timeout=10)
        before, _, filtered = review_runner._publication_projection(
            payload, forbidden=gateway.forbidden_publication, allowed_tools=frozenset()
        )
        assert not filtered and before == payload
        asyncio.run(receive())
        after, receipt, filtered = review_runner._publication_projection(
            payload, forbidden=gateway.forbidden_publication, allowed_tools=frozenset()
        )
        assert filtered and not after["comments"]
        assert receipt["source_attribution"]["counts"]["external_context"] == 1
    finally:
        counts = gateway.close()["tools"][tool]
    assert counts["cache_hits"] == counts["completed"] == counts["failed"] == 1
