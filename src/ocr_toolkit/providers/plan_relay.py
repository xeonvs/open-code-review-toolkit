"""One private native plan run, bound to one operator-selected HTTPS endpoint."""

from __future__ import annotations

import asyncio
import hmac
import re
import secrets
import ssl
import threading
from collections import deque
from collections.abc import Iterator
from concurrent.futures import Future
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from email.utils import format_datetime, parsedate_to_datetime
from typing import Any

import httpx2

from ocr_toolkit.analysis_plan import AnalysisPlan
from ocr_toolkit.provider_config import TERMINAL_ENDPOINTS, ProviderConfig
from ocr_toolkit.providers.plan_requests import (
    _MAX_REQUEST,
    project_request,
    qualify_plan_transport,
)

_MAX_RESPONSE = 8_000_000
_CONNECTIONS = 8
_MAX_CALLS = 4096
_MAX_TOTAL = 512_000_000
_UNAVAILABLE = "Analysis plan transport unavailable"
_FRAMING = frozenset(
    {
        "host",
        "content-length",
        "transfer-encoding",
        "connection",
        "content-encoding",
        "accept-encoding",
        "expect",
        "upgrade",
        "trailer",
        "proxy-authorization",
        "cookie",
    }
)


def _retry_headers(headers: httpx2.Headers) -> bytes:
    """Forward only canonical retry controls. Drop ambiguous duplicates."""
    fields = []
    delay = headers.get("retry-after", "")
    if re.fullmatch(r"[0-9]{1,9}", delay):
        fields.append(f"Retry-After: {int(delay)}")
    elif len(delay) == 29 and delay.isascii() and delay.endswith(" GMT"):
        with suppress(ValueError, OverflowError, TypeError):
            if format_datetime(parsedate_to_datetime(delay), usegmt=True) == delay:
                fields.append(f"Retry-After: {delay}")
    retry = headers.get("x-should-retry", "").lower()
    if retry in ("true", "false"):
        fields.append(f"x-should-retry: {retry}")
    return "".join(field + "\r\n" for field in fields).encode("ascii")


@dataclass(slots=True)
class Exchange:
    """Closed observations, in completion order. No request or response content."""

    route: str = "unclassified"
    outcome: str = "request_rejected"
    upstream_status: int | None = None


class PlanRelay:
    """Expose only per-run loopback credentials to the native API client."""

    def __init__(self, provider: ProviderConfig, plan: AnalysisPlan) -> None:
        self.protocol = provider.request_controls.protocol
        self.endpoint = provider.require_inference_endpoint()
        self.model = provider.require_model()
        self.headers = provider.request_headers()
        names = {name.lower() for name in self.headers}
        if (
            names & _FRAMING
            or len(names) != len(self.headers)
            or not self.endpoint.startswith("https://")
            or any(
                not value.isascii() or not value.isprintable() for value in self.headers.values()
            )
        ):
            raise ValueError("Unsupported plan transport settings")
        self.plan = plan
        self._token = secrets.token_hex(32)
        self._root = "" if self.protocol == "anthropic" else "/v1"
        self._path = self._root + TERMINAL_ENDPOINTS[self.protocol]
        self._authority = ""
        self._calls = 0
        self._bytes = 0
        self._active: set[asyncio.Task[Any]] = set()
        self._ready: Future[asyncio.AbstractEventLoop] = Future()
        self._stop = asyncio.Event()
        self._failed = False
        self.delivered = False
        self._submission_digest: str | None = None
        self.exchanges: deque[Exchange] = deque(maxlen=32)
        self.omitted = 0
        self.local_failure = False
        self.provider_bad_request = False
        self.closed = False

    @property
    def rejected_locally(self) -> bool | None:
        """Attribute native HTTP 400 only with one observed source across this run."""
        if self.local_failure == self.provider_bad_request:
            return None
        return self.local_failure

    def native_settings(self) -> dict[str, Any]:
        """Override only the private runtime configuration after provider validation."""
        return {
            "url": f"http://{self._authority}{self._root}",
            "auth_token": self._token,
            "auth_header": "Authorization",
            "extra_headers": {},
        }

    def _admit(self, head: bytes) -> int:
        lines = head.decode("ascii").split("\r\n")
        if lines[0] != f"POST {self._path} HTTP/1.1" or len(lines) > 64:
            raise ValueError
        headers = {}
        for line in lines[1:-2]:
            key, separator, value = line.partition(":")
            key = key.lower()
            if (
                not separator
                or key in headers
                or not re.fullmatch("[a-z0-9-]+", key)
                or not value.isprintable()
            ):
                raise ValueError
            headers[key] = value.strip()
        length = headers.get("content-length", "")
        if (
            headers.get("host") != self._authority
            or not hmac.compare_digest(headers.get("authorization", ""), f"Bearer {self._token}")
            or headers.get("content-type") != "application/json"
            or {"transfer-encoding", "content-encoding", "expect", "upgrade"} & headers.keys()
            or not re.fullmatch("[1-9][0-9]{0,7}", length)
            or int(length) > _MAX_REQUEST
        ):
            raise ValueError
        return int(length)

    async def _forward(
        self, raw: bytes, transport: httpx2.AsyncHTTPTransport, exchange: Exchange
    ) -> tuple[int, bytes, bytes]:
        body, route = project_request(
            raw,
            protocol=self.protocol,
            model=self.model,
            plan=self.plan,
            submission_digest=self._submission_digest,
        )
        exchange.route = route.stage if route else "primary"
        exchange.outcome = "request_limit"
        self._calls += 1
        self._bytes += len(body)
        if self._calls > _MAX_CALLS or self._bytes > _MAX_TOTAL:
            raise ValueError
        exchange.outcome = "transport_failed"
        headers = {"Content-Type": "application/json", "Accept-Encoding": "identity"}
        if self.protocol == "anthropic":
            headers["Anthropic-Version"] = "2023-06-01"
        headers.update(self.headers)
        request = httpx2.Request("POST", self.endpoint, headers=headers, content=body)
        response = await transport.handle_async_request(request)
        try:
            exchange.outcome = "response_rejected"
            exchange.upstream_status = response.status_code
            # Never follow redirections, adopt cookies or echo remote diagnostics.
            if 400 <= response.status_code <= 599:
                exchange.outcome = "provider_error"
                if response.status_code == 400:
                    self.provider_bad_request = True
                return (
                    response.status_code,
                    b'{"error":{"message":"Provider rejected request"}}',
                    _retry_headers(response.headers),
                )
            if (
                response.status_code != 200
                or response.headers.get("content-encoding", "identity").lower() != "identity"
            ):
                raise ValueError
            result = bytearray()
            async for chunk in response.aiter_raw():
                self._bytes += len(chunk)
                if len(result) + len(chunk) > _MAX_RESPONSE or self._bytes > _MAX_TOTAL:
                    raise ValueError
                result.extend(chunk)
            if route is not None and result:
                self._submission_digest = route.submission_digest
                self.delivered = True
            exchange.outcome = "received" if result else "empty"
            return 200, bytes(result), b""
        finally:
            await response.aclose()

    async def _exchange(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        transport: httpx2.AsyncHTTPTransport,
    ) -> None:
        exchange = None
        try:
            try:
                async with asyncio.timeout(10):
                    head = await reader.readuntil(b"\r\n\r\n")
                    raw = await reader.readexactly(self._admit(head))
                exchange = Exchange()
                async with asyncio.timeout(300):
                    status, payload, retry = await self._forward(raw, transport, exchange)
            except Exception:
                # The native client owns retry decisions. A local rejection
                # is terminal. Do not log request data or arbitrary exceptions.
                retry = b""
                status, payload = 400, b'{"error":{"message":"Plan request rejected"}}'
                if exchange is not None:
                    self.local_failure = True
            if exchange is not None:
                if len(self.exchanges) == self.exchanges.maxlen:
                    self.omitted += 1
                self.exchanges.append(exchange)
            writer.write(
                f"HTTP/1.1 {status} Response\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\n".encode()
                + retry
                + b"\r\n"
                + payload
            )
            with suppress(OSError, TimeoutError):
                async with asyncio.timeout(10):
                    await writer.drain()
        finally:
            writer.close()

    async def _serve(self) -> None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        async with httpx2.AsyncHTTPTransport(
            verify=context, trust_env=False, retries=0
        ) as transport:

            def connect(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                if len(self._active) >= _CONNECTIONS or self._stop.is_set():
                    writer.close()
                    return
                task = asyncio.create_task(self._exchange(reader, writer, transport))
                self._active.add(task)
                task.add_done_callback(self._active.discard)

            server = await asyncio.start_server(connect, "127.0.0.1", 0, limit=16_384)
            async with server:
                self._authority = f"127.0.0.1:{server.sockets[0].getsockname()[1]}"
                self._ready.set_result(asyncio.get_running_loop())
                await self._stop.wait()
                server.close()
                for task in self._active:
                    task.cancel()
                await asyncio.gather(*self._active, return_exceptions=True)

    def run(self) -> None:
        try:
            asyncio.run(self._serve())
        except Exception:
            self._failed = True
            if not self._ready.done():
                self._ready.set_exception(ValueError(_UNAVAILABLE))


@contextmanager
def plan_relay(
    provider: ProviderConfig, plan: AnalysisPlan, *, version: str, auth_mode: str
) -> Iterator[PlanRelay]:
    qualify_plan_transport(provider, version=version, auth_mode=auth_mode)
    relay = PlanRelay(provider, plan)
    thread = threading.Thread(target=relay.run, name="ocr-plan", daemon=True)
    thread.start()
    try:
        try:
            relay._ready.result(timeout=10)
        except TimeoutError:
            raise ValueError(_UNAVAILABLE) from None
        yield relay
    finally:

        def stop(ready: Future[asyncio.AbstractEventLoop]) -> None:
            if ready.exception() is None:
                with suppress(RuntimeError):
                    ready.result().call_soon_threadsafe(relay._stop.set)

        relay._ready.add_done_callback(stop)
        thread.join(timeout=5)
        if thread.is_alive() or relay._failed:
            raise ValueError(_UNAVAILABLE)
        relay.closed = True
