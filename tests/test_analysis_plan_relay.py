"""Lifecycle and transport controls at both sides of the private plan channel."""

import http.client
import json
import socket
import threading
from contextlib import contextmanager
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import analysis_plan, review_runner
from ocr_toolkit.analysis_plan import AnalysisPlan
from ocr_toolkit.provider_config import provider_config_from_environment
from ocr_toolkit.providers import plan_relay
from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab

BODY = b'{ "model":"m", "messages":[{"role":"user","content":"review only"}] }'
PLAN = AnalysisPlan("Private impact claim.")


def _provider(url, **extra):
    return provider_config_from_environment(
        {"OCR_LLM_URL": url, "OCR_LLM_TOKEN": "synthetic-key", "OCR_LLM_MODEL": "m", **extra}
    )


@contextmanager
def _relay(url, **extra):
    provider = _provider(url, **extra)
    with plan_relay.plan_relay(provider, PLAN, version="1.14.12", auth_mode="api-key") as relay:
        settings = relay.native_settings()
        root = urlsplit(settings["url"])
        assert root.hostname == "127.0.0.1"
        assert "synthetic-key" not in repr(settings)
        yield (
            root,
            {
                "Authorization": "Bearer " + settings["auth_token"],
                "Content-Type": "application/json",
            },
            relay,
        )
    assert not relay.delivered
    assert not any(t.name == "ocr-plan" for t in threading.enumerate())
    with pytest.raises(OSError):
        socket.create_connection((root.hostname, root.port), timeout=1)


def _send(root, headers, body=BODY, target="/v1/chat/completions"):
    connection = http.client.HTTPConnection(root.hostname, root.port, timeout=5)
    try:
        connection.request("POST", target, body, headers)
        response = connection.getresponse()
        if response.status == 429:
            assert response.headers["Retry-After"] == "15"
            assert response.headers["X-Should-Retry"] == "false"
            assert "Set-Cookie" not in response.headers
        return response.status, response.read()
    finally:
        connection.close()


@pytest.mark.parametrize(
    "mode",
    [
        "normal",
        "redirect",
        "cookie",
        "compressed",
        "partial",
        "closed",
        "budget",
        "size",
        "calls",
        "total",
        "error",
    ],
)
def test_scoped_https_transport(tmp_path, monkeypatch, mode, capsys):
    seen = []

    def serve(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        seen.append(
            (
                self.path,
                body,
                self.headers.get("X-Credential"),
                self.headers.get("X-Project"),
                self.headers.get("Cookie"),
                self.headers.get("Authorization"),
            )
        )
        if mode == "closed":
            self.close_connection = True
            return
        response = b'{"ok":true}' if mode != "error" else b'{"secret":"never echo upstream error"}'
        self.send_response({"redirect": 307, "error": 429}.get(mode, 200))
        if mode == "error":
            self.send_header("Retry-After", "15")
            self.send_header("X-Should-Retry", "false")
            self.send_header("Set-Cookie", "server=value")
        if mode == "redirect":
            self.send_header("Location", "/other-endpoint")
        if mode == "cookie":
            self.send_header("Set-Cookie", "server=value")
        if mode == "compressed":
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(response) + (1 if mode == "partial" else 0)))
        self.end_headers()
        self.wfile.write(response)

    monkeypatch.setattr(_GitLabHandler, "do_POST", serve, raising=False)
    if mode == "size":
        monkeypatch.setattr(plan_relay, "_MAX_RESPONSE", 8)
    if mode == "budget":
        monkeypatch.setattr(plan_relay, "_MAX_TOTAL", len(BODY))
    if mode == "calls":
        monkeypatch.setattr(plan_relay, "_MAX_CALLS", 0)
    if mode == "total":
        monkeypatch.setattr(plan_relay, "_MAX_TOTAL", len(BODY) - 1)
    with (
        _https_gitlab(tmp_path / "tls") as root,
        _relay(
            root + "/v1",
            OCR_LLM_EXTRA_HEADERS='{"X-Project":"synthetic-peer"}',
            OCR_LLM_AUTH_HEADER="X-Credential",
        ) as (url, headers, relay),
    ):
        for _ in range(2 if mode == "cookie" else 1):
            status, payload = _send(url, headers)
            assert status == {"normal": 200, "cookie": 200, "error": 429}.get(mode, 400)
            assert b"never echo" not in payload
            if status == 200:
                assert payload == b'{"ok":true}'
    expected = {
        "calls": ("request_limit", None),
        "total": ("request_limit", None),
        "closed": ("transport_failed", None),
        "redirect": ("response_rejected", 307),
        "error": ("provider_error", 429),
        "cookie": ("received", 200),
        "normal": ("received", 200),
    }.get(mode, ("response_rejected", 200))
    assert list(relay.exchanges) == [plan_relay.Exchange("primary", *expected)] * (
        2 if mode == "cookie" else 1
    )
    assert len(seen) == (0 if mode in {"calls", "total"} else 2 if mode == "cookie" else 1)
    assert all(
        row
        == (
            "/api/v4/v1/chat/completions",
            BODY,
            "Bearer synthetic-key",
            "synthetic-peer",
            None,
            None,
        )
        for row in seen
    )
    logs = capsys.readouterr()
    assert "synthetic-key" not in logs.err + logs.out and "never echo" not in logs.err + logs.out


def test_relay_keeps_bounded_closed_observations_and_ambiguous_origin(tmp_path, monkeypatch):
    received = []

    def serve(self):
        received.append(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_error(400, "synthetic-private-upstream-detail")

    monkeypatch.setattr(_GitLabHandler, "do_POST", serve, raising=False)
    with (
        _https_gitlab(tmp_path) as api,
        plan_relay.plan_relay(
            _provider(api + "/v1"), PLAN, version="1.14.16", auth_mode="api-key"
        ) as relay,
    ):
        settings = relay.native_settings()
        url = urlsplit(settings["url"])
        headers = {
            "Authorization": "Bearer " + settings["auth_token"],
            "Content-Type": "application/json",
        }
        assert relay.rejected_locally is None
        assert _send(url, headers)[0] == 400
        assert relay.rejected_locally is False
        assert relay.exchanges[-1] == plan_relay.Exchange("primary", "provider_error", 400)
        for _ in range(33):
            assert _send(url, headers, b'{"model":"wrong"}')[0] == 400
    assert received == [BODY]
    assert relay.closed and relay.rejected_locally is None and relay.omitted == 2
    assert len(relay.exchanges) == 32
    assert all(event == plan_relay.Exchange() for event in relay.exchanges)


def test_private_listener_refuses_foreign_and_malformed_requests(tmp_path, monkeypatch):
    seen = []

    def unexpected(self):
        seen.append(self.path)
        self.send_error(400)

    monkeypatch.setattr(_GitLabHandler, "do_POST", unexpected, raising=False)
    with _https_gitlab(tmp_path) as api, _relay(api) as (root, headers, relay):
        assert _send(root, headers, target="/other")[0] == 400
        assert _send(root, {**headers, "Authorization": "Bearer unrelated"})[0] == 400
        assert _send(root, {**headers, "Host": "example.invalid"})[0] == 400
        assert _send(root, {**headers, "Content-Type": "text/plain"})[0] == 400
        assert _send(root, {**headers, "Transfer-Encoding": "chunked"})[0] == 400
        assert _send(root, {**headers, "Content-Length": "0"})[0] == 400
        assert _send(root, {**headers, "Content-Length": "20000000"})[0] == 400
        assert _send(root, headers, b'{"model":"m","tools":[{"name":"submit_analysis"}]}')[0] == 400
        for line in (b"Bad", b"Content-Length: 1\r\ncontent-length: 2", b"non header: value"):
            with socket.create_connection((root.hostname, root.port), timeout=3) as client:
                client.sendall(b"POST /v1/chat/completions HTTP/1.1\r\n" + line + b"\r\n\r\n")
                assert client.recv(128).startswith(b"HTTP/1.1 400")
        assert not seen
        assert list(relay.exchanges) == [plan_relay.Exchange()]


@pytest.mark.parametrize("case", ["interrupt", "model", "provider", "providers", "missing"])
def test_private_config_binding_and_interrupt(tmp_path, monkeypatch, case):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("OCR_LLM_URL", "https://provider.example.invalid/v1")
    monkeypatch.setenv("OCR_LLM_TOKEN", "synthetic-key")
    monkeypatch.setenv("OCR_LLM_MODEL", "m")
    review_runner._write_isolated_runtime_config()
    state = review_runner.ReviewRunState(local=True, plan=PLAN, plan_version="1.14.12")
    original = review_runner.read_ocr_config()
    options = {}
    if case == "interrupt":
        with pytest.raises(KeyboardInterrupt), review_runner._plan_execution(state, options):
            assert "synthetic-key" not in repr(review_runner.read_ocr_config())
            assert "OCR_LLM_TOKEN" not in options["child_environment"]
            raise KeyboardInterrupt
    else:
        if case == "model":
            original["llm"]["model"] = "other"
        elif case == "missing":
            del original["llm"]
        else:
            original[case] = "other"
        review_runner.write_ocr_config(original)
        with (
            pytest.raises(review_runner.ReviewRunnerError, match="isolated"),
            review_runner._plan_execution(state, options),
        ):
            pytest.fail("accepted a changed provider")
    assert review_runner.read_ocr_config() == original
    assert not any(t.name == "ocr-plan" for t in threading.enumerate())


def test_listener_closes_pending_connections_and_caps_concurrency(monkeypatch):
    monkeypatch.setattr(plan_relay, "_CONNECTIONS", 1)
    with _relay("https://provider.example.invalid") as (root, _, _relay_instance):
        client = socket.create_connection((root.hostname, root.port), timeout=3)
        client.sendall(b"POST ")
        with socket.create_connection((root.hostname, root.port), timeout=3) as other:
            assert other.recv(1) == b""
    with client:
        assert client.recv(1) == b""


def test_unavailable_listener_is_terminal(monkeypatch):
    async def unavailable(*args, **kwargs):
        raise OSError("private setup")

    monkeypatch.setattr(plan_relay.asyncio, "start_server", unavailable)
    with (
        pytest.raises(ValueError, match="transport unavailable"),
        _relay("https://provider.example.invalid"),
    ):
        pytest.fail("unavailable transport accepted")


@pytest.mark.parametrize("header", ["Host", "Transfer-Encoding", "Content-Length", "Cookie"])
def test_operator_cannot_replace_http_framing(header):
    with (
        pytest.raises(ValueError, match="transport settings"),
        _relay(
            "https://provider.example.invalid",
            OCR_LLM_EXTRA_HEADERS=json.dumps({header: "invalid"}),
        ),
    ):
        pytest.fail("framing override accepted")


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--analysis=false"],
        ["--analysis=auto"],
        ["--analysis=advice"],
        ["--analysis", "--analysis"],
        ["--analysis", "--provider", "other"],
        ["--analysis", "--model=other"],
    ],
)
def test_mode_refusal_before_read_and_execution(tmp_path, monkeypatch, args):
    monkeypatch.setattr(analysis_plan, "_read_markdown", lambda *_: pytest.fail("read plan"))
    monkeypatch.setenv("OCR_ANALYSIS", "true")
    with pytest.raises(review_runner.ReviewRunnerError):
        review_runner.run_evidence_review(
            tmp_path / "result", tmp_path / "stderr", args, local=True, plan_path="PLAN.md"
        )
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("case", ["missing", "sensitive", "alias", "chatgpt"])
def test_rejected_plan_preserves_existing_artifacts(tmp_path, monkeypatch, case):
    plan = tmp_path / "plan.md"
    result = tmp_path / "result.json"
    stderr = tmp_path / "stderr"
    result.write_text("unchanged")
    stderr.write_text("unchanged")
    monkeypatch.setenv("OCR_LLM_AUTH_MODE", "chatgpt" if case == "chatgpt" else "api-key")
    if case != "missing":
        plan.write_text("Review the CLI." if case != "sensitive" else "alice@example.invalid")
    with pytest.raises(review_runner.ReviewRunnerError):
        review_runner.run_evidence_review(
            plan if case == "alias" else result,
            stderr,
            ["--analysis"],
            local=True,
            plan_path=str(plan),
        )
    assert result.read_text() == stderr.read_text() == "unchanged"
    if case == "alias":
        assert plan.read_text() == "Review the CLI."


@pytest.mark.parametrize(
    ("delay", "expected"),
    [
        ("Wed, 21 Oct 2015 07:28:00 GMT", b"Retry-After: Wed, 21 Oct 2015 07:28:00 GMT\r\n"),
        ("Wed, 99 Oct 2015 07:28:00 GMT", b""),
        ("0001", b"Retry-After: 1\r\n"),
        ("15, 20", b""),
        ("unknown", b""),
    ],
)
def test_retry_controls_are_closed(delay, expected):
    headers = plan_relay.httpx2.Headers({"Retry-After": delay, "X-Should-Retry": "not boolean"})
    assert plan_relay._retry_headers(headers) == expected
