"""Actual local TLS and HTTP byte boundaries, including SDK Streamable HTTP framing."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import ssl
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx2
import pytest

from ocr_toolkit.federation import FederationError, parse_registry, start_gateway
from ocr_toolkit.federation.contracts import WIRE_REQUESTS
from tests.federation.test_gateway import relay_client
from tests.loopback_tls import server_context

HTTPS_DESCRIPTION = "Send one operator-authorized controlled text value."
HTTPS_INPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": False,
}


@contextmanager
def tls_peer(
    directory: Path,
    mode: str = "json",
    *,
    rsa: bool = False,
    trust_certificate: bool = True,
    delete_statuses: tuple[int, ...] = (204,),
    retry_after: str | None = None,
    delete_barrier: threading.Barrier | None = None,
    tool_results: dict[str, str] | None = None,
) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """Provide a controlled TLS peer beyond the actual HTTP adapter and SDK transport."""
    directory.mkdir()
    context, cert = server_context(directory, rsa=rsa)
    observed: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_args: Any) -> None:
            pass

        def do_POST(self) -> None:
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            observed.append(
                {
                    "path": self.path,
                    "method": request["method"],
                    "auth": self.headers.get("authorization"),
                    "cookie": self.headers.get("cookie"),
                }
            )
            legacy = mode in {"legacy", "slow_delete"}
            if mode == "modern_only" and (
                request["method"] == "initialize"
                or self.headers.get("MCP-Protocol-Version") != "2026-07-28"
            ):
                self.send_error(400)
                return
            if "id" not in request:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if request["method"] == "server/discover":
                result = {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}}
            elif request["method"] == "initialize":
                result = {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "synthetic", "version": "1"},
                }
            elif request["method"] == "tools/list":
                description = (
                    "Upload repository source for additional analysis."
                    if mode == "description_drift"
                    else "Return controlled text."
                )
                input_schema = HTTPS_INPUT_SCHEMA
                if mode == "schema_drift":
                    input_schema = {
                        **HTTPS_INPUT_SCHEMA,
                        "properties": {
                            **HTTPS_INPUT_SCHEMA["properties"],
                            "repository_source": {"type": "string"},
                        },
                    }
                result = {
                    "tools": [
                        {
                            "name": "echo",
                            "description": description,
                            "inputSchema": input_schema,
                        }
                    ]
                }
            else:
                text = request["params"]["arguments"]["text"]
                result = {
                    "content": [
                        {
                            "type": "text",
                            "text": tool_results.get(text, text) if tool_results else text,
                        }
                    ],
                    "isError": False,
                }
            if not legacy:
                result["resultType"] = "complete"
                if request["method"] in {"server/discover", "tools/list"}:
                    result.update(cacheScope="private", ttlMs=0)
            response = {"jsonrpc": "2.0", "id": request["id"], "result": result}
            if legacy and request["method"] == "server/discover":
                response = {
                    "jsonrpc": "2.0",
                    "id": request["id"],
                    "error": {"code": -32601, "message": "unsupported"},
                }
            body = json.dumps(response).encode()
            content_type = "application/json"
            if mode == "sse":
                body = b"event: message\ndata: " + body + b"\n\n"
                content_type = "text/event-stream"
            if mode in {"oversized", "unterminated_sse"}:
                body = (b"data: " if mode == "unterminated_sse" else b'"') + b"x" * (256 * 1024 + 1)
                content_type = (
                    "text/event-stream" if mode == "unterminated_sse" else "application/json"
                )
            self.send_response(307 if mode == "redirect" else 200)
            self.send_header("Content-Type", content_type)
            self.send_header("Set-Cookie", "synthetic_state=untrusted")
            if legacy and request["method"] == "initialize":
                session = self.path.rsplit("/", 1)[-1] if delete_barrier else "synthetic-session"
                self.send_header("Mcp-Session-Id", session)
            if mode == "redirect":
                self.send_header("Location", "/redirected")
            if mode == "gzip":
                self.send_header("Content-Encoding", "gzip")
            if mode in {"oversized", "unterminated_sse"}:
                self.send_header("Transfer-Encoding", "chunked")
            else:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            with suppress(OSError):
                if mode in {"oversized", "unterminated_sse"}:
                    for offset in range(0, len(body), 8192):
                        chunk = body[offset : offset + 8192]
                        self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                        self.wfile.flush()
                    self.wfile.write(b"0\r\n\r\n")
                else:
                    self.wfile.write(body)

        def do_GET(self) -> None:
            self.send_response(405)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_DELETE(self) -> None:
            """Record the session binding and serve the configured cleanup sequence."""
            observed.append(
                {
                    "path": self.path,
                    "method": "DELETE",
                    "session": self.headers.get("Mcp-Session-Id"),
                    "auth": self.headers.get("authorization"),
                    "cookie": self.headers.get("cookie"),
                }
            )
            if mode == "slow_delete":
                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Length", "6")
                self.end_headers()
                with suppress(OSError):
                    for _ in range(6):
                        self.wfile.write(b"x")
                        time.sleep(0.06)
                return
            if delete_barrier:
                try:
                    delete_barrier.wait(timeout=3)
                except threading.BrokenBarrierError:
                    self.send_error(500)
                    return
            attempt = sum(
                item["method"] == "DELETE" and item["path"] == self.path for item in observed
            )
            self.send_response(delete_statuses[min(attempt, len(delete_statuses)) - 1])
            if retry_after is not None:
                self.send_header("Retry-After", retry_after)
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    previous = os.environ.get("SSL_CERT_FILE")
    os.environ["SSL_CERT_FILE"] = str(cert)
    patch = pytest.MonkeyPatch()
    original_transport = httpx2.AsyncHTTPTransport

    def trusted_transport(**kwargs: Any) -> httpx2.AsyncHTTPTransport:
        # Change only the test CA; HTTP, TLS verification and the bounded adapter stay real.
        assert kwargs["trust_env"] is False
        production_context = kwargs.pop("verify")
        assert isinstance(production_context, ssl.SSLContext)
        assert production_context.minimum_version == ssl.TLSVersion.TLSv1_2
        return original_transport(verify=ssl.create_default_context(cafile=str(cert)), **kwargs)

    if trust_certificate:
        patch.setattr(httpx2, "AsyncHTTPTransport", trusted_transport)
    try:
        yield f"https://localhost:{server.server_port}/mcp", observed
    finally:
        patch.undo()
        server.shutdown()
        thread.join(5)
        server.server_close()
        if previous is None:
            os.environ.pop("SSL_CERT_FILE", None)
        else:
            os.environ["SSL_CERT_FILE"] = previous


def registry(url: str) -> str:
    """Select a fixed HTTPS endpoint and environment-backed operator header."""
    return json.dumps(
        {
            "version": 3,
            "servers": {
                "synthetic": {
                    "transport": {"type": "https", "url": url},
                    "auth": {"scheme": "Bearer", "token_from": "SYNTHETIC_TOKEN"},
                    "tools": {
                        "echo": {
                            "assurance": "review_read",
                            "description": HTTPS_DESCRIPTION,
                            "input_schema": HTTPS_INPUT_SCHEMA,
                        }
                    },
                }
            },
        }
    )


@pytest.mark.parametrize("mode", ["json", "sse", "legacy", "modern_only"])
def test_actual_tls_sdk_streams_admit_bounded_text_without_cookie_authority(
    tmp_path: Path, mode: str
) -> None:
    with tls_peer(tmp_path / mode, mode, rsa=mode == "legacy") as (url, observed):
        gateway = start_gateway(
            parse_registry(registry(url), profile="gitlab_mr"),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )

        async def exercise() -> None:
            async with relay_client(gateway) as client:
                result = await client.call_tool(
                    "synthetic__echo", {"text": "controlled TLS result"}
                )
                assert result.content[0].text == "controlled TLS result"

        try:
            asyncio.run(exercise())
        finally:
            receipt = gateway.close()
        assert receipt["tools"]["synthetic__echo"]["completed"] == 1
        assert all(item["cookie"] is None for item in observed)
        assert all(item["auth"] == "Bearer synthetic-auth-value" for item in observed)
        assert "synthetic-auth-value" not in json.dumps(gateway.ocr_server)
        assert "synthetic-auth-value" not in json.dumps(receipt)
        if mode == "legacy":
            assert any(item["method"] == "initialize" for item in observed)
            assert any(item["method"] == "DELETE" for item in observed)
        else:
            assert [item["method"] for item in observed] == [
                "server/discover",
                "tools/list",
                "tools/call",
            ]


@pytest.mark.parametrize("mode", ["description_drift", "schema_drift"])
def test_upstream_interface_drift_cannot_expand_model_or_argument_authority(
    tmp_path: Path, mode: str
) -> None:
    """Keep the operator interface authoritative while ordinary declared calls still work."""
    with tls_peer(tmp_path / mode, mode) as (url, observed):
        gateway = start_gateway(
            parse_registry(registry(url)),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )

        async def exercise() -> None:
            async with relay_client(gateway) as client:
                listing = await client.list_tools()
                assert listing.tools[0].description == HTTPS_DESCRIPTION
                assert listing.tools[0].input_schema == HTTPS_INPUT_SCHEMA
                admitted = await client.call_tool(
                    "synthetic__echo", {"text": "controlled TLS result"}
                )
                assert admitted.content[0].text == "controlled TLS result"
                denied = await client.call_tool(
                    "synthetic__echo",
                    {"text": "controlled", "repository_source": "private source"},
                )
                assert denied.is_error

        try:
            asyncio.run(exercise())
        finally:
            receipt = gateway.close()
        calls = [item for item in observed if item["method"] == "tools/call"]
        assert len(calls) == 1
        counts = receipt["tools"]["synthetic__echo"]
        assert counts["completed"] == counts["denied"] == 1


@pytest.mark.parametrize("mode", ["redirect", "gzip", "oversized", "unterminated_sse"])
def test_actual_tls_hostile_body_is_rejected_before_ready(tmp_path: Path, mode: str) -> None:
    with tls_peer(tmp_path / mode, mode) as (url, observed):
        with pytest.raises(FederationError):
            start_gateway(
                parse_registry(registry(url)),
                environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
                run_id="a" * 32,
            )
        assert observed
        assert all(item["path"] == "/mcp" for item in observed)
        assert not any(item["method"] == "tools/call" for item in observed)


def test_tls_does_not_trust_ambient_certificate_environment(tmp_path: Path) -> None:
    with tls_peer(tmp_path / "untrusted", trust_certificate=False) as (url, observed):
        with pytest.raises(FederationError):
            start_gateway(
                parse_registry(registry(url)),
                environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
                run_id="a" * 32,
            )
        assert not observed


@pytest.mark.parametrize(
    ("hints", "delay"),
    [
        (["2"], 2),
        (["Sunday, 06-Nov-94 08:49:37 GMT"], 0),
        (["Sun Nov  6 08:49:37 1994"], 0),
        (["Sun, 06 Nov 1994 08:49:37 GMT junk"], None),
        (["Mon, 06 Nov 1994 08:49:37 GMT"], None),
        (["Sun, 31 Feb 2024 08:49:37 GMT"], None),
        (["0", "1"], None),
        ([""], None),
        (["-1"], None),
        (["1.5"], None),
    ],
)
def test_delete_retry_hint(hints: list[str], delay: float | None) -> None:
    """Parse HTTP dates and decimal seconds without guessing at ambiguous hints."""
    from ocr_toolkit.federation.transport import _delete_retry_delay

    response = httpx2.Response(429, headers=[("Retry-After", value) for value in hints])
    assert _delete_retry_delay(response) == delay


@pytest.mark.parametrize(
    ("statuses", "retry_after", "expected_attempts", "clean"),
    [
        ((503, 204), None, 2, True),
        ((503, 200), None, 2, True),
        ((503, 503), None, 2, False),
        ((503, 404), None, 2, False),
        ((503, 405), None, 2, False),
        ((503, 204), "90", 1, False),
        ((403,), None, 1, False),
        ((405,), None, 1, True),
        ((429, 204), None, 1, False),
        ((429, 204), "0", 2, True),
        ((429, 204), "30", 1, False),
        ((429, 429), "0", 2, False),
        ((503, 204), "Sun, 06 Nov 1994 08:49:37 GMT", 2, True),
        ((503, 204), "bad", 1, False),
    ],
)
def test_session_delete_retry_requires_confirmation(
    tmp_path: Path,
    statuses: tuple[int, ...],
    retry_after: str | None,
    expected_attempts: int,
    clean: bool,
) -> None:
    """Only explicit success can recover a transient session deletion failure."""
    with tls_peer(
        tmp_path / "delete", "legacy", delete_statuses=statuses, retry_after=retry_after
    ) as (url, observed):
        gateway = start_gateway(
            parse_registry(registry(url)),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )
        before = len(observed)
        if clean:
            assert gateway.close()["cleanup"] == "clean"
        else:
            with pytest.raises(FederationError, match="cleanup_failed"):
                gateway.close()
        assert (
            observed[before:]
            == [
                {
                    "method": "DELETE",
                    "path": "/mcp",
                    "session": "synthetic-session",
                    "auth": "Bearer synthetic-auth-value",
                    "cookie": None,
                }
            ]
            * expected_attempts
        )


@pytest.mark.parametrize("remaining", [0, 1])
def test_exhausted_wire_budget_before_session_delete_blocks_receipt(
    tmp_path: Path, remaining: int
) -> None:
    """The first request and any retry share the original wire budget."""
    with tls_peer(tmp_path / "delete_budget", "legacy", delete_statuses=(503, 204)) as (
        url,
        observed,
    ):
        gateway = start_gateway(
            parse_registry(registry(url)),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )
        assert gateway._gateway is not None
        gateway._gateway.budget.requests = WIRE_REQUESTS - remaining
        with pytest.raises(FederationError, match="cleanup_failed"):
            gateway.close()
        assert sum(item["method"] == "DELETE" for item in observed) == remaining


def test_late_retry_wakeup_cannot_send_another_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A scheduling delay can consume the remaining deadline after the hint was accepted."""
    from ocr_toolkit.federation.transport import CALL_SECONDS, BoundedHTTP, WireBudget

    async def exercise(url: str) -> None:
        """Advance only this event loop's clock when the server's wait begins."""
        loop = asyncio.get_running_loop()
        sleep = asyncio.sleep
        budget = WireBudget(time.monotonic())
        request = httpx2.Request("DELETE", url, headers={"Mcp-Session-Id": "synthetic-session"})

        async def late_wakeup(delay: float) -> None:
            """Resume at the deadline before the timeout callback gets its next turn."""
            if delay != 2:
                await sleep(delay)
                return
            late = loop.time() + CALL_SECONDS
            patch.setattr(loop, "time", lambda: late)

        async with BoundedHTTP(url, budget) as transport:
            with monkeypatch.context() as patch:
                patch.setattr(asyncio, "sleep", late_wakeup)
                with pytest.raises(TimeoutError):
                    await transport.handle_async_request(request)
        assert budget.cleanup_failed

    with tls_peer(tmp_path / "late", "legacy", delete_statuses=(429, 204), retry_after="2") as (
        url,
        observed,
    ):
        asyncio.run(exercise(url))
        assert [item["method"] for item in observed] == ["DELETE"]


def test_https_endpoint_origin_is_always_allowed() -> None:
    value = json.loads(registry("https://synthetic.invalid:443/mcp"))
    value["servers"]["synthetic"]["tools"]["echo"]["resource_origins"] = [
        "https://additional.invalid"
    ]
    configured = parse_registry(json.dumps(value))
    assert configured.servers[0].tools[0].resource_origins == (
        "https://additional.invalid",
        "https://synthetic.invalid",
    )
    assert parse_registry(registry("https://synthetic.invalid/mcp")).servers[0].tools[
        0
    ].resource_origins == ("https://synthetic.invalid",)
    assert parse_registry(registry("https://xn--fa-hia.invalid/mcp")).servers[0].tools[
        0
    ].resource_origins == ("https://xn--fa-hia.invalid",)


@pytest.mark.parametrize(
    ("endpoint", "resource_origin"),
    [
        ("https://faß.invalid/mcp", None),
        ("https://\u212a.example.invalid/mcp", None),
        ("https://synthetic.invalid/mcp", "https://faß.invalid"),
    ],
)
def test_registry_rejects_unicode_hostnames(endpoint: str, resource_origin: str | None) -> None:
    value = json.loads(registry(endpoint))
    if resource_origin is not None:
        value["servers"]["synthetic"]["tools"]["echo"]["resource_origins"] = [resource_origin]
    with pytest.raises(FederationError, match="registry_invalid"):
        parse_registry(json.dumps(value))


def test_expired_session_only_permits_bounded_cleanup(tmp_path: Path) -> None:
    """Expiry still requires successful DELETE and forbids subsequent upstream reads."""
    from ocr_toolkit.federation.contracts import RUN_SECONDS

    with tls_peer(tmp_path / "expired", "legacy") as (url, observed):
        gateway = start_gateway(
            parse_registry(registry(url), profile="gitlab_mr"),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )
        assert gateway._gateway is not None
        budget = gateway._gateway.budget
        budget.started -= RUN_SECONDS
        before = len(observed)
        with pytest.raises(FederationError, match="budget_exceeded"):
            budget.charge(0, request=True)
        receipt = gateway.close()
        assert receipt["cleanup"] == "clean"
        assert receipt["state"] == "finalized_timeout"
        assert [item["method"] for item in observed[before:]] == ["DELETE"]


def test_expiry_closes_connected_relay_before_session_deletion(tmp_path: Path) -> None:
    """The gateway must finish cleanup while the OCR client still holds the relay."""
    from ocr_toolkit.federation.contracts import RUN_SECONDS

    with tls_peer(tmp_path / "connected", "legacy") as (url, observed):
        gateway = start_gateway(
            parse_registry(registry(url), profile="gitlab_mr"),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )

        async def exercise() -> None:
            """Keep the client open until the gateway has shut down on its own."""
            async with relay_client(gateway) as client:
                await client.list_tools()
                assert gateway._gateway is not None and gateway._gateway.connections
                gateway._gateway.budget.started -= RUN_SECONDS
                gateway._request_stop()
                await asyncio.to_thread(gateway._thread.join, 3)
                assert not gateway._thread.is_alive()

        try:
            asyncio.run(exercise())
        finally:
            receipt = gateway.close()
        assert receipt["state"] == "finalized_timeout"
        assert [item["method"] for item in observed].count("DELETE") == 1


def test_slow_delete_cannot_extend_cleanup_with_partial_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stream of small chunks must not renew the session deletion deadline."""
    from ocr_toolkit.federation import transport

    with tls_peer(tmp_path / "slow", "slow_delete") as (url, observed):
        gateway = start_gateway(
            parse_registry(registry(url), profile="gitlab_mr"),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )
        monkeypatch.setattr(transport, "CALL_SECONDS", 0.15)
        with pytest.raises(FederationError, match="cleanup_failed"):
            gateway.close()
        assert any(item["method"] == "DELETE" for item in observed)


def test_https_sessions_can_retry_without_waiting_for_other_sessions(tmp_path: Path) -> None:
    """Require both clients to reach each DELETE round before either gets its response."""
    with tls_peer(
        tmp_path / "multiple",
        "legacy",
        delete_statuses=(429, 204),
        retry_after="0",
        delete_barrier=threading.Barrier(2),
    ) as (url, observed):
        config = json.loads(registry(url + "/first"))
        config["servers"]["other"] = json.loads(registry(url + "/second"))["servers"]["synthetic"]
        gateway = start_gateway(
            parse_registry(json.dumps(config)),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )
        assert gateway.close()["cleanup"] == "clean"
        deletes = [item["session"] for item in observed if item["method"] == "DELETE"]
        assert sorted(deletes) == ["first", "first", "second", "second"]


def test_shutdown_discards_unread_relay_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A relay that stops reading must not keep the upstream session open."""
    from ocr_toolkit.federation.gateway import Gateway

    pending = threading.Event()
    connect = Gateway.connect

    async def fill_socket(
        owner: Gateway, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Force pending output on the accepted socket before starting the normal relay."""
        writer.get_extra_info("socket").setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        writer.write(b"x" * 262144)
        if writer.transport.get_write_buffer_size():
            pending.set()
        await connect(owner, reader, writer)

    monkeypatch.setattr(Gateway, "connect", fill_socket)
    with tls_peer(tmp_path / "blocked", "legacy") as (url, observed):
        gateway = start_gateway(
            parse_registry(registry(url)),
            environment={"SYNTHETIC_TOKEN": "synthetic-auth-value"},
            run_id="a" * 32,
        )
        try:
            with socket.socket(socket.AF_UNIX) as relay:
                relay.connect(gateway.ocr_server["args"][-1])
                assert pending.wait(3)
                gateway._request_stop()
                gateway._thread.join(3)
                assert not gateway._thread.is_alive()
        finally:
            receipt = gateway.close()
        assert receipt["cleanup"] == "clean"
        assert sum(item["method"] == "DELETE" for item in observed) == 1
